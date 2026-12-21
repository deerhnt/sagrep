"""Select rule files and entries independently of output generation."""

import re
from pathlib import Path

from ..diagnostics import Diagnostics
from .rule_models import RuleEntry, RuleFile


class RuleSelector:
    """Select rule files and entries using configured filename and rule-ID filters.

    Owns the configured filename and rule-id filters so the selection
    rules have a single reason to change.
    """

    def __init__(
        self,
        rule_filter_files: list[re.Pattern[str]] | None = None,
        rule_filter_ids: list[re.Pattern[str]] | None = None,
        *, include_rules: bool = True, diagnostics: Diagnostics | None = None,
    ) -> None:
        self._file_patterns = rule_filter_files or []
        self._id_patterns = rule_filter_ids or []
        self._include_rules = include_rules
        self._diagnostics = diagnostics

    def select_rule_files(self, rule_files: list[RuleFile]) -> list[RuleFile]:
        """Gate opt-in basenames before the loader reads YAML."""
        sorted_rule_files = sorted(rule_files, key=lambda entry: entry.file_path)

        selected = [
            rule_file
            for rule_file in sorted_rule_files
            if self._matches_filename(rule_file.file_path.name)
        ]
        self._log_selection("filename_filter", [str(file.file_path) for file in sorted_rule_files], {str(file.file_path) for file in selected})
        return selected

    def _matches_filename(self, basename: str) -> bool:
        if self._file_patterns:
            return any(pattern.search(basename) for pattern in self._file_patterns)
        return not basename.startswith("_")

    def select_rule_entries(self, rule_entries: list[RuleEntry]) -> list[RuleEntry]:
        """Return rule entries whose id matches any configured pattern."""
        if not self._include_rules:
            selected = []
        elif self._id_patterns:
            selected = [
                rule_entry
                for rule_entry in rule_entries
                if self.matches_rule_id(rule_entry.rule_id)
            ]
        else:
            selected = rule_entries
        self._log_selection("rule_id_filter", [entry.rule_id for entry in rule_entries], {entry.rule_id for entry in selected})
        return selected

    def matches_rule_id(self, rule_id: str) -> bool:
        return self._include_rules and (
            not self._id_patterns or any(pattern.search(rule_id) for pattern in self._id_patterns)
        )

    def can_select_ast_entry(self, entry: RuleEntry) -> bool:
        """Keep multi-language entries eligible until their generated IDs are known."""
        return self._include_rules and ("languages" in entry.data or self.matches_rule_id(entry.rule_id))

    def _log_selection(self, reason: str, inputs: list[str], selected: set[str]) -> None:
        """Report actual selection decisions without loading excluded rule files."""
        if self._diagnostics is not None:
            self._diagnostics.log_stage("selection." + reason, candidates=len(inputs), selected=len(selected), excluded=len(inputs) - len(selected))
            for value in inputs:
                status = "selected" if value in selected else "excluded"
                target = self._diagnostics.format_path(Path(value)) if reason == "filename_filter" else value
                self._diagnostics.log_detail("selection", f"{status} reason={reason} target={target}")
