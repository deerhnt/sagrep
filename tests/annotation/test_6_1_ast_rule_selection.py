"""Verify ast rule selection 6 1.

Run: python -m pytest tests/annotation/test_6_1_ast_rule_selection.py -q
Select cases: python -m pytest tests/annotation/test_6_1_ast_rule_selection.py -q -k scope
"""

import json
import logging
import re
import subprocess
from pathlib import Path

import pytest
import yaml

from tests.annotation.support import make_converter, make_generator, make_runner
from sagrep.cli import build_arg_parser
from sagrep.config_rule.config_loader import ConfigLoader
from sagrep.diagnostics import Diagnostics
from sagrep.extended_directive.component import ComponentRegistry
from sagrep.config_rule.rule_generator import RuleGenerationError
from sagrep.config_rule.rule_loader import RuleFileDiscover, RuleFileLoader
from sagrep.extended_directive.occurs import OccursFilter
from sagrep.process.rule_scan import RuleScan


def write_config(path: Path, values: dict) -> str:
    path.write_text(json.dumps(values), encoding="utf-8")
    return str(path)


def rule_loader() -> RuleFileLoader:
    return RuleFileLoader()


def ast_grep_runner(config: Path, target: Path) -> RuleScan:
    config_file = write_config(
        config / "sag-config.json",
        {"env_path": str(config), "scan_paths": [str(target)]},
    )
    return make_runner(ConfigLoader().load(str(config_file)))


class TestConfigFilter:
    def test_ast_grep_runner_owns_concrete_occurs_filter(self, tmp_path: Path) -> None:
        config = tmp_path / "config"
        target = tmp_path / "target"
        (config / ".rules").mkdir(parents=True)
        target.mkdir()
        config_file = write_config(
            config / "sag-config.json",
            {"env_path": str(config), "scan_paths": [str(target)]},
        )
        runner = make_runner(ConfigLoader().load(str(config_file)))

        assert isinstance(runner.occurs_filter, OccursFilter)

    def test_generates_matching_rule_files(self, tmp_path: Path) -> None:
        target = tmp_path / "target"
        rules = target / ".rules"
        output = tmp_path / ".gen"
        rules.mkdir(parents=True)
        (rules / "test-config.yaml").write_text(
            "id: test-rule\nlanguage: Python\nrule: {pattern: test}\n",
            encoding="utf-8",
        )
        (rules / "other-config.yaml").write_text(
            "id: other-rule\nlanguage: Python\nrule: {pattern: other}\n",
            encoding="utf-8",
        )
        entries = RuleFileDiscover(".rules").discover(
            [target], is_scan=True, pattern=re.compile("test-config")
        )
        generator = make_generator(
            loader=rule_loader(),
            converter=make_converter(tmp_path),
            component_registry=ComponentRegistry(),
            output_path=output,
        )

        generated = generator.generate(entries, is_scan=True)

        assert [path.name for path in generated] == ["test-config.yml"]
        assert (output / "scan" / "test-config.yml").exists()

    def test_runner_resolves_scan_files_from_rule_file_base(
        self, tmp_path: Path, monkeypatch
    ) -> None:
        monkeypatch.chdir(tmp_path)
        config_root = tmp_path / "config"
        target = tmp_path / "target"
        sgconfig_root = tmp_path / "sgconfig-root"
        (config_root / ".rules").mkdir(parents=True)
        (target / ".rules").mkdir(parents=True)
        scan_rule = target / ".rules" / "scan.yml"
        scan_rule.write_text(
            "id: scan\n"
            "language: Python\n"
            "rule: {pattern: test}\n"
            "files:\n"
            "  - example/*.py\n",
            encoding="utf-8",
        )
        config_file = write_config(
            tmp_path / "sag-config.json",
            {
                "env_path": str(config_root),
                "scan_paths": [str(target)],
                "sgconfig_path": str(sgconfig_root / "sgconfig.yml"),
                "no_annotations": True,
            },
        )

        runner = make_runner(ConfigLoader().load(str(config_file)))
        entries = runner._prepare_scan().rule_entries
        generated = sorted(runner.env.gen_path.rglob("*.yml"))
        document = next(
            yaml.safe_load_all(generated[0].read_text(encoding="utf-8"))
        )

        assert document["files"] == ["../target/example/*.py"]
        assert entries[0].data == document

    def test_runner_resolves_each_scan_root_from_its_rule_file_base(
        self, tmp_path: Path, monkeypatch
    ) -> None:
        monkeypatch.chdir(tmp_path)
        config_root = tmp_path / "config"
        first_target = tmp_path / "first"
        second_target = tmp_path / "second"
        (config_root / ".rules").mkdir(parents=True)
        for target in (first_target, second_target):
            rules = target / ".rules"
            rules.mkdir(parents=True)
            (rules / (target.name + ".yml")).write_text(
                "id: scan-" + target.name + "\n"
                "language: Python\n"
                "rule: {pattern: test}\n",
                encoding="utf-8",
            )
        config_file = write_config(
            tmp_path / "sag-config.json",
            {
                "env_path": str(config_root),
                "scan_paths": [str(first_target), str(second_target)],
                "sgconfig_path": str(tmp_path / "sgconfig.yml"),
                "no_annotations": True,
            },
        )

        runner = make_runner(ConfigLoader().load(str(config_file)))
        entries = runner._prepare_scan().rule_entries
        generated = sorted(runner.env.gen_path.rglob("*.yml"))
        documents = {
            document["id"]: document
            for path in generated
            for document in yaml.safe_load_all(path.read_text(encoding="utf-8"))
        }

        assert documents["scan-first"]["files"] == ["first/**"]
        assert documents["scan-second"]["files"] == ["second/**"]
        assert {entry.rule_id: entry.data for entry in entries} == documents

    def test_rule_loader_distinguishes_common_and_scan_rules(self, tmp_path: Path) -> None:
        config = tmp_path / "config"
        target = tmp_path / "target"
        (config / ".rules").mkdir(parents=True)
        (target / "src" / ".rules").mkdir(parents=True)
        common_rule = config / ".rules" / "common.yml"
        scan_rule = target / "src" / ".rules" / "scan.yml"
        common_rule.write_text("id: common\n", encoding="utf-8")
        scan_rule.write_text("id: scan\n", encoding="utf-8")
        discover = RuleFileDiscover(".rules")

        assert [entry.file_path for entry in discover.discover([config])] == [common_rule]
        assert [entry.file_path for entry in discover.discover([target], is_scan=True)] == [scan_rule]

    def test_nested_scan_rule_uses_rule_directory_parent_as_base_path(
        self, tmp_path: Path
    ) -> None:
        scan_root = tmp_path / "target"
        rule_path = scan_root / "src" / ".rules" / "nested" / "scan.yml"
        rule_path.parent.mkdir(parents=True)
        rule_path.write_text("id: scan\n", encoding="utf-8")

        entries = RuleFileDiscover(".rules").discover([scan_root], is_scan=True)

        assert entries[0].base_path == scan_root / "src"

    def test_rule_generator_uses_configured_rules_directory(self, tmp_path: Path) -> None:
        root = tmp_path / "config"
        rules = root / "custom-rules" / "files" / "tmp"
        rules.mkdir(parents=True)
        rule = rules / "test.yml"
        rule.write_text("id: test\nlanguage: Python\nrule: {pattern: test}\n", encoding="utf-8")
        discover = RuleFileDiscover("custom-rules")
        generator = make_generator(
            loader=rule_loader(),
            converter=make_converter(root),
            component_registry=ComponentRegistry(),
            output_path=tmp_path / ".gen",
            rules_dir="custom-rules",
        )

        generated = generator.generate(discover.discover([root]), is_scan=False)

        assert generated[0].name == "files~tmp~test.yml"

    def test_generates_matching_common_rule_files(self, tmp_path: Path) -> None:
        config = tmp_path / "config"
        rules = config / ".rules"
        rules.mkdir(parents=True)
        (rules / "test-config.yaml").write_text(
            "id: test-rule\nlanguage: Python\nrule: {pattern: test}\n",
            encoding="utf-8",
        )
        (rules / "other-config.yaml").write_text(
            "id: other-rule\nlanguage: Python\nrule: {pattern: other}\n",
            encoding="utf-8",
        )
        discover = RuleFileDiscover(".rules")
        generator = make_generator(
            loader=rule_loader(),
            converter=make_converter(config),
            component_registry=ComponentRegistry(),
            output_path=config / ".gen",
            rule_filter_files=[re.compile("test-config")],
        )

        generated = generator.generate(discover.discover([config]), is_scan=False)

        assert [path.name for path in generated] == ["test-config.yml"]
        assert (config / ".gen" / "test-config.yml").exists()

    def test_validates_matching_common_rule_files(self, tmp_path: Path) -> None:
        config = tmp_path / "config"
        rules = config / ".rules"
        rules.mkdir(parents=True)
        (rules / "test-config.yaml").write_text("[\n", encoding="utf-8")
        generator = make_generator(
            loader=rule_loader(),
            converter=make_converter(config),
            component_registry=ComponentRegistry(),
            output_path=config / ".gen",
            rule_filter_files=[re.compile("test-config")],
        )

        with pytest.raises(RuleGenerationError):
            generator.generate(
                RuleFileDiscover(".rules").discover([config]),
                is_scan=False,
            )

    def test_no_filter_uses_common_config_path(self, tmp_path: Path) -> None:
        config = tmp_path / "config"
        target = tmp_path / "target"
        (config / ".rules").mkdir(parents=True)
        target.mkdir()

        runner = ast_grep_runner(config, target)

        command = runner.get_command()

        assert "--config" in command
        assert ".gen" not in command

    @pytest.mark.parametrize("include_primary", [True, False], ids=["primary-and-append", "append-only"])
    def test_runner_generates_common_rules_from_config_paths(
        self, tmp_path: Path, include_primary: bool,
    ) -> None:
        config = tmp_path / "config"
        shared = tmp_path / "shared-sg"
        target = tmp_path / "target"
        (config / ".rules").mkdir(parents=True)
        (shared / ".rules").mkdir(parents=True)
        target.mkdir()
        if include_primary:
            (config / ".rules" / "primary.yml").write_text(
                "id: primary\nlanguage: Python\nrule: {pattern: primary}\n",
                encoding="utf-8",
            )
        (shared / ".rules" / "shared.yml").write_text(
            "id: shared\nlanguage: Python\nrule: {pattern: shared}\n",
            encoding="utf-8",
        )
        config_file = write_config(
            config / "sag-config.json",
            {
                "env_path": str(config),
                "append_rules_paths": [str(shared)],
                "scan_paths": [str(target)],
            },
        )
        runner = make_runner(ConfigLoader().load(str(config_file)))

        entries = runner._prepare_scan().rule_entries
        generated = sorted(runner.env.gen_path.rglob("*.yml"))

        expected_files = ["primary.yml", "shared.yml"] if include_primary else ["shared.yml"]
        expected_ids = ["primary", "shared"] if include_primary else ["shared"]
        assert [path.name for path in generated] == expected_files
        assert [entry.rule_id for entry in entries] == expected_ids

    def test_runner_reports_environment_and_rule_generation_paths(
        self, caplog, tmp_path: Path, monkeypatch
    ) -> None:
        monkeypatch.chdir(tmp_path)
        config = tmp_path / "config"
        shared = tmp_path / "shared"
        target = tmp_path / "target"
        common_rule = config / ".rules" / "primary.yml"
        shared_rule = shared / ".rules" / "shared.yml"
        scan_rule = target / ".rules" / "scan.yml"
        for rule_path, rule_id in (
            (common_rule, "primary"),
            (shared_rule, "shared"),
            (scan_rule, "scan"),
        ):
            rule_path.parent.mkdir(parents=True, exist_ok=True)
            rule_path.write_text(
                f"id: {rule_id}\nlanguage: Python\nrule: {{pattern: {rule_id}}}\n",
                encoding="utf-8",
            )
        config_file = write_config(
            config / "sag-config.json",
            {
                "env_path": str(config),
                "append_rules_paths": [str(shared)],
                "scan_paths": [str(target)],
                "no_annotations": True,
            },
        )
        with caplog.at_level(logging.DEBUG, logger="sagrep"):
            runner = make_runner(ConfigLoader().load(config_file))
            monkeypatch.setattr(
                runner._command,
                "execute",
                lambda: subprocess.CompletedProcess(
                    args=[], returncode=0, stdout="[]", stderr=""
                ),
            )
            runner.run()

        assert "settings_path: config/sag-config.json" in caplog.text
        assert "sgconfig_path: config/sgconfig.yml" in caplog.text
        assert "sgconfig_base_path: config/" in caplog.text
        assert "working_path: ." in caplog.text
        assert "  - config/.rules/" in caplog.text
        assert "\n  - config/.rules/" in caplog.text
        assert "\n  - shared/.rules/" in caplog.text
        assert "gen_path: config/.gen/" in caplog.text
        assert "config/.rules/primary.yml" in caplog.text
        assert "shared/.rules/shared.yml" in caplog.text
        assert "Generated compiled rule files (relative to .gen)" in caplog.text
        assert "primary.yml" in caplog.text
        assert "shared.yml" in caplog.text
        assert "scan/scan.yml" in caplog.text

    def test_diagnostics_reports_skipped_rule_generation(self, caplog) -> None:
        with caplog.at_level(logging.DEBUG, logger="sagrep"):
            Diagnostics().log_rule_generation_skipped()

        assert caplog.text.count("(skipped)") == 1
        assert "Common rule files" not in caplog.text

    def test_cli_accepts_verbose_level_and_log_level(self) -> None:
        args = build_arg_parser().parse_args(
            ["--verbose", "--log-level", "debug"]
        )

        assert args.verbose == 1
        assert args.log_level == "DEBUG"

        args = build_arg_parser().parse_args(["--verbose=2"])

        assert args.verbose == 2

    def test_cli_rejects_invalid_verbose_and_log_levels(self) -> None:
        with pytest.raises(SystemExit):
            build_arg_parser().parse_args(["--verbose=4"])

        with pytest.raises(SystemExit):
            build_arg_parser().parse_args(["--log-level", "TRACE"])
