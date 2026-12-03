"""Build format-neutral reports without losing source coordinates."""

from __future__ import annotations

from pathlib import Path

from ..shared.module import PathResolver
from .models import FiltersHint, Finding, Report, SeverityCounts


class ReportBuilder:
    """Summarize findings with one shared severity-based result policy."""

    def __init__(self, base_path: Path | None = None) -> None:
        self._base_path = base_path

    def build(
        self, raw: list[Finding], *, selected_file_count: int | None = None,
        selected_rule_count: int | None = None,
    ) -> Report:
        """Return finding copies with counts, retaining unshortened source content."""
        findings, counts, file_count = self._collect_findings(raw)
        report: Report = {
            "result": "failed" if counts["error"] else "passed",
            "fix_required": counts["error"],
            "warnings": counts["warning"],
            "summary": {
                "findings": len(findings),
                "files": file_count,
                "by_severity": counts,
            },
            "findings": findings,
        }
        filters_hint = self._build_filters_hint(selected_file_count, selected_rule_count)
        if filters_hint:
            report["filters_hint"] = filters_hint
        return report

    def _collect_findings(self, raw: list[Finding]) -> tuple[list[Finding], SeverityCounts, int]:
        """Collect eligible findings and count each reported file once."""
        counts: SeverityCounts = {"error": 0, "warning": 0, "info": 0, "hint": 0}
        base_path = self._base_path if self._base_path is not None else Path.cwd()
        findings: list[Finding] = []
        eligible_paths: dict[str, bool] = {}
        for finding in raw:
            location = finding["location"]
            if location is not None:
                path = location["path"]
                if path not in eligible_paths:
                    eligible_paths[path] = not PathResolver.is_rule_source(Path(path), base_path)
                if not eligible_paths[path]:
                    continue
            severity = finding["severity"]
            if severity not in counts:
                raise ValueError(f"Unsupported finding severity: {severity!r}")
            counts[severity] += 1
            findings.append(finding.copy())
        return findings, counts, sum(eligible_paths.values())

    def count_selected_files(
        self, selected_paths: tuple[Path, ...] | None, *, base_path: Path | None = None,
    ) -> int | None:
        """Count selected source files, preserving the difference between empty and unset."""
        if selected_paths is None:
            return None
        if base_path is None:
            base_path = self._base_path if self._base_path is not None else Path.cwd()
        return sum(not PathResolver.is_rule_source(path, base_path) for path in selected_paths)

    def _build_filters_hint(
        self, selected_file_count: int | None, selected_rule_count: int | None,
    ) -> FiltersHint:
        filters_hint: FiltersHint = {}
        if selected_file_count is not None:
            filters_hint["files"] = selected_file_count
        if selected_rule_count is not None:
            filters_hint["rules"] = selected_rule_count
        return filters_hint
