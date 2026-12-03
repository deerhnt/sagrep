"""Verify the common semantic boundary for dynamic and message annotations.

Run: python -m pytest tests/annotation/test_directive_interpretation.py -q
Messages: python -m pytest tests/annotation/test_directive_interpretation.py -q -k todo
"""

from pathlib import Path

import pytest

from sagrep.annotation.directive_syntax import DirectiveSyntaxParser
from sagrep.annotation.directive_interpreter import AnnotationDirectiveInterpreter
from sagrep.extended_directive.directives import YamlAnnotationRule


@pytest.mark.parametrize("route", ["comment", "yaml"])
@pytest.mark.parametrize("key,severity,search", [
    ("fire", "warning", True), ("require", "error", True), ("deny", "error", True),
    ("fire(warning)", "warning", True), ("fire(error)", "error", True),
    ("require(warning)", "warning", True), ("deny(info)", "info", True),
    ("doc", "info", False), ("info", "info", False), ("warning", "warning", False),
    ("error", "error", False), ("todo", "warning", False),
])
def test_routes_share_semantics_without_inventing_message_search_rules(
    route: str, key: str, severity: str, search: bool,
) -> None:
    parser = DirectiveSyntaxParser()
    interpreter = AnnotationDirectiveInterpreter(parser)
    if route == "comment":
        result = interpreter.interpret(parser.parse(f"@{key}: /sample/i"), source_ordinal=7)
    else:
        result = interpreter.interpret_yaml(YamlAnnotationRule(key, "/sample/i", 7, 1, Path("rules.yml")))
    directive, rule = result
    assert directive.severity == severity
    assert directive.source_ordinal == 7
    if search:
        assert rule is not None
        assert (rule.search_pattern, rule.is_regex, rule.regex_flags) == ("sample", True, "i")
        assert directive.message == ""
    else:
        assert rule is None
        assert directive.message == "/sample/i"
        assert directive.occurrence_options == ()


def test_literal_dynamic_directive_produces_search_pair() -> None:
    parser = DirectiveSyntaxParser()
    directive, rule = AnnotationDirectiveInterpreter(parser).interpret(parser.parse("@fire: literal"))
    assert directive.directive_name == "fire"
    assert rule is not None
    assert (rule.search_pattern, rule.is_regex) == ("literal", False)
