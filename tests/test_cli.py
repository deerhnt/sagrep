import json
import logging
import os
import re
import subprocess
from pathlib import Path

import pytest
import yaml

from sagrep import cli
from sagrep.command.ast_grep_command import AstGrepCommand
from sagrep.constant import (
    LOG_LEVEL_CHOICES,
    VERBOSE_LEVEL_CHOICES,
    VERBOSE_LEVEL_COMPACT,
    VERBOSE_LEVEL_PRETTY,
)
from sagrep.diagnostics import Diagnostics
from sagrep.output_build.cli_output import CliOutput
from sagrep.output_build.models import Report
from sagrep.output_build.report_builder import ReportBuilder


def test_cli_application_reuses_injected_scan_loader_and_output(tmp_path, monkeypatch):
    (tmp_path / ".rules").mkdir()
    (tmp_path / "sgconfig.yml").write_text("ruleDirs: [.gen]\n", encoding="utf-8")
    settings = tmp_path / "settings.json"
    settings.write_text(json.dumps({"env_path": ".", "scan_paths": ["."]}), encoding="utf-8")
    calls = []
    written = []

    class Loader(cli.ConfigLoader):
        def load(self, *args, **kwargs):
            calls.append("load")
            return super().load(*args, **kwargs)

        def initialize(self, *args, **kwargs):
            calls.append("initialize")
            return super().initialize(*args, **kwargs)

    class Output(CliOutput):
        def write(self, text, destination=None):
            written.append((text, destination))

    monkeypatch.chdir(tmp_path)
    app = cli.CliApplication(loader=Loader(), output=Output())
    assert app.run(["--config", str(settings), "--dry-run"]) == 0
    assert calls == ["load", "initialize"]
    [(command, destination)] = written
    assert command.startswith("ast-grep scan ")
    assert destination is None


@pytest.mark.parametrize("engine", ["ast", "text"])
def test_cli_direct_run_uses_the_shared_runner(engine, tmp_path, monkeypatch, capsys):
    def preview(settings, working_path, diagnostics, *condition, preview, **options):
        assert settings.scan_paths == [tmp_path]
        assert working_path == tmp_path
        if engine == "ast":
            assert condition == ("JavaScript", "needle")
            assert options["selector"] is None
            assert options["kind"] is None
        else:
            (rule,) = condition
            assert rule.search_value == "needle"
        preview(f"{engine} command")

    def reject_scan(*args, **kwargs):
        pytest.fail("Direct Run loaded configured Scan settings")

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli.ConfigSetup, "load_scan_config", reject_scan)
    monkeypatch.setattr(cli.SagrepRunner, f"run_direct_{engine}", staticmethod(preview))
    args = [f"--run={engine}", "--pattern=needle", "--dry-run"]
    if engine == "ast":
        args.append("--lang=JavaScript")
    assert cli.main(args) == 0
    assert capsys.readouterr().out == f"{engine} command\n"


def _write_native_settings(settings_path: Path) -> None:
    """Keep non-setup tests on the complete-configuration Scan path."""
    config = cli.ConfigLoader().load(str(settings_path))
    config.sgconfig_path.parent.mkdir(parents=True, exist_ok=True)
    generated = config.env_path / config.rules_gen_dir
    relative = Path(os.path.relpath(generated, config.sgconfig_path.parent)).as_posix()
    config.sgconfig_path.write_text(yaml.safe_dump({"ruleDirs": [relative]}), encoding="utf-8")


def test_dryrun_displays_command_without_directory_change(tmp_path: Path, monkeypatch, capsys) -> None:
    config_root = tmp_path / "config dir"
    (config_root / ".rules").mkdir(parents=True)
    target = tmp_path / "target"
    target.mkdir()
    (config_root / "sgconfig.yml").write_text("ruleDirs: [.gen]\n", encoding="utf-8")
    settings = tmp_path / "settings.json"
    settings.write_text(json.dumps({
        "env_path": str(config_root), "scan_paths": [str(target)],
        "sgconfig_path": str(config_root / "sgconfig.yml"),
    }), encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    assert cli.main(["--config", str(settings), "--dry-run"]) == 0

    output = capsys.readouterr().out
    assert output.startswith("ast-grep scan --config sgconfig.yml")
    assert output.count("\n") == 1
    assert "cd " not in output
    assert "&&" not in output
    assert "../target" in output


def test_cli_creates_a_diagnostics_instance_per_invocation(
    tmp_path: Path,
    monkeypatch,
    capsys,
) -> None:
    settings_path = tmp_path / "sag-config.json"
    settings_path.write_text(
        json.dumps({"env_path": str(tmp_path)}),
        encoding="utf-8",
    )
    _write_native_settings(settings_path)
    instances = []

    class StubRunner:
        def __init__(self, config, env, extra_args, diagnostics) -> None:
            instances.append(diagnostics)

        def get_command(self) -> str:
            return "ast-grep scan"

    monkeypatch.setattr(cli, "SagrepRunner", StubRunner)

    for _ in range(2):
        assert cli.main(["--config", str(settings_path), "--dry-run"]) == 0

    capsys.readouterr()
    assert len(instances) == 2
    assert all(isinstance(instance, Diagnostics) for instance in instances)
    assert instances[0] is not instances[1]


def test_main_uses_invocation_cwd_as_working_path(
    tmp_path: Path,
    monkeypatch,
    capsys,
) -> None:
    project_root = tmp_path / "project"
    project_root.mkdir()
    invocation_path = tmp_path / "invocation"
    invocation_path.mkdir()
    settings_path = project_root / "sag-config.json"
    settings_path.write_text(
        json.dumps(
            {
                "env_path": ".sag",
                "sgconfig_path": "config/sgconfig.yml",
            }
        ),
        encoding="utf-8",
    )
    _write_native_settings(settings_path)
    captured_env = None

    class StubRunner:
        def __init__(self, config, env, extra_args, diagnostics=None) -> None:
            nonlocal captured_env
            captured_env = env

        def get_command(self) -> str:
            return "ast-grep scan"

    monkeypatch.chdir(invocation_path)
    monkeypatch.setattr(cli, "SagrepRunner", StubRunner)

    result = cli.main(["--config", str(settings_path), "--dry-run"])
    captured = capsys.readouterr()

    assert result == 0
    assert captured.err == ""
    assert captured_env is not None
    assert captured_env.sgconfig_base_path == project_root / "config"
    assert captured_env.working_path == invocation_path


def test_verbose_main_logs_environment_and_rule_generation_paths(
    tmp_path: Path,
    monkeypatch,
    capsys,
) -> None:
    project_root = tmp_path / "project"
    env_root = project_root / ".sag"
    rules_path = env_root / ".rules"
    code_path = project_root / "code"
    common_rule = rules_path / "common.yml"
    rules_path.mkdir(parents=True)
    code_path.mkdir(parents=True)
    common_rule.write_text(
        "id: common\nlanguage: Python\nrule: {pattern: common}\n",
        encoding="utf-8",
    )
    settings_path = project_root / "sag-config.json"
    settings_path.write_text(
        json.dumps(
            {
                "env_path": ".sag",
                "scan_paths": ["code"],
                "no_annotations": True,
            }
        ),
        encoding="utf-8",
    )
    _write_native_settings(settings_path)
    monkeypatch.chdir(project_root)
    monkeypatch.setattr(
        AstGrepCommand,
        "execute",
        lambda command: subprocess.CompletedProcess(
            args=command.create(), returncode=0, stdout="[]", stderr=""
        ),
    )

    exit_code = cli.main(
        ["--config", str(settings_path), "--verbose=2", "--log-level", "DEBUG"]
    )
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.out == ("Result: PASSED (0 errors)\n\nSummary: 0 findings in 0 files\n"
                            "  Error: 0 / Warning: 0 / Info: 0 / Hint: 0\n\n---\nNo findings.\n\n\nCompleted.\n")
    assert "Diagnostics ->" in captured.err
    assert captured.err.index("Diagnostics ->") < captured.err.index("Environment ->")
    assert (
        "Diagnostics ->\n"
        " verbose_level: 2\n"
        " log_level: DEBUG (explicit)"
    ) in captured.err
    assert "verbose_level: 2" in captured.err
    assert "log_level: DEBUG (explicit)" in captured.err
    assert "json_format:" not in captured.err
    assert "dryrun:" not in captured.err
    assert "settings_path: sag-config.json" in captured.err
    assert "sgconfig_path: sgconfig.yml" in captured.err
    assert "sgconfig_base_path: ./" in captured.err
    assert (
        "Environment ->\n"
        " working_path: .\n"
        " settings_path: sag-config.json\n"
        " sgconfig_path: sgconfig.yml\n"
        " sgconfig_base_path: ./"
    ) in captured.err
    assert "\n  - .sag/.rules/" in captured.err
    assert "gen_path: .sag/.gen/" in captured.err
    assert ".sag/.rules/common.yml" in captured.err
    assert "Generated compiled rule files (relative to .gen)" in captured.err
    assert "common.yml" in captured.err
    assert captured.err.rstrip().endswith("Result report -> stdout")


def test_verbose_diagnostics_use_stderr_with_existing_root_handler(
    tmp_path: Path,
    monkeypatch,
    capsys,
) -> None:
    settings_path = tmp_path / "sag-config.json"
    settings_path.write_text(
        json.dumps({"env_path": str(tmp_path)}),
        encoding="utf-8",
    )
    _write_native_settings(settings_path)

    class StubRunner:
        def __init__(self, config, env, extra_args, diagnostics=None) -> None:
            pass

        def get_command(self) -> str:
            return "ast-grep scan"

        def run(self) -> Report:
            return ReportBuilder().build([])

    root_logger = logging.getLogger()
    root_handler = logging.NullHandler()
    monkeypatch.setattr(root_logger, "handlers", [root_handler])
    monkeypatch.setattr(root_logger, "level", logging.ERROR)
    sagrep_logger = logging.getLogger("sagrep")
    previous_handlers = sagrep_logger.handlers[:]
    previous_level = sagrep_logger.level
    previous_propagate = sagrep_logger.propagate
    monkeypatch.setattr(cli, "SagrepRunner", StubRunner)

    exit_code = cli.main(["--config", str(settings_path), "--verbose=2"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert "[DEBUG] sagrep: Command ->" in captured.err
    assert "Command ->\n # ast-grep scan" in captured.err
    assert re.search(
        r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2},\d{3} \[DEBUG\]",
        captured.err,
        re.MULTILINE,
    )
    assert captured.out == ("Result: PASSED (0 errors)\n\nSummary: 0 findings in 0 files\n"
                            "  Error: 0 / Warning: 0 / Info: 0 / Hint: 0\n\n---\nNo findings.\n\n\nCompleted.\n")
    assert sagrep_logger.handlers == previous_handlers
    assert sagrep_logger.level == previous_level
    assert sagrep_logger.propagate == previous_propagate
    assert root_logger.handlers == [root_handler]
    assert root_logger.level == logging.ERROR


def test_verbose_dryrun_explains_missing_result_json(
    tmp_path: Path,
    monkeypatch,
    capsys,
) -> None:
    settings_path = tmp_path / "sag-config.json"
    settings_path.write_text(
        json.dumps({"env_path": str(tmp_path)}),
        encoding="utf-8",
    )
    _write_native_settings(settings_path)

    class StubRunner:
        def __init__(self, config, env, extra_args, diagnostics=None) -> None:
            pass

        def get_command(self) -> str:
            return "ast-grep scan"

    monkeypatch.setattr(cli, "SagrepRunner", StubRunner)

    exit_code = cli.main(
        ["--config", str(settings_path), "--verbose=2", "--dry-run", "--log-level", "DEBUG"]
    )
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.out == "ast-grep scan\n"
    assert "dryrun:" not in captured.err
    assert "Command ->\n # ast-grep scan" in captured.err
    assert captured.err.count("(skipped)") == 1
    assert "Common rule files ->" not in captured.err
    assert "ast-grep was not executed" in captured.err
    assert "result report is unavailable" in captured.err
    assert captured.err.index("Diagnostics ->") < captured.err.index("Command ->")


@pytest.mark.parametrize(
    ("format_options", "expected_json_option"),
    [
        ([], "--json=compact"),
        (["--verbose=1"], "--json=compact"),
        (["--verbose=2"], "--json=compact"),
        (["--verbose=3"], "--json=pretty"),
        (["--json=pretty"], "--json=compact"),
    ],
)
def test_ast_grep_json_format_matches_verbose_mode(
    format_options: list[str],
    expected_json_option: str,
    tmp_path: Path,
    monkeypatch,
    capsys,
) -> None:
    env_path = tmp_path / ".sag"
    (env_path / ".rules").mkdir(parents=True)
    settings_path = tmp_path / "sag-config.json"
    settings_path.write_text(
        json.dumps({"env_path": str(env_path)}),
        encoding="utf-8",
    )
    _write_native_settings(settings_path)
    monkeypatch.chdir(tmp_path)

    exit_code = cli.main(
        [
            "--config",
            str(settings_path),
            *format_options,
            "--dry-run",
            "--log-level",
            "ERROR",
        ]
    )
    captured = capsys.readouterr()

    assert exit_code == 0
    assert expected_json_option in captured.out
    other_json_option = (
        "--json=pretty"
        if expected_json_option == "--json=compact"
        else "--json=compact"
    )
    assert other_json_option not in captured.out


def test_cli_levels_are_shared_constants() -> None:
    assert VERBOSE_LEVEL_COMPACT == 1
    assert VERBOSE_LEVEL_PRETTY == 2
    assert VERBOSE_LEVEL_CHOICES == (VERBOSE_LEVEL_COMPACT, VERBOSE_LEVEL_PRETTY, 3)
    assert LOG_LEVEL_CHOICES == ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")
    assert cli.build_arg_parser().parse_args(["--verbose"]).verbose == (
        VERBOSE_LEVEL_COMPACT
    )


def test_cli_log_output_accepts_named_streams() -> None:
    parser = cli.build_arg_parser()

    assert parser.parse_args([]).log_output is None
    for selection in ("none", "stdout", "stderr", "all"):
        assert parser.parse_args(["--log-output", selection]).log_output == selection
    with pytest.raises(SystemExit):
        parser.parse_args(["--log-options=4"])


def test_main_generates_scan_scope_relative_to_command_working_path(
    tmp_path: Path,
    monkeypatch,
) -> None:
    repository_root = tmp_path / "repository"
    config_root = repository_root / "examples" / "rules" / "composition"
    scan_rule_dir = config_root / "code" / "comment" / ".rules"
    settings_root = config_root / "settings"
    (config_root / ".sag" / ".rules").mkdir(parents=True)
    settings_root.mkdir()
    scan_rule_dir.mkdir(parents=True)
    (config_root / "sgconfig.yml").write_text(
        "ruleDirs:\n  - .sag/.gen\n",
        encoding="utf-8",
    )
    (scan_rule_dir / "comment.yml").write_text(
        "id: comment\n"
        "language: Python\n"
        "rule: {pattern: test}\n",
        encoding="utf-8",
    )
    (settings_root / "sag-config.json").write_text(
        json.dumps(
            {
                "env_path": "../.sag",
                "sgconfig_path": "../sgconfig.yml",
                "scan_paths": ["../code"],
                "no_annotations": True,
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.chdir(repository_root)
    monkeypatch.setattr(
        AstGrepCommand,
        "execute",
        lambda command: subprocess.CompletedProcess(
            args=command.create(),
            returncode=0,
            stdout="[]",
            stderr="",
        ),
    )

    result = cli.main(["--config", "examples/rules/composition/settings/"])

    assert result == 0
    generated_path = next((config_root / ".sag" / ".gen" / "scan").glob("*.yml"))
    document = next(yaml.safe_load_all(generated_path.read_text(encoding="utf-8")))
    assert document["files"] == ["code/comment/**"]



@pytest.mark.parametrize("option", ["--version", "-v"])
@pytest.mark.parametrize("arguments", [[], ["--config", "missing.json"], ["--run", "ast"], ["--dry-run", "--json"]])
def test_version_exits_before_configuration_or_search(tmp_path, monkeypatch, capsys, option, arguments):
    # Request: --version and -v -> Test: print the own-package release and exit without Scan side effects.
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PATH", "")
    with pytest.raises(SystemExit) as exit_info:
        cli.main([*arguments, option])
    assert exit_info.value.code == 0
    captured = capsys.readouterr()
    assert captured.out == f"sagrep {cli.VERSION}\n"
    assert captured.err == ""
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("target", ["-v", "--version"])
def test_version_spelling_after_separator_is_a_literal_target(tmp_path, monkeypatch, capsys, target):
    # Request: add aliases without breaking targets -> Test: -- protects an option-like filename.
    (tmp_path / target).write_text("needle")
    monkeypatch.chdir(tmp_path)
    assert cli.main(["--run", "text", "--pattern", "needle", "--json", "--", target]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["summary"] == {"findings": 1, "files": 1,
                                 "by_severity": {"error": 0, "warning": 0, "info": 1, "hint": 0}}
    assert report["findings"][0]["location"]["path"] == target
