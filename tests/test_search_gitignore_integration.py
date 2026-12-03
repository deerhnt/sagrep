"""Verify Text and native AST Gitignore behavior against real Git and ast-grep.

Run all: python -m pytest tests/test_search_gitignore_integration.py -q -m "detailed or not detailed"
Select cases: python -m pytest tests/test_search_gitignore_integration.py -q -k ast -m "detailed or not detailed"
"""

import json
import shutil
from pathlib import Path
import shlex
import subprocess

import pytest

from sagrep import cli
from sagrep.command.ast_grep_command import AstGrepCommand


SOURCE_FILES = (
    "source/build/generated.py", "source/ignored.py", "source/nested/drop.py",
    "source/nested/keep.py", "source/no_ignore/plain.py", "source/visible.py",
)
IGNORED_FILES = {"source/build/generated.py", "source/ignored.py", "source/nested/drop.py"}


@pytest.fixture(scope="module")
def git_template(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Initialize one empty repository to copy into isolated test projects."""
    root = tmp_path_factory.mktemp("git-template")
    subprocess.run(["git", "init", "--quiet", str(root)], check=True, capture_output=True)
    return root / ".git"


def _write_project(root: Path, git_template: Path, engine: str, with_gitignore: bool, condition: str = "pattern") -> Path:
    """Create a real repository containing both ignored and searchable Python sources."""
    shutil.copytree(git_template, root / ".git")
    for name in SOURCE_FILES:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("needle()\n", encoding="utf-8")
    if with_gitignore:
        (root / ".gitignore").write_text("source/ignored.py\nsource/build/\n", encoding="utf-8")
        (root / "source/nested/.gitignore").write_text("*.py\n!keep.py\n", encoding="utf-8")
    rules = root / ".rules"
    rules.mkdir()
    if engine == "text":
        expression = "pattern: needle()" if condition == "pattern" else r"regex: 'needle\(\)'"
        rule = f"id: tokens\nengine: text\nfiles: ['source/**/*.py']\n{expression}\n"
    else:
        expression = "{pattern: 'needle()'}" if condition == "pattern" else r"{all: [{pattern: 'needle()'}, {regex: '^needle\(\)$'}]}"
        rule = f"id: tokens\nlanguage: Python\nseverity: info\nrule: {expression}\n"
    (rules / "tokens.yml").write_text(rule, encoding="utf-8")
    (root / "sgconfig.yml").write_text("ruleDirs: [.gen]\n", encoding="utf-8")
    settings = root / "sag-config.json"
    settings.write_text(json.dumps({"env_path": ".", "scan_paths": ["source"]}), encoding="utf-8")
    return settings


def _search_options(mode: str, engine: str, condition: str) -> list[str]:
    """Select CLI search conditions while preserving the same one-match-per-file fixture."""
    if mode == "scan":
        return []
    options = ["--run", engine]
    if engine == "ast":
        options += ["--run-lang", "Python", "--run-pattern", "needle()"]
        if condition == "regex":
            options += ["--run-regex", r"^needle\(\)$"]
    elif condition == "regex":
        options += ["--run-regex", r"needle\(\)"]
    else:
        options += ["--run-pattern", "needle()"]
    return options


@pytest.mark.parametrize("engine", ["text", "ast"])
@pytest.mark.parametrize("mode", ["scan", "run"])
@pytest.mark.parametrize(("condition", "use_gitignore", "with_gitignore"), [
    pytest.param(condition, use_gitignore, True,
                 marks=pytest.mark.detailed if condition == "regex" or use_gitignore is True else ())
    for condition in ("pattern", "regex") for use_gitignore in (True, False, None)
] + [pytest.param(condition, None, False, marks=pytest.mark.detailed if condition == "regex" else ())
     for condition in ("pattern", "regex")])
def test_real_search_gitignore_results(
    tmp_path: Path, git_template: Path, engine: str, mode: str, condition: str, use_gitignore: bool | None, with_gitignore: bool,
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """Request: Gitignore ON/OFF in each mode -> recursive literal/regex results match Git's ignored set."""
    settings = _write_project(tmp_path, git_template, engine, with_gitignore, condition)
    ignored = subprocess.run(
        ["git", "-C", str(tmp_path), "ls-files", "--others", "--ignored", "--exclude-standard", "-z"],
        capture_output=True, check=False,
    )
    assert ignored.returncode == 0, ignored.stderr
    ignored_paths = set(ignored.stdout.decode().rstrip("\0").split("\0")) if ignored.stdout else set()
    assert ignored_paths == (IGNORED_FILES if with_gitignore else set())
    monkeypatch.chdir(tmp_path)
    options = [] if use_gitignore is None else [f"--gitignore={str(use_gitignore).lower()}"]

    result = cli.main(["--config", str(settings), "--json", *_search_options(mode, engine, condition), *options])

    output = capsys.readouterr()
    assert output.err == ""
    assert result == int(mode == "scan" and engine == "text")
    report = json.loads(output.out)
    expected = [
        name for name in SOURCE_FILES
        if not with_gitignore or use_gitignore is False or name not in IGNORED_FILES
    ]
    assert sorted(finding["location"]["path"] for finding in report["findings"]) == expected
    assert report["summary"] == {
        "findings": len(expected), "files": len(expected),
        "by_severity": {"error": len(expected) if mode == "scan" and engine == "text" else 0,
                        "warning": 0, "info": 0 if mode == "scan" and engine == "text" else len(expected), "hint": 0},
    }
    assert all(finding["matched_text"] == "needle()" for finding in report["findings"])


@pytest.mark.parametrize("mode", ["scan", pytest.param("run", marks=pytest.mark.detailed)])
@pytest.mark.parametrize("engine", ["text", "ast"])
@pytest.mark.parametrize("configured", [True, False], ids=["json-on", "json-off"])
@pytest.mark.parametrize("override", [None, 0, 1], ids=["inherit", "cli-off", "cli-on"])
def test_real_search_gitignore_configuration_precedence(
    tmp_path: Path, git_template: Path, monkeypatch, capsys, mode: str, engine: str, configured: bool, override: int | None,
) -> None:
    """Request: Gitignore in each mode -> CLI overrides JSON in real Text and AST searches."""
    settings = _write_project(tmp_path, git_template, engine, True)
    configuration = json.loads(settings.read_text(encoding="utf-8"))
    configuration["use_gitignore"] = configured
    settings.write_text(json.dumps(configuration), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    options = [] if override is None else [f"--gitignore={override}"]
    enabled = configured if override is None else bool(override)

    assert cli.main(["--config", str(settings), "--json", *_search_options(mode, engine, "pattern"), *options]) == int(mode == "scan" and engine == "text")

    captured = capsys.readouterr()
    assert captured.err == ""
    report = json.loads(captured.out)
    expected = sorted(set(SOURCE_FILES) - IGNORED_FILES) if enabled else list(SOURCE_FILES)
    assert sorted(finding["location"]["path"] for finding in report["findings"]) == expected
    assert report["summary"] == {
        "findings": len(expected), "files": len(expected),
        "by_severity": {"error": len(expected) if mode == "scan" and engine == "text" else 0,
                        "warning": 0, "info": 0 if mode == "scan" and engine == "text" else len(expected), "hint": 0},
    }


@pytest.mark.parametrize("mode", ["scan", "run"])
@pytest.mark.parametrize("engine", ["text", "ast"])
@pytest.mark.parametrize("condition", ["pattern", pytest.param("regex", marks=pytest.mark.detailed)])
@pytest.mark.parametrize("enabled", [True, False], ids=["enabled", "disabled"])
def test_real_search_gitignore_all_sources_ignored(
    tmp_path: Path, git_template: Path, monkeypatch, capsys, mode: str, engine: str, condition: str, enabled: bool,
) -> None:
    """Request: Gitignore ON/OFF -> excluded contents produce no findings and exit zero."""
    settings = _write_project(tmp_path, git_template, engine, True, condition)
    (tmp_path / ".gitignore").write_text("source/**\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    status = cli.main([
        "--config", str(settings), "--json", *_search_options(mode, engine, condition),
        f"--gitignore={int(enabled)}",
    ])

    captured = capsys.readouterr()
    assert captured.err == ""
    assert status == int(not enabled and mode == "scan" and engine == "text")
    report = json.loads(captured.out)
    expected = [] if enabled else list(SOURCE_FILES)
    assert sorted(finding["location"]["path"] for finding in report["findings"]) == expected
    assert report["summary"] == {
        "findings": len(expected), "files": len(expected),
        "by_severity": {"error": len(expected) if mode == "scan" and engine == "text" else 0,
                        "warning": 0, "info": 0 if mode == "scan" and engine == "text" else len(expected), "hint": 0},
    }


@pytest.mark.parametrize("run_mode", [False, pytest.param(True, marks=pytest.mark.detailed)], ids=["scan", "run"])
@pytest.mark.parametrize("engine", ["text", "ast"])
@pytest.mark.parametrize("condition", ["pattern", pytest.param("regex", marks=pytest.mark.detailed)])
@pytest.mark.parametrize("use_gitignore", [True, False, None], ids=["enabled", "disabled", "default"])
def test_real_explicit_file_gitignore_policy(
    tmp_path: Path, git_template: Path, monkeypatch, capsys, run_mode: bool, engine: str, condition: str, use_gitignore: bool | None,
) -> None:
    """Request: each mode's Gitignore behavior -> retain each engine's explicit-file selection policy."""
    settings = _write_project(tmp_path, git_template, engine, True, condition)
    configuration = json.loads(settings.read_text(encoding="utf-8"))
    configuration["scan_paths"] = ["source/ignored.py"]
    settings.write_text(json.dumps(configuration), encoding="utf-8")
    if engine == "text" and not run_mode:
        rule_path = tmp_path / ".rules/tokens.yml"
        rule = rule_path.read_text(encoding="utf-8")
        rule_path.write_text(rule.replace("source/**/*.py", "source/ignored.py"), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    options = [] if use_gitignore is None else [f"--gitignore={int(use_gitignore)}"]
    expected = 0 if engine == "text" and use_gitignore is not False else 1

    status = cli.main([
        "--config", str(settings), "--json",
        *_search_options("run" if run_mode else "scan", engine, condition), *options,
    ])

    captured = capsys.readouterr()
    assert captured.err == ""
    assert status == int(bool(expected) and not run_mode and engine == "text")
    report = json.loads(captured.out)
    assert report["summary"] == {
        "findings": expected, "files": expected,
        "by_severity": {"error": expected if not run_mode and engine == "text" else 0, "warning": 0,
                        "info": 0 if not run_mode and engine == "text" else expected, "hint": 0},
    }
    assert [finding["location"]["path"] for finding in report["findings"]] == (["source/ignored.py"] if expected else [])


@pytest.mark.parametrize("run_mode", [False, True], ids=["scan", "run"])
@pytest.mark.parametrize("engine", ["text", "ast"])
@pytest.mark.parametrize("enabled", [True, False], ids=["enabled", "disabled"])
def test_real_explicit_ignored_directory_policy(
    tmp_path: Path, git_template: Path, monkeypatch, capsys, run_mode: bool, engine: str, enabled: bool,
) -> None:
    """Request: Gitignore in each mode -> AST retains native explicit-root behavior and nested rules."""
    settings = _write_project(tmp_path, git_template, engine, True)
    (tmp_path / ".gitignore").write_text("source/\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    expected = list(SOURCE_FILES)
    if enabled:
        expected = [] if engine == "text" else [name for name in SOURCE_FILES if name != "source/nested/drop.py"]

    status = cli.main([
        "--config", str(settings), "--json",
        *_search_options("run" if run_mode else "scan", engine, "pattern"), f"--gitignore={int(enabled)}",
    ])

    captured = capsys.readouterr()
    assert captured.err == ""
    assert status == int(bool(expected) and not run_mode and engine == "text")
    report = json.loads(captured.out)
    assert sorted(finding["location"]["path"] for finding in report["findings"]) == expected
    assert report["summary"] == {
        "findings": len(expected), "files": len(expected),
        "by_severity": {"error": len(expected) if not run_mode and engine == "text" else 0, "warning": 0,
                        "info": 0 if not run_mode and engine == "text" else len(expected), "hint": 0},
    }


@pytest.mark.parametrize("run_mode", [False, True], ids=["scan", "run"])
@pytest.mark.parametrize("use_gitignore", [True, False], ids=["enabled", "disabled"])
def test_native_command_gitignore_option(tmp_path: Path, run_mode: bool, use_gitignore: bool) -> None:
    command = AstGrepCommand(
        tmp_path / "sgconfig.yml", [tmp_path / "source"], run_mode=run_mode,
        working_path=tmp_path, use_gitignore=use_gitignore,
    )

    arguments = shlex.split(command.create())

    if use_gitignore:
        assert "--no-ignore" not in arguments
    else:
        assert arguments[arguments.index("--no-ignore") + 1] == "vcs"
