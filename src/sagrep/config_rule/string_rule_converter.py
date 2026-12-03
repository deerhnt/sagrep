"""Prepare loaded Text YAML rules without loading or searching source files."""

from dataclasses import dataclass
from glob import escape
from pathlib import Path

import regex

from ..shared.types import JsonObject
from ..constant import ENGINE_TEXT, RULE_FILE_EXTENSIONS
from ..extended_directive.directives import FileExtensionsDirective
from ..string_search.models import PathSpec, SearchRule
from .rule_converter import FileExtensionsConverter, FilePathConverter
from .rule_models import RuleEntry, RuleFile


@dataclass(frozen=True, slots=True)
class StringRuleInputs:
    """Retain one rule's metadata and search inputs in an explicit path coordinate."""

    entry: RuleEntry
    search_base_path: Path
    path_specs: tuple[PathSpec, ...]


class StringRuleConverter:
    """Convert a loaded Text rule into search inputs, leaving execution separate."""

    def __init__(
        self,
        path_converter: FilePathConverter,
        extensions_converter: FileExtensionsConverter | None = None,
    ) -> None:
        self._path_converter = path_converter
        self._extensions_converter = (
            extensions_converter if extensions_converter is not None else FileExtensionsConverter()
        )

    def convert(
        self,
        entry: RuleEntry,
        rule_file: RuleFile,
        configured_path_globs: tuple[str, ...],
    ) -> StringRuleInputs:
        """Prepare one rule; fallback globs use the converter's sgconfig coordinate."""
        try:
            if not entry.is_string_rule:
                raise ValueError(f"Text preparation requires engine: {ENGINE_TEXT}")
            rules = self._search_rules(entry)
            path_globs = self._path_globs(entry, rule_file, configured_path_globs)
            path_spec = PathSpec(path_globs=path_globs, rules=rules, native_scope=bool(entry.data.get("files")))
        except ValueError as exc:
            location = entry.source_location if entry.source_path else str(rule_file.file_path)
            raise ValueError(f"{location}: rule {entry.rule_id!r}: {exc}") from exc

        return StringRuleInputs(
            entry=entry,
            search_base_path=self._path_converter.sgconfig_base_path,
            path_specs=(path_spec,),
        )

    def _search_rules(self, entry: RuleEntry) -> tuple[SearchRule, ...]:
        """Expand expressions in mapping order and validate regex syntax."""
        rules: list[SearchRule] = []
        for field_name, value in entry.data.items():
            if field_name not in {"pattern", "regex"}:
                continue
            if not isinstance(value, str) or not value:
                raise ValueError(f"{field_name} expression must be a non-empty string")
            rules.append(SearchRule(value, rule_id=entry.rule_id))
            if field_name == "regex":
                try:
                    regex.compile(value)
                except regex.error as exc:
                    raise ValueError(f"invalid regex expression: {exc}") from exc
                rules.append(SearchRule(value, is_regex=True, rule_id=entry.rule_id))

        if not rules:
            raise ValueError("at least one pattern or regex expression is required")
        return tuple(rules)

    def _path_globs(
        self,
        entry: RuleEntry,
        rule_file: RuleFile,
        configured_path_globs: tuple[str, ...],
    ) -> tuple[str, ...]:
        """Compose extension scopes and resolve them in the existing path coordinate."""
        has_rule_scope = "files" in entry.data
        extensions = (
            FileExtensionsDirective.parse(entry.data[RULE_FILE_EXTENSIONS]).extensions
            if RULE_FILE_EXTENSIONS in entry.data else ()
        )
        input_base = self._path_converter.sgconfig_base_path
        if rule_file.is_scan_rule:
            if rule_file.base_path is None:
                raise ValueError("Scan rule files require a base_path")
            input_base = rule_file.base_path
            if not has_rule_scope or entry.data["files"] == []:
                owner = escape(self._path_converter.resolve_pattern(input_base.as_posix(), input_base))
                scopes = self._extensions_converter.convert_search_file_scopes(("",), extensions) if extensions else ("**",)
                return tuple(f"{owner}/{scope}" for scope in scopes)
        if has_rule_scope:
            patterns = self._file_patterns(entry.data)
        else:
            patterns = configured_path_globs
            if not patterns:
                raise ValueError("configured candidate targets are required when files is omitted")

        patterns = patterns or ("",)
        if extensions:
            patterns = self._extensions_converter.convert_search_file_scopes(patterns, extensions)
        return tuple(
            self._path_converter.resolve_pattern(pattern, input_base, escape_owner=rule_file.is_scan_rule)
            for pattern in patterns
        )

    def _file_patterns(self, document: JsonObject) -> tuple[str, ...]:
        """Validate file scopes without coercing scalar or non-string values."""
        files = document.get("files")
        if not isinstance(files, list) or not all(isinstance(pattern, str) for pattern in files):
            raise ValueError("files must be a list of strings")
        return tuple(files)
