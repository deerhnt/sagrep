"""Verify ast runner processing 6.

Run: python -m pytest tests/annotation/test_6_ast_runner_processing.py -q
Select cases: python -m pytest tests/annotation/test_6_ast_runner_processing.py -q -k scope
"""

import json
import pytest

from types import SimpleNamespace
from unittest.mock import Mock
from pathlib import Path

import sagrep.process.runner as runner_module
from sagrep.process.rule_scan import RuleScan
from sagrep.config_rule.config_loader import ConfigLoader
from sagrep.config_rule.config_models import Config, Env
from sagrep.config_rule.rule_generator import RuleGenerationError
from sagrep.diagnostics import Diagnostics
from sagrep.output_build.transformer import FindingConverter, PreTransformer


class TestRunnerTransform:
    def test_uses_constructor_injected_transformers(self, tmp_path):
        pre_transformer = Mock(spec=PreTransformer)
        finding_converter = Mock(spec=FindingConverter)
        diagnostics = Diagnostics()
        rules_path = tmp_path / ".rules"
        rules_path.mkdir()

        runner = runner_module.SagrepRunner(
            config=Config(
                env_path=tmp_path,
                scan_paths=[],
                rules_dir=".rules",
                rules_gen_dir=".gen",
                rules_path=rules_path,
                append_rules_paths=[],
                sgconfig_path=tmp_path / "sgconfig.yml",
                rule_filter_ids=[],
                rule_filter_files=[],
                find_opts=None,
                no_rules_gen=False,
                no_annotations=True,
                output_text_max=0,
                output_lines_max=0,
                separate=False,
            ),
            env=Env(
                sgconfig_base_path=tmp_path,
                working_path=tmp_path,
                rules_paths=[rules_path],
                gen_path=tmp_path / ".gen",
            ),
            pre_transformer=pre_transformer,
            finding_converter=finding_converter,
            diagnostics=diagnostics,
        )

        assert runner.diagnostics is diagnostics
        assert runner._scan is not None
        assert runner._scan._command.diagnostics is diagnostics
        assert runner.pre_transformer is pre_transformer
        assert runner.finding_converter is finding_converter

    def test_passes_extra_args_to_scan_command(self, tmp_path: Path) -> None:
        (tmp_path / ".rules").mkdir()
        (tmp_path / "sgconfig.yml").write_text("ruleDirs: []\n", encoding="utf-8")
        settings = tmp_path / "sag-config.json"
        settings.write_text(json.dumps({"env_path": str(tmp_path)}), encoding="utf-8")
        loader = ConfigLoader()
        config = loader.load(str(settings))
        scan = RuleScan(config, loader.initialize(config, working_path=tmp_path), extra_args=["--strict"])
        command = scan._command

        assert command.extra_args == ["--strict"]
        assert command.use_gitignore is True

    def test_rejects_orphaned_generated_configs_without_changing_them(self, tmp_path, monkeypatch):
        generated_path = tmp_path / ".gen"
        generated_path.mkdir()
        (tmp_path / ".rules").mkdir()
        stale = "id: stale\nlanguage: JavaScript\nrule: {pattern: never_present}\n"
        (generated_path / "stale.yml").write_text(stale, encoding="utf-8")
        (tmp_path / "sgconfig.yml").write_text("ruleDirs: [.gen]\n", encoding="utf-8")
        settings = tmp_path / "settings.json"
        settings.write_text(json.dumps({
            "env_path": str(tmp_path), "sgconfig_path": "sgconfig.yml",
            "no_rules_gen": True, "no_annotations": True,
        }), encoding="utf-8")
        loader = ConfigLoader()
        config = loader.load(str(settings))
        runner = RuleScan(
            config, loader.initialize(config, working_path=tmp_path),
        )
        monkeypatch.setattr(runner._command, "execute", Mock(return_value=SimpleNamespace(stdout="[]")))

        with pytest.raises(RuleGenerationError, match="Regenerate"):
            runner.run()

        runner._command.execute.assert_not_called()
        assert generated_path.exists()
        assert (generated_path / "stale.yml").read_text(encoding="utf-8") == stale

    def test_preserves_existing_generated_output_when_rule_loading_fails(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        rules_path = tmp_path / ".rules"
        rules_path.mkdir()
        target_path = tmp_path / "src"
        target_path.mkdir()
        (target_path / "app.js").write_text("hello();\n", encoding="utf-8")
        rule_file = rules_path / "rule.yml"
        rule_file.write_text(
            "id: valid-rule\nlanguage: JavaScript\nrule: {pattern: hello}\n",
            encoding="utf-8",
        )
        (tmp_path / "sgconfig.yml").write_text("ruleDirs: [.gen]\n", encoding="utf-8")
        settings = tmp_path / "settings.json"
        settings.write_text(
            json.dumps(
                {
                    "env_path": str(tmp_path),
                    "sgconfig_path": "sgconfig.yml",
                    "scan_paths": [str(target_path)],
                    "no_annotations": True,
                }
            ),
            encoding="utf-8",
        )
        loader = ConfigLoader()
        config = loader.load(str(settings))
        env = loader.initialize(config, working_path=tmp_path)
        first_runner = RuleScan(config, env)
        monkeypatch.setattr(
            first_runner._command,
            "execute",
            Mock(return_value=SimpleNamespace(stdout="[]")),
        )
        first_runner.run()

        generated_file = tmp_path / ".gen" / "rule.yml"
        assert generated_file.is_file()
        previous_generated = generated_file.read_text(encoding="utf-8")

        rule_file.write_text("id: [unterminated\n", encoding="utf-8")
        second_runner = RuleScan(config, env)
        monkeypatch.setattr(
            second_runner._command,
            "execute",
            Mock(return_value=SimpleNamespace(stdout="[]")),
        )

        with pytest.raises(Exception):
            second_runner.run()

        second_runner._command.execute.assert_not_called()
        assert generated_file.is_file()
        assert generated_file.read_text(encoding="utf-8") == previous_generated
