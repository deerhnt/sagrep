"""Protect shared directive grammar while retaining route-specific values."""

import pytest

from sagrep.annotation.directive_syntax import DirectiveSyntaxError, DirectiveSyntaxParser


@pytest.mark.parametrize("header, options", [
    ("fire", ()),
    ("fire  ", ()),
    ("fire()", ()),
    ("fire ( )", ()),
    ("fire (warning, regex, >=2)  ", ("warning", "regex", ">=2")),
])
def test_comment_and_yaml_headers_keep_the_same_options(
    header: str, options: tuple[str, ...],
) -> None:
    parser = DirectiveSyntaxParser()

    comment = parser.parse(f"@{header}: token")
    yaml = parser.parse_yaml(header, "token")

    assert (comment.name, comment.options, comment.value) == ("fire", options, "token")
    assert yaml == comment


@pytest.mark.parametrize("header, message", [
    ("fire(", "malformed option syntax"),
    ("fire((warning))", "malformed option syntax"),
    ("fire(warning,)", "empty option is not allowed"),
    ("fire(warning,warning)", "duplicate option: warning"),
])
def test_invalid_options_keep_the_same_error_on_both_routes(header: str, message: str) -> None:
    parser = DirectiveSyntaxParser()

    with pytest.raises(DirectiveSyntaxError, match=message):
        parser.parse(f"@{header}: token")
    with pytest.raises(DirectiveSyntaxError, match=message):
        parser.parse_yaml(header, "token")


def test_yaml_rejects_an_unknown_name_before_parsing_its_options() -> None:
    with pytest.raises(DirectiveSyntaxError, match="unsupported dynamic directive: unknown"):
        DirectiveSyntaxParser().parse_yaml("unknown(", "token")


def test_yaml_values_preserve_whitespace_and_quotes() -> None:
    parser = DirectiveSyntaxParser()
    value = '  "token"\n  next  '

    assert parser.parse_yaml("fire", value).value == value
    assert parser.parse('@fire: "token"').value == "token"
