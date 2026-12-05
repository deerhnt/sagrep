"""Verify ast command execution 6 2.

Run: python -m pytest tests/annotation/test_6_2_ast_command_execution.py -q
Select cases: python -m pytest tests/annotation/test_6_2_ast_command_execution.py -q -k scope
"""

import logging
import shlex
import shutil
from pathlib import Path

import pytest

import sagrep.command.ast_grep_command as command_module
from sagrep.command import AstGrepCommand
from sagrep.command import FindBuilder
from sagrep.diagnostics import Diagnostics
from sagrep.shared.exceptions import SaGrepNotFoundError


class TestAstGrepCommand:
    def test_public_mode_changes_update_arguments_and_completion(self, tmp_path: Path) -> None:
        """Preserve invocation selection after callers change the public mode fields."""
        command = AstGrepCommand(tmp_path / "config.yml", [], working_path=tmp_path)
        result = command_module.subprocess.CompletedProcess([], 1, "[]", "")
        assert " scan " in command.create()
        assert "--include-metadata" in command.create()
        assert not command._is_successful(result)

        command.run_mode = True
        assert " run " in command.create()
        assert "--include-metadata" not in command.create()
        assert command._is_successful(result)

        command.inline_rule = "{}"
        assert "--inline-rules" in command.create()
        assert not command._is_successful(result)

        command.inline_rule = None
        assert " run " in command.create()
        assert command._is_successful(result)

    def test_inline_rule_does_not_override_managed_scan(self) -> None:
        """Request: direct AST regex -> the inline transport cannot replace managed Scan rules."""
        with pytest.raises(ValueError, match="inline_rule is only supported for direct Run"):
            AstGrepCommand(Path("config.yml"), [], working_path=Path.cwd(), inline_rule="{}")

    def test_inline_run_uses_native_scan_success_checks(self) -> None:
        """Request: AST regex execution -> inline native scans retain Scan error/status validation."""
        command = AstGrepCommand(
            Path("config.yml"), [], working_path=Path.cwd(), run_mode=True, inline_rule="{}",
        )
        assert "--inline-rules" in command.create()
        assert "--config" not in command.create()
        result = command_module.subprocess.CompletedProcess([], 1, "[]", "")
        assert not command._is_successful(result)
        result.stderr = "Error: 1 error(s) found in code.\nHelp: Scan succeeded and found error level diagnostics in the codebase.\n"
        assert command._is_successful(result)
        result.returncode = 0
        result.stderr = ""
        assert command._is_successful(result)
        result.stderr = "ERROR: unreadable target\n"
        assert not command._is_successful(result)

    @pytest.mark.parametrize("newline", ["\n", "\r\n"])
    @pytest.mark.parametrize("trailing", [0, 1, 2])
    def test_accepts_exact_completion_with_verified_trailing_newlines(self, newline: str, trailing: int) -> None:
        command = AstGrepCommand(Path("config.yml"), [], working_path=Path.cwd())
        stderr = (
            f"Error: 12 error(s) found in code.{newline}"
            "Help: Scan succeeded and found error level diagnostics in the codebase."
            + newline * trailing
        )
        result = command_module.subprocess.CompletedProcess([], 1, "[]", stderr)
        assert command._is_successful(result)
        result.stderr += "Error: unreadable file\n"
        assert not command._is_successful(result)

    @pytest.mark.parametrize("stderr", ["Error: previous step succeeded\n", "Scan succeeded\nError: unreadable file\n"])
    def test_find_pipeline_does_not_hide_errors_containing_succeeded(self, stderr: str) -> None:
        command = AstGrepCommand(
            Path("config.yml"), [Path("target")], working_path=Path.cwd(),
            find_builder=FindBuilder([Path("target")], [], working_path=Path.cwd()),
        )
        result = command_module.subprocess.CompletedProcess([], 0, "[]", stderr)
        assert not command._is_successful(result)

    @pytest.mark.parametrize("run_mode", [False, True])
    def test_verbose_inspection_preserves_success(self, run_mode: bool) -> None:
        command = AstGrepCommand(Path("config.yml"), [], working_path=Path.cwd(), run_mode=run_mode, verbose=1)
        stderr = "sg: summary|file: scannedFileCount=1,skippedFileCount=0\n"
        if not run_mode:
            stderr += "Error: 1 error(s) found in code.\nHelp: Scan succeeded and found error level diagnostics in the codebase.\n"
        result = command_module.subprocess.CompletedProcess([], 0 if run_mode else 1, "[]", stderr)
        assert command._is_successful(result)
        assert "--inspect=summary" in command.create()
        result.stderr += "ERROR: unreadable target\n"
        assert not command._is_successful(result)

    def test_inspection_is_not_ignored_when_verbose_is_disabled(self) -> None:
        command = AstGrepCommand(Path("config.yml"), [], working_path=Path.cwd(), run_mode=True)
        result = command_module.subprocess.CompletedProcess([], 0, "[]", "sg: summary|file: scannedFileCount=1,skippedFileCount=0\n")
        assert not command._is_successful(result)

    # Request: simplify inspection patterns -> Test: category prefixes identify opaque diagnostic details.
    @pytest.mark.parametrize("verbose", [3])
    @pytest.mark.parametrize("run_mode", [False, True])
    @pytest.mark.parametrize("newline", ["\n", "\r\n"])
    @pytest.mark.parametrize("line", ["sg: summary|additional details", "sg: entity|additional details"])
    def test_native_inspection_does_not_parse_detail_fields(
        self, verbose: int, run_mode: bool, newline: str, line: str,
    ) -> None:
        command = AstGrepCommand(
            Path("config.yml"), [], working_path=Path.cwd(), run_mode=run_mode, verbose=verbose,
        )
        result = command_module.subprocess.CompletedProcess([], 0, "[]", line + newline)
        assert command._is_successful(result)

    # Request: simplify inspection patterns -> Test: unrelated stderr remains an execution error.
    @pytest.mark.parametrize("verbose", [3])
    @pytest.mark.parametrize("run_mode", [False, True])
    @pytest.mark.parametrize("error", [
        "Error: unreadable file", "sg: error|unreadable file", " sg: summary|details",
        "sg: summary_extra|details", "sg: entity",
    ])
    def test_native_inspection_does_not_hide_other_stderr(
        self, verbose: int, run_mode: bool, error: str,
    ) -> None:
        command = AstGrepCommand(
            Path("config.yml"), [], working_path=Path.cwd(), run_mode=run_mode, verbose=verbose,
        )
        stderr = "sg: summary|file: scannedFileCount=1,skippedFileCount=0\n" + error + "\n"
        result = command_module.subprocess.CompletedProcess([], 0, "[]", stderr)
        assert not command._is_successful(result)

    @pytest.mark.parametrize("run_mode", [False, True])
    def test_execution_does_not_probe_the_native_version(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, run_mode: bool,
    ) -> None:
        executable = tmp_path / "ast-grep"
        executable.touch()
        command = AstGrepCommand(
            env_path=Path("config.yml"), scan_paths=[Path("target")],
            run_mode=run_mode, working_path=Path.cwd(),
        )
        arguments: list[list[str]] = []

        def run(args: list[str], **kwargs) -> "command_module.subprocess.CompletedProcess[str]":
            """Observe the external process boundary without running a native command."""
            arguments.append(args)
            return command_module.subprocess.CompletedProcess(args, 0, "[]", "")

        monkeypatch.setattr(shutil, "which", lambda _: str(executable))
        monkeypatch.setattr(command_module.subprocess, "run", run)
        assert command.execute().stdout == "[]"
        assert len(arguments) == 1
        assert arguments[0][1] == ("run" if run_mode else "scan")
        assert "--version" not in arguments[0]

    def test_scan_retries_when_native_metadata_flag_is_unsupported(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    ) -> None:
        executable = tmp_path / "ast-grep"
        executable.touch()
        command = AstGrepCommand(tmp_path / "config.yml", [], working_path=tmp_path)
        arguments: list[list[str]] = []

        def run(args: list[str], **kwargs) -> "command_module.subprocess.CompletedProcess[str]":
            arguments.append(list(args))
            if "--include-metadata" in args:
                error = "error: unexpected argument '--include-metadata' found\n"
                return command_module.subprocess.CompletedProcess(args, 2, "", error)
            return command_module.subprocess.CompletedProcess(args, 0, "[]", "")

        monkeypatch.setattr(shutil, "which", lambda _: str(executable))
        monkeypatch.setattr(command_module.subprocess, "run", run)

        assert command.execute().stdout == "[]"
        assert [args[1] for args in arguments] == ["scan", "scan"]
        assert "--include-metadata" in arguments[0]
        assert "--include-metadata" not in arguments[1]

    @pytest.mark.parametrize("arguments", [
        ["-r", "rule.yml"], ["-rrule.yml"], ["-r=rule.yml"],
        ["--rule", "rule.yml"], ["--rule=rule.yml"],
        ["--inline-rules", "id: other"], ["--inline-rules=id: other"],
        ["-c", "other.yml"], ["-cother.yml"], ["-c=other.yml"],
        ["--config", "other.yml"], ["--config=other.yml"],
    ])
    def test_rejects_native_scan_overrides(self, arguments: list[str]) -> None:
        with pytest.raises(ValueError, match="native override"):
            AstGrepCommand(
                env_path=Path("sgconfig.yml"), scan_paths=[Path("target")],
                extra_args=arguments, working_path=Path.cwd(),
            )

    def test_direct_run_keeps_native_arguments(self) -> None:
        arguments = ["--pattern", "token", "--config=other.yml"]
        command = AstGrepCommand(
            env_path=Path("sgconfig.yml"), scan_paths=[Path("target")],
            extra_args=arguments, working_path=Path.cwd(), run_mode=True,
        )

        assert command.extra_args == arguments

    def test_creates_ast_grep_run_command_without_config(self):
        command = AstGrepCommand(
            env_path="ignored.yml",
            scan_paths=["../code_samples"],
            extra_args=["--strict"],
            run_mode=True,
            working_path=Path.cwd(),
        )

        expected = shlex.join(
            [
                "ast-grep",
                "run",
                "--json=compact",
                "--strict",
                "../code_samples",
            ]
        )

        assert command.create() == expected

    def test_omits_scan_paths_when_find_filtering_is_enabled(self):
        command = AstGrepCommand(
            env_path="config.yml",
            scan_paths=[Path("target")],
            extra_args=[],
            find_builder=FindBuilder(
                scan_paths=[Path("target")],
                options=["name=*.py"],
                working_path=Path.cwd(),
            ),
            working_path=Path.cwd(),
        )

        assert command.create().endswith(
            "ast-grep scan --config config.yml --json=compact --include-metadata"
        )

    def test_creates_ast_grep_scan_command(self, tmp_path):
        command = AstGrepCommand(
            env_path="../rules/sgconfig.yml",
            scan_paths=["../samples"],
            extra_args=[],
            working_path=Path.cwd(),
        )

        assert command.scan_paths == ["../samples"]
        expected = shlex.join(
            [
                "ast-grep",
                "scan",
                "--config",
                "../rules/sgconfig.yml",
                "--json=compact",
                "--include-metadata",
                "../samples",
            ]
        )
        assert command.get_command() == ""
        assert isinstance(command.create(), str)
        assert command.create() == expected
        assert command.get_command() == expected

    def test_creates_scan_command_with_paths_relative_to_execution_directory(
        self,
        tmp_path,
        monkeypatch,
    ):
        monkeypatch.chdir(tmp_path)
        config_path = tmp_path / "examples" / "annotations" / "comments" / "languages" / "sgconfig.yml"
        scan_path = tmp_path / "examples" / "annotations" / "comments" / "languages" / "code"
        command = AstGrepCommand(
            env_path=config_path,
            scan_paths=[scan_path],
            working_path=tmp_path,
        )

        assert command.create() == shlex.join(
            [
                "ast-grep",
                "scan",
                "--config",
                "examples/annotations/comments/languages/sgconfig.yml",
                "--json=compact",
                "--include-metadata",
                "examples/annotations/comments/languages/code",
            ]
        )

    def test_does_not_read_execution_directory(self, monkeypatch):
        calls = []
        execution_path = Path.cwd()

        def get_execution_path(cls):
            calls.append(True)
            return execution_path

        monkeypatch.setattr(Path, "cwd", classmethod(get_execution_path))

        AstGrepCommand(
            env_path="config.yml",
            scan_paths=["target"],
            working_path=execution_path,
        ).create()

        assert calls == []

    def test_creates_scan_command_with_rule_filter(self):
        command = AstGrepCommand(
            env_path="config.yml",
            scan_paths=["target"],
            rule_filter="generated-rule-",
            working_path=Path.cwd(),
        )

        assert command.create() == shlex.join(
            [
                "ast-grep",
                "scan",
                "--config",
                "config.yml",
                "--filter",
                "generated-rule-",
                "--json=compact",
                "--include-metadata",
                "target",
            ]
        )

    def test_create_is_pure_and_does_not_resolve_executable(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(
            shutil,
            "which",
            lambda _: (_ for _ in ()).throw(AssertionError("which() must not be called in create()")),
        )
        command = AstGrepCommand(
            env_path=Path("config.yml"),
            scan_paths=[Path("target dir")],
            working_path=Path.cwd(),
        )

        assert command.create() == shlex.join(
            [
                "ast-grep",
                "scan",
                "--config",
                "config.yml",
                "--json=compact",
                "--include-metadata",
                "target dir",
            ]
        )

    def test_creates_command_before_running(self, monkeypatch):
        command = AstGrepCommand(
            env_path="config.yml",
            scan_paths=["target"],
            extra_args=[],
            working_path=Path.cwd(),
        )
        completed = command_module.subprocess.CompletedProcess(
            args=[],
            returncode=1,
            stdout='[{"ruleId": "sample"}]',
            stderr=(
                "Error: 6 error(s) found in code.\n"
                "Help: Scan succeeded and found error level diagnostics in the codebase.\n"
            ),
        )
        captured = {}

        monkeypatch.setattr(shutil, "which", lambda _: "/usr/bin/ast-grep")

        def fake_run(arguments, **kwargs):
            captured["arguments"] = arguments
            captured["kwargs"] = kwargs
            return completed

        monkeypatch.setattr(command_module.subprocess, "run", fake_run)

        assert command.execute() is completed
        assert command.get_command() == shlex.join(
            [
                "ast-grep",
                "scan",
                "--config",
                "config.yml",
                "--json=compact",
                "--include-metadata",
                "target",
            ]
        )
        assert captured["arguments"] == [
            "/usr/bin/ast-grep",
            "scan",
            "--config",
            "config.yml",
            "--json=compact",
            "--include-metadata",
            "target",
        ]
        assert captured["kwargs"]["shell"] is False
        assert "timeout" not in captured["kwargs"]

    def test_executes_with_paths_relative_to_explicit_working_path(
        self,
        tmp_path,
        monkeypatch,
    ):
        working_path = tmp_path / "work dir"
        config_path = tmp_path / "config dir" / "sgconfig.yml"
        scan_path = tmp_path / "target dir"
        completed = command_module.subprocess.CompletedProcess(
            args=[], returncode=0, stdout="[]", stderr=""
        )
        captured = {}

        monkeypatch.setattr(shutil, "which", lambda _: "ast-grep")

        def fake_run(arguments, **kwargs):
            captured["arguments"] = arguments
            captured["kwargs"] = kwargs
            return completed

        monkeypatch.setattr(command_module.subprocess, "run", fake_run)
        command = AstGrepCommand(
            env_path=config_path,
            scan_paths=[scan_path],
            working_path=working_path,
        )

        command.execute()

        assert command.get_command() == shlex.join(
            [
                "ast-grep",
                "scan",
                "--config",
                "../config dir/sgconfig.yml",
                "--json=compact",
                "--include-metadata",
                "../target dir",
            ]
        )
        assert captured["arguments"] == [
            "ast-grep",
            "scan",
            "--config",
            "../config dir/sgconfig.yml",
            "--json=compact",
            "--include-metadata",
            "../target dir",
        ]
        assert captured["kwargs"]["shell"] is False
        assert captured["kwargs"]["cwd"] == working_path

    @pytest.mark.parametrize(
        ("run_mode", "returncode", "stderr", "accepted"),
        [
            (False, 0, "", True),
            (
                False,
                1,
                "Error: 1 error(s) found in code.\n"
                "Help: Scan succeeded and found error level diagnostics in the codebase.\n",
                True,
            ),
            (False, 0, "Error: No files found for ../missing (os error 2)\n", False),
            (False, 8, "", False),
            (
                False,
                2,
                "Error: operation failed; previous step succeeded\n",
                False,
            ),
            (
                False,
                1,
                "Error: No files found for ../missing\n"
                "Error: 1 error(s) found in code.\n"
                "Help: Scan succeeded and found error level diagnostics in the codebase.\n",
                False,
            ),
            (True, 0, "", True),
            (True, 1, "", True),
            (True, 1, "Error: No files found for ../missing (os error 2)\n", False),
            (True, 2, "", False),
        ],
    )
    def test_validates_direct_native_process_results_by_mode(
        self,
        monkeypatch: pytest.MonkeyPatch,
        run_mode: bool,
        returncode: int,
        stderr: str,
        accepted: bool,
    ) -> None:
        command = AstGrepCommand(
            env_path=Path("config.yml"),
            scan_paths=[Path("target")],
            extra_args=["--pattern", "foo()"] if run_mode else [],
            run_mode=run_mode,
            working_path=Path.cwd(),
        )
        completed = command_module.subprocess.CompletedProcess(
            args=[], returncode=returncode, stdout="[]", stderr=stderr
        )
        monkeypatch.setattr(shutil, "which", lambda _: "ast-grep")
        monkeypatch.setattr(
            command_module.subprocess, "run", lambda *args, **kwargs: completed
        )

        if accepted:
            assert command.execute() is completed
        else:
            with pytest.raises(command_module.SaGrepExecutionError) as exc_info:
                command.execute()
            assert exc_info.value.returncode == returncode
            assert exc_info.value.stderr == stderr

    def test_logs_process_output_before_raising_execution_error(
        self, caplog, monkeypatch
    ):
        command = AstGrepCommand(
            env_path="config.yml",
            scan_paths=["target"],
            working_path=Path.cwd(),
            diagnostics=Diagnostics(log_output="all"),
        )
        completed = command_module.subprocess.CompletedProcess(
            args=[],
            returncode=1,
            stdout='[\n  {"ruleId": "sample"}\n]',
            stderr="Error: invalid config\n",
        )

        monkeypatch.setattr(shutil, "which", lambda _: "ast-grep")
        monkeypatch.setattr(
            command_module.subprocess, "run", lambda *args, **kwargs: completed
        )

        with caplog.at_level(logging.DEBUG, logger="sagrep"):
            with pytest.raises(command_module.SaGrepExecutionError):
                command.execute()

        assert (
            'Command output (stdout) ->\n[\n  {"ruleId": "sample"}\n]'
            in caplog.text
        )
        assert "Command output (stderr) ->\nError: invalid config" in caplog.text

    @pytest.mark.parametrize("selection", ["none", "stdout", "stderr", "all"])
    def test_log_output_selects_raw_streams(self, selection: str, caplog) -> None:
        diagnostics = Diagnostics(log_output=selection)
        with caplog.at_level(logging.DEBUG, logger="sagrep"):
            for index in range(1, 4):
                diagnostics.log_process_output(f"output-{index}", f"error-{index}")
        for index in range(1, 4):
            assert (f"Command output (stdout) ->\noutput-{index}" in caplog.text) == (selection in {"stdout", "all"})
            assert (f"Command output (stderr) ->\nerror-{index}" in caplog.text) == (selection in {"stderr", "all"})


@pytest.mark.parametrize("use_find", [False, True])
@pytest.mark.parametrize("missing", [False, True])
def test_process_launch_contract(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, use_find: bool, missing: bool,
) -> None:
    find_builder = FindBuilder([tmp_path], ["name=*.py"], working_path=tmp_path) if use_find else None
    command = AstGrepCommand(
        env_path=tmp_path / "sgconfig.yml", scan_paths=[tmp_path],
        working_path=tmp_path, find_builder=find_builder,
    )
    display = command.create()
    launch_error = FileNotFoundError("native executable disappeared")
    launches: list[bool] = []

    def run(
        arguments: list[str], *, capture_output: bool, text: bool,
        encoding: str, shell: bool, cwd: Path, check: bool, input: str | None,
    ) -> "command_module.subprocess.CompletedProcess[str]":
        """Inspect direct process arguments and stdin without invoking external programs."""
        launches.append(shell)
        assert capture_output is True
        assert text is True
        assert encoding == "utf-8"
        assert shell is False
        assert cwd == tmp_path
        assert check is False
        if use_find and len(launches) == 1:
            assert arguments == ["native-find", ".", "-type", "f", "-name", "*.py", "-print0"]
            assert input is None
        elif use_find:
            assert arguments == [
                "native-xargs", "-0", "-r", "-s", "4096", "native-ast-grep", "scan",
                "--config", "sgconfig.yml", "--json=compact", "--include-metadata",
            ]
            assert input == "sample.py\0"
        else:
            assert arguments == [
                "native-ast-grep", "scan", "--config", "sgconfig.yml",
                "--json=compact", "--include-metadata", ".",
            ]
            assert input is None
        if missing:
            raise launch_error
        output = "sample.py\0" if use_find and len(launches) == 1 else "[]"
        return command_module.subprocess.CompletedProcess(arguments, 0, output, "")

    monkeypatch.setattr(shutil, "which", lambda name: "native-" + name)
    monkeypatch.setattr(command_module.subprocess, "run", run)

    if missing:
        with pytest.raises(SaGrepNotFoundError, match="could not be invoked") as error:
            command.execute()
        assert error.value.__cause__ is launch_error
    else:
        result = command.execute()
        assert (result.returncode, result.stdout, result.stderr) == (0, "[]", "")
    assert launches == ([False, False] if use_find and not missing else [False])
    assert command.get_command() == display
