"""Verify explicit-condition precedence through generated-rule round trips.

Run all: python -m pytest tests/occurs/test_metadata.py -q -m "detailed or not detailed"
Select cases: python -m pytest tests/occurs/test_metadata.py -q -k null -m "detailed or not detailed"
"""

from dataclasses import replace
from pathlib import Path

import pytest

from sagrep.config_rule.rule_loader import RuleFileLoader
from sagrep.process.runner import SagrepRunner
from tests.occurs.support import FIXTURES, make_runner, write_rules


def _runner(root: Path, route: str, case: str, count: int) -> SagrepRunner:
    """Write the selected metadata-precedence case as a real searchable rule."""
    entry = next(entry for entry in RuleFileLoader().load([FIXTURES / "metadata_rules.yml"]) if entry.rule_id == case)
    document = entry.to_dict()
    if route.startswith("ast"):
        document.pop("engine")
        document.pop("pattern")
        document["language"] = "JavaScript"
        document["rule"] = {"kind": "string", "regex": "TOKEN"} if route == "ast-regex" else {"pattern": '"TOKEN"'}
    write_rules(root, [document])
    source = 'const value = "' + ("TOKEN" if count else "clean") + '";\n'
    (root / "source" / "first.js").write_text(source, encoding="utf-8")
    return make_runner(root)


@pytest.mark.parametrize("route", ["ast-regex", pytest.param("ast-pattern", marks=pytest.mark.detailed), "string"])
@pytest.mark.parametrize("count", [0, 1])
def test_top_level_null_disables_reserved_condition(occurs_project: Path, route: str, count: int) -> None:
    """An explicit null must survive conversion instead of reviving old metadata."""
    runner = _runner(occurs_project, route, "null-override", count)

    report = runner.run()

    assert report["summary"]["findings"] == count
    assert all(finding["message"] == "Check" for finding in report["findings"])
    # Reusing generated rules must keep the same disabled condition.
    generated = {path: path.read_bytes() for path in (occurs_project / ".gen").rglob("*.yml")}
    runner.config = replace(runner.config, no_rules_gen=True)
    assert runner.run() == report
    assert {path: path.read_bytes() for path in generated} == generated


@pytest.mark.parametrize("route", ["ast-regex", pytest.param("ast-pattern", marks=pytest.mark.detailed), "string"])
@pytest.mark.parametrize("count", [0, 1])
@pytest.mark.parametrize("case", ["explicit-override", "metadata-fallback"])
def test_nonnull_condition_precedence(occurs_project: Path, route: str, count: int, case: str) -> None:
    runner = _runner(occurs_project, route, case, count)
    report = runner.run()
    expected = count == (1 if case == "explicit-override" else 0)
    assert report["summary"]["findings"] == int(expected)
    if expected:
        finding = report["findings"][0]
        assert (finding["location"] is None) is (count == 0)
        assert f"Found {count} " in finding["message"]
