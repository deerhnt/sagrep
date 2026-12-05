"""Round-trip permanent AST metadata declarations through actual generation.

Run all: python -m pytest tests/occurs/test_ast_metadata.py -q -m "detailed or not detailed"
Select cases: python -m pytest tests/occurs/test_ast_metadata.py -q -k null -m "detailed or not detailed"
"""

from dataclasses import replace
from pathlib import Path
import re
import subprocess
from typing import cast

import pytest

from sagrep.shared.types import JsonObject
from sagrep.config_rule.rule_loader import RuleFileLoader
from tests.occurs.ast_support import install_ast_rules, install_ast_sources
from tests.occurs.support import make_runner


def test_configured_scan_does_not_probe_native_version(
    occurs_project: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_ast_sources(occurs_project)
    install_ast_rules(occurs_project, "metadata.yml")
    run = subprocess.run

    def run_native(args: list[str], **kwargs) -> subprocess.CompletedProcess[str]:
        assert "--version" not in args
        return run(args, **kwargs)

    monkeypatch.setattr(subprocess, "run", run_native)

    assert make_runner(occurs_project).run()["summary"]["findings"] > 0


@pytest.mark.parametrize(("rule_id", "initial_count", "clean_count", "condition_present"), [
    ("ast-meta-null", 2, 0, False), ("ast-meta-explicit", 2, 0, True),
    ("ast-meta-fallback", 2, 0, True), ("ast-meta-zero", 1, 1, True),
    ("ast-meta-disabled-zero", 0, 0, False),
])
@pytest.mark.parametrize("reuse", [False, pytest.param(True, marks=pytest.mark.detailed)], ids=["regenerate", "reuse"])
def test_ast_metadata_precedence(occurs_project: Path, rule_id: str, initial_count: int, clean_count: int, condition_present: bool, reuse: bool) -> None:
    install_ast_sources(occurs_project)
    install_ast_rules(occurs_project, "metadata.yml")
    runner = make_runner(occurs_project)
    runner.config = replace(runner.config, rule_filter_ids=[re.compile(f"^{rule_id}$")])
    report = runner.run()
    assert report["summary"]["findings"] == initial_count
    assert all(("Found " in finding["message"]) is condition_present for finding in report["findings"])
    generated = {path: path.read_bytes() for path in (occurs_project / ".gen").rglob("*.yml")}
    entry = next(entry for entry in RuleFileLoader().load(list(generated)) if entry.rule_id == rule_id)
    assert entry.occurs is None
    assert "occurs" not in entry.data
    assert "sagrep_occurs" not in cast(JsonObject, entry.data["metadata"])
    assert cast(JsonObject, entry.data["metadata"])["label"] == "preserved"
    (occurs_project / "source" / "more.js").write_text('// emit(7);\nconst decoy = "emit(8)";\n', encoding="utf-8")
    runner.config = replace(runner.config, no_rules_gen=reuse)
    assert runner.run()["summary"]["findings"] == clean_count
    if reuse:
        assert {path: path.read_bytes() for path in generated} == generated
