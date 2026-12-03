"""Preserve native normalization contracts while extracting private processing steps.

Run: python -m pytest tests/test_pre_transformer_boundaries.py -q
Select JSON checks: python -m pytest tests/test_pre_transformer_boundaries.py -q -k json
"""

import re

import pytest

from sagrep.shared.types import JsonObject
from sagrep.shared.exceptions import SaGrepOutputParseError
from sagrep.output_build.transformer import PreTransformer


def test_disabled_normalization_preserves_the_input_list() -> None:
    """Request: preserve disabled behavior -> invalid unused splitting metadata is never compiled."""
    finding: JsonObject = {"ruleId": "bad", "text": "x x", "metadata": {"find": "["}}
    findings = [finding]

    result = PreTransformer().transform(findings, separate=False)

    assert result is findings
    assert result[0] is finding


@pytest.mark.parametrize(("text", "metadata"), [
    ("x x", None), ("x x", {}), ("x x", {"find": None}),
    ("no hit", {"find": "x"}), ("single x", {"find": "x"}), (None, {"find": "x"}),
])
def test_unsplit_findings_retain_their_identity(text: str | None, metadata: JsonObject | None) -> None:
    """Request: extract single-finding decisions -> keep original pass-through objects."""
    finding: JsonObject = {"ruleId": "pass", "text": text, "metadata": metadata}

    result = PreTransformer().transform([finding])

    assert len(result) == 1
    assert result[0] is finding


def test_normalization_retains_order_between_split_and_unsplit_findings() -> None:
    """Request: separate collection from normalization -> preserve original branch ordering."""
    before: JsonObject = {"ruleId": "before", "text": "untouched"}
    middle: JsonObject = {
        "ruleId": "split", "text": "x x", "metadata": {"find": "x"},
        "range": {"start": {"line": 0, "column": 0}, "end": {"line": 0, "column": 3},
                  "byteOffset": {"start": 0, "end": 3}},
    }
    after: JsonObject = {"ruleId": "after", "text": "single x", "metadata": {"find": "x"}}

    result = PreTransformer().transform([before, middle, after])

    assert [finding["ruleId"] for finding in result] == ["before", "split", "split", "after"]
    assert [finding["text"] for finding in result] == ["untouched", "x", "x", "single x"]
    assert result[0] is before
    assert result[-1] is after
    assert middle["text"] == "x x"


@pytest.mark.parametrize(("labels", "expected_style"), [
    (None, "primary"), ([], "primary"), ([{}], "primary"),
    ([{"style": "secondary"}], "secondary"),
])
def test_split_results_preserve_native_ownership_boundaries(
    labels: list[JsonObject] | None, expected_style: str,
) -> None:
    """Request: isolate native-piece construction -> retain shallow ownership and label/range relationships."""
    metadata: JsonObject = {"find": "x", "category": "native"}
    details: JsonObject = {"nested": [1]}
    original_range = {
        "start": {"line": 0, "column": 0}, "end": {"line": 0, "column": 3},
        "byteOffset": {"start": 0, "end": 3},
    }
    finding: JsonObject = {
        "ruleId": "split", "text": "x x", "range": original_range,
        "metadata": metadata, "labels": labels, "details": details,
    }

    results = PreTransformer().transform([finding])

    assert len(results) == 2
    assert results[0] is not results[1]
    for piece in results:
        assert piece is not finding
        assert piece["ruleId"] == "split"
        assert piece["metadata"] is metadata
        assert piece["details"] is details
        assert piece["text"] == "x"
        piece_labels = piece["labels"]
        assert isinstance(piece_labels, list)
        assert len(piece_labels) == 1
        assert piece_labels[0]["style"] == expected_style
        assert piece_labels[0]["text"] == piece["text"]
        assert piece_labels[0]["range"] is piece["range"]
        assert piece["range"] is not original_range
    assert finding["range"] is original_range
    assert finding["labels"] is labels
    assert finding["text"] == "x x"


def test_enabled_normalization_retains_the_existing_regex_exception() -> None:
    """Request: keep the unapproved exception change separate -> retain re.error for now."""
    with pytest.raises(re.error):
        PreTransformer().transform([{"ruleId": "bad", "text": "x x", "metadata": {"find": "["}}])


@pytest.mark.parametrize("multiple_arrays", [False, True])
@pytest.mark.parametrize("raw", ["{}", "null", "1", '"text"', "[null]", "[[]]", "[1]"])
def test_native_json_shape_errors_keep_the_complete_original_output(raw: str, multiple_arrays: bool) -> None:
    """Request: extract array validation -> preserve shape errors and original native output."""
    source = " \r\n" + raw + "\t"

    with pytest.raises(SaGrepOutputParseError) as error:
        PreTransformer().parse_json(source, multiple_arrays=multiple_arrays)

    assert str(error.value) == "ast-grep JSON output was not the expected JSON array of matches"
    assert error.value.raw_output == source


@pytest.mark.parametrize("multiple_arrays", [False, True])
@pytest.mark.parametrize("raw", ["", " \t\r\n", "[]", " \n [] \t"])
def test_empty_native_json_keeps_its_existing_meaning(raw: str, multiple_arrays: bool) -> None:
    """Request: preserve decoding behavior -> empty streams and arrays remain valid empty results."""
    assert PreTransformer().parse_json(raw, multiple_arrays=multiple_arrays) == []


def test_native_json_batch_errors_do_not_return_partial_results() -> None:
    """Request: preserve batch validation -> a malformed later batch rejects the complete response."""
    raw = '[{"ruleId":"first"}]\n{"ruleId":"invalid-batch"}'

    with pytest.raises(SaGrepOutputParseError) as error:
        PreTransformer().parse_json(raw, multiple_arrays=True)

    assert error.value.raw_output == raw
    assert "expected JSON array" in str(error.value)


@pytest.mark.parametrize("multiple_arrays", [False, True])
def test_native_json_trailing_data_keeps_its_decode_error(multiple_arrays: bool) -> None:
    """Request: preserve JSON iteration -> trailing malformed data remains a decoding error."""
    raw = '[{"ruleId":"first"}]\n!'

    with pytest.raises(SaGrepOutputParseError) as error:
        PreTransformer().parse_json(raw, multiple_arrays=multiple_arrays)

    assert str(error.value).startswith("ast-grep stdout was not valid JSON:")
    assert error.value.raw_output == raw
