"""Tests for CommentMarkerRouter (step 5.1).

Run: python -m pytest tests/annotation/test_5_1_comment_marker_routing.py -q
Select cases: python -m pytest tests/annotation/test_5_1_comment_marker_routing.py -q -k scope
"""

from pathlib import Path

import pytest

from sagrep.annotation import CommentMarkerRouter, DetectedMarker



def _marker(detected_text: str, start_byte: int = 0) -> DetectedMarker:
    return DetectedMarker(
        source_path=Path("sample.js"),
        start_byte=start_byte,
        end_byte=start_byte + len(detected_text),
        detected_text=detected_text,
    )


@pytest.mark.parametrize(
    ("text", "in_apply", "in_dynamic"),
    [
        pytest.param("// @apply: component-1", True, False, id="apply"),
        pytest.param("// @fire: FIRST", False, True, id="dynamic"),
        pytest.param("/*\n * @apply: component\n * @fire: first\n */", True, True, id="mixed"),
    ],
)
def test_single_marker_routing(text: str, in_apply: bool, in_dynamic: bool) -> None:
    marker = _marker(text)

    routes = CommentMarkerRouter().route((marker,))

    assert routes.apply_markers == ((marker,) if in_apply else ())
    assert routes.dynamic_markers == ((marker,) if in_dynamic else ())


def test_routes_preserve_marker_order() -> None:
    first = _marker("// @fire: A", start_byte=0)
    second = _marker("// @apply: B", start_byte=20)
    third = _marker("// @require: C", start_byte=40)

    routes = CommentMarkerRouter().route((first, second, third))

    assert routes.apply_markers == (second,)
    assert routes.dynamic_markers == (first, third)


@pytest.mark.parametrize(("text", "expected"), [
    pytest.param("// @fire TOKEN", "sample.js:20-.*contain", id="malformed"),
    pytest.param("/* @apply: component-1\n * @unknown: value */", "sample.js:20-.*unsupported directive: unknown", id="unknown-in-apply"),
])
def test_invalid_marker_routing_reports_source_range(text: str, expected: str) -> None:
    marker = _marker(text, start_byte=20)
    with pytest.raises(ValueError, match=expected):
        CommentMarkerRouter().route((marker,))
