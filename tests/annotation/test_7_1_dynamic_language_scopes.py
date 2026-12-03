"""Verify dynamic language scopes 7 1.

Run: python -m pytest tests/annotation/test_7_1_dynamic_language_scopes.py -q
Select cases: python -m pytest tests/annotation/test_7_1_dynamic_language_scopes.py -q -k scope
"""

from pathlib import Path

import pytest

from sagrep.annotation import (
    AnnotationFoundResult,
    AnnotationMatcher,
    CommentAnnotationRuleExtractor,
    FoundMatch,
)
from sagrep.shared.types import JsonObject
from tests.annotation.support import to_detected_markers

_ANNOTATION_FIXTURE_DIRECTORY = Path(__file__).parents[1] / "testdata" / "annotation"


def _find_fixture_matches(
    source_path: Path,
    detected_texts: tuple[str, ...],
) -> tuple[bytes, list[AnnotationFoundResult]]:
    source = source_path.read_bytes()
    findings: list[JsonObject] = []
    for detected_text in detected_texts:
        marker_bytes = detected_text.encode("utf-8")
        marker_start = source.index(marker_bytes)
        findings.append(
            {
                "text": detected_text,
                "range": {
                    "byteOffset": {
                        "start": marker_start,
                        "end": marker_start + len(marker_bytes),
                    }
                },
            }
        )
    markers = to_detected_markers(source_path, findings)
    _, find_rules = CommentAnnotationRuleExtractor().extract(source_path, markers)
    results = AnnotationMatcher().find_matches(source_path, find_rules)
    return source, results


def _assert_match_position(source: bytes, match: FoundMatch) -> None:
    source_text = source.decode("utf-8")
    line = source_text.splitlines()[match.line - 1]
    assert source[match.start_byte:match.end_byte] == match.text.encode("utf-8")
    assert line[match.column - 1:].startswith(match.text)


@pytest.mark.parametrize(
    ("extension", "directive_text", "expected_text"),
    [
        ("py", "# @fire: PY-CLASS", "PY-CLASS"),
        ("js", "/* @fire: JS-CLASS */", "JS-CLASS"),
    ],
    ids=["python", "javascript"],
)
def test_language_fixtures_resolve_class_scope_and_preserve_utf8_positions(
    extension: str,
    directive_text: str,
    expected_text: str,
) -> None:
    source_path = _ANNOTATION_FIXTURE_DIRECTORY / f"sample.{extension}"
    source, results = _find_fixture_matches(source_path, (directive_text,))
    matches = results[0].found_matches

    assert [match.text for match in matches] == [expected_text]
    _assert_match_position(source, matches[0])


@pytest.mark.parametrize(
    ("extension", "directive_text", "expected_text"),
    [
        ("py", "# @fire: PY-METHOD", "PY-METHOD"),
        ("js", "// @fire: JS-METHOD", "JS-METHOD"),
    ],
    ids=["python", "javascript"],
)
def test_language_fixtures_limit_method_scope_and_exclude_comments(
    extension: str,
    directive_text: str,
    expected_text: str,
) -> None:
    source_path = _ANNOTATION_FIXTURE_DIRECTORY / f"sample.{extension}"
    source, results = _find_fixture_matches(source_path, (directive_text,))
    matches = results[0].found_matches

    assert [match.text for match in matches] == [expected_text]
    _assert_match_position(source, matches[0])


def test_java_fixture_resolves_constructor_as_method_scope() -> None:
    source_path = _ANNOTATION_FIXTURE_DIRECTORY / "sample.java"
    _, results = _find_fixture_matches(
        source_path,
        ("// @fire: JAVA-CONSTRUCTOR",),
    )

    assert [match.text for match in results[0].found_matches] == ["JAVA-CONSTRUCTOR"]


def test_python_fixture_excludes_standalone_triple_quoted_directive() -> None:
    source_path = _ANNOTATION_FIXTURE_DIRECTORY / "sample.py"
    source, results = _find_fixture_matches(
        source_path,
        ('"""@fire: PY-DIRECTIVE"""',),
    )
    matches = results[0].found_matches

    assert [match.text for match in matches] == ["PY-DIRECTIVE"]
    assert matches[0].start_byte == source.rindex(b"PY-DIRECTIVE")


@pytest.mark.parametrize(
    ("directive_text", "expected_text"),
    [
        ("// @fire: PhpContract", "PhpContract"),
        ("// @fire: PHP-TRAIT", "PHP-TRAIT"),
        ("// @fire: PHP-ENUM", "PHP-ENUM"),
    ],
    ids=["interface", "trait", "enum"],
)
def test_php_fixture_supports_interface_trait_and_enum_scopes(
    directive_text: str,
    expected_text: str,
) -> None:
    source_path = _ANNOTATION_FIXTURE_DIRECTORY / "sample.php"
    _, results = _find_fixture_matches(source_path, (directive_text,))

    assert [match.text for match in results[0].found_matches] == [expected_text]


def test_javascript_fixture_resolves_class_expression_scope() -> None:
    source_path = _ANNOTATION_FIXTURE_DIRECTORY / "sample.js"
    _, results = _find_fixture_matches(
        source_path,
        ("/* @fire: JS-EXPRESSION */",),
    )

    assert [match.text for match in results[0].found_matches] == ["JS-EXPRESSION"]


def test_javascript_object_method_marker_falls_back_to_class_scope() -> None:
    source_path = _ANNOTATION_FIXTURE_DIRECTORY / "sample.js"
    _, results = _find_fixture_matches(
        source_path,
        ("// @fire: JS-OBJECT-METHOD",),
    )

    assert [match.text for match in results[0].found_matches] == [
        "JS-OBJECT-METHOD",
        "JS-OBJECT-METHOD",
    ]


@pytest.mark.parametrize(
    ("extension", "detected_texts", "expected_texts"),
    [
        (
            "py",
            (
                "# @fire: PY-SEQUENCE-FIRST",
                "'''@fire: PY-SEQUENCE-SECOND'''",
            ),
            ("PY-SEQUENCE-FIRST", "PY-SEQUENCE-SECOND"),
        ),
        (
            "js",
            (
                "// @fire: JS-SEQUENCE-FIRST",
                "/**\n * @fire: JS-SEQUENCE-SECOND\n */",
            ),
            ("JS-SEQUENCE-FIRST", "JS-SEQUENCE-SECOND"),
        ),
    ],
    ids=["python", "javascript"],
)
def test_consecutive_comment_directives_attach_to_the_following_declaration(
    extension: str,
    detected_texts: tuple[str, str],
    expected_texts: tuple[str, str],
) -> None:
    source_path = _ANNOTATION_FIXTURE_DIRECTORY / f"sample.{extension}"
    source, results = _find_fixture_matches(source_path, detected_texts)

    assert [result.find_rule.search_pattern for result in results] == list(expected_texts)
    assert [
        [match.text for match in result.found_matches]
        for result in results
    ] == [[expected_text] for expected_text in expected_texts]
    for result in results:
        _assert_match_position(source, result.found_matches[0])