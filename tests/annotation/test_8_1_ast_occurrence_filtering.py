"""Tests for the OccursDirective model and concrete OccursFilter.

Run: python -m pytest tests/annotation/test_8_1_ast_occurrence_filtering.py -q
Select cases: python -m pytest tests/annotation/test_8_1_ast_occurrence_filtering.py -q -k scope
"""

from __future__ import annotations

from dataclasses import is_dataclass
from pathlib import Path

import pytest

from sagrep.config_rule.rule_models import RuleEntry
from sagrep.extended_directive.directives import OccursDirective, OccursOperator
from sagrep.extended_directive.occurs import (
    OccursFilter,
    ZeroMatchFinding,
)


PATH = Path("rules.yaml")


def rule_entry(
    configuration: dict[str, object] | None,
    rule_id: str = "rule-1",
    **fields: object,
) -> RuleEntry:
    data: dict[str, object] = {"id": rule_id}
    if configuration is not None:
        data["occurs"] = configuration
    data.update(fields)
    return RuleEntry(data, source_path=PATH)


def test_occurs_parse_returns_none_for_missing_configuration() -> None:
    assert OccursDirective.parse(None, PATH) is None


@pytest.mark.parametrize(
    ("configuration", "expected"),
    [
        ({"eq": 0}, OccursDirective((("eq", 0),), OccursOperator.AND)),
        ({"operator": "AND", "gte": 0}, OccursDirective((("gte", 0),), OccursOperator.AND)),
        ({"lt": 1}, OccursDirective((("lt", 1),), OccursOperator.AND)),
        ({"gt": 2, "lt": 5}, OccursDirective((("gt", 2), ("lt", 5)), OccursOperator.AND)),
        ({"eq": 3, "operator": "or"}, OccursDirective((("eq", 3),), OccursOperator.OR)),
        (
            {"eq": 3, "gte": 3, "lte": 3},
            OccursDirective((("gte", 3), ("lte", 3), ("eq", 3)), OccursOperator.AND),
        ),
        (
            {"ne": 9, "gt": 1, "lte": 8, "operator": "OR"},
            OccursDirective((("gt", 1), ("lte", 8), ("ne", 9)), OccursOperator.OR),
        ),
    ],
)
def test_occurs_parse_normalizes_operator_and_order(
    configuration: dict[str, object], expected: OccursDirective,
) -> None:
    result = OccursDirective.parse(configuration, PATH)

    assert result == expected
    assert result is not None
    assert result.operator is expected.operator


@pytest.mark.parametrize("operator", ["xor", None, 1])
def test_occurs_constructor_rejects_unsupported_operator(operator: object) -> None:
    with pytest.raises(ValueError, match="unsupported occurs operator"):
        OccursDirective((("eq", 0),), operator)  # type: ignore[arg-type]


def test_occurs_operator_can_be_updated_after_parsing() -> None:
    result = OccursDirective.parse({"eq": 0}, PATH)
    assert result is not None

    result.operator = OccursOperator.OR
    assert result.operator is OccursOperator.OR


def test_zero_match_finding_is_a_dataclass_with_rule_fields() -> None:
    assert is_dataclass(ZeroMatchFinding)
    finding = ZeroMatchFinding("rule-1", "info", "message")

    assert finding.rule_id == "rule-1"
    assert finding.severity == "info"
    assert finding.message == "message"


@pytest.mark.parametrize(
    ("configuration", "message"),
    [
        ([], "must be a mapping"),
        ({"unknown": 1}, "unsupported keys"),
        ({"operator": "sometimes", "eq": 1}, "must be 'and' or 'or'"),
        ({"gt": -1}, "non-negative integer"),
        ({"lte": 1.5}, "non-negative integer"),
        ({"eq": True}, "non-negative integer"),
        ({}, "at least one"),
        ({"operator": "and"}, "at least one"),
    ],
)
def test_occurs_parse_rejects_invalid_configuration(
    configuration: object,
    message: str,
) -> None:
    with pytest.raises(ValueError, match=message):
        OccursDirective.parse(configuration, PATH)


@pytest.mark.parametrize(
    ("configuration", "count", "expected"),
    [
        ({"lt": 1}, 0, True),
        ({"lt": 1}, 1, False),
        ({"lt": 2}, 1, True),
        ({"lt": 2}, 2, False),
        ({"ne": 3}, 2, True),
        ({"ne": 3}, 3, False),
        ({"gt": 3}, 3, False),
        ({"gt": 3}, 4, True),
        ({"gte": 1}, 0, False),
        ({"gte": 1}, 1, True),
        ({"lte": 3}, 3, True),
        ({"lte": 3}, 4, False),
        ({"gte": 2, "lte": 4}, 1, False),
        ({"gte": 2, "lte": 4}, 3, True),
        ({"gte": 2, "lte": 4}, 5, False),
        ({"lt": 2, "gt": 4, "operator": "or"}, 1, True),
        ({"lt": 2, "gt": 4, "operator": "or"}, 4, False),
                ({"lt": 2, "gt": 4, "operator": "or"}, 5, True),
                ({"lte": 0}, 0, True),
                ({"lte": 0}, 1, False),
    ],
)
def test_ast_occurrence_evaluator_uses_rule_entry_occurs(
    configuration: dict[str, object],
    count: int,
    expected: bool,
) -> None:
    assert OccursFilter().evaluate(count, rule_entry(configuration)) is expected


def test_ast_occurrence_evaluator_returns_true_for_rule_without_occurs() -> None:
    assert OccursFilter().evaluate(3, rule_entry(None)) is True


def test_ast_occurrence_evaluator_rejects_invalid_count() -> None:
    with pytest.raises(ValueError, match="non-negative integer"):
        OccursFilter().evaluate(-1, rule_entry({"eq": 0}))


def test_occurs_filter_rejects_runtime_entries_without_valid_ids() -> None:
    entry = rule_entry({"eq": 0})
    entry.data.pop("id")

    with pytest.raises(ValueError, match="non-empty string rule ID"):
        OccursFilter().process([entry], [])


def test_message_describes_the_rule_entry_condition() -> None:
    result = OccursFilter().message(3, rule_entry({"gte": 2, "lte": 4}))

    assert result == " (Found 3 matches; Condition: >= 2 and <= 4)"


def test_message_uses_singular_match_wording() -> None:
    result = OccursFilter().message(1, rule_entry({"ne": 0}))

    assert result == " (Found 1 match; Condition: != 0)"


def test_message_is_empty_for_rule_without_occurs() -> None:
    assert OccursFilter().message(1, rule_entry(None)) == ""


def test_shared_zero_policy_returns_zero_match_findings_in_rule_order() -> None:
    zero_entry = rule_entry({"eq": 0}, "zero-rule")
    less_than_one_entry = rule_entry({"lt": 1}, "less-than-one-rule")
    lte_zero_entry = rule_entry({"lte": 0}, "lte-zero-rule")
    positive_entry = rule_entry({"gte": 1}, "positive-rule")
    entries = [
        zero_entry,
        less_than_one_entry,
        lte_zero_entry,
        positive_entry,
        rule_entry(None),
    ]

    _, result = OccursFilter().process(entries, [])

    assert [finding.rule_id for finding in result] == [
        "zero-rule",
        "less-than-one-rule",
        "lte-zero-rule",
    ]


@pytest.mark.parametrize(("configured_severity", "expected_severity"), [
    (None, "error"),
    ("warning", "warning"),
])
def test_create_zero_match_finding_uses_severity_and_excludes_metadata(
    configured_severity: str | None, expected_severity: str,
) -> None:
    fields: dict[str, object] = {"message": "Required sample.", "metadata": {"find": "sample"}}
    if configured_severity is not None:
        fields["severity"] = configured_severity
    entry = rule_entry({"eq": 0}, **fields)

    native_findings, result = OccursFilter().process([entry], [])

    assert native_findings == []
    assert result == [ZeroMatchFinding(
        "rule-1",
        expected_severity,
        "Required sample.",
        occurrence_message=" (Found 0 matches; Condition: == 0)",
    )]


def test_create_zero_match_findings_uses_exact_returned_rule_ids() -> None:
    missing_entry = rule_entry({"eq": 0}, "missing-rule", message="Missing.")
    returned_entry = rule_entry({"eq": 0}, "returned-rule", message="Returned.")

    _, result = OccursFilter().process(
        [missing_entry, returned_entry],
        [{"ruleId": "returned-rule"}],
    )

    assert [finding.rule_id for finding in result] == ["missing-rule"]


def test_ast_occurrence_filter_keeps_satisfied_findings_with_separate_suffix() -> None:
    entry = rule_entry({"eq": 2})
    findings = [{"ruleId": "rule-1", "message": "Original"} for _ in range(2)]

    result, zero_matches = OccursFilter().process([entry], findings)

    assert zero_matches == []
    assert len(result) == 2
    assert all(finding["message"] == "Original" for finding in result)
    assert all(
        finding["occurrence_message"] == " (Found 2 matches; Condition: == 2)"
        for finding in result
    )
    assert all(result_item is finding for result_item, finding in zip(result, findings))
    assert all(
        finding["occurrence_message"] == " (Found 2 matches; Condition: == 2)"
        for finding in findings
    )


def test_ast_occurrence_filter_suppresses_unsatisfied_findings() -> None:
    entry = rule_entry({"eq": 2})
    findings = [{"ruleId": "rule-1", "message": "Original"}]

    assert OccursFilter().process([entry], findings) == ([], [])


def test_ast_occurrence_filter_preserves_returned_order_before_zero_match_findings() -> None:
    ordinary_entry = rule_entry(None, "ordinary-rule")
    zero_entry = rule_entry({"eq": 0}, "zero-rule", message="Missing.")
    findings = [
        {"ruleId": "ordinary-rule", "message": "First"},
        {"ruleId": "unknown-rule", "message": "Second"},
    ]

    result, zero_matches = OccursFilter().process([ordinary_entry, zero_entry], findings)

    assert [finding["ruleId"] for finding in result] == [
        "ordinary-rule",
        "unknown-rule",
    ]
    assert all(item is finding and "occurrence_message" not in item for item, finding in zip(result, findings))
    assert zero_matches == [
        ZeroMatchFinding("zero-rule", "error", "Missing.", " (Found 0 matches; Condition: == 0)"),
    ]


@pytest.mark.parametrize(
    "finding",
    [
        {},
        {"ruleId": ""},
        {"ruleId": 123},
    ],
)
def test_ast_occurrence_filter_rejects_findings_without_valid_rule_ids(
    finding: dict[str, object],
) -> None:
    with pytest.raises(ValueError, match="finding ruleId"):
        OccursFilter().process([], [finding])
