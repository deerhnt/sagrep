from pathlib import Path
import shlex
import shutil

import pytest

import sagrep.command.ast_grep_command as command_module
from sagrep.command import AstGrepCommand, FindBuilder


class TestFindBuilder:
    @pytest.mark.parametrize("name", ["-source", "!", "(", ")"])
    def test_expression_like_root_is_a_literal_path(self, tmp_path: Path, name: str) -> None:
        """Request: check find defects -> expression-like roots must be protected as paths."""
        builder = FindBuilder([tmp_path / name], [], working_path=tmp_path)
        assert shlex.split(builder.build_find_command()) == ["find", f"./{name}", "-type", "f", "-print0"]

    def test_caller_option_mutation_does_not_bypass_validation(self, tmp_path: Path) -> None:
        """Request: check find defects -> builder owns a stable validated option sequence."""
        options = ["name=*.js"]
        builder = FindBuilder([tmp_path], options, working_path=tmp_path)
        options.append("exec=unexpected")
        assert builder.options == ["name=*.js"]

    def test_builds_scan_path_relative_to_explicit_working_path(self, tmp_path):
        working_path = tmp_path / "work"
        target_path = tmp_path / "target"
        builder = FindBuilder(
            scan_paths=[target_path],
            options=["name=*.php"],
            working_path=working_path,
        )

        assert builder.build_find_command() == (
            "find ../target -type f -name '*.php' -print0"
        )

    def test_builds_find_pipeline(self):
        builder = FindBuilder(
            scan_paths=[Path("../code_samples")],
            options=["mtime=1", "mmin=2", "size=+10k"],
            working_path=Path.cwd(),
        )

        result = builder.build("ast-grep scan --config config.yml")

        assert result == (
            "find ../code_samples -type f -mtime 1 -mmin 2 -size +10k "
            "-print0 | xargs -0 -r -s 4096 ast-grep scan --config config.yml"
        )

    @pytest.mark.parametrize(
        ("options", "expected"),
        [
            pytest.param(
                ["iregex=.*\\.\\(py\\|js\\)$"],
                "find target -type f -iregex '.*\\.\\(py\\|js\\)$' -print0",
                id="case-insensitive-regex",
            ),
            pytest.param(
                ["not", "path=*/tests/*"],
                "find target -type f -not -path '*/tests/*' -print0",
                id="negated-path",
            ),
            pytest.param(
                ["path=*/tests/*", "not", "regex=.*test.*"],
                "find target -type f -path '*/tests/*' -not -regex '.*test.*' -print0",
                id="path-then-negated-regex",
            ),
            pytest.param(["not"], None, id="standalone-not"),
            pytest.param(
                ["regex=.*/\\(annotation\\|normal\\)/.*", "not", "path=*/tests/*"],
                "find target -type f -regex '.*/\\(annotation\\|normal\\)/.*' -not -path '*/tests/*' -print0",
                id="regex-then-negated-path",
            ),
        ],
    )
    def test_builds_find_predicates(self, options, expected):
        if expected is None:
            with pytest.raises(ValueError, match="requires a following predicate"):
                FindBuilder(scan_paths=[Path("target")], options=options, working_path=Path.cwd())
            return
        builder = FindBuilder(
            scan_paths=[Path("target")],
            options=options,
            working_path=Path.cwd(),
        )

        assert builder.build_find_command() == expected

    def test_command_composes_find_pipeline_when_enabled(self):
        find_builder = FindBuilder(
            scan_paths=[Path("target")],
            options=["name=*.html"],
            working_path=Path.cwd(),
        )
        command = AstGrepCommand(
            env_path="config.yml",
            scan_paths=[Path("target")],
            extra_args=[],
            find_builder=find_builder,
            working_path=Path.cwd(),
        )

        assert command.create() == (
            "find target -type f -name '*.html' -print0 | xargs -0 -r -s 4096 "
            "ast-grep scan --config config.yml --json=compact --include-metadata"
        )

    def test_execute_runs_composed_find_pipeline(self, monkeypatch):
        find_builder = FindBuilder(
            scan_paths=[Path("target")],
            options=["name=*.html"],
            working_path=Path.cwd(),
        )
        command = AstGrepCommand(
            env_path="config.yml",
            scan_paths=[Path("target")],
            extra_args=[],
            find_builder=find_builder,
            working_path=Path.cwd(),
        )
        completed = command_module.subprocess.CompletedProcess(
            args=[], returncode=0, stdout="[]", stderr="Scan succeeded\n"
        )
        captured: list[list[str]] = []

        monkeypatch.setattr(shutil, "which", lambda name: name)

        def fake_run(arguments, **kwargs):
            captured.append(arguments)
            assert kwargs["shell"] is False
            if arguments[0] == "find":
                assert kwargs["input"] is None
                return command_module.subprocess.CompletedProcess(arguments, 0, "target/file.html\0", "")
            assert kwargs["input"] == "target/file.html\0"
            return completed

        monkeypatch.setattr(command_module.subprocess, "run", fake_run)

        assert command.execute() is completed
        assert captured == [
            ["find", "target", "-type", "f", "-name", "*.html", "-print0"],
            ["xargs", "-0", "-r", "-s", "4096", "ast-grep", "scan", "--config", "config.yml",
             "--json=compact", "--include-metadata"],
        ]
        assert command.get_command().startswith("find target")

    def test_rejects_unknown_find_option(self):
        with pytest.raises(ValueError, match="unsupported find option"):
            FindBuilder(
                scan_paths=[Path("target")],
                options=["unknown=value"],
                working_path=Path.cwd(),
            )

    def test_accepts_any_value_for_supported_find_option(self):
        builder = FindBuilder(
            scan_paths=[Path("target")],
            options=["mtime=not-an-int"],
            working_path=Path.cwd(),
        )

        assert builder.build_find_command() == (
            "find target -type f -mtime not-an-int -print0"
        )

    @pytest.mark.parametrize("options", [{"name": "*.py"}, "name=*.py", ["name=*.py", 1]])
    def test_rejects_unnormalized_find_options(self, options):
        with pytest.raises(ValueError, match="list of strings"):
            FindBuilder(
                scan_paths=[Path("target")], options=options, working_path=Path.cwd(),
            )

    def test_empty_options_keep_find_pipeline_enabled(self):
        builder = FindBuilder(
            scan_paths=[Path("target")], options=[], working_path=Path.cwd(),
        )

        assert builder.build_find_command() == "find target -type f -print0"
