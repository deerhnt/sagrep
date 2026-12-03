"""Centralized diagnostic logging for sagrep."""

from __future__ import annotations

import logging
import os
import sys
from collections.abc import Iterable, Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from textwrap import indent
from typing import TYPE_CHECKING

from .constant import VERBOSE_LEVEL_SYSTEM

if TYPE_CHECKING:
    from .config_rule.config_models import Config, Env
    from .config_rule.rule_models import RuleFile
    from .output_build.models import Report

LOG_FORMAT = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"


class Diagnostics:
    """Configure and render sagrep's command and environment diagnostics."""

    def __init__(self, log_output: str | None = None, *, logger: logging.Logger | None = None) -> None:
        self._logger = logger if logger is not None else logging.getLogger("sagrep")
        if log_output is not None and log_output not in {"none", "stdout", "stderr", "all"}:
            raise ValueError("log_output must be none, stdout, stderr, or all")
        self._log_output = log_output
        self._verbose_level: int | None = None

    @contextmanager
    def configure(
        self, verbose_level: int | None, log_level: str | None
    ) -> Iterator[None]:
        """Temporarily route diagnostics to stderr at the selected level."""
        effective_level = log_level or (
            "DEBUG" if verbose_level is not None else "WARNING"
        )
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(logging.Formatter(LOG_FORMAT))
        previous_handlers = self._logger.handlers[:]
        previous_level = self._logger.level
        previous_propagate = self._logger.propagate
        previous_verbose = self._verbose_level
        self._verbose_level = verbose_level
        self._logger.handlers[:] = [handler]
        self._logger.setLevel(getattr(logging, effective_level))
        self._logger.propagate = False

        try:
            yield
        finally:
            self._logger.handlers[:] = previous_handlers
            self._logger.setLevel(previous_level)
            self._logger.propagate = previous_propagate
            self._verbose_level = previous_verbose
            handler.close()

    def log_mode(
        self,
        verbose_level: int | None,
        log_level: str | None,
    ) -> None:
        """Summarize verbose and logging levels before other records."""
        effective_log_level = log_level or (
            "DEBUG" if verbose_level is not None else "WARNING"
        )
        level_source = "explicit" if log_level is not None else "default"
        summary = (
            f"verbose_level: {verbose_level if verbose_level is not None else '(disabled)'}\n"
            f"log_level: {effective_log_level} ({level_source})"
        )
        self._logger.info(
            "Diagnostics ->\n%s",
            self._indent_block(summary),
        )

    def log_command(self, command: str) -> None:
        """Log the command before execution or dry-run output."""
        if not self._debug_context_enabled():
            return
        self._logger.debug(
            "Command ->\n%s",
            self._indent_block(command, marker="# "),
        )

    def log_dry_run(self) -> None:
        """Explain why dry-run output has no report."""
        self._logger.info(
            "Dry run -> ast-grep was not executed; result report is unavailable."
        )

    def log_process_output(
        self, stdout: str, stderr: str,
    ) -> None:
        """Log selected raw streams independently of required execution errors."""
        selection = self._log_output or ("all" if self._verbose_level == VERBOSE_LEVEL_SYSTEM else "none")
        for name, value in (("stdout", stdout), ("stderr", stderr)):
            if value and selection in {name, "all"}:
                self._logger.debug("Command output (%s) ->\n%s", name, value)

    def log_stage(self, stage: str, **counts: int) -> None:
        """Emit measured stage counts when verbose diagnostics are enabled."""
        if self.is_enabled(1):
            values = ", ".join(f"{name}={value}" for name, value in counts.items())
            self._logger.info("Stage %s -> %s", stage, values)

    def log_detail(self, stage: str, detail: str, *, min_level: int = 2) -> None:
        """Emit an observed record at its minimum verbose level and severity."""
        if self.is_enabled(min_level):
            severity = logging.INFO if min_level == 1 else logging.DEBUG
            self._logger.log(severity, "Detail %s -> %s", stage, detail)

    def is_enabled(self, min_level: int) -> bool:
        """Check verbosity and severity before constructing a diagnostic payload."""
        severity = logging.INFO if min_level == 1 else logging.DEBUG
        return self._allows_level(min_level) and self._logger.isEnabledFor(severity)

    def _allows_level(self, min_level: int, *, when_unset: bool = False) -> bool:
        if self._verbose_level is None:
            return when_unset
        return self._verbose_level >= min_level

    def _debug_context_enabled(self) -> bool:
        """Retain explicit severity-only context logging without bypassing active verbosity."""
        return self._allows_level(2, when_unset=True) and self._logger.isEnabledFor(logging.DEBUG)

    def format_path(self, path: Path | None) -> str:
        """Render a diagnostic path relative to the current working directory."""
        return self._relative_path(path, Path.cwd()) if path is not None else "(none)"

    def format_source_location(self, path: Path | None, location: str) -> str:
        """Relativize a known source prefix, retaining its exact provenance suffix."""
        if path is None or not location.startswith(str(path)):
            return location
        return self.format_path(path) + location[len(str(path)):]

    def log_inspection(self, inspection: str) -> None:
        """Present native inspection separately from raw stream selection."""
        if self.is_enabled(1) and inspection:
            self._logger.info("Native inspection ->\n%s", inspection.rstrip())

    def log_result_output(self) -> None:
        """Mark that the following CLI result is written to stdout."""
        self._logger.info("Result report -> stdout")

    def log_report(self, report: Report, *, details: bool = False) -> None:
        """Log report totals and optionally each finding at level 3."""
        self.log_stage("output", findings=report["summary"]["findings"], files=report["summary"]["files"])
        if details and self.is_enabled(3):
            for finding in report["findings"]:
                self.log_detail(
                    "output",
                    f"rule={finding['rule_id']} language={finding['language']} location={finding['location']}",
                    min_level=3,
                )

    def log_scan_configuration(self, config: Config, env: Env) -> None:
        """Log resolved environment and configuration without reloading settings."""
        self.log_environment(env, config.sgconfig_path, config.config_file)
        self.log_stage(
            "configuration", reuse=int(config.no_rules_gen), comment_enabled=int(not config.no_annotations),
            scan_roots=len(config.scan_paths), use_gitignore=int(config.use_gitignore), separate=int(config.separate),
            output_text_max=config.output_text_max, output_lines_max=config.output_lines_max,
        )

    def log_environment(
        self, env: Env, sgconfig_path: Path, config_file: Path | None = None,
    ) -> None:
        """Log the resolved environment paths when DEBUG is enabled."""
        if not self._debug_context_enabled():
            return

        rules_paths = "\n".join(
            f"- {self._relative_directory_path(path, env.working_path)}"
            for path in env.rules_paths
        ) or "(none)"
        settings_line = (
            f"settings_path: {self._relative_path(config_file, env.working_path)}\n"
            if config_file is not None else ""
        )
        environment = (
            "working_path: "
            f"{self.format_path(env.working_path)}\n"
            f"{settings_line}"
            f"sgconfig_path: {self._relative_path(sgconfig_path, env.working_path)}\n"
            "sgconfig_base_path: "
            f"{self._relative_directory_path(env.sgconfig_base_path, env.working_path)}\n"
            f"rules_paths:\n{self._indent_block(rules_paths)}\n"
            f"gen_path: {self._relative_directory_path(env.gen_path, env.working_path)}"
        )
        self._logger.debug(
            "Environment ->\n%s",
            self._indent_block(environment),
        )

    def log_common_rule_files(
        self, rule_files: Sequence[RuleFile], working_path: Path
    ) -> None:
        """Log all discovered common rule files before generation filters."""
        self._log_paths(
            "Common rule files (relative to working_path)",
            (
                self._relative_path(rule_file.file_path, working_path)
                for rule_file in rule_files
            ),
        )

    def log_generated_rule_files(
        self, paths: Sequence[Path], gen_path: Path
    ) -> None:
        """Log generated rule files relative to their output root."""
        if not self._debug_context_enabled():
            return

        gen_root = gen_path.resolve()
        self._log_paths(
            "Generated compiled rule files (relative to .gen)",
            (
                path.resolve().relative_to(gen_root).as_posix()
                for path in paths
            ),
        )

    def log_rule_generation_skipped(self) -> None:
        """Report skipped output publication without claiming YAML loading was skipped."""
        self._log_paths(
            "Generated compiled rule files (relative to .gen)",
            ["(skipped)"],
        )

    def _log_paths(self, title: str, paths: Iterable[str]) -> None:
        if not self._debug_context_enabled():
            return

        lines = "\n".join(f"- {path}" for path in paths) or "(none)"
        self._logger.debug(
            "%s ->\n%s", title, self._indent_block(lines)
        )

    def _indent_block(self, text: str, marker: str = "") -> str:
        """Indent every line in a diagnostic block."""
        prefix = " " * 1 + marker
        return indent(text, prefix, predicate=lambda line: True)

    def _relative_path(self, path: Path, base_path: Path) -> str:
        try:
            return Path(os.path.relpath(path, start=base_path)).as_posix()
        except ValueError:
            return path.as_posix()

    def _relative_directory_path(self, path: Path, base_path: Path) -> str:
        relative_path = self._relative_path(path, base_path)
        return (
            relative_path
            if relative_path.endswith("/")
            else f"{relative_path}/"
        )
