"""Exercise numeric boundaries using an independent YAML truth table.

Run: python -m pytest tests/occurs/test_conditions.py -q
Select cases: python -m pytest tests/occurs/test_conditions.py -q -k zero
"""

import pytest

from sagrep.config_rule.rule_models import RuleEntry
from sagrep.extended_directive.directives import OccursDirective
from sagrep.extended_directive.occurs_evaluator import OccursEvaluator
from tests.occurs.support import accepted_counts, condition_entries


@pytest.mark.parametrize("entry", condition_entries(), ids=lambda entry: entry.rule_id)
def test_condition_boundaries(entry: RuleEntry) -> None:
    """Compare normalized YAML conditions against literal expected count lists."""
    evaluator = OccursEvaluator()
    assert [evaluator.evaluate_condition(count, entry.occurs) for count in range(5)] == [
        entry.occurs is None or count in accepted_counts(entry) for count in range(5)
    ]


@pytest.mark.parametrize(("condition", "text"), [
    ("eq-zero", "== 0"), ("ne-two", "!= 2"), ("implicit-and", ">= 1 and <= 3"),
    ("outside-range-or", "> 3 or < 1"), ("uppercase-or", ">= 3 or == 0"),
    ("all-comparisons", "> 0 and >= 1 and < 4 and <= 3 and == 2 and != 3"),
])
def test_condition_text_uses_normalized_order(condition: str, text: str) -> None:
    entry = next(entry for entry in condition_entries() if entry.rule_id == condition)
    assert entry.occurs is not None
    assert OccursEvaluator().condition_text(entry.occurs) == text


@pytest.mark.parametrize(("options", "counts"), [
    (("=0",), (0,)), (("==2",), (2,)), (("!=2",), (0, 1, 3, 4)),
    ((">2",), (3, 4)), ((">=2",), (2, 3, 4)), (("<2",), (0, 1)),
    (("<=2",), (0, 1, 2)), (("2=>",), (2, 3, 4)), (("2-",), (2, 3, 4)),
    (("1-3",), (1, 2, 3)), ((">=1", "<=3", "!=2"), (1, 3)),
    ((">2", "<2"), ()), (("0-0",), (0,)),
])
def test_dynamic_option_boundaries(options: tuple[str, ...], counts: tuple[int, ...]) -> None:
    condition = OccursDirective.from_options(options)
    evaluator = OccursEvaluator()
    assert [evaluator.evaluate_condition(count, condition) for count in range(5)] == [
        count in counts for count in range(5)
    ]


@pytest.mark.parametrize("options", [(), ("",), ("-1",), ("3-1",), ("==",), ("1.5",), ("=>2",), ("or",)])
def test_invalid_dynamic_options_fail(options: tuple[str, ...]) -> None:
    with pytest.raises(ValueError, match="occurrence option"):
        OccursDirective.from_options(options)
