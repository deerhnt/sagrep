"""Verify source iterable state and ordering.

Run: python -m pytest tests/annotation/test_source_iterables.py -q
Select traversal cases: python -m pytest tests/annotation/test_source_iterables.py -q -k syntax
"""

from pathlib import Path

import pytest
from tree_sitter import Parser

from sagrep.annotation.languages import language_config_for
from sagrep.annotation.models import DetectedMarker
from sagrep.annotation.source import SourceMarkers, SyntaxNodes


@pytest.mark.parametrize(("source", "expected"), [
    (b"", ["program"]),
    (b"foo(1);", ["program", "expression_statement", "call_expression",
                  "identifier", "arguments", "(", "number", ")", ";"]),
])
def test_syntax_nodes_retain_document_order(source: bytes, expected: list[str]) -> None:
    root = Parser(language_config_for(Path("case.js")).language).parse(source).root_node
    nodes = SyntaxNodes(root)
    assert [node.type for node in nodes] == expected
    assert [node.type for node in nodes] == expected


def test_syntax_node_iterations_have_independent_cursors() -> None:
    root = Parser(language_config_for(Path("case.js")).language).parse(b"foo(1);").root_node
    nodes = SyntaxNodes(root)
    first, second = iter(nodes), iter(nodes)
    assert next(first) == next(second) == root
    assert next(first).type == "expression_statement"
    assert next(first).type == "call_expression"
    assert next(second).type == "expression_statement"


def test_source_markers_validate_only_consumed_paths(tmp_path: Path) -> None:
    source = tmp_path / "case.js"
    valid = DetectedMarker(source, 0, 15, "// @fire: TOKEN")
    foreign = DetectedMarker(tmp_path / "other.js", 20, 35, "// @fire: TOKEN")
    markers = SourceMarkers(source, (valid, foreign))
    assert markers.resolved_source == source.resolve()
    iterator = iter(markers)
    assert next(iterator) is valid
    with pytest.raises(ValueError, match="other.js:20-35.*different source file"):
        next(iterator)
    assert next(iter(markers)) is valid


def test_source_marker_alias_cache_is_local_to_each_iteration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = tmp_path / "case.js"
    alias = tmp_path / "nested" / ".." / "case.js"
    marker = DetectedMarker(alias, 0, 15, "// @fire: TOKEN")
    markers = SourceMarkers(source, (marker, marker))
    resolve = Path.resolve
    resolved_paths: list[Path] = []

    def count_resolution(path: Path, *args, **kwargs) -> Path:
        resolved_paths.append(path)
        return resolve(path, *args, **kwargs)

    monkeypatch.setattr(Path, "resolve", count_resolution)
    assert list(markers) == [marker, marker]
    assert list(markers) == [marker, marker]
    assert resolved_paths == [alias, alias]
