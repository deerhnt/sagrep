"""Tests for CommentMarkerDiscovery (step 4.1).

Run: python -m pytest tests/annotation/test_4_1_comment_marker_discovery.py -q
Select cases: python -m pytest tests/annotation/test_4_1_comment_marker_discovery.py -q -k scope
"""

from pathlib import Path

import pytest

from sagrep.annotation import CommentAnnotationRuleExtractor, CommentMarkerRouter
from sagrep.string_search.preparation import FileSelector

from sagrep.annotation import CommentMarkerDiscovery


_FIXTURE_DIRECTORY = Path(__file__).parents[1] / "testdata" / "annotation"


def test_ordinary_strings_yield_no_markers() -> None:
    markers = CommentMarkerDiscovery().discover(_FIXTURE_DIRECTORY / "marker_negative.py")

    assert markers == ()


def test_line_and_block_comments_are_detected_in_document_order() -> None:
    source_path = _FIXTURE_DIRECTORY / "marker_apply.js"

    markers = CommentMarkerDiscovery().discover(source_path)

    assert [marker.detected_text for marker in markers] == [
        "// @apply: component-1",
        "/* @apply: {components} */",
    ]


def test_detected_range_matches_detected_text_in_source(tmp_path: Path) -> None:
    source = "const a = 1; // @fire: A\n".encode("utf-8")
    source_path = tmp_path / "range.js"
    source_path.write_bytes(source)

    (marker,) = CommentMarkerDiscovery().discover(source_path)

    assert marker.source_path == source_path
    assert source[marker.start_byte : marker.end_byte].decode("utf-8") == marker.detected_text


def test_python_standalone_triple_quoted_directive_is_detected(tmp_path: Path) -> None:
    # A leading statement is required: a first-statement string is a docstring and is excluded.
    source_path = tmp_path / "directive.py"
    source_path.write_text('x = 1\n"""@fire: PY-A"""\n', encoding="utf-8")

    markers = CommentMarkerDiscovery().discover(source_path)

    assert [marker.detected_text for marker in markers] == ['"""@fire: PY-A"""']


def test_python_leading_docstring_directive_is_not_detected(tmp_path: Path) -> None:
    source_path = tmp_path / "docstring.py"
    source_path.write_text('"""@fire: PY-A"""\nx = 1\n', encoding="utf-8")

    assert CommentMarkerDiscovery().discover(source_path) == ()


def test_unsupported_extension_yields_no_markers(tmp_path: Path) -> None:
    source_path = tmp_path / "notes.txt"
    source_path.write_text("// @fire: A\n", encoding="utf-8")

    assert CommentMarkerDiscovery().discover(source_path) == ()


@pytest.mark.parametrize("prefix", ["r", "R", "u", "U"])
def test_prefixed_python_marker_reaches_dynamic_extraction(tmp_path: Path, prefix: str) -> None:
    source_path = tmp_path / "prefixed.py"
    source_path.write_text('value = 1\n' + prefix + '"""@fire: TOKEN"""\n', encoding="utf-8")
    markers = CommentMarkerDiscovery().discover(source_path)
    routes = CommentMarkerRouter().route(markers)
    _, rules = CommentAnnotationRuleExtractor().extract(source_path, routes.dynamic_markers)
    assert len(markers) == 1
    assert [rule.search_pattern for rule in rules] == ["TOKEN"]


def test_threaded_discovery_uses_ruleless_inventory_and_keeps_file_order(tmp_path: Path) -> None:
    for name in ("b.js", "a.js"):
        (tmp_path / name).write_text("// @require: TOKEN\n", encoding="utf-8")
    paths = tuple(Path(path) for path in FileSelector().select_files(("*.js", "a.*"), tmp_path))
    batches = CommentMarkerDiscovery(max_workers=2).discover_files(paths)
    assert [[marker.source_path for marker in batch] for batch in batches] == [[paths[0]], [paths[1]]]


@pytest.mark.parametrize("filename,count", [
    ("sample.py", 5), ("sample.js", 6),
])
def test_original_samples_keep_exact_marker_bytes(filename: str, count: int) -> None:
    source_path = _FIXTURE_DIRECTORY / filename
    source = source_path.read_bytes()
    markers = CommentMarkerDiscovery().discover(source_path)
    assert len(markers) == count
    assert [marker.start_byte for marker in markers] == sorted(marker.start_byte for marker in markers)
    for marker in markers:
        assert source[marker.start_byte:marker.end_byte].decode("utf-8", errors="surrogateescape") == marker.detected_text


def test_unsupported_discovery_preserves_empty_groups_without_reads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    def forbidden(*args, **kwargs):
        raise AssertionError("Unsupported discovery read a source file")

    monkeypatch.setattr(Path, "read_bytes", forbidden)
    assert CommentMarkerDiscovery().discover_files((tmp_path / "a.txt", tmp_path / "b.txt")) == ((), ())


def test_supported_source_read_error_propagates(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def forbidden(path: Path) -> bytes:
        raise PermissionError("source is unreadable")

    monkeypatch.setattr(Path, "read_bytes", forbidden)
    with pytest.raises(PermissionError, match="source is unreadable"):
        CommentMarkerDiscovery().discover(tmp_path / "source.js")
