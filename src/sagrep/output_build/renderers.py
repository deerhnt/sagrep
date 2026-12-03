"""Serialize the shared report without changing its contents or writing output."""

from abc import ABC, abstractmethod
from collections import Counter
from collections.abc import Iterator
import json
import textwrap
import unicodedata
from typing import TypedDict

from ..shared.types import JsonObject
from ..constant import DEFAULT_EXCERPT_LINES_MAX, SEVERITIES
from .models import Finding, Report


class OccursPosition(TypedDict):
    pos: int
    total: int


class ReportRenderer(ABC):
    """Share presentation rules across the Text and JSON renderers."""

    _SHORTEN_THRESHOLD = 50
    _HEAD_SUFFIX = " ..."
    _MIDDLE_MARKER = "  ...  "

    @abstractmethod
    def render(self, report: Report) -> str:
        """Return the report presentation with one final newline."""
        raise NotImplementedError

    def _positioned_findings(self, findings: list[Finding]) -> Iterator[tuple[Finding, OccursPosition | None]]:
        """Assign one-based positions to eligible findings without reordering the report."""
        rule_ids = [finding["rule_id"] if finding.get("has_occurs") else None for finding in findings]
        totals = Counter(rule_id for rule_id in rule_ids if rule_id is not None)
        positions: Counter[str] = Counter()
        for finding, rule_id in zip(findings, rule_ids):
            annotation_occurs = finding.get("annotation_occurs")
            if annotation_occurs is not None and "pos" in annotation_occurs:
                yield finding, {"pos": annotation_occurs["pos"], "total": annotation_occurs["total"]}
            elif rule_id is None:
                yield finding, None
            else:
                positions[rule_id] += 1
                yield finding, {"pos": positions[rule_id], "total": totals[rule_id]}

    def _shorten_text(self, value: str, limit: int) -> str:
        """Retain a head or head/tail within a positive character limit."""
        if limit <= 0 or len(value) <= limit:
            return value
        if len(value) < self._SHORTEN_THRESHOLD or limit < self._SHORTEN_THRESHOLD:
            if limit <= len(self._HEAD_SUFFIX):
                return self._HEAD_SUFFIX[:limit]
            return value[:limit - len(self._HEAD_SUFFIX)] + self._HEAD_SUFFIX
        available = limit - len(self._MIDDLE_MARKER)
        head = available // 2
        tail = available - head
        return value[:head] + self._MIDDLE_MARKER + value[-tail:]


class JsonRenderer(ReportRenderer):
    """Serialize reports as compact or indented UTF-8-compatible JSON."""

    def __init__(
        self, pretty: bool = False, *, output_text_max: int = 0, output_lines_max: int = 0,
        json_output: dict[str, bool] | None = None,
    ) -> None:
        self._pretty = pretty
        self._output_text_max = output_text_max
        self._output_lines_max = output_lines_max
        self._json_output = dict(json_output) if json_output is not None else {}

    def render(self, report: Report) -> str:
        """Escape lone surrogate source bytes while preserving normal Unicode JSON text."""
        findings = [
            self._serialize_finding(finding, occurs)
            for finding, occurs in self._positioned_findings(report["findings"])
        ]
        serialized: JsonObject = {}
        for key, value in report.items():
            if key == "filters_hint":
                continue
            if key == "summary" and self._json_output.get("filters_hint", True):
                if filters_hint := report.get("filters_hint"):
                    serialized["filters_hint"] = dict(filters_hint)
            serialized[key] = findings if key == "findings" else value
        text = json.dumps(
            serialized, ensure_ascii=False, indent=2 if self._pretty else None,
            separators=None if self._pretty else (",", ":"),
        )
        return text.encode("utf-8", errors="backslashreplace").decode("utf-8") + "\n"

    def _serialize_finding(self, finding: Finding, occurs: OccursPosition | None) -> JsonObject:
        result: JsonObject = {}
        for key, value in finding.items():
            if key in {"annotation_scope", "annotation_occurs", "has_occurs", "zero_match_condition"}:
                continue
            if self._json_output.get(key, True):
                result[key] = value
            if key == "search_hint" and self._json_output.get("found_hint", True):
                if annotation_occurs := finding.get("annotation_occurs"):
                    result["found_hint"] = {"occurs": annotation_occurs}
                elif occurs is not None:
                    result["found_hint"] = {"occurs": occurs}
        if self._json_output.get("matched_text", True):
            result["matched_text"] = self._shorten_text(finding["matched_text"], self._output_text_max)
        if self._json_output.get("source_excerpt", True):
            result["source_excerpt"] = self._shorten_text(finding["source_excerpt"], self._output_lines_max)
        return result


class TextRenderer(ReportRenderer):
    """Present findings as plain diagnostic blocks with escaped controls."""

    def __init__(
        self, *, output_lines_max: int = 0,
        output_excerpt_lines_max: int = DEFAULT_EXCERPT_LINES_MAX,
        color: bool = False,
    ) -> None:
        if isinstance(output_excerpt_lines_max, bool) or not isinstance(output_excerpt_lines_max, int) or output_excerpt_lines_max <= 0:
            raise ValueError("output_excerpt_lines_max must be a positive integer")
        self._output_lines_max = output_lines_max
        self._output_excerpt_lines_max = output_excerpt_lines_max
        self._color = color

    def render(self, report: Report) -> str:
        summary = report["summary"]
        count = summary["findings"]
        files = summary["files"]
        errors = report["fix_required"]
        warnings = report["warnings"]
        status = self._colorize(report["result"].upper(), {"passed": "32", "failed": "31"}[report["result"]])
        result = f"Result: {status} ({errors} {'error' if errors == 1 else 'errors'}"
        if errors:
            result += " to fix"
        if warnings:
            result += f", {warnings} {'warning' if warnings == 1 else 'warnings'}"
        result += ")"
        filters = self._format_filters(report)
        counts = report["summary"]["by_severity"]
        metadata = self._format_metadata(report)
        header = "\n".join([
            *([*metadata, ""] if metadata else []),
            result,
            "",
            *([filters, ""] if filters else []),
            f"Summary: {count} {'finding' if count == 1 else 'findings'} in "
            f"{files} {'file' if files == 1 else 'files'}",
            "  " + " / ".join(f"{severity.capitalize()}: {counts[severity]}" for severity in SEVERITIES),
            "",
            "---",
        ])
        body = self._render_findings(report["findings"])
        return f"{header}\n{body}\n\n\nCompleted.\n"

    def _format_metadata(self, report: Report) -> list[str]:
        """Preserve metadata line breaks while escaping terminal controls."""
        meta = report.get("meta", {})
        return [
            "\n".join(self._escape(line) for line in value.replace("\r\n", "\n").split("\n"))
            for value in (meta.get("title", ""),)
            if value
        ]

    def _format_filters(self, report: Report) -> str:
        hint = report.get("filters_hint")
        if not hint:
            return ""
        counts = []
        if "files" in hint:
            counts.append(f"{hint['files']} files")
        if "rules" in hint:
            counts.append(f"{hint['rules']} rules")
        return "Filtered: " + ", ".join(counts)

    def _render_findings(self, findings: list[Finding]) -> str:
        return "\n\n".join(
            self._finding_block(finding, occurs)
            for finding, occurs in self._positioned_findings(findings)
        ) if findings else "No findings."

    def _finding_block(self, finding: Finding, occurs: OccursPosition | None) -> str:
        lines = [self._header(finding, occurs)]
        location = finding["location"]
        origin = location is not None and location["kind"] == "origin"
        message = self._escape(finding["message"].replace("\r\n", "\n").rstrip())
        if message:
            lines.append(f"  {message}")
        if annotation_occurs := finding.get("annotation_occurs"):
            conditions = self._escape(" and ".join(annotation_occurs["conditions"]))
            lines.append(f"  Count condition: {conditions} (actual: {annotation_occurs['total']})")
        if location is not None:
            label = "declared at" if origin else "at"
            lines.append(f'  {label} {self._escape(location["path"])}:'
                         f'{location["line"]}:{location["column"]}')
            if not origin and finding["source_excerpt"]:
                lines.append("")
                lines.extend(self._excerpt_lines(finding["source_excerpt"], location["line"]))
        condition = finding.get("zero_match_condition")
        if condition is not None:
            lines.extend(("", self._colorize(f"  - | {self._escape(condition)}", "2")))
        return "\n".join(lines)

    def _header(self, finding: Finding, occurs: OccursPosition | None) -> str:
        severity = finding["severity"]
        header = f"[{self._escape(severity[:1].upper() + severity[1:])}]"
        if finding["rule_id"] is not None:
            header += f' {self._escape(finding["rule_id"])}'
        elif "annotation" in finding:
            name = finding["annotation"]
            title = {
                "fire": "Annotation ", "require": "Annotation ", "deny": "Annotation ",
                "doc": "Document",
            }.get(name, "Message")
            scope = finding.get("annotation_scope")
            if scope == "dir":
                scope = "yaml"
            suffix = f" / {self._escape(scope)}" if scope else ""
            header += f" {title}(@{self._escape(name)}{suffix})"
        if occurs is not None:
            header += f' ({occurs["pos"]}/{occurs["total"]})'
        color = {"error": "31", "warning": "93", "info": "36", "hint": "94"}.get(severity)
        return self._colorize(header, color)

    def _colorize(self, value: str, color: str | None) -> str:
        if not self._color or color is None:
            return value
        return f"\x1b[{color}m{value}\x1b[0m"

    def _excerpt_lines(self, excerpt: str, start_line: int) -> list[str]:
        """Attach source numbers before selecting or shortening excerpt lines."""
        source = list(enumerate(textwrap.dedent(excerpt.replace("\r\n", "\n")).split("\n"), start=start_line))
        last_line = source[-1][0]
        maximum = self._output_excerpt_lines_max
        if len(source) > maximum:
            head = (maximum + 1) // 2
            tail = maximum // 2
            source = source[:head] + (source[-tail:] if tail else [])
        lines: list[str] = []
        previous = start_line - 1
        for number, line in self._limit_excerpt_lines(source):
            if number > previous + 1:
                lines.append("  ...")
            prefix = f"  {number} |"
            content = prefix + (f" {self._escape(line)}" if line else "")
            lines.append(self._colorize(content, "2"))
            previous = number
        if previous < last_line:
            lines.append("  ...")
        return lines

    def _limit_excerpt_lines(self, lines: list[tuple[int, str]]) -> list[tuple[int, str]]:
        """Share the character budget across retained lines without deleting coordinates."""
        if self._output_lines_max <= 0 or sum(len(text) for _, text in lines) + len(lines) - 1 <= self._output_lines_max:
            return lines
        remaining = max(0, self._output_lines_max - (len(lines) - 1))
        result: list[tuple[int, str]] = []
        for index, (number, line) in enumerate(lines):
            budget = remaining // (len(lines) - index)
            shortened = self._shorten_text(line, budget) if budget else ""
            result.append((number, shortened))
            remaining -= len(shortened)
        return result

    def _escape(self, value: str) -> str:
        """Escape terminal controls and formatting controls while preserving Unicode text."""
        escapes = {"\n": "\\n", "\r": "\\r", "\t": "\\t"}
        parts: list[str] = []
        for char in value:
            if char in escapes:
                parts.append(escapes[char])
            elif unicodedata.category(char) in {"Cc", "Cf", "Cs", "Zl", "Zp"}:
                code = ord(char)
                parts.append(f"\\x{code:02x}" if code <= 0xff else f"\\u{code:04x}")
            else:
                parts.append(char)
        return "".join(parts)
