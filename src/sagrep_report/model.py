"""Validate sagrep JSON and normalize it into a stable internal schema.

All tolerance for format drift lives here, so the HTML front end only ever
sees the normalized schema.

Tolerated (never an error): unknown keys, missing optional keys, null values,
unknown severities, odd value types.
Fatal (FormatError): no "findings" array, or findings that are mostly not
shaped like findings at all.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import TypedDict

JsonObject = dict[str, object]
SEVERITY_ORDER = ["error", "warning", "info", "hint"]


class FormatError(Exception):
    """The JSON differs too much from the expected sagrep format."""


class FindingView(TypedDict):
    """Finding fields consumed by the HTML report."""

    id: int
    rule: str
    language: str
    severity: str
    message: str
    kind: str
    path: str
    line: int | None
    column: int | None
    matched: str
    excerpt: str
    expr: str
    regex: bool
    occPos: int | None
    occTotal: int | None
    occCondition: str


@dataclass
class Report:
    """Normalized report ready for HTML rendering."""

    result: str
    fix_required: int | None
    warnings: int | None
    findings: list[FindingView]
    notes: list[str] = field(default_factory=list)
    title_hint: str = ""

    @property
    def title(self) -> str:
        return f"sagrep report: {self.title_hint}" if self.title_hint else "sagrep report"


class ReportBuilder:
    """Builds a Report from parsed sagrep JSON."""

    def build(self, data: JsonObject) -> Report:
        raw = self._findings_array(data)
        items, notes = self._object_entries(raw)
        self._require_finding_shape(items)
        findings = [self._normalize(item, i) for i, item in enumerate(items)]
        notes += self._consistency_notes(data, items)
        meta = self._dict(data.get("meta"))
        return Report(
            result=self._str(data.get("result")),
            fix_required=self._int(data.get("fix_required")),
            warnings=self._int(data.get("warnings")),
            findings=findings,
            notes=notes,
            title_hint=self._optional_text(meta.get("title")),
        )

    # --- validation -------------------------------------------------------

    def _findings_array(self, data: JsonObject) -> list[object]:
        raw = data.get("findings")
        if not isinstance(raw, list):
            raise FormatError('missing "findings" array: not sagrep --json output?')
        return raw

    def _object_entries(self, raw: list[object]) -> tuple[list[JsonObject], list[str]]:
        items = [r for r in raw if isinstance(r, dict)]
        if raw and len(items) * 2 < len(raw):
            raise FormatError('"findings" entries are not objects')
        notes = []
        if len(items) < len(raw):
            notes.append(f"skipped {len(raw) - len(items)} non-object entries in findings")
        return items, notes

    def _require_finding_shape(self, items: list[JsonObject]) -> None:
        informative = sum(1 for r in items if "message" in r or "location" in r)
        if items and informative * 2 < len(items):
            raise FormatError('most findings have neither "message" nor "location"')

    def _consistency_notes(self, data: JsonObject, findings: list[JsonObject]) -> list[str]:
        notes = []
        missing_paths = sum(
            1 for finding in findings
            if isinstance(location := finding.get("location"), dict) and not location.get("path")
        )
        if missing_paths:
            notes.append(f"{missing_paths} findings have no location.path")
        reported = self._int(self._dict(data.get("summary")).get("findings"))
        if reported is not None and reported != len(findings):
            notes.append(f"summary.findings is {reported} but {len(findings)} findings were parsed")
        return notes

    # --- normalization ----------------------------------------------------

    def _normalize(self, raw: JsonObject, idx: int) -> FindingView:
        loc = self._dict(raw.get("location"))
        hint = self._dict(raw.get("search_hint"))
        occurs = self._dict(self._dict(raw.get("found_hint")).get("occurs"))
        conditions = occurs.get("conditions")
        annotation = self._str(raw.get("annotation"))
        return {
            "id": idx,
            "rule": self._rule_label(raw, annotation),
            "language": self._str(raw.get("language")),
            "severity": self._str(raw.get("severity")).lower() or "unknown",
            "message": self._str(raw.get("message")).strip(),
            "kind": self._str(loc.get("kind")),  # "match" | "origin" (no match position)
            "path": self._str(loc.get("path")),
            "line": self._int(loc.get("line")),
            "column": self._int(loc.get("column")),
            "matched": self._str(raw.get("matched_text")),
            "excerpt": self._str(raw.get("source_excerpt")),
            "expr": self._str(hint.get("expression")),
            "regex": bool(hint.get("regex")),
            "occPos": self._int(occurs.get("pos")),
            "occTotal": self._int(occurs.get("total")),
            "occCondition": " and ".join(c for c in conditions if isinstance(c, str))
            if isinstance(conditions, list) else "",
        }

    def _rule_label(self, raw: JsonObject, annotation: str) -> str:
        """Findings from annotation directives have no rule_id: label them @<annotation>."""
        return self._str(raw.get("rule_id")) or (f"@{annotation}" if annotation else "(none)")

    # --- coercion helpers -------------------------------------------------

    @staticmethod
    def _dict(v: object) -> JsonObject:
        return v if isinstance(v, dict) else {}

    @staticmethod
    def _str(v: object) -> str:
        return "" if v is None else str(v)

    @staticmethod
    def _optional_text(v: object) -> str:
        return v.strip() if isinstance(v, str) else ""

    @staticmethod
    def _int(v: object) -> int | None:
        if isinstance(v, bool) or not isinstance(v, (int, float, str)):
            return None
        try:
            return int(v)
        except (TypeError, ValueError, OverflowError):  # OverflowError: JSON "Infinity"
            return None
