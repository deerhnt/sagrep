"""Prepare terminal message results without search or occurrence evaluation."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .comment_markers import SourceCommentRoutes
from .directive_syntax import DirectiveSyntaxParser
from .directive_interpreter import AnnotationDirectiveInterpreter
from .models import AnnotationResult

if TYPE_CHECKING:
    from ..config_rule.rule_models import RuleGroup


class AnnotationMessagePreparer:
    """Adapt shared interpreted messages to terminal results with YAML or Comment origins."""

    def __init__(self) -> None:
        self._interpreter = AnnotationDirectiveInterpreter(DirectiveSyntaxParser())

    def prepare_yaml(self, groups: tuple[RuleGroup, ...]) -> tuple[AnnotationResult, ...]:
        """Prepare each YAML message once, independently of target or language expansion."""
        results: list[AnnotationResult] = []
        for group in groups:
            for statement in group.dispatch_statements:
                for annotation in statement.message_yaml_annotations:
                    directive, _rule = self._interpreter.interpret_yaml(annotation)
                    results.append(AnnotationResult(
                        directive, "", annotation.source_path, annotation.source_line or 0,
                        annotation.source_column or 0, annotation.source_byte_offset or 0, (),
                        annotation.source_location, route="yaml",
                    ))
        return tuple(results)

    def prepare_comments(self, sources: tuple[SourceCommentRoutes, ...]) -> tuple[AnnotationResult, ...]:
        """Use discovery provenance and already parsed syntax without rereading source files."""
        results: list[AnnotationResult] = []
        for source in sources:
            for marker, ordinal, syntax in source.routes.message_directives:
                try:
                    directive, _rule = self._interpreter.interpret(syntax, source_ordinal=ordinal)
                except ValueError as error:
                    raise ValueError(f"{marker.source_location}: {error}") from error
                results.append(AnnotationResult(
                    directive, "", marker.source_path, marker.origin_line, marker.origin_column,
                    marker.start_byte, (), marker.source_location, route="comment",
                ))
        return tuple(results)

