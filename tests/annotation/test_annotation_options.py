"""Verify authored Annotation options through parsing and real source matching.

Run all: python -m pytest tests/annotation/test_annotation_options.py -q -m "detailed or not detailed"
Select quoted values: python -m pytest tests/annotation/test_annotation_options.py -q -k quoted -m "detailed or not detailed"
"""

from pathlib import Path

import pytest

from sagrep.annotation.comment_annotation import CommentDirectiveParser, CommentAnnotationRuleExtractor
from sagrep.annotation.comment_markers import CommentMarkerDiscovery
from sagrep.annotation.matcher import AnnotationMatcher
from sagrep.annotation.models import AnnotationDirective
from sagrep.extended_directive.occurs import AnnotationEvaluator
from tests.annotation.yaml_support import prepare_dynamic_inputs


_SOURCES = [
    pytest.param("js", "// fixture", "const value", id="javascript"),
    pytest.param("php", "<?php", "$value", id="php", marks=pytest.mark.detailed),
]


@pytest.mark.parametrize(("extension", "header", "assignment"), _SOURCES)
@pytest.mark.parametrize("name", ["fire", "require", "deny"])
@pytest.mark.parametrize("value", ["/text/", "/sample/i", "/[/z", "(?i)sample"])
def test_quoted_comment_values_keep_literal_matching(
    tmp_path: Path, name: str, value: str, extension: str, header: str, assignment: str,
) -> None:
    """Request: quoted slash values are Text -> preserve the complete value and match span."""
    path = tmp_path / f"quoted.{extension}"
    source = f'{header}\r\n// @{name}(info, <5): "{value}"\r\n{assignment} = "é text {value}";\r\n'.encode()
    path.write_bytes(source)
    directives, rules = CommentAnnotationRuleExtractor().extract(path, CommentMarkerDiscovery().discover(path))

    assert (rules[0].search_pattern, rules[0].is_regex, rules[0].regex_flags) == (value, False, "")
    assert (directives[0].severity, directives[0].occurrence_options) == ("info", ("<5",))
    matches = AnnotationMatcher().find_matches(path, rules)[0].found_matches
    assert len(matches) == 1
    assert matches[0].text == value
    assert (matches[0].line, matches[0].column) == (3, len(f'{assignment} = "é text ') + 1)
    assert (matches[0].start_byte, matches[0].end_byte) == (source.rindex(value.encode()), source.rindex(value.encode()) + len(value.encode()))


@pytest.mark.parametrize(("extension", "header", "assignment"), _SOURCES)
def test_case_insensitive_regex_forms_have_identical_spans(
    tmp_path: Path, extension: str, header: str, assignment: str,
) -> None:
    """Request: two regex forms mean the same -> retain equal matches and separate origins."""
    path = tmp_path / f"equivalent.{extension}"
    path.write_text(f'{header}\n// @fire(regex): (?i)sample\n// @fire: /sample/i\n{assignment} = "sample SAMPLE Sample other";\n', encoding="utf-8")
    directives, rules = CommentAnnotationRuleExtractor().extract(path, CommentMarkerDiscovery().discover(path))
    results = AnnotationMatcher().find_matches(path, rules)

    assert len(directives) == len(results) == 2
    assert results[0].found_matches == results[1].found_matches
    assert [match.text for match in results[0].found_matches] == ["sample", "SAMPLE", "Sample"]
    assert rules[0].detected_marker != rules[1].detected_marker


@pytest.mark.parametrize(("header", "value", "pattern", "is_regex", "flags", "severity", "occurs"), [
    ("", "sample", "sample", False, "", "warning", ()),
    (" ()", '"sample"', "sample", False, "", "warning", ()),
    ("(info, regex)", "sample", "sample", True, "", "info", ()),
    (" (warning)", "sample", "sample", False, "", "warning", ()),
    ("(regex)", '"sample"', "sample", True, "", "warning", ()),
    ("(regex)", "(?i)sample", "(?i)sample", True, "", "warning", ()),
    ("", "/sample/i", "sample", True, "i", "warning", ()),
    ("(<5)", "sample", "sample", False, "", "warning", ("<5",)),
    ("(1=>, <=5)", "sample", "sample", False, "", "warning", ("1=>", "<=5")),
    ("(1-5)", "sample", "sample", False, "", "warning", ("1-5",)),
    ("(<5)", "(?i)sample", "(?i)sample", False, "", "warning", ("<5",)),
    ("(1-5, info)", "sample", "sample", False, "", "info", ("1-5",)),
    ("(5-, info)", "sample", "sample", False, "", "info", ("5-",)),
    ("(regex)", '"/text/"', "text", True, "", "warning", ()),
    (" ( <5, regex, info )", "(?i)sample", "(?i)sample", True, "", "info", ("<5",)),
    ("", r'"a\\b\"c"', 'a\\b"c', False, "", "warning", ()),
])
def test_dynamic_option_examples_keep_their_semantics(
    header: str, value: str, pattern: str, is_regex: bool,
    flags: str, severity: str, occurs: tuple[str, ...],
) -> None:
    """Request: preserve option examples -> normalize each option example through the real parser."""
    name = "fire"
    directive, rule = CommentDirectiveParser().parse(f"@{name}{header}: {value}", Path("sample.js"))[0]
    assert (rule.search_pattern, rule.is_regex, rule.regex_flags, directive.severity, directive.occurrence_options) == (
        pattern, is_regex, flags, severity, occurs,
    )
    assert directive.directive_name == name
    assert directive.message == ""
    assert rule.detected_marker is None


@pytest.mark.parametrize("name", ["fire", "require", "deny"])
@pytest.mark.parametrize(("options", "accepted"), [
    (("1=>", "<=5"), (1, 2, 3, 4, 5)),
    (("1-5",), (1, 2, 3, 4, 5)),
    (("5-",), (5, 6)),
    (("<5",), (0, 1, 2, 3, 4)),
])
def test_explicit_counts_replace_each_directive_default(name: str, options: tuple[str, ...], accepted: tuple[int, ...]) -> None:
    """Request: count options are shared -> preserve zero and range boundaries for every dynamic name."""
    directive = AnnotationDirective(name, occurrence_options=options)
    evaluator = AnnotationEvaluator()
    assert tuple(count for count in range(7) if evaluator.evaluate(count, directive)) == accepted


@pytest.mark.parametrize(("header", "value"), [
    ("fire(info, regex, 1-5)", "(?i)sample"),
    ("require(regex)", "/sample/i"),
    ("deny(warning, <5)", "(?i)sample"),
    ("fire ( )", "sample"),
])
def test_comment_yaml_options_share_semantic_interpretation(tmp_path: Path, header: str, value: str) -> None:
    """Request: preserve shared grammar -> compare actual semantic parsers, not YAML reading alone."""
    directive, rule = CommentDirectiveParser().parse(f"@{header}: {value}", tmp_path / "sample.js")[0]
    yaml = prepare_dynamic_inputs(tmp_path, f"dispatch:\n  language: JavaScript\n  {header}: '{value}'\n")[0]
    assert directive == yaml.directive
    assert rule == yaml.find_rule


@pytest.mark.parametrize("quoting", ["'", '"'])
def test_yaml_scalar_quotes_do_not_disable_regex_literals(tmp_path: Path, quoting: str) -> None:
    """Request: only Comment quoting changes -> retain regex inference after YAML scalar decoding."""
    plan = prepare_dynamic_inputs(tmp_path, f"dispatch:\n  language: JavaScript\n  fire: {quoting}/text/{quoting}\n")[0]
    assert (plan.find_rule.search_pattern, plan.find_rule.is_regex, plan.find_rule.regex_flags) == ("text", True, "")


@pytest.mark.parametrize(("header", "value", "reason"), [
    ("fire(regex)", "[", "invalid regular expression"),
    ("fire", "/sample/z", "invalid regular expression literal flags"),
    ("fire(info,)", "sample", "empty option is not allowed"),
    ("fire(unknown)", "sample", "unknown option: unknown"),
    ("fire(info, warning)", "sample", "multiple severity options are not allowed"),
])
def test_shared_semantic_failures_keep_route_context(tmp_path: Path, header: str, value: str, reason: str) -> None:
    """Request: unify interpretation -> retain Comment and YAML source-specific failures."""
    path = tmp_path / "sample.js"
    text = f"@{header}: {value}"
    with pytest.raises(ValueError, match=reason) as comment_error:
        CommentDirectiveParser().parse(text, path)
    assert str(path) in str(comment_error.value)
    assert "invalid dynamic annotation" in str(comment_error.value)
    assert repr(text) in str(comment_error.value)

    with pytest.raises(ValueError, match=reason) as yaml_error:
        prepare_dynamic_inputs(tmp_path, f"dispatch:\n  language: JavaScript\n  {header}: '{value}'\n")
    assert "dynamic.yml document 1 directive 1 line 3 column 3" in str(yaml_error.value)
