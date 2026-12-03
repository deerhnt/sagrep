"""Verify scoped dynamic evaluation and output using existing source fixtures.

Run: python -m pytest tests/annotation/test_7_to_9_existing_source_fixtures.py -q
Select examples: python -m pytest tests/annotation/test_7_to_9_existing_source_fixtures.py -q -k examples
"""

from pathlib import Path

import pytest

from sagrep.annotation.comment_annotation import CommentAnnotationRuleExtractor
from sagrep.annotation.comment_markers import CommentMarkerDiscovery
from sagrep.annotation.matcher import AnnotationMatcher
from sagrep.annotation.models import CommentDynamicInputs
from sagrep.config_rule.rule_converter import FilePathConverter
from sagrep.extended_directive.occurs import AnnotationEvaluator
from sagrep.output_build.transformer import FindingConverter


_PROJECT = Path(__file__).resolve().parents[2]
_CLASS_PATTERNS = {"js": "JS-CLASS", "py": "PY-CLASS"}


@pytest.mark.parametrize("extension", ["py", "js"])
@pytest.mark.parametrize("folder", ["tests/testdata/annotation", "examples/annotations/comments/languages/code"])
def test_existing_fixtures_preserve_scope_counts_origins_and_public_positions(
    folder: str, extension: str,
) -> None:
    path = _PROJECT / folder / f"sample.{extension}"
    source = path.read_bytes()
    directives, rules = CommentAnnotationRuleExtractor().extract(
        path, CommentMarkerDiscovery().discover(path),
    )
    patterns = (
        {"class-value", "class-missing", "method-value", "method-missing"}
        if folder.startswith("examples/annotations/comments/")
        else {_CLASS_PATTERNS[extension]}
    )
    selected = [(directive, rule) for directive, rule in zip(directives, rules, strict=True)
                if rule.search_pattern in patterns]
    inputs = CommentDynamicInputs(
        path, tuple(directive for directive, _rule in selected),
        tuple(rule for _directive, rule in selected),
    )

    raw = AnnotationMatcher().search_batch((), (inputs,), (path.parent,))
    accepted = AnnotationEvaluator().process(raw)
    findings = FindingConverter(FilePathConverter(_PROJECT)).transform_annotations(accepted)

    assert len(raw) == len(findings) == (6 if folder.startswith("examples/annotations/comments/") else 1)
    for result, finding, (_directive, rule) in zip(raw, findings, selected, strict=True):
        assert any(result is retained for retained in accepted)
        assert finding["rule_id"] is None
        assert finding["location"]["path"] == path.relative_to(_PROJECT).as_posix()
        if result.directive.directive_name == "require":
            assert result.matches == ()
            assert finding["matched_text"] == ""
            assert rule.detected_marker is not None
            assert finding["location"]["byte_offset"] == rule.detected_marker.start_byte
        else:
            assert [match.text for _path, match in result.matches] == [rule.search_pattern]
            assert finding["matched_text"] == rule.search_pattern
            start = finding["location"]["byte_offset"]
            assert source[start:start + len(finding["matched_text"].encode())] == finding["matched_text"].encode()
        prefix = source[:finding["location"]["byte_offset"]].decode("utf-8")
        assert finding["location"]["line"] == prefix.count("\n") + 1
        assert finding["location"]["column"] == len(prefix.rsplit("\n", 1)[-1]) + 1
