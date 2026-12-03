"""Verify count decisions after actual AST/Text Searches and rule generation.

Run all: python -m pytest tests/occurs/test_rule_pipeline.py -q -m "detailed or not detailed"
Select cases: python -m pytest tests/occurs/test_rule_pipeline.py -q -k matrix -m "detailed or not detailed"
"""

from pathlib import Path

import pytest
import yaml

from sagrep.shared.types import JsonObject
from sagrep.config_rule.rule_models import RuleEntry
from sagrep.extended_directive.occurs_evaluator import OccursEvaluator
from tests.occurs.support import accepted_counts, condition_entries, make_runner, write_rules


def _document(entry: RuleEntry, route: str, scan: bool) -> JsonObject:
    """Adapt only the search expression/scope; keep fixture conditions unchanged."""
    document = entry.to_dict()
    document.update({"files": ["./first.js" if scan else "source/first.js"],
                     "message": "Occurrence check", "severity": "warning"})
    if route == "ast":
        document.pop("engine")
        document.pop("pattern")
        document.update({"language": "JavaScript", "rule": {"kind": "string", "regex": "TOKEN"},
                         "metadata": {"find": "TOKEN"}})
    return document


@pytest.mark.parametrize("route", ["ast", "string"])
@pytest.mark.parametrize("scan", [False, pytest.param(True, marks=pytest.mark.detailed)], ids=["common", "scan"])
@pytest.mark.parametrize("count", range(5))
def test_complete_condition_matrix(occurs_project: Path, route: str, scan: bool, count: int) -> None:
    """Check the entire truth table after native splitting or Text Searching."""
    source = 'const first = "' + " ".join(["TOKEN"] * count) + '";\n'
    (occurs_project / "source" / "first.js").write_text(source, encoding="utf-8")
    entries = condition_entries()
    write_rules(occurs_project, [_document(entry, route, scan) for entry in entries], scan=scan)

    report = make_runner(occurs_project).run()

    expected_ids: list[str] = []
    for entry in entries:
        test_expected = max(1, count) if count in accepted_counts(entry) else 0
        findings = [finding for finding in report["findings"] if finding["rule_id"] == entry.rule_id]
        assert len(findings) == test_expected, entry.rule_id
        expected_ids.extend([entry.rule_id] * test_expected)
        condition = entry.occurs
        suffix = ""
        if condition is not None:
            word = "match" if count == 1 else "matches"
            suffix = f" (Found {count} {word}; Condition: {OccursEvaluator().condition_text(condition)})"
        for finding in findings:
            assert finding["message"] == "Occurrence check" + suffix
            assert finding["severity"] == "warning"
            if count:
                assert finding["location"] is not None
                assert finding["location"]["kind"] == "match"
                assert finding["location"]["path"] == "source/first.js"
                if route == "string" or count > 1:
                    assert finding["matched_text"] == "TOKEN"
            else:
                assert finding["location"] is None
                assert finding["language"] == ("raw" if route == "string" else None)
                assert finding["matched_text"] == finding["source_excerpt"] == ""
    assert sorted(finding["rule_id"] for finding in report["findings"]) == sorted(expected_ids)
    assert report["summary"] == {
        "findings": len(expected_ids), "files": int(bool(expected_ids) and count > 0),
        "by_severity": {"error": 0, "warning": len(expected_ids), "info": 0, "hint": 0},
    }
    generated = [document for path in (occurs_project / ".gen").rglob("*.yml")
                 for document in yaml.safe_load_all(path.read_text(encoding="utf-8"))]
    assert all("engine" not in document for document in generated)
    if route == "string":
        assert {document["id"] for document in generated} == {"control"}
