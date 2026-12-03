"""Verify annotation detection in representative real comment syntax.

Run all: python -m pytest tests/annotation/test_language_marker_detection.py -q -m "detailed or not detailed"
Select cases: python -m pytest tests/annotation/test_language_marker_detection.py -q -k Lua -m "detailed or not detailed"
"""

from pathlib import Path

import pytest
from tree_sitter import Language, Parser

from sagrep.annotation import AnnotationMatcher
from sagrep.annotation.comment_annotation import CommentAnnotationRuleExtractor
from sagrep.annotation.comment_markers import CommentMarkerDiscovery, CommentMarkerRouter
from sagrep.annotation.directive_syntax import DirectiveSyntaxParser
from sagrep.annotation.languages import language_config_for
from sagrep.languages import LANGUAGE_DEFINITIONS
import sagrep.annotation.comment_markers as comment_markers


@pytest.mark.parametrize(("source", "expected_parses", "expected_markers"), [
    (b'const value = "ordinary";\n' * 100, 0, 0),
    (b'// @unknown: value\n', 0, 0),
    (b'const text = "@fire: TOKEN";\n', 1, 0),
    (b'// @fire: TOKEN\nconst text = "TOKEN";\n', 1, 1),
    (b'const text = "@require: TOKEN";\n', 1, 0),
    (b'// @require: TOKEN\n', 1, 1),
    (b'const text = "@deny: TOKEN";\n', 1, 0),
    (b'// @deny: TOKEN\n', 1, 1),
    (b'// @fireball: TOKEN\n', 0, 0),
    (b'// @require_extra: TOKEN\n', 0, 0),
    (b'// @deny_extra: TOKEN\n', 0, 0),
    (b'const text = "TOKEN";\n', 0, 0),
], ids=[
    "marker-free", "unsupported-token", "quoted-token", "comment-marker",
    "quoted-require", "comment-require", "quoted-deny", "comment-deny",
    "fire-lookalike", "require-lookalike", "deny-lookalike", "value-without-marker",
])
def test_discovery_parses_only_possible_marker_sources(
    source: bytes, expected_parses: int, expected_markers: int, monkeypatch,
) -> None:
    """Marker-free sources avoid syntax work; possible markers still need real parsing."""
    parses = 0

    def measured_parser(language: Language) -> Parser:
        nonlocal parses
        parses += 1
        return Parser(language)

    monkeypatch.setattr(comment_markers, "Parser", measured_parser)

    markers = CommentMarkerDiscovery().discover_bytes(Path("sample.js"), source)

    assert len(markers) == expected_markers
    assert parses == expected_parses


_SAMPLES = Path(__file__).parents[1] / "testdata" / "annotation_languages"
_C_COMMENTS = ("// {body}", "/* {body} */", "/**\n * {body}\n */")
_COMMENT_FORMS = {
    "Bash": ("# {body}",),
    "C": _C_COMMENTS,
    "Cpp": _C_COMMENTS,
    "CSharp": (*_C_COMMENTS, "/// {body}"),
    "Css": ("/* {body} */",),
    "Elixir": ("# {body}",),
    "Go": _C_COMMENTS,
    "Html": ("<!-- {body} -->", "<!--\n{body}\n-->"),
    "Java": _C_COMMENTS,
    "JavaScript": _C_COMMENTS,
    "Kotlin": _C_COMMENTS,
    "Lua": ("-- {body}", "--[[ {body} ]]", "--[=[\n{body}\n]=]", "--[==[{body}]==]"),
    "Php": (*_C_COMMENTS, "# {body}"),
    "Python": ("# {body}",),
    "Ruby": ("# {body}", "=begin\n{body}\n=end"),
    "Rust": (*_C_COMMENTS, "/// {body}", "//! {body}", "/*! {body} */"),
    "Scala": _C_COMMENTS,
    "Swift": (*_C_COMMENTS, "/// {body}"),
    "TypeScript": _C_COMMENTS,
    "Tsx": _C_COMMENTS,
}



def _ordinary_source(name: str, suffix: str) -> str:
    """Keep real code and marker-like strings, replacing the fixture's annotation."""
    fixture_suffix = suffix if suffix == ".scss" else LANGUAGE_DEFINITIONS[name]["extensions"][0]
    source = (_SAMPLES / (name.lower() + fixture_suffix)).read_text(encoding="utf-8").replace(
        "@fire: needle", "ordinary comment",
    )
    return source.replace("@fire: ghost", "@fire: ghost @require: ghost @deny: ghost @apply: ghost")


def _source_with_comments(name: str, suffix: str, comments: str) -> bytes:
    source = _ordinary_source(name, suffix)
    if name == "Php":
        source = source.replace("<?php\n", "<?php\n" + comments + "\n", 1)
    else:
        source = comments + "\n\n" + source
    return source.encode("utf-8")


def test_comment_form_matrix_covers_the_confirmed_language_set() -> None:
    assert set(_COMMENT_FORMS) == set(LANGUAGE_DEFINITIONS)


@pytest.mark.parametrize(("name", "suffix"), [
    pytest.param(name, suffix, marks=pytest.mark.detailed if name not in {"JavaScript", "Python"} else ())
    for name, definition in LANGUAGE_DEFINITIONS.items()
    for suffix in definition["extensions"]
    if name in {"C", "Css", "Java", "JavaScript", "Php", "Python", "Rust", "TypeScript"}
])
def test_each_comment_form_detects_and_routes_all_four_directives(
    tmp_path: Path, name: str, suffix: str,
) -> None:
    forms = ("// {body}", *_COMMENT_FORMS[name]) if suffix == ".scss" else _COMMENT_FORMS[name]
    for form in forms:
        path = tmp_path / ("source" + suffix)
        names = ("fire", "require", "deny", "apply")
        values = ("needle", "required", "forbidden", "component-1")
        comments = [form.format(body=f"@{directive}: {value}") for directive, value in zip(names, values)]
        source = _source_with_comments(name, suffix, "\n\n".join(comments))
        assert not Parser(language_config_for(path).language).parse(source).root_node.has_error

        markers = CommentMarkerDiscovery().discover_bytes(path, source)

        # Rust documentation nodes include their terminating newline.
        assert [marker.detected_text.rstrip("\n") for marker in markers] == comments
        syntax = DirectiveSyntaxParser()
        parsed = [syntax.parse(token) for marker in markers for token in syntax.directive_texts(marker.detected_text)]
        assert [(directive.name, directive.value) for directive in parsed] == list(zip(names, values))
        for marker in markers:
            assert source[marker.start_byte:marker.end_byte].decode("utf-8") == marker.detected_text
        routes = CommentMarkerRouter().route(markers)
        assert routes.dynamic_markers == markers[:3]
        assert routes.apply_markers == markers[3:]
        directives, rules = CommentAnnotationRuleExtractor().extract(path, routes.dynamic_markers)
        assert [directive.directive_name for directive in directives] == list(names[:3])
        assert [rule.search_pattern for rule in rules] == list(values[:3])
        path.write_bytes(source)
        results = AnnotationMatcher().find_matches(path, rules)
        assert [[match.text for match in result.found_matches] for result in results] == [["needle"], [], []]


@pytest.mark.parametrize(("name", "suffix"), [
    pytest.param(name, suffix, marks=pytest.mark.detailed if name not in {"JavaScript", "Python"} else ())
    for name, definition in LANGUAGE_DEFINITIONS.items()
    for suffix in definition["extensions"]
    if name in {"C", "Css", "Java", "JavaScript", "Php", "Python", "Rust", "TypeScript"}
])
def test_mixed_directives_keep_quoted_marker_text_inside_the_value(
    name: str, suffix: str,
) -> None:
    forms = ("// {body}", *_COMMENT_FORMS[name]) if suffix == ".scss" else _COMMENT_FORMS[name]
    for form in forms:
        path = Path("source" + suffix)
        comment = form.format(body='@apply: component-1 @fire: "needle @require: literal" @deny: forbidden')
        source = _source_with_comments(name, suffix, comment)
        assert not Parser(language_config_for(path).language).parse(source).root_node.has_error

        markers = CommentMarkerDiscovery().discover_bytes(path, source)

        assert len(markers) == 1
        syntax = DirectiveSyntaxParser()
        parsed = [syntax.parse(token) for token in syntax.directive_texts(markers[0].detected_text)]
        assert [(directive.name, directive.value) for directive in parsed] == [
            ("apply", "component-1"), ("fire", "needle @require: literal"), ("deny", "forbidden"),
        ]
        routes = CommentMarkerRouter().route(markers)
        assert routes.apply_markers == routes.dynamic_markers == markers


@pytest.mark.parametrize(("name", "suffix"), [
    pytest.param(name, suffix, marks=pytest.mark.detailed if name not in {"JavaScript", "Python"} else ())
    for name, definition in LANGUAGE_DEFINITIONS.items()
    for suffix in definition["extensions"]
    if name in {"C", "Css", "Java", "JavaScript", "Php", "Python", "Rust", "TypeScript"}
])
def test_plain_comments_and_marker_like_strings_are_not_annotations(name: str, suffix: str) -> None:
    path = Path("source" + suffix)
    source = _ordinary_source(name, suffix).encode("utf-8")
    assert not Parser(language_config_for(path).language).parse(source).root_node.has_error

    assert CommentMarkerDiscovery().discover_bytes(path, source) == ()
