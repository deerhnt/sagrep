"""Shared format-neutral records for public reports."""

from typing import Literal, TypedDict

from typing_extensions import NotRequired

class FindingLocation(TypedDict):
    """Identify a match or directive origin in original source coordinates."""

    kind: Literal["match", "origin"]
    path: str
    line: int
    column: int
    byte_offset: int


class SearchHint(TypedDict):
    """Describe one representative expression without reproducing a full rule."""

    expression: str
    regex: bool


class AnnotationOccurs(TypedDict):
    """Describe the explicit count conditions and evaluated total for one annotation."""

    conditions: list[str]
    total: int
    pos: NotRequired[int]


class Finding(TypedDict):
    """Describe one emitted diagnostic with an optional source location."""

    rule_id: str | None
    language: str | None
    severity: str
    message: str
    search_hint: SearchHint | None
    location: FindingLocation | None
    matched_text: str
    source_excerpt: str
    annotation: NotRequired[str]
    annotation_scope: NotRequired[str]
    annotation_occurs: NotRequired[AnnotationOccurs]
    has_occurs: NotRequired[bool]
    zero_match_condition: NotRequired[str]


class SeverityCounts(TypedDict):
    error: int
    warning: int
    info: int
    hint: int


class ReportSummary(TypedDict):
    findings: int
    files: int
    by_severity: SeverityCounts


class FiltersHint(TypedDict, total=False):
    files: int
    rules: int


class Report(TypedDict):
    meta: NotRequired[dict[str, str]]
    result: Literal["passed", "failed"]
    fix_required: int
    warnings: int
    filters_hint: NotRequired[FiltersHint]
    summary: ReportSummary
    findings: list[Finding]
