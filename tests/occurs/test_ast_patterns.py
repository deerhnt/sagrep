"""Exercise native structural rule shapes instead of String-regex adaptations.

Run: python -m pytest tests/occurs/test_ast_patterns.py -q
Select cases: python -m pytest tests/occurs/test_ast_patterns.py -q -k inside
"""

from dataclasses import replace
from pathlib import Path
import re
from typing import cast

import pytest

from sagrep.shared.types import JsonObject
from sagrep.config_rule.rule_models import RuleEntry
from tests.occurs.ast_support import ast_entries, install_ast_rules, install_ast_sources
from tests.occurs.support import make_runner


@pytest.mark.parametrize("entry", ast_entries("structural.yml"), ids=lambda entry: entry.rule_id)
def test_ast_structural_occurrence(occurs_project: Path, entry: RuleEntry) -> None:
    """Use actual pattern/kind/composite/relational matches and fixed expectations."""
    install_ast_sources(occurs_project)
    install_ast_rules(occurs_project, "structural.yml")
    runner = make_runner(occurs_project)
    runner.config = replace(runner.config, rule_filter_ids=[re.compile(f"^{re.escape(entry.rule_id)}$")])
    report = runner.run()
    metadata = cast(JsonObject, entry.data["metadata"])
    assert report["summary"]["findings"] == metadata["test_expected"]
    assert all(finding["rule_id"] == entry.rule_id for finding in report["findings"])
    for finding in report["findings"]:
        if metadata.get("locationless"):
            assert finding["location"] is None
            assert finding["matched_text"] == ""
        else:
            assert finding["location"] is not None
            assert finding["location"]["kind"] == "match"
            assert finding["matched_text"].startswith(("emit(", "other("))
            assert finding["location"]["line"] < 6
    if entry.rule_id == "ast-cross-file":
        assert report["summary"]["files"] == 2
    if entry.rule_id == "ast-multiline":
        assert report["findings"][0]["matched_text"] == 'emit(\n  "é😀"\n)'


@pytest.mark.parametrize("separate", [False, True])
def test_ast_rule_ids_keep_independent_counts_at_shared_spans(occurs_project: Path, separate: bool) -> None:
    """The same native node may belong to several rules without count mixing."""
    install_ast_sources(occurs_project)
    install_ast_rules(occurs_project, "structural.yml")
    runner = make_runner(occurs_project)
    runner.config = replace(runner.config, separate=separate)
    report = runner.run()
    assert report["summary"] == {
        "findings": 29, "files": 3,
        "by_severity": {"error": 2, "warning": 0, "info": 0, "hint": 27},
    }
    for entry in ast_entries("structural.yml"):
        findings = [finding for finding in report["findings"] if finding["rule_id"] == entry.rule_id]
        assert len(findings) == cast(JsonObject, entry.data["metadata"])["test_expected"], entry.rule_id
    shared = [finding for finding in report["findings"] if finding["location"]
              and finding["location"]["path"] == "source/calls.js" and finding["location"]["byte_offset"] == 0]
    assert {finding["rule_id"] for finding in shared} == {
        "ast-call-pattern", "ast-call-kind", "ast-all", "ast-any", "ast-not", "ast-cross-file", "ast-ignored-file",
    }
    assert [finding["rule_id"] for finding in report["findings"][-2:]] == ["ast-required-missing", "ast-no-targets"]
    assert all(finding["location"] is not None for finding in report["findings"][:-2])
