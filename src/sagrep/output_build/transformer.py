"""Normalize native AST responses and render accepted search branches.

Native normalization validates JSON and splits occurrences using metadata.find.
Public conversion handles paths and branch positions without count decisions.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Literal, Pattern, cast

from ..shared.types import FindingRange, JsonObject
from ..constant import LANGUAGE_RAW, META_FIND
from ..shared.exceptions import SaGrepOutputParseError
from ..diagnostics import Diagnostics
from ..shared.module import PathResolver
from ..config_rule.rule_converter import FilePathConverter
from ..config_rule.rule_models import RuleEntry
from ..extended_directive.occurs import StringRuleResults, ZeroMatchFinding
from ..annotation.models import AnnotationResult
from ..string_search.models import SearchResult
from .models import AnnotationOccurs, Finding, SearchHint


class PreTransformer:
    """Validate native JSON and normalize AST result units before counting.

    Findings are ast-grep's own match objects -- this transformer only
    rewrites their `text`, `range`, `labels`, and source `lines` fields.
    """

    def __init__(
        self,
        patterns: dict[str, Pattern[str]] | None = None,
    ) -> None:
        """Build the transformer.

        Args:
            patterns: Optional map of ruleId -> pattern, used to override
                or supplement whatever pattern would otherwise be recovered
                from a finding's `metadata.find` field. Pass compiled patterns;
                use `re.compile(re.escape(value))` for literal matching. Findings whose
                ruleId has no override and whose `metadata` carries no
                `find` key, and findings with zero or one match, pass
                through unchanged.
        """
        self._explicit_patterns = dict(patterns) if patterns is not None else {}

    def parse_json(self, raw_stdout: str, *, multiple_arrays: bool = False) -> list[JsonObject]:
        """Validate native arrays; accept a batch sequence only for explicit find-backed scans."""
        if not raw_stdout.strip():
            return []
        decoder = json.JSONDecoder()
        whitespace = re.compile(r"[ \t\r\n]*")
        position = 0
        parsed_array = False
        findings: list[JsonObject] = []
        try:
            while position < len(raw_stdout):
                position = whitespace.match(raw_stdout, position).end()
                if position == len(raw_stdout):
                    break
                if parsed_array and not multiple_arrays:
                    raise json.JSONDecodeError("Extra data", raw_stdout, position)
                data, position = decoder.raw_decode(raw_stdout, position)
                batch = self._validate_native_array(data, raw_stdout)
                if parsed_array:
                    findings.extend(batch)
                else:
                    findings = batch
                parsed_array = True
        except json.JSONDecodeError as exc:
            raise SaGrepOutputParseError(f"ast-grep stdout was not valid JSON: {exc}", raw_output=raw_stdout) from exc
        return findings

    def _validate_native_array(self, data: object, raw_stdout: str) -> list[JsonObject]:
        """Validate an unchecked decoded JSON value before narrowing it to native matches."""
        if not isinstance(data, list) or not all(isinstance(item, dict) for item in data):
            raise SaGrepOutputParseError(
                "ast-grep JSON output was not the expected JSON array of matches", raw_output=raw_stdout,
            )
        return cast(list[JsonObject], data)

    def exclude_rules_sources(self, findings: list[JsonObject], base_path: Path) -> list[JsonObject]:
        """Remove reserved source matches before native result normalization."""
        paths = dict.fromkeys(path for finding in findings if isinstance(path := finding.get("file"), str) and path)
        excluded = {path for path in paths if PathResolver.is_rule_source(Path(path), base_path)}
        if not excluded:
            return findings
        return [finding for finding in findings if not isinstance(path := finding.get("file"), str) or path not in excluded]

    def transform(
        self, findings: list[JsonObject], separate: bool = True, *, rule_entries: list[RuleEntry] | None = None,
    ) -> list[JsonObject]:
        if not separate:
            return findings
        metadata_by_id = {
            entry.rule_id: metadata for entry in rule_entries or []
            if isinstance(metadata := entry.data.get("metadata"), dict)
        }
        pieces = []
        for finding in findings:
            rule_id = finding.get("ruleId")
            if finding.get("metadata") is None and isinstance(rule_id, str) and rule_id in metadata_by_id:
                finding = {**finding, "metadata": metadata_by_id[rule_id]}
            pieces.extend(self._normalize_finding(finding))
        return pieces

    def _normalize_finding(self, finding: JsonObject) -> list[JsonObject]:
        """Normalize one native result, retaining its original object unless it splits."""
        pattern = self._pattern_for(finding)
        text = finding.get("text")
        if pattern is None or not isinstance(text, str):
            return [finding]
        matches = list(pattern.finditer(text))
        return self._split(finding, text, matches) if len(matches) > 1 else [finding]

    def _pattern_for(self, finding: JsonObject) -> Pattern[str] | None:
        """Resolve the pattern to split `finding` on.

        An explicit override for the finding's ruleId wins; otherwise the
        pattern is recovered from the finding's `metadata.find` field.
        """
        rule_id = finding.get("ruleId")
        if isinstance(rule_id, str) and rule_id in self._explicit_patterns:
            return self._explicit_patterns[rule_id]

        metadata = finding.get("metadata")
        if not isinstance(metadata, dict):
            return None

        raw_pattern = metadata.get(META_FIND)
        if not isinstance(raw_pattern, str) or not raw_pattern:
            return None

        return re.compile(raw_pattern)

    def _split(
        self,
        finding: JsonObject,
        text: str,
        matches: list[re.Match[str]],
    ) -> list[JsonObject]:
        """Split in match order, advancing coordinates only over unvisited text."""
        base_range = cast(FindingRange, finding["range"])
        label_style = self._label_style(finding)
        previous_end = 0
        previous_position = (
            base_range["byteOffset"]["start"],
            base_range["start"]["line"],
            base_range["start"]["column"],
        )
        lines = finding.get("lines")
        source_lines = lines.replace("\r\n", "\n").split("\n") if isinstance(lines, str) else None

        split_findings: list[JsonObject] = []
        for match in matches:
            matched_text = match.group()
            gap = text[previous_end:match.start()]
            match_range = self._range_for(gap, matched_text, previous_position)
            previous_end = match.end()
            previous_position = (
                match_range["byteOffset"]["end"],
                match_range["end"]["line"],
                match_range["end"]["column"],
            )

            split_finding = finding.copy()
            split_finding["text"] = matched_text
            split_finding["range"] = match_range
            split_finding["labels"] = [{"text": matched_text, "range": match_range, "style": label_style}]
            if source_lines is not None:
                split_finding["lines"] = self._excerpt_for_range(
                    source_lines, match_range, base_range["start"]["line"],
                )
            split_findings.append(split_finding)

        return split_findings

    def _excerpt_for_range(
        self, source_lines: list[str], match_range: FindingRange, base_line: int,
    ) -> str:
        """Select complete source lines covered by the half-open native range."""
        start_line = match_range["start"]["line"] - base_line
        end_line = match_range["end"]["line"] - base_line
        if end_line > start_line and match_range["end"]["column"] == 0:
            end_line -= 1
        return "\n".join(source_lines[start_line:end_line + 1])

    def _label_style(self, finding: JsonObject) -> str:
        labels = finding.get("labels")
        if not isinstance(labels, list) or not labels:
            return "primary"
        if isinstance(labels[0], dict):
            style = labels[0].get("style")
            if isinstance(style, str):
                return style
        return "primary"

    def _range_for(
        self,
        gap: str,
        matched_text: str,
        previous_position: tuple[int, int, int],
    ) -> FindingRange:
        """Advance from the previous match end over only the new gap and match."""
        previous_byte, previous_line, previous_column = previous_position
        start_line, start_col = self._advance(
            previous_line, previous_column, gap
        )
        end_line, end_col = self._advance(
            start_line, start_col, matched_text
        )

        byte_start = previous_byte + len(gap.encode("utf-8"))
        byte_end = byte_start + len(matched_text.encode("utf-8"))

        return {
            "byteOffset": {"start": byte_start, "end": byte_end},
            "start": {"line": start_line, "column": start_col},
            "end": {"line": end_line, "column": end_col},
        }

    def _advance(
        self, base_line: int, base_column: int, text: str
    ) -> tuple[int, int]:
        """Advance a position through the complete text, retaining newline and column semantics."""
        newline_count = text.count("\n")

        if newline_count == 0:
            return base_line, base_column + len(text)

        chars_after_last_newline = len(text) - text.rfind("\n") - 1
        return base_line + newline_count, chars_after_last_newline


class FindingConverter:
    """Convert accepted branch results to the public SaGrep format."""

    def __init__(self, path_converter: FilePathConverter, *, diagnostics: Diagnostics | None = None) -> None:
        self.path_converter = path_converter
        self._diagnostics = diagnostics

    def transform_direct_run_ast(
        self, findings: list[JsonObject], pattern: str, *, input_base_path: Path, is_regex: bool = False,
    ) -> list[Finding]:
        """Convert native direct matches with the user's hint and no managed rule identity."""
        hint: SearchHint = {"expression": pattern, "regex": is_regex}
        converted = [self._transform_finding(finding, input_base_path, hint=hint) for finding in findings]
        for finding in converted:
            finding["rule_id"] = None
        return converted

    def transform_direct_run_text(self, results: tuple[tuple[SearchResult, ...], ...]) -> list[Finding]:
        """Convert direct Text matches without manufacturing managed RuleEntry records."""
        findings: list[Finding] = []
        for group in results:
            for result in group:
                hint: SearchHint = {"expression": result.rule.search_value, "regex": result.rule.is_regex}
                message = self._message("", hint, "")
                for match in result.matches:
                    findings.append(self._source_finding(
                        match.source_path, match.matched_text, match.lines, match.line_number,
                        match.column_number, match.start_byte, language=LANGUAGE_RAW,
                        severity="info", message=message, search_hint=hint,
                    ))
        return findings

    def transform(
        self, findings: list[JsonObject],
        *, input_base_path: Path | None = None,
        rule_entries: list[RuleEntry] | None = None,
    ) -> list[Finding]:
        """Render AST findings from their native base into the public coordinate."""
        return self.transform_branches(
            findings, [], (), (), input_base_path=input_base_path, rule_entries=rule_entries,
        )

    def transform_branches(
        self, ast_findings: list[JsonObject], zero_match_findings: list[ZeroMatchFinding],
        string_results: tuple[StringRuleResults, ...], annotations: tuple[AnnotationResult, ...],
        *, input_base_path: Path | None = None,
        rule_entries: list[RuleEntry] | None = None,
    ) -> list[Finding]:
        """Convert accepted branches in AST, Text, YAML, then Comment order."""
        entries = {entry.rule_id: entry for entry in (rule_entries or [])}
        hints = {rule_id: self._entry_hint(entry) for rule_id, entry in entries.items()}
        ast = (
            [self._transform_finding(
                finding, input_base_path, entries.get(self._string_value(finding, "ruleId")),
                hints.get(self._string_value(finding, "ruleId")),
            ) for finding in ast_findings]
            + [self._transform_zero_match(
                finding, hints.get(finding.rule_id), entries.get(finding.rule_id),
            ) for finding in zero_match_findings]
        )
        text = self.transform_strings(string_results)
        dynamic = self.transform_annotations(annotations)
        if self._diagnostics is not None:
            self._diagnostics.log_stage("output.routes", ast=len(ast), text=len(text), annotation=len(dynamic))
        return ast + text + dynamic

    def transform_strings(self, results: tuple[StringRuleResults, ...]) -> list[Finding]:
        """Render accepted Text matches or one locationless zero-count result."""
        findings: list[Finding] = []
        for result in results:
            hint = self._entry_hint(result.entry)
            if not result.matches:
                if result.zero_match is None:
                    raise ValueError("Empty Text results require a zero-match record")
                finding = self._transform_zero_match(result.zero_match, hint)
                finding["language"] = LANGUAGE_RAW
                findings.append(finding)
                continue
            message = self._message(
                self._string_value(result.entry.data, "message"), hint,
                result.entry.rule_id, result.occurrence_message,
            )
            severity = self._string_value(result.entry.data, "severity", "error")
            for match in result.matches:
                finding = self._source_finding(
                    match.source_path, match.matched_text, match.lines, match.line_number,
                    match.column_number, match.start_byte, rule_id=result.entry.rule_id,
                    language=LANGUAGE_RAW, severity=severity, message=message, search_hint=hint,
                )
                if result.entry.occurs is not None:
                    finding["has_occurs"] = True
                findings.append(finding)
        return findings

    def transform_annotations(self, results: tuple[AnnotationResult, ...]) -> list[Finding]:
        """Render accepted matches, using directive origins only for zero counts."""
        findings: list[Finding] = []
        route_counts = {"yaml": 0, "comment": 0, "unknown": 0}
        for result in results:
            first_finding = len(findings)
            directive = result.directive
            rule = result.find_rule
            hint: SearchHint | None = (
                {"expression": rule.search_pattern, "regex": rule.is_regex} if rule is not None else None
            )
            occurs: AnnotationOccurs | None = None
            if rule is not None and directive.occurrence_options:
                occurs = {"conditions": list(directive.occurrence_options), "total": len(result.matches)}
            if not result.matches:
                message = self._annotation_message(result, hint, result.scope_kind, result.scope_names)
                finding = self._source_finding(
                    str(result.origin_path) if result.origin_path else "", "", "", result.origin_line, result.origin_column,
                    result.origin_byte_offset, language=result.language,
                    severity=directive.severity, message=message, search_hint=hint, kind="origin",
                    annotation=directive.directive_name,
                    annotation_scope=result.scope_kind or None,
                    annotation_occurs=occurs,
                )
                if hint is not None:
                    finding["zero_match_condition"] = hint["expression"]
                findings.append(finding)
            for position, (path, match) in enumerate(result.matches, start=1):
                scope_names = (path.parent.as_posix(),) if result.scope_kind == "dir" else result.scope_names
                message = self._annotation_message(result, hint, result.scope_kind, scope_names)
                findings.append(self._source_finding(
                    str(path), match.text, match.lines, match.line, match.column, match.start_byte,
                    language=result.language, severity=directive.severity, message=message, search_hint=hint,
                    annotation=directive.directive_name,
                    annotation_scope=result.scope_kind or None,
                    annotation_occurs={**occurs, "pos": position} if occurs is not None else None,
                ))
            route = result.route
            route_counts[route] += len(findings) - first_finding
            if self._diagnostics is not None:
                for index in range(first_finding, len(findings)):
                    self._diagnostics.log_detail(
                        "output.annotation", f"route={route} source={self._diagnostics.format_source_location(result.origin_path, result.source_location) or 'unknown'} "
                        f"language={result.language} directive={directive.directive_name} "
                        f"location={findings[index]['location']}",
                    )
        if self._diagnostics is not None:
            self._diagnostics.log_stage("output.annotation_routes", **route_counts)
        return findings

    def _annotation_message(
        self, result: AnnotationResult, hint: SearchHint | None, scope_kind: str,
        scope_names: tuple[str, ...],
    ) -> str:
        """Describe the actual result without changing custom or message-only text."""
        directive = result.directive
        rule = result.find_rule
        if directive.message.strip() or rule is None:
            return self._message(directive.message, hint, "")
        context = self._format_scope_context(scope_kind, scope_names)
        expression = json.dumps(rule.search_pattern, ensure_ascii=False)
        present = bool(result.matches)
        if directive.directive_name == "fire" and present:
            message = f"Matched regex {expression}" if rule.is_regex else f"Found text {expression}"
            return f"{message}{context}."
        noun = "regex" if rule.is_regex else "text"
        if rule.is_regex:
            outcome = "matched" if present else "did not match"
        else:
            outcome = "was found" if present else "was not found"

        if directive.directive_name == "require":
            message = f"Required {noun} {expression} {outcome}"
        elif directive.directive_name == "deny":
            message = f"Disallowed {noun} {expression} {outcome}"
        else:
            message = f"{noun.capitalize()} {expression} {outcome}"
        return f"{message}{context}."

    def _format_scope_context(self, kind: str, names: tuple[str, ...]) -> str:
        """Format context carried by the matched scope without re-resolving it."""
        if not kind or not names:
            return ""
        if kind == "dir":
            paths = tuple(dict.fromkeys(
                self._normalize_file_path(value).rstrip("/") + "/"
                for value in names
            ))
            if len(paths) == 1:
                return f' in path {json.dumps(paths[0], ensure_ascii=False)}'
            return " in paths " + ", ".join(json.dumps(path, ensure_ascii=False) for path in paths)
        if kind == "global":
            return f' in {json.dumps(self._normalize_file_path(names[0]), ensure_ascii=False)}'
        return f' in {json.dumps(names[0], ensure_ascii=False)} {kind}'

    def _source_finding(
        self, source_path: str, text: str, lines: str, line: int, column: int, byte_offset: int,
        *, rule_id: str = "", language: str = "", severity: str = "error", message: str = "",
        kind: Literal["match", "origin"] = "match", search_hint: SearchHint | None = None,
        annotation: str | None = None,
        annotation_scope: str | None = None,
        annotation_occurs: AnnotationOccurs | None = None,
    ) -> Finding:
        """Retain one-based source positions at the shared public output boundary."""
        finding: Finding = {
            "rule_id": self._known_rule_id(rule_id),
            "language": language or None, "severity": severity, "message": message,
            "search_hint": search_hint,
            "location": {
                "kind": kind, "path": self._normalize_file_path(source_path),
                "line": max(1, line), "column": max(1, column),
                "byte_offset": byte_offset,
            } if source_path else None,
            "matched_text": text, "source_excerpt": lines,
        }
        if annotation is not None:
            finding["annotation"] = annotation
        if annotation_scope is not None:
            finding["annotation_scope"] = annotation_scope
        if annotation_occurs is not None:
            finding["annotation_occurs"] = annotation_occurs
        return finding

    def _transform_finding(
        self, finding: JsonObject,
        input_base_path: Path | None = None,
        entry: RuleEntry | None = None, hint: SearchHint | None = None,
    ) -> Finding:
        finding_range = cast(FindingRange, finding["range"])
        text = self._string_value(finding, "text")
        rule_id = self._string_value(finding, "ruleId")
        path = self._normalize_file_path(self._string_value(finding, "file"), input_base_path)

        message = self._string_value(finding, "message")
        if entry is not None and not self._string_value(entry.data, "message").strip():
            message = ""

        converted: Finding = {
            "rule_id": self._known_rule_id(rule_id),
            "language": self._string_value(finding, "language") or None,
            "severity": self._string_value(finding, "severity", "info"),
            "message": self._message(message, hint, rule_id, self._string_value(finding, "occurrence_message")),
            "search_hint": hint,
            "location": {
                "kind": "match", "path": path,
                "line": finding_range["start"]["line"] + 1,
                "column": finding_range["start"]["column"] + 1,
                "byte_offset": finding_range["byteOffset"]["start"],
            } if path else None,
            "matched_text": text,
            "source_excerpt": self._string_value(finding, "lines"),
        }
        if entry is not None and entry.occurs is not None:
            converted["has_occurs"] = True
        return converted

    def _transform_zero_match(
        self, finding: ZeroMatchFinding, hint: SearchHint | None, entry: RuleEntry | None = None,
    ) -> Finding:
        converted: Finding = {
            "rule_id": self._known_rule_id(finding.rule_id),
            "language": None,
            "severity": finding.severity,
            "message": self._message(finding.message, hint, finding.rule_id, finding.occurrence_message),
            "search_hint": hint,
            "location": None,
            "matched_text": "",
            "source_excerpt": "",
        }
        if hint is not None:
            converted["zero_match_condition"] = hint["expression"]
        elif entry is not None:
            condition = entry.data.get("rule")
            if isinstance(condition, dict):
                converted["zero_match_condition"] = json.dumps(
                    condition, ensure_ascii=False, separators=(",", ":"),
                )
        return converted

    def _entry_hint(self, entry: RuleEntry) -> SearchHint | None:
        """Select one direct expression, allowing only one AST combinator level."""
        if entry.is_string_rule:
            return self._node_hint(entry.data)
        rule = entry.data.get("rule")
        if not isinstance(rule, dict):
            return None
        node = cast(JsonObject, rule)
        hint = self._node_hint(node)
        if hint is not None:
            return hint
        for name in ("all", "any"):
            children = node.get(name)
            if not isinstance(children, list):
                continue
            for child in children:
                if isinstance(child, dict):
                    hint = self._node_hint(cast(JsonObject, child))
                    if hint is not None:
                        return hint
        return None

    def _node_hint(self, node: JsonObject) -> SearchHint | None:
        """Read direct pattern/context/regex text without traversing rule relations."""
        pattern = node.get("pattern")
        if isinstance(pattern, dict):
            pattern = pattern.get("context")
        if isinstance(pattern, str) and pattern:
            return {"expression": pattern, "regex": False}
        regex = node.get("regex")
        if isinstance(regex, str) and regex:
            return {"expression": regex, "regex": True}
        return None

    def _message(self, message: str, hint: SearchHint | None, rule_id: str, suffix: str = "") -> str:
        """Fill an empty base diagnostic before appending its count diagnostic."""
        if not message.strip():
            subject = hint["expression"] if hint is not None else self._known_rule_id(rule_id)
            message = f"Triggered - {subject}" if subject else "Triggered."
        return message + suffix

    def _known_rule_id(self, rule_id: str) -> str | None:
        """Represent missing rule identities as absence."""
        return rule_id or None

    def _string_value(
        self,
        finding: JsonObject,
        key: str,
        default: str = "",
    ) -> str:
        value = finding.get(key)
        return value if isinstance(value, str) else default

    def _normalize_file_path(self, file_path: str, input_base_path: Path | None = None) -> str:
        if not file_path:
            return ""
        return self.path_converter.convert_finding_path(file_path, input_base_path)
