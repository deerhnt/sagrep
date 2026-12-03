"""Verify occurrence counts on selected executable AST component variants.

Run all: python -m pytest tests/occurs/test_ast_components.py -q -m "detailed or not detailed"
Select cases: python -m pytest tests/occurs/test_ast_components.py -q -k zero -m "detailed or not detailed"
"""

from pathlib import Path

import pytest

from sagrep.config_rule.rule_loader import RuleFileLoader
from tests.occurs.ast_support import install_ast_rules, install_ast_sources
from tests.occurs.support import make_runner


@pytest.mark.parametrize("selection", ["yaml", "comment", pytest.param("none", marks=pytest.mark.detailed)])
@pytest.mark.parametrize(("rule_id", "expected"), [("cmp-positive", 3), ("cmp-zero", 1), ("cmp-rejected", 0), ("cmp-unselected", 0)])
def test_ast_component_occurrences(occurs_project: Path, selection: str, rule_id: str, expected: int) -> None:
    """Raw unselected components never produce zero diagnostics."""
    install_ast_sources(occurs_project)
    install_ast_rules(occurs_project, "components.yml")
    if selection == "yaml":
        install_ast_rules(occurs_project, "apply.yml", scan=True)
    elif selection == "comment":
        source = occurs_project / "source" / "calls.js"
        source.write_text('// @apply: cmp-positive\n// @apply: cmp-zero\n// @apply: cmp-rejected\n' + source.read_text(encoding="utf-8"), encoding="utf-8")
    report = make_runner(occurs_project, annotations=selection == "comment").run()
    findings = [finding for finding in report["findings"] if finding["rule_id"] == rule_id]
    assert len(findings) == (0 if selection == "none" else expected)
    assert report["summary"]["findings"] == (0 if selection == "none" else 4)
    if rule_id == "cmp-zero":
        assert all(finding["location"] is None for finding in findings)
    else:
        assert all(finding["location"]["path"] == "source/calls.js" for finding in findings)
    generated = list((occurs_project / ".gen" / "comps").rglob("*.yml"))
    entries = RuleFileLoader().load(generated)
    assert "cmp-unselected" not in {entry.rule_id for entry in entries}
    assert all(not entry.is_component and entry.occurs is None for entry in entries)
    assert all("occurs" not in entry.data and "sagrep_occurs" not in entry.data.get("metadata", {}) for entry in entries)
