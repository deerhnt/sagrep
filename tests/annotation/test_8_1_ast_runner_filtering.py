"""Integration tests for runner occurrence processing.

Run: python -m pytest tests/annotation/test_8_1_ast_runner_filtering.py -q
Select cases: python -m pytest tests/annotation/test_8_1_ast_runner_filtering.py -q -k scope
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from tests.annotation.support import make_runner
from sagrep.config_rule.config_loader import ConfigLoader
from sagrep.process.rule_scan import RuleScan


def finding(rule_id: str, path: str) -> dict[str, object]:
    return {
        "ruleId": rule_id,
        "file": path,
        "language": "Html",
        "message": "Original message",
        "text": "match",
        "lines": "match",
        "range": {
            "byteOffset": {"start": 0, "end": 5},
            "start": {"line": 1, "column": 1},
            "end": {"line": 1, "column": 6},
        },
    }


def create_runner(tmp_path: Path) -> RuleScan:
    config_root = tmp_path / "config"
    target = tmp_path / "target"
    (config_root / ".rules").mkdir(parents=True)
    target.mkdir()
    setting_path = tmp_path / "sag-config.json"
    setting_path.write_text(
        json.dumps(
            {
                "env_path": str(config_root),
                "scan_paths": [str(target)],
                "no_rules_gen": False,
            }
        ),
        encoding="utf-8",
    )
    return make_runner(ConfigLoader().load(str(setting_path)))


def test_ast_runner_filters_rule_entries_after_native_response(tmp_path: Path) -> None:
    runner = create_runner(tmp_path)
    raw = [
        finding("limited-rule", "one.html"),
        finding("limited-rule", "two.html"),
        finding("limited-rule", "three.html"),
    ]
    (runner.env.rules_paths[0] / "rules.yml").write_text(
        "id: limited-rule\nlanguage: Html\nrule: {pattern: '<x>'}\noccurs: {ne: 2}\n",
        encoding="utf-8",
    )
    runner._command.execute = lambda: subprocess.CompletedProcess(
        [], 0, stdout=json.dumps(raw), stderr=""
    )

    result = runner.run()

    assert result["summary"]["findings"] == 3
    assert len(result["findings"]) == 3
    assert "Found 3 matches" in result["findings"][0]["message"]


def test_ast_runner_emits_zero_match_finding_for_empty_native_response(tmp_path: Path) -> None:
    runner = create_runner(tmp_path)
    (runner.env.rules_paths[0] / "rules.yml").write_text(
        "id: missing-rule\nlanguage: Html\nrule: {pattern: '<x>'}\n"
        "message: Required sample.\noccurs: {eq: 0}\n",
        encoding="utf-8",
    )
    runner._command.execute = lambda: subprocess.CompletedProcess(
        [], 0, stdout="[]", stderr=""
    )

    result = runner.run()

    assert result["summary"] == {
        "findings": 1, "files": 0,
        "by_severity": {"error": 1, "warning": 0, "info": 0, "hint": 0},
    }
    assert result["findings"][0]["rule_id"] == "missing-rule"
    assert result["findings"][0]["message"] == (
        "Required sample. (Found 0 matches; Condition: == 0)"
    )
    assert result["findings"][0]["location"] is None
    assert result["findings"][0]["matched_text"] == ""
