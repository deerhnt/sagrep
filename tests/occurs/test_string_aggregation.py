"""Count real Text condition slots across files without merging diagnostics.

Run all: python -m pytest tests/occurs/test_string_aggregation.py -q -m "detailed or not detailed"
Select cases: python -m pytest tests/occurs/test_string_aggregation.py -q -k regex -m "detailed or not detailed"
"""

from pathlib import Path

import pytest

from sagrep.config_rule.rule_loader import RuleFileLoader
from tests.occurs.support import FIXTURES, make_runner, write_rules


@pytest.mark.parametrize(("rule_id", "test_expected", "source_files"), [
    ("literal-total", 3, 2), ("regex-double", 6, 2),
    pytest.param("regex-metacharacters", 3, 2, marks=pytest.mark.detailed),
    pytest.param("combined-conditions", 6, 2, marks=pytest.mark.detailed),
    pytest.param("overlapping-scopes", 3, 2, marks=pytest.mark.detailed),
    ("empty-targets", 1, 0),
    pytest.param("clean-file", 1, 0, marks=pytest.mark.detailed),
    pytest.param("absent-pattern", 1, 0, marks=pytest.mark.detailed),
    ("positive-rejected", 0, 0),
    pytest.param("below-minimum", 0, 0, marks=pytest.mark.detailed),
    pytest.param("absent-without-condition", 0, 0, marks=pytest.mark.detailed),
    ("independent-rule", 1, 1),
])
def test_string_counts_all_selected_conditions(occurs_project: Path, rule_id: str, test_expected: int, source_files: int) -> None:
    """Expected counts are fixed independently of the search implementation."""
    entries = RuleFileLoader().load([FIXTURES / "expression_rules.yml"])
    write_rules(occurs_project, [entry.to_dict() for entry in entries])
    report = make_runner(occurs_project).run()
    findings = [finding for finding in report["findings"] if finding["rule_id"] == rule_id]
    assert len(findings) == test_expected
    assert all(finding["language"] == "raw" for finding in findings)
    assert len({finding["location"]["path"] for finding in findings if finding["location"]}) == source_files
    if source_files:
        assert {finding["matched_text"] for finding in findings} == {"TOKEN"}
        assert all(finding["location"]["kind"] == "match" for finding in findings)
    else:
        assert all(finding["location"] is None for finding in findings)
    if rule_id in {"regex-double", "combined-conditions"}:
        spans = [(finding["location"]["path"], finding["location"]["byte_offset"]) for finding in findings]
        assert len(set(spans)) == 3
    assert report["summary"] == {
        "findings": 25, "files": 2,
        "by_severity": {"error": 25, "warning": 0, "info": 0, "hint": 0},
    }
