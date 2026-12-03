"""Verify Comment marker handoffs through the normal Scan runner."""

import json
from pathlib import Path
import subprocess

import pytest

from sagrep.config_rule.config_loader import ConfigLoader
from tests.annotation.support import ObservedRunner


def _runner(root: Path, source_root: Path) -> ObservedRunner:
    (root / ".rules").mkdir()
    (root / "sgconfig.yml").write_text("ruleDirs: [.gen]\n", encoding="utf-8")
    settings = root / "settings.json"
    settings.write_text(json.dumps({
        "env_path": str(root),
        "sgconfig_path": "sgconfig.yml",
        "scan_paths": [str(source_root)],
    }), encoding="utf-8")
    loader = ConfigLoader()
    config = loader.load(str(settings))
    return ObservedRunner(config, loader.initialize(config, working_path=root))


def test_comment_apply_runs_once_and_targets_the_whole_source_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    source_root = tmp_path / "source"
    source_root.mkdir()
    runner = _runner(tmp_path, source_root)
    (tmp_path / ".rules" / "components.yml").write_text(
        """id: component-1
component: true
language: JavaScript
severity: warning
message: Selected component
rule:
  kind: string
  regex: needle
""",
        encoding="utf-8",
    )
    (tmp_path / ".rules" / "baseline.yml").write_text(
        """id: baseline
language: JavaScript
severity: warning
message: Baseline
rule:
  kind: string
  regex: never-present
""",
        encoding="utf-8",
    )
    source = source_root / "source.js"
    source.write_text(
        'class Example {\n'
        '  value() {\n'
        '    // @apply: component-1\n'
        '    const first = "needle";\n'
        '  }\n'
        '  field = "needle";\n'
        '}\n',
        encoding="utf-8",
    )
    (source_root / "other.js").write_text('const other = "needle";\n', encoding="utf-8")
    original_execute = runner._command.execute
    executions = 0

    def execute() -> subprocess.CompletedProcess[str]:
        nonlocal executions
        executions += 1
        return original_execute()

    monkeypatch.setattr(runner._command, "execute", execute)

    output = runner.run()

    assert executions == 1
    assert output["summary"] == {
        "findings": 2, "files": 1,
        "by_severity": {"error": 0, "warning": 2, "info": 0, "hint": 0},
    }
    assert {item["rule_id"] for item in output["findings"]} == {"component-1"}
    assert {Path(item["location"]["path"]).name for item in output["findings"]} == {"source.js"}


def test_comment_dynamic_inputs_keep_metadata_separate_from_find_rules(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    source_root = tmp_path / "source"
    source_root.mkdir()
    runner = _runner(tmp_path, source_root)
    source = source_root / "source.js"
    source.write_text(
        "// @fire(warning): needle\n"
        "// @require: missing\n"
        'const value = "needle";\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(
        runner._command,
        "execute",
        lambda: subprocess.CompletedProcess([], 0, "[]", ""),
    )

    runner.run()

    dynamic_inputs = runner.inputs.comment_inputs
    assert len(dynamic_inputs) == 1
    source_inputs = dynamic_inputs[0]
    assert source_inputs.source_path == source.resolve()
    assert [(directive.directive_name, directive.severity) for directive in source_inputs.directives] == [
        ("fire", "warning"), ("require", "error"),
    ]
    assert [rule.search_pattern for rule in source_inputs.find_rules] == ["needle", "missing"]
    assert [rule.detected_marker.source_path for rule in source_inputs.find_rules] == [
        source.resolve(), source.resolve(),
    ]