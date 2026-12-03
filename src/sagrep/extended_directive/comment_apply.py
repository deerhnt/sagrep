"""Resolve comment @apply markers to registered components for one source file."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from ..annotation.directive_syntax import (
    APPLY_DIRECTIVE_NAME,
    ApplySelector,
    DirectiveSyntaxParser,
    DirectiveSyntaxError,
)
from ..annotation.models import DetectedMarker
from ..annotation.source import SourceMarkers
from ..annotation.comment_markers import SourceCommentRoutes
from ..config_rule.rule_models import RuleEntry
from ..shared.module import PathResolver
from .component import ComponentRegistry, UnknownAssociationTargetError
from .directives import ApplyDirective


@dataclass(frozen=True, slots=True)
class CommentApplySelection:
    """Components selected by comment @apply markers in one source file."""

    source_path: Path
    apply_directive: ApplyDirective
    components: tuple[RuleEntry, ...]


class CommentApplyResolver:
    """Resolve @apply selectors to components without mutating registry associations.

    Unlike ComponentAssociator, the result is local to one source file, so shared
    `associated_apply_directives` on registry entries are left untouched.
    """

    def __init__(
        self, registry: ComponentRegistry, *, syntax_parser: DirectiveSyntaxParser | None = None,
    ) -> None:
        self._registry = registry
        self._syntax_parser = syntax_parser if syntax_parser is not None else DirectiveSyntaxParser()

    def resolve_sources(
        self, sources: tuple[SourceCommentRoutes, ...], base_path: Path,
    ) -> tuple[CommentApplySelection, ...]:
        """Resolve ordered source selections without changing shared YAML associations."""
        selections: list[CommentApplySelection] = []
        for source in sources:
            selection = self.resolve(source.source_path, base_path, source.routes.apply_markers)
            if selection is not None:
                selections.append(selection)
        return tuple(selections)

    def resolve(
        self,
        source_path: Path,
        base_path: Path,
        apply_markers: tuple[DetectedMarker, ...],
    ) -> CommentApplySelection | None:
        """Return the deduplicated components for `source_path`, or None without apply markers."""
        if not apply_markers:
            return None
        components_by_id: dict[str, RuleEntry] = {}
        source_markers = SourceMarkers(source_path, apply_markers)
        for marker in source_markers:
            for component in self._components_for_marker(marker):
                components_by_id.setdefault(component.rule_id, component)
        try:
            apply_directive = ApplyDirective.parse(
                base_path=base_path,
                files=[PathResolver.relative_path(source_markers.resolved_source, base_path.resolve())],
            )
        except ValueError as exc:
            raise ValueError(f"{apply_markers[0].source_location}: {exc}") from exc
        return CommentApplySelection(
            source_path=source_path,
            apply_directive=apply_directive,
            components=tuple(components_by_id.values()),
        )

    def _components_for_marker(self, marker: DetectedMarker) -> Iterator[RuleEntry]:
        """Yield canonical selections while preserving marker context on syntax failures."""
        try:
            directive_source = self._syntax_parser.unwrap_quoted_source(marker.detected_text)
            for directive_text in self._syntax_parser.directive_texts(directive_source):
                syntax = self._syntax_parser.parse(directive_text)
                if syntax.name != APPLY_DIRECTIVE_NAME:
                    continue
                if syntax.options:
                    raise ValueError(f"@apply does not accept options: {marker.source_location}")
                selector = self._syntax_parser.parse_apply_selector(syntax.value)
                yield from self._components_for_selector(selector, marker)
        except DirectiveSyntaxError as exc:
            raise ValueError(f"{marker.source_location}: {exc}") from exc

    def _components_for_selector(self, selector: ApplySelector, marker: DetectedMarker) -> list[RuleEntry]:
        if selector.is_group:
            rule_group = self._registry.get_group_by_id(selector.target)
            if rule_group is None:
                raise self._unknown_target_error(selector, marker)
            return rule_group.component_rule_entries()
        component_target = self._registry.get_component_by_id(selector.target)
        if component_target is None:
            raise self._unknown_target_error(selector, marker)
        _, component_entry = component_target
        return [component_entry]

    def _unknown_target_error(self, selector: ApplySelector, marker: DetectedMarker) -> UnknownAssociationTargetError:
        return UnknownAssociationTargetError(
            f"apply references an unknown component rule: {selector.target} at {marker.source_location}"
        )
