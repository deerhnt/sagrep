"""Models for Annotation search inputs and raw search results."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

@dataclass(frozen=True, slots=True)
class DetectedMarker:
    """Hold detected marker provenance and byte offsets for source validation."""

    source_path: Path
    start_byte: int
    end_byte: int
    detected_text: str
    origin_line: int = field(default=0, compare=False)
    origin_column: int = field(default=0, compare=False)

    @property
    def source_location(self) -> str:
        """Describe the source file and exact marker byte range."""
        return f"{self.source_path}:{self.start_byte}-{self.end_byte}"


@dataclass(frozen=True, slots=True)
class AnnotationFindRule:
    """Define one normalized search and its optional comment scope anchor."""

    search_pattern: str
    is_regex: bool
    regex_flags: str = ""
    detected_marker: DetectedMarker | None = None


@dataclass(frozen=True, slots=True)
class AnnotationDirective:
    """Hold metadata for one dynamic or message-only Annotation directive."""

    directive_name: str
    severity: str = "error"
    occurrence_options: tuple[str, ...] = ()
    message: str = ""
    source_ordinal: int = field(default=0, compare=False)


@dataclass(frozen=True, slots=True)
class FoundMatch:
    """Represent one source match with its text, location, and capture groups."""

    text: str
    start_byte: int
    end_byte: int
    line: int
    column: int
    groups: tuple[str | None, ...] = ()
    lines: str = field(default="", compare=False)


@dataclass(frozen=True, slots=True)
class AnnotationFoundResult:
    """Associate a find rule with every raw match found in its scope."""

    find_rule: AnnotationFindRule
    found_matches: tuple[FoundMatch, ...]
    language: str = field(default="", compare=False)
    origin_line: int = field(default=0, compare=False)
    origin_column: int = field(default=0, compare=False)
    scope_kind: str = field(default="", compare=False)
    scope_names: tuple[str, ...] = field(default=(), compare=False)


@dataclass(frozen=True, slots=True)
class CommentDynamicInputs:
    """Keep separate dynamic metadata and search inputs for one Comment source."""

    source_path: Path
    directives: tuple[AnnotationDirective, ...]
    find_rules: tuple[AnnotationFindRule, ...]


@dataclass(frozen=True, slots=True)
class AnnotationResult:
    """Keep an Annotation's matches or terminal message with its declaration origin."""

    directive: AnnotationDirective
    language: str
    origin_path: Path | None
    origin_line: int
    origin_column: int
    origin_byte_offset: int
    matches: tuple[tuple[Path, FoundMatch], ...]
    source_location: str = ""
    find_rule: AnnotationFindRule | None = None
    route: Literal["yaml", "comment", "unknown"] = "unknown"
    scope_kind: str = ""
    scope_names: tuple[str, ...] = ()
