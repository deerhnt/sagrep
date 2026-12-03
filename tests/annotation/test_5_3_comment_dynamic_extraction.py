"""Tests for CommentAnnotationRuleExtractor marker input and origins (step 5.3).

Run: python -m pytest tests/annotation/test_5_3_comment_dynamic_extraction.py -q
Select cases: python -m pytest tests/annotation/test_5_3_comment_dynamic_extraction.py -q -k scope
"""

from pathlib import Path

import pytest

from sagrep.annotation import CommentAnnotationRuleExtractor, DetectedMarker



def _marker(source_path: Path, source: bytes, detected_text: str) -> DetectedMarker:
    marker_bytes = detected_text.encode("utf-8")
    start = source.index(marker_bytes)
    return DetectedMarker(
        source_path=source_path,
        start_byte=start,
        end_byte=start + len(marker_bytes),
        detected_text=detected_text,
    )


def test_dynamic_markers_produce_rules_in_source_order(tmp_path: Path) -> None:
    source = b'// @fire: FIRST\n// @require: SECOND\nconst x = "FIRST SECOND";\n'
    source_path = tmp_path / "order.js"
    source_path.write_bytes(source)
    second = _marker(source_path, source, "// @require: SECOND")
    first = _marker(source_path, source, "// @fire: FIRST")

    directives, rules = CommentAnnotationRuleExtractor().extract(source_path, (second, first))

    assert [directive.directive_name for directive in directives] == ["fire", "require"]
    assert [rule.search_pattern for rule in rules] == ["FIRST", "SECOND"]


def test_rules_keep_their_detected_marker_origin(tmp_path: Path) -> None:
    source = b'// @fire: FIRST\nconst x = "FIRST";\n'
    source_path = tmp_path / "origin.js"
    source_path.write_bytes(source)
    marker = _marker(source_path, source, "// @fire: FIRST")

    _, rules = CommentAnnotationRuleExtractor().extract(source_path, (marker,))

    assert rules[0].detected_marker == marker


def test_identical_markers_are_extracted_once(tmp_path: Path) -> None:
    source = b'// @fire: FIRST\nconst x = "FIRST";\n'
    source_path = tmp_path / "duplicate.js"
    source_path.write_bytes(source)
    marker = _marker(source_path, source, "// @fire: FIRST")

    directives, rules = CommentAnnotationRuleExtractor().extract(source_path, (marker, marker))

    assert len(directives) == 1
    assert len(rules) == 1


def test_apply_markers_are_skipped_when_mixed_with_dynamic_directives(tmp_path: Path) -> None:
    comment = "/*\n * @apply: component\n * @fire: first\n */"
    source = f'{comment}\nconst value = "first";\n'.encode("utf-8")
    source_path = tmp_path / "mixed.js"
    source_path.write_bytes(source)
    marker = _marker(source_path, source, comment)

    directives, rules = CommentAnnotationRuleExtractor().extract(source_path, (marker,))

    assert [directive.directive_name for directive in directives] == ["fire"]
    assert [rule.search_pattern for rule in rules] == ["first"]


def test_markers_without_dynamic_directives_yield_no_rules(tmp_path: Path) -> None:
    source = b"// @apply: component-1\n"
    source_path = tmp_path / "apply-only.js"
    source_path.write_bytes(source)
    marker = _marker(source_path, source, "// @apply: component-1")

    directives, rules = CommentAnnotationRuleExtractor().extract(source_path, (marker,))

    assert directives == []
    assert rules == []



def test_extraction_rejects_markers_from_another_file(tmp_path: Path) -> None:
    marker = DetectedMarker(tmp_path / "other.js", 0, 14, "// @fire: TOKEN")
    with pytest.raises(ValueError, match="other.js:0-14.*different source file"):
        CommentAnnotationRuleExtractor().extract(tmp_path / "target.js", (marker,))


def test_extraction_validates_all_marker_sources_before_interpreting_values(tmp_path: Path) -> None:
    source = tmp_path / "source.js"
    markers = (
        DetectedMarker(source, 0, 29, "// @fire(unknown): TOKEN"),
        DetectedMarker(tmp_path / "other.js", 40, 54, "// @fire: TOKEN"),
    )
    with pytest.raises(ValueError, match="other.js:40-54.*different source file"):
        CommentAnnotationRuleExtractor().extract(source, markers)


def test_dynamic_error_keeps_marker_byte_range(tmp_path: Path) -> None:
    path = tmp_path / "invalid.js"
    marker = DetectedMarker(path, 20, 42, "// @fire(unknown): TOKEN")
    with pytest.raises(ValueError, match="invalid.js:20-42.*unknown option"):
        CommentAnnotationRuleExtractor().extract(path, (marker,))


def test_repeated_dynamic_origins_resolve_each_distinct_path_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = tmp_path / "source.js"
    alias = tmp_path / "nested" / ".." / "source.js"
    markers = tuple(
        DetectedMarker(path, rank * 30, rank * 30 + 15, "// @fire: TOKEN")
        for rank, path in enumerate([source, alias] * 4)
    )
    resolve = Path.resolve
    resolved_paths: list[Path] = []

    def count_resolution(path: Path, *args, **kwargs) -> Path:
        resolved_paths.append(path)
        return resolve(path, *args, **kwargs)

    monkeypatch.setattr(Path, "resolve", count_resolution)
    directives, rules = CommentAnnotationRuleExtractor().extract(source, tuple(reversed(markers)))

    assert resolved_paths == [source, alias]
    assert len(directives) == len(rules) == len(markers)
    assert [rule.detected_marker for rule in rules] == list(markers)
