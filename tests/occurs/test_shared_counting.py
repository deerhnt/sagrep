"""Check the shared AST/Text count policy through typed route entry points.

Run: python -m pytest tests/occurs/test_shared_counting.py -q
Select zero cases: python -m pytest tests/occurs/test_shared_counting.py -q -k zero
"""

from pathlib import Path

import pytest

from sagrep.config_rule.rule_converter import FilePathConverter
from sagrep.config_rule.rule_models import RuleEntry
from sagrep.config_rule.string_rule_converter import StringRuleInputs
from sagrep.extended_directive.occurs import OccursFilter, ZeroMatchFinding
from sagrep.output_build.transformer import FindingConverter
from sagrep.string_search.models import PathSpec, SearchMatch, SearchResult, SearchRule
from tests.occurs.support import accepted_counts, condition_entries


def _string_results(entry: RuleEntry, sizes: tuple[int, ...]) -> tuple[StringRuleInputs, tuple[tuple[SearchResult, ...], ...]]:
    """Keep repeated condition slots on one owning YAML rule, including empty slots."""
    rule = SearchRule("TOKEN", rule_id=entry.rule_id)
    spec = PathSpec(("*.js",), (rule,))
    inputs = StringRuleInputs(entry, Path.cwd(), (spec,) * len(sizes))
    match = SearchMatch("TOKEN", "source.js", 0, 5, 1, 1, "TOKEN")
    groups = tuple((SearchResult(rule, (match,) * size),) for size in sizes)
    return inputs, groups


@pytest.mark.parametrize("entry", condition_entries(), ids=lambda entry: entry.rule_id)
def test_ast_and_string_count_decisions_match(entry: RuleEntry) -> None:
    for count in range(5):
        # Request: share count and zero-match handling across both search routes.
        inputs, groups = _string_results(entry, (count // 2, count - count // 2))
        native = [{"ruleId": entry.rule_id} for _ in range(count)]
        filtering = OccursFilter()
        ast_matches, ast_zeros = filtering.process([entry], native)
        strings = filtering.process_string((inputs,), groups)
        accepted = count in accepted_counts(entry)
        assert len(ast_matches) == (count if accepted else 0), count
        assert len(ast_zeros) == int(accepted and count == 0)
        assert len(strings) == int(accepted)
        if strings:
            result = strings[0]
            assert len(result.matches) == count
            assert result.occurrence_message == filtering.message(count, entry)
            if count:
                assert result.zero_match is None
            else:
                assert result.zero_match == ast_zeros[0]


def test_string_zero_record_preserves_message_severity_and_hint(tmp_path: Path) -> None:
    # Request: both routes create the same zero record before public conversion.
    entry = RuleEntry({"id": "missing", "engine": "text", "pattern": "ABSENT",
                       "occurs": {"eq": 0}, "severity": "warning", "message": "Required"})
    inputs, groups = _string_results(entry, (0, 0))
    results = OccursFilter().process_string((inputs,), groups)
    expected = ZeroMatchFinding("missing", "warning", "Required", " (Found 0 matches; Condition: == 0)")
    assert results[0].zero_match == expected
    findings = FindingConverter(FilePathConverter(tmp_path)).transform_strings(results)
    assert len(findings) == 1
    assert findings[0]["message"] == "Required (Found 0 matches; Condition: == 0)"
    assert findings[0]["severity"] == "warning"
    assert findings[0]["search_hint"] == {"expression": "ABSENT", "regex": False}
    assert findings[0]["location"] is None
    assert findings[0]["language"] == "raw"


def test_string_rejects_duplicate_effective_rule_ids() -> None:
    # Request: validate shared rule identity before aggregating counts.
    entry = RuleEntry({"id": "duplicate", "engine": "text", "pattern": "TOKEN"})
    inputs, groups = _string_results(entry, (1,))
    with pytest.raises(ValueError, match="duplicate effective rule id"):
        OccursFilter().process_string((inputs, inputs), groups + groups)


def test_ast_keeps_interleaved_matches_and_unknown_ids() -> None:
    # Request: shared counting must preserve native response order and unknown IDs.
    entries = [RuleEntry({"id": "A", "occurs": {"eq": 2}}), RuleEntry({"id": "B"}),
               RuleEntry({"id": "zero", "occurs": {"eq": 0}})]
    native = [{"ruleId": rule_id} for rule_id in ("A", "B", "unknown", "A")]
    matches, zeros = OccursFilter().process(entries, native)
    assert [id(match) for match in matches] == [id(match) for match in native]
    assert [zero.rule_id for zero in zeros] == ["zero"]
    assert "occurrence_message" not in native[1]
    assert "occurrence_message" not in native[2]


def test_string_zero_stays_before_positive_rule(tmp_path: Path) -> None:
    # Request: sharing zero records must not move String zeros after positive matches.
    zero = RuleEntry({"id": "zero", "engine": "text", "pattern": "ABSENT", "occurs": {"eq": 0}})
    positive = RuleEntry({"id": "positive", "engine": "text", "pattern": "TOKEN", "occurs": {"eq": 3}})
    zero_input, zero_groups = _string_results(zero, (0,))
    positive_input, positive_groups = _string_results(positive, (1, 2))
    results = OccursFilter().process_string((zero_input, positive_input), zero_groups + positive_groups)
    findings = FindingConverter(FilePathConverter(tmp_path)).transform_strings(results)
    assert [finding["rule_id"] for finding in findings] == ["zero", "positive", "positive", "positive"]
    assert results[0].zero_match is not None
    assert results[1].zero_match is None


def test_string_group_mismatch_is_rejected() -> None:
    # Request: keep the prepared PathSpec/result-group validation.
    entry = RuleEntry({"id": "check", "engine": "text", "pattern": "TOKEN"})
    inputs, groups = _string_results(entry, (1, 2))
    with pytest.raises(ValueError, match="Text result groups"):
        OccursFilter().process_string((inputs,), groups[:1])
