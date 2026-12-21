"""Extract dynamic Annotation directives from simple comment detections."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from .directive_syntax import (
    APPLY_DIRECTIVE_NAME,
    DYNAMIC_DIRECTIVE_NAMES,
    IGNORE_DIRECTIVE_NAME,
    MESSAGE_SEVERITIES,
    DirectiveSyntaxParser,
)
from .directive_interpreter import AnnotationDirectiveInterpreter
from .models import AnnotationDirective, AnnotationFindRule, CommentDynamicInputs, DetectedMarker
from .comment_markers import SourceCommentRoutes
from .source import SourceMarkers


class CommentDirectiveParser:
    """Adapt Comment directive syntax to shared dynamic interpretation."""

    def __init__(self, *, syntax_parser: DirectiveSyntaxParser | None = None) -> None:
        self._syntax_parser = syntax_parser if syntax_parser is not None else DirectiveSyntaxParser()
        self._interpreter = AnnotationDirectiveInterpreter(self._syntax_parser)

    def parse(self, detected_text: str, source_path: Path) -> list[tuple[AnnotationDirective, AnnotationFindRule]]:
        """Return canonical metadata/search pairs in source order with Comment error context."""
        parsed: list[tuple[AnnotationDirective, AnnotationFindRule]] = []
        directive_source = self._syntax_parser.unwrap_quoted_source(detected_text)
        directive_texts = self._syntax_parser.directive_texts(directive_source)
        for ordinal, directive_text in enumerate(directive_texts):
            try:
                syntax = self._syntax_parser.parse(directive_text)
                if syntax.name in (APPLY_DIRECTIVE_NAME, IGNORE_DIRECTIVE_NAME) or syntax.name in MESSAGE_SEVERITIES:
                    continue
                if syntax.name not in DYNAMIC_DIRECTIVE_NAMES:
                    raise ValueError(f"unsupported directive: {syntax.name}")

                directive, rule = self._interpreter.interpret(syntax, source_ordinal=ordinal)
                assert rule is not None
                parsed.append((directive, rule))
            except ValueError as error:
                raise ValueError(
                    f"invalid dynamic annotation {directive_text!r} " f"in {source_path}: {error}"
                ) from error
        return parsed


class CommentAnnotationRuleExtractor:
    """Extract directive metadata and search rules from comment detections."""

    def __init__(self, *, directive_parser: CommentDirectiveParser | None = None) -> None:
        self._directive_parser = directive_parser if directive_parser is not None else CommentDirectiveParser()

    def extract_sources(self, sources: tuple[SourceCommentRoutes, ...]) -> tuple[CommentDynamicInputs, ...]:
        """Extract separate metadata/search inputs per source with dynamic markers."""
        inputs: list[CommentDynamicInputs] = []
        for source in sources:
            if source.routes.dynamic_markers:
                directives, rules = self.extract(source.source_path, source.routes.dynamic_markers)
                inputs.append(CommentDynamicInputs(source.source_path, tuple(directives), tuple(rules)))
        return tuple(inputs)

    def extract(
        self,
        source_path: Path,
        markers: tuple[DetectedMarker, ...],
    ) -> tuple[list[AnnotationDirective], list[AnnotationFindRule]]:
        """Return same-order directive metadata and search rules, one set per distinct marker."""
        distinct_markers = self._distinct_markers_in_source_order(source_path, markers)

        annotation_directives: list[AnnotationDirective] = []
        find_rules: list[AnnotationFindRule] = []
        for detected_marker in distinct_markers:
            try:
                directives = self._directive_parser.parse(detected_marker.detected_text, source_path)
            except ValueError as exc:
                raise ValueError(f"{detected_marker.source_location}: {exc}") from exc
            for directive, find_rule in directives:
                find_rules.append(replace(find_rule, detected_marker=detected_marker))
                annotation_directives.append(directive)

        return annotation_directives, find_rules

    def _distinct_markers_in_source_order(
        self,
        source_path: Path,
        markers: tuple[DetectedMarker, ...],
    ) -> list[DetectedMarker]:
        # Identical markers (same position and text) are extracted once.
        distinct_by_identity: dict[tuple[int, int, str], DetectedMarker] = {}
        for marker in SourceMarkers(source_path, markers):
            identity = (marker.start_byte, marker.end_byte, marker.detected_text)
            distinct_by_identity.setdefault(identity, marker)
        return sorted(distinct_by_identity.values(), key=lambda marker: marker.start_byte)
