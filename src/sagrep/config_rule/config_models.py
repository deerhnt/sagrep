"""Resolved settings records shared independently of configuration loading."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re

from ..constant import DEFAULT_EXCERPT_LINES_MAX


@dataclass(frozen=True)
class Config:
    """Configuration object holding resolved values."""

    env_path: Path
    scan_paths: list[Path]

    rules_dir: str
    rules_gen_dir: str
    rules_path: Path
    append_rules_paths: list[Path]

    sgconfig_path: Path

    rule_filter_ids: list[re.Pattern[str]]
    rule_filter_files: list[re.Pattern[str]]
    find_opts: list[str] | None

    no_rules_gen: bool
    no_annotations: bool

    output_text_max: int
    output_lines_max: int

    separate: bool
    verbose: int | None = None
    use_gitignore: bool = True
    config_file: Path | None = None
    raw_scan_paths: tuple[str, ...] = ()
    legacy_path: bool = False
    output_excerpt_lines_max: int = DEFAULT_EXCERPT_LINES_MAX
    color: bool = False
    find_bin_path: Path | None = None
    ast_grep_bin_path: Path | None = None
    json_output: dict[str, bool] = field(default_factory=dict)
    rule_filter_annotations: frozenset[str] = frozenset()
    meta: dict[str, str] = field(default_factory=dict)
    cli_rule_selection: bool = False

    @property
    def has_rule_filter(self) -> bool:
        return bool(self.rule_filter_files or self.rule_filter_ids)

    @property
    def includes_named_rules(self) -> bool:
        if self.cli_rule_selection:
            return bool(self.rule_filter_ids) or not self.rule_filter_annotations
        return self.has_rule_filter or not self.rule_filter_annotations

    def matches_annotation(self, name: str, *, is_yaml: bool) -> bool:
        """Select a direct annotation finding by directive name and declaration route."""
        if self.cli_rule_selection:
            if self.rule_filter_files and not is_yaml:
                return False
            if not self.rule_filter_ids and not self.rule_filter_annotations:
                return True
        elif not self.has_rule_filter and not self.rule_filter_annotations:
            return True
        return name in self.rule_filter_annotations


@dataclass(frozen=True)
class Env:
    """Environment values."""

    sgconfig_base_path: Path
    working_path: Path
    rules_paths: list[Path]
    gen_path: Path


@dataclass(frozen=True, slots=True)
class DirectRunSettings:
    """Keep only settings consumed by direct search, separate from Scan preparation."""

    scan_paths: list[Path]
    use_gitignore: bool
    output_text_max: int
    output_lines_max: int
    config_file: Path | None
    raw_scan_paths: tuple[str, ...]
    ignored_settings: tuple[str, ...]
    output_excerpt_lines_max: int = DEFAULT_EXCERPT_LINES_MAX
    color: bool = False
    find_opts: list[str] | None = None
    find_bin_path: Path | None = None
    ast_grep_bin_path: Path | None = None
    json_output: dict[str, bool] = field(default_factory=dict)
    meta: dict[str, str] = field(default_factory=dict)
