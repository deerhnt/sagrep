"""Integration tests: Text Search hits are analyzed by tree-sitter marker discovery and scoped matching.

Run: python -m pytest tests/annotation/test_4_to_7_comment_source_handoff.py -q
Select cases: python -m pytest tests/annotation/test_4_to_7_comment_source_handoff.py -q -k scope
"""

from pathlib import Path

import pytest

from sagrep.annotation import (
    AnnotationFindRule,
    AnnotationMatcher,
    CommentAnnotationRuleExtractor,
    CommentMarkerDiscovery,
    CommentMarkerRouter,
)
from sagrep.string_search import PathSpec, SearchMatch, SearchRule, StringSearcher


_BASE_PATH = Path(__file__).parents[1] / "testdata" / "annotation"
_DIRECTIVE_VALUE = "@fire"


def _string_search_hits(file_name: str, search_value: str) -> tuple[SearchMatch, ...]:
    spec = PathSpec(path_globs=(file_name,), rules=(SearchRule(search_value=search_value),))
    return StringSearcher().search([spec], base_path=_BASE_PATH)[0][0].matches


def _dynamic_rules(source_path: Path) -> list[AnnotationFindRule]:
    markers = CommentMarkerDiscovery().discover(source_path)
    routes = CommentMarkerRouter().route(markers)
    _, rules = CommentAnnotationRuleExtractor().extract(source_path, routes.dynamic_markers)
    return rules


def _scoped_matches(source_path: Path, search_pattern: str) -> tuple:
    rules = [rule for rule in _dynamic_rules(source_path) if rule.search_pattern == search_pattern]
    results = AnnotationMatcher().find_matches(source_path, rules)
    return tuple(match for result in results for match in result.found_matches)


@pytest.mark.parametrize(
    ("filename", "expected_count"),
    [pytest.param("sample.py", 5, id="python"), pytest.param("sample.js", 6, id="javascript")],
)
def test_each_string_search_directive_hit_is_one_tree_sitter_marker(filename: str, expected_count: int) -> None:
    source_path = _BASE_PATH / filename
    hits = _string_search_hits(filename, _DIRECTIVE_VALUE)
    markers = CommentMarkerDiscovery().discover(source_path)

    assert len(markers) == len(hits) == expected_count
    for hit, marker in zip(hits, markers):
        assert marker.start_byte <= hit.start_byte < marker.end_byte


@pytest.mark.parametrize(
    ("filename", "pattern", "raw_count", "expected_line"),
    [
        pytest.param("sample.py", "PY-METHOD", 5, 10, id="python"),
        pytest.param("sample.js", "JS-METHOD", 4, 8, id="javascript"),
    ],
)
def test_method_scope_excludes_comments_and_other_scopes(
    filename: str, pattern: str, raw_count: int, expected_line: int,
) -> None:
    source_path = _BASE_PATH / filename
    raw_hits = _string_search_hits(filename, pattern)

    scoped = _scoped_matches(source_path, pattern)

    assert len(raw_hits) == raw_count
    assert [match.line for match in scoped] == [expected_line]
    assert {match.start_byte for match in scoped} <= {hit.start_byte for hit in raw_hits}


def test_supplied_bytes_preserve_both_routes_without_reading_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = tmp_path / "source.js"
    data = "// café ".encode("utf-8") + b"\xff @fire: value\r\nconst x = 'value';\r\n"

    def forbidden(*args, **kwargs):
        raise AssertionError("A caller-supplied source was read again")

    monkeypatch.setattr(Path, "read_bytes", forbidden)
    results = StringSearcher().search_text(
        data.decode("utf-8", errors="surrogateescape"), str(source), [SearchRule("value")],
    )
    markers = CommentMarkerDiscovery().discover_bytes(source, data)
    routes = CommentMarkerRouter().route(markers)
    directives, rules = CommentAnnotationRuleExtractor().extract(source, routes.dynamic_markers)

    (marker,) = markers
    assert marker.detected_text.encode("utf-8", errors="surrogateescape") == data[marker.start_byte:marker.end_byte]
    assert [match.start_byte for match in results[0].matches] == [data.index(b"value"), data.rindex(b"value")]
    assert [match.line_number for match in results[0].matches] == [1, 2]
    assert [directive.directive_name for directive in directives] == ["fire"]
    assert rules[0].detected_marker is marker
