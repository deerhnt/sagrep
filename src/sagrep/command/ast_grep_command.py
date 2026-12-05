"""Create and execute ast-grep scan commands."""

from __future__ import annotations

from collections.abc import Callable
import os
import re
import shlex
import shutil
import subprocess
from pathlib import Path

from ..arguments import AstGrepArgs
from ..constant import AST_GREP_BIN_PATH, VERBOSE_LEVEL_CHOICES, VERBOSE_LEVEL_SYSTEM
from ..diagnostics import Diagnostics
from ..shared.exceptions import (
    SaGrepExecutionError,
    SaGrepNotFoundError,
)
from .find_builder import FindBuilder
from .find_command import FindCommand

_SCAN_COMPLETION = (
    r"Error: \d+ error\(s\) found in code\.\r?\n"
    r"Help: Scan succeeded and found error level diagnostics in the codebase\.(?:\r?\n){0,2}"
)
_SCAN_ERROR_DIAGNOSTICS_RE = re.compile(r"\A" + _SCAN_COMPLETION + r"\Z")
_FIND_SCAN_COMPLETIONS_RE = re.compile(r"\A(?:" + _SCAN_COMPLETION + r")+\Z")
_TERMINAL_COLOR = re.compile(r"\x1b\[[0-9;]*m")

_NATIVE_INSPECTION_PREFIXES = ("sg: summary|", "sg: entity|")


class AstGrepCommand:
    """Build and execute an ast-grep scan command with optional find filtering."""

    def __init__(
        self,
        env_path: Path,
        scan_paths: list[Path],
        extra_args: list[str] | None = None,
        find_builder: FindBuilder | None = None,
        run_mode: bool = False,
        rule_filter: str | None = None,
        *,
        working_path: Path,
        diagnostics: Diagnostics | None = None,
        verbose: int | None = None,
        use_gitignore: bool = True,
        inline_rule: str | None = None,
        ast_grep_bin_path: Path | None = None,
    ) -> None:
        self.env_path = env_path
        self.scan_paths = list(scan_paths)
        self.working_path = working_path
        self.extra_args = list(extra_args or [])
        self.find_builder = find_builder
        self.run_mode = run_mode
        self.rule_filter = rule_filter
        self.diagnostics = diagnostics if diagnostics is not None else Diagnostics()
        self.verbose = verbose
        self.use_gitignore = use_gitignore
        self.inline_rule = inline_rule
        self.ast_grep_bin_path = str(ast_grep_bin_path) if ast_grep_bin_path is not None else AST_GREP_BIN_PATH
        self.command: str = ""
        if self.inline_rule is not None and not self.run_mode:
            raise ValueError("inline_rule is only supported for direct Run")
        if not self.run_mode:
            AstGrepArgs().validate_managed_scan(self.extra_args)

    def _build_arguments(self) -> list[str]:
        """Build the logical native argument list."""
        if self.run_mode and self.rule_filter:
            raise ValueError("rule_filter is only supported in scan mode")

        scan_paths = [
            self._to_relative_path(path, self.working_path)
            for path in self.scan_paths
        ]
        build_prefix, _accepts = self._select_native_operations()
        command_parts = build_prefix()

        json_option = "--json=" + ("pretty" if self.verbose == VERBOSE_LEVEL_SYSTEM else "compact")

        command_parts.append(json_option)
        if self.verbose in VERBOSE_LEVEL_CHOICES:
            command_parts.append("--inspect=" + ("entity" if self.verbose >= 2 else "summary"))
        if not self.run_mode:
            command_parts.append("--include-metadata")

        if not self.use_gitignore:
            command_parts.extend(["--no-ignore", "vcs"])

        command_parts.extend(self.extra_args)
        command_parts.extend(scan_paths)
        return command_parts

    def _select_native_operations(
        self,
    ) -> tuple[Callable[[], list[str]], Callable[[int, str], bool]]:
        """Pair each current native argument form with its completion contract."""
        if self.inline_rule is not None:
            return self._inline_prefix, self._scan_succeeded
        if self.run_mode:
            return self._run_prefix, self._run_succeeded
        return self._scan_prefix, self._scan_succeeded

    def _inline_prefix(self) -> list[str]:
        assert self.inline_rule is not None
        return [self.ast_grep_bin_path, "scan", "--inline-rules", self.inline_rule]

    def _run_prefix(self) -> list[str]:
        return [self.ast_grep_bin_path, "run"]

    def _scan_prefix(self) -> list[str]:
        arguments = [self.ast_grep_bin_path, "scan", "--config", self._to_relative_path(self.env_path, self.working_path)]
        if self.rule_filter:
            arguments.extend(["--filter", self.rule_filter])
        return arguments

    def _uses_find(self) -> bool:
        return self.find_builder is not None

    def create(self) -> str:
        """Create and retain a readable command preview without executing it."""
        command_parts = self._build_arguments()

        if self._uses_find():
            return self._build_find_command(self._without_targets(command_parts))
        ast_grep_command = shlex.join(command_parts)

        self.command = ast_grep_command

        return self.command

    def _build_find_command(self, command_parts: list[str]) -> str:
        command = shlex.join(command_parts)
        self.command = self.find_builder.build(command)
        return self.command

    def _without_targets(self, arguments: list[str]) -> list[str]:
        """Keep native options while xargs supplies the selected file arguments."""
        return arguments[:len(arguments) - len(self.scan_paths)]

    def _is_successful(self, result: "subprocess.CompletedProcess[str]") -> bool:
        stderr, _inspection = self._split_native_stderr(result.stderr)
        stderr = _TERMINAL_COLOR.sub("", stderr)
        if self._uses_find():
            return self._find_succeeded(result.returncode, stderr)
        _build_prefix, accepts = self._select_native_operations()
        return accepts(result.returncode, stderr)

    def _find_succeeded(self, returncode: int, stderr: str) -> bool:
        """Accept only verified find/xargs completions, including combined native batches."""
        if self.run_mode and self.inline_rule is None:
            return returncode in {0, 123} and not stderr
        return (returncode == 0 and stderr in {"", "Scan succeeded\n", "Scan succeeded\r\n"}) or (
            returncode in {1, 123} and _FIND_SCAN_COMPLETIONS_RE.fullmatch(stderr) is not None
        )

    def _run_succeeded(self, returncode: int, stderr: str) -> bool:
        return returncode in {0, 1} and not stderr

    def _scan_succeeded(self, returncode: int, stderr: str) -> bool:
        """Recognize Scan diagnostics without accepting unrelated native errors."""
        if returncode == 0:
            return not stderr
        if returncode == 1:
            return _SCAN_ERROR_DIAGNOSTICS_RE.fullmatch(stderr) is not None
        return False

    def _split_native_stderr(self, stderr: str) -> tuple[str, str]:
        """Return remaining stderr and inspection output identified by category prefixes."""
        if self.verbose not in VERBOSE_LEVEL_CHOICES:
            return stderr, ""
        stderr_lines: list[str] = []
        inspection_lines: list[str] = []
        for line in stderr.splitlines(keepends=True):
            target = inspection_lines if line.startswith(_NATIVE_INSPECTION_PREFIXES) else stderr_lines
            target.append(line)
        return "".join(stderr_lines), "".join(inspection_lines)

    def execute(self, *, selected_paths: tuple[Path, ...] | None = None) -> "subprocess.CompletedProcess[str]":
        """Execute the command and raise package errors for process failures."""
        if selected_paths is not None and self.find_builder is None:
            raise ValueError("selected_paths require find filtering")
        command = self.create()
        if self.find_builder is not None and selected_paths is None:
            selected_paths = FindCommand(self.find_builder).execute()
        if selected_paths == ():
            result = subprocess.CompletedProcess(command, 0, "", "")
        else:
            executable = self._resolve_executable(self.ast_grep_bin_path, "ast-grep")
            arguments = self._build_arguments()
            arguments[0] = executable
            result = self._run_native(arguments, selected_paths)

        self.diagnostics.log_process_output(
            result.stdout,
            result.stderr,
        )
        _stderr, inspection = self._split_native_stderr(result.stderr)
        self.diagnostics.log_inspection(inspection)
        self.diagnostics.log_stage("native", returncode=result.returncode)

        if not self._is_successful(result):
            raise SaGrepExecutionError(
                "ast-grep did not report a successful scan",
                returncode=result.returncode,
                stderr=result.stderr,
            )

        return result

    def _run_native(
        self, arguments: list[str], selected_paths: tuple[Path, ...] | None,
    ) -> "subprocess.CompletedProcess[str]":
        """Retry managed Scan when the native metadata flag is unavailable."""
        result = self._run_targets(arguments, selected_paths)
        if (
            not self.run_mode and result.returncode != 0 and not result.stdout
            and result.stderr.startswith("error: unexpected argument '--include-metadata' found\n")
        ):
            arguments = arguments.copy()
            arguments.remove("--include-metadata")
            return self._run_targets(arguments, selected_paths)
        return result

    def _run_targets(
        self, arguments: list[str], selected_paths: tuple[Path, ...] | None,
    ) -> "subprocess.CompletedProcess[str]":
        if selected_paths is None:
            return self._run_process(arguments)
        return self._run_batches(arguments, selected_paths)

    def _resolve_executable(self, name: str, label: str) -> str:
        executable = shutil.which(name)
        if executable is None:
            raise SaGrepNotFoundError(f"{label} executable not found: {name}")
        return executable

    def _run_process(
        self, arguments: list[str], *, input_text: str | None = None,
    ) -> "subprocess.CompletedProcess[str]":
        """Launch a native execution stage with literal arguments and inherited environment."""
        try:
            return subprocess.run(
                arguments, capture_output=True, text=True, encoding="utf-8",
                input=input_text, shell=False, cwd=self.working_path, check=False,
            )
        except FileNotFoundError as exc:
            raise SaGrepNotFoundError(f"executable could not be invoked: {arguments[0]}") from exc

    def _run_batches(
        self, native_arguments: list[str], selected_paths: tuple[Path, ...],
    ) -> "subprocess.CompletedProcess[str]":
        """Pass a validated selection to one xargs process without repeating find."""
        assert self.find_builder is not None
        arguments = [
            self._resolve_executable("xargs", "GNU xargs"), "-0", "-r", "-s", self.find_builder.XARGS_SIZE,
        ] + self._without_targets(native_arguments)
        paths = [self._to_relative_path(path, self.working_path) for path in selected_paths]
        payload = "".join(
            ("./" if path.startswith("-") or path.split("/", 1)[0] in {"!", "(", ")"} else "") + path + "\0"
            for path in paths
        )
        return self._run_process(arguments, input_text=payload)

    def get_command(self) -> str:
        """Return the last command created by this instance."""
        return self.command

    def _to_relative_path(self, path: Path, cwd: Path) -> str:
        """Return a path relative to the command execution directory."""
        return Path(os.path.relpath(path, start=cwd)).as_posix()
