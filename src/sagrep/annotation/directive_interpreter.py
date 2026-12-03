"""Interpret Annotation directive semantics independently of input route and origin."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from .directive_syntax import DirectiveSyntax, DirectiveSyntaxParser, MESSAGE_SEVERITIES, RegexValue
from .models import AnnotationDirective, AnnotationFindRule

if TYPE_CHECKING:
    from ..extended_directive.directives import YamlAnnotationRule


class AnnotationDirectiveInterpreter:
    """Normalize dynamic and message syntax into canonical metadata and optional search input."""

    def __init__(self, syntax_parser: DirectiveSyntaxParser) -> None:
        self._syntax_parser = syntax_parser

    def interpret(
        self, syntax: DirectiveSyntax, *, source_ordinal: int = 0,
    ) -> tuple[AnnotationDirective, AnnotationFindRule | None]:
        """Interpret one declaration; only dynamic directives produce a search rule."""
        rule: AnnotationFindRule | None
        if syntax.name in MESSAGE_SEVERITIES:
            directive, rule = self._interpret_message(syntax), None
        else:
            directive, rule = self._interpret_dynamic(syntax)
        return replace(directive, source_ordinal=source_ordinal), rule

    def interpret_yaml(self, annotation: YamlAnnotationRule) -> tuple[AnnotationDirective, AnnotationFindRule | None]:
        """Validate decoded YAML once and preserve its declaration context for either behavior."""
        try:
            if not isinstance(annotation.value, str):
                label = "message" if annotation.name.partition("(")[0].strip() in MESSAGE_SEVERITIES else "dynamic value"
                raise ValueError(f"{label} must be a non-empty string")
            syntax = self._syntax_parser.parse_yaml(annotation.name, annotation.value)
            return self.interpret(syntax, source_ordinal=annotation.directive_ordinal)
        except ValueError as error:
            raise ValueError(f"{annotation.source_location}: {error}") from error

    def _interpret_message(self, syntax: DirectiveSyntax) -> AnnotationDirective:
        """Validate literal-only message semantics and build its metadata."""
        if syntax.options:
            raise ValueError("message directives do not support options")
        if not syntax.value.strip():
            raise ValueError("message must be a non-empty string")
        return AnnotationDirective(syntax.name, MESSAGE_SEVERITIES[syntax.name], message=syntax.value)

    def _interpret_dynamic(self, syntax: DirectiveSyntax) -> tuple[AnnotationDirective, AnnotationFindRule]:
        """Decode search options and regex values without adapting source provenance."""
        options = self._syntax_parser.parse_dynamic_options(
            syntax.options, default_severity="warning" if syntax.name == "fire" else "error",
        )
        value = (
            RegexValue(syntax.value, "", False)
            if syntax.value_is_quoted and not options.uses_regex
            else self._syntax_parser.parse_regex_value(syntax.value, validate=options.uses_regex)
        )
        return (
            AnnotationDirective(
                directive_name=syntax.name, severity=options.severity,
                occurrence_options=options.occurrence_options,
            ),
            AnnotationFindRule(
                search_pattern=value.pattern, is_regex=options.uses_regex or value.is_literal,
                regex_flags=value.flags,
            ),
        )

