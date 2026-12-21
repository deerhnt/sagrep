"""Verify find selection through real GNU tools and native AST Scan.

Run all: python -m pytest tests/test_find_execution.py -q -m "detailed or not detailed"
Select batching cases: python -m pytest tests/test_find_execution.py -q -k batch -m "detailed or not detailed"
"""

import json
import os
from pathlib import Path
import shutil
import shlex
import subprocess
import sys
import time

import pytest

from sagrep import cli
from sagrep.command import AstGrepCommand, FindBuilder, FindCommand
from sagrep.config_rule.rule_generator import RuleGenerator
from sagrep.output_build.transformer import PreTransformer
from sagrep.shared.exceptions import SaGrepExecutionError, SaGrepNotFoundError, SaGrepOutputParseError
from tests.occurs.support import make_project, write_rules


@pytest.fixture
def gnu_tools(monkeypatch: pytest.MonkeyPatch) -> None:
    """Select installed GNU tools without installing tools or changing the user's PATH."""
    candidates: list[Path] = []
    find_path = shutil.which("find")
    if find_path is not None:
        candidates.append(Path(find_path).parent)
    git_path = shutil.which("git")
    if git_path is not None:
        candidates.append(Path(git_path).parent.parent / "usr/bin")
    if os.name == "nt":
        candidates.append(Path("C:/Program Files/Git/usr/bin"))
    suffix = ".exe" if os.name == "nt" else ""
    for directory in candidates:
        executables = [directory / (name + suffix) for name in ("find", "xargs")]
        if not all(executable.is_file() for executable in executables):
            continue
        versions = [subprocess.run(
            [str(executable), "--version"], capture_output=True, text=True,
            encoding="utf-8", check=False, timeout=10,
        ) for executable in executables]
        if all(result.returncode == 0 and "GNU" in result.stdout for result in versions):
            monkeypatch.setenv("PATH", str(directory) + os.pathsep + os.environ["PATH"])
            if shutil.which("ast-grep") is None:
                pytest.skip("real find integration requires ast-grep on PATH")
            return
    pytest.skip("real find integration requires GNU find and xargs")


@pytest.mark.parametrize(("predicate", "languages"), [
    ("name=*.py", ["Python"]), ("name=*.missing", []),
])
def test_direct_ast_auto_uses_find_selection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], gnu_tools: None,
    predicate: str, languages: list[str],
) -> None:
    (tmp_path / "calls.js").write_text("emit(1);", encoding="utf-8")
    (tmp_path / "calls.py").write_text("emit(2)", encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    assert cli.main(["--run=ast", "--pattern=emit($A)", f"--find={predicate}", "--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert [finding["language"] for finding in report["findings"]] == languages
    assert report["filters_hint"]["files"] == len(languages)


@pytest.mark.parametrize("scope", [{}, {"files": ["./*.txt"]}])
def test_source_local_text_scope_intersects_find(tmp_path, monkeypatch, capsys, gnu_tools, scope):
    settings = make_project(tmp_path)
    source = tmp_path / "source"
    for name in ("child/keep.txt", "child/deep/keep.txt", "child/skip.txt", "sibling/keep.txt"):
        path = source / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("selection token", encoding="utf-8")
    directory = source / "child/.rules"
    directory.mkdir()
    (directory / "child.yml").write_text(
        json.dumps({"id": "child", "engine": "raw", "pattern": "selection token", **scope}),
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)

    assert cli.main(["--config", str(settings), "--find", "name=keep.txt", "--json"]) == 1
    report = json.loads(capsys.readouterr().out)
    assert {(item["rule_id"], item["location"]["path"]) for item in report["findings"]} == {
        ("child", "source/child/keep.txt"), ("child", "source/child/deep/keep.txt"),
    }


@pytest.mark.parametrize("engine", ["ast", "raw"])
@pytest.mark.parametrize("predicate,count", [("name=*.js", 1), ("name=absent.js", 0), (None, None)])
def test_direct_report_counts_only_active_find_predicates(
    tmp_path: Path, gnu_tools: None, capsys, engine: str, predicate: str | None, count: int | None,
) -> None:
    """Request: show Filters only for specified conditions -> empty settings omit counts, unlike zero selections."""
    source = tmp_path / "calls.js"
    source.write_text("foo(1); foo(2);", encoding="utf-8")
    settings = tmp_path / "sag-config.json"
    settings.write_text(json.dumps({"find_opts": []}), encoding="utf-8")
    pattern = ["--lang", "JavaScript", "--pattern", "foo($A)"] if engine == "ast" else ["--pattern", "foo"]
    options = ["--run", engine, *pattern, "--config", str(settings), str(source)]
    if predicate is not None:
        options.extend(["--find", predicate])

    assert cli.main([*options, "--json=pretty"]) == 0
    report = json.loads(capsys.readouterr().out)
    if count is None:
        assert "filters_hint" not in report
    else:
        assert report["filters_hint"] == {"files": count}
        assert list(report).index("filters_hint") < list(report).index("summary")
    assert report["summary"]["findings"] == (0 if count == 0 else 2)
    assert report["summary"]["files"] == (0 if count == 0 else 1)


@pytest.mark.parametrize(("format_args", "expected"), [
    ([], "Filtered: 1 files, 2 rules"),
    (["--json"], {"files": 1, "rules": 2}),
    (["--json", "--rule-id", "^absent-rule$"], {"files": 1, "rules": 0}),
    (["--json", "--rule-yml=cases", "--rule-id=^absent-rule$"], {"files": 1, "rules": 0}),
])
def test_scan_report_counts_selected_rules_before_matching(
    tmp_path: Path, gnu_tools: None, capsys, format_args: list[str], expected: str | dict[str, int],
) -> None:
    """Request: show find and rule selection counts -> preparation counts do not depend on matches."""
    settings = make_project(tmp_path)
    write_rules(tmp_path, [
        {"id": "ast-selected", "language": "JavaScript", "rule": {"pattern": "foo($A)"}},
        {"id": "text-selected", "engine": "raw", "pattern": "never-matches"},
        {"id": "unselected", "language": "JavaScript", "rule": {"pattern": "foo($A)"}},
    ])
    (tmp_path / "source" / "filter.js").write_text("foo(1); foo(2); foo(3);", encoding="utf-8")
    saved = json.loads(settings.read_text(encoding="utf-8"))
    settings.write_text(json.dumps({
        **saved, "find_opts": ["name=filter.js"], "filter": "-selected$",
    }), encoding="utf-8")

    assert cli.main(["--config", str(settings), *format_args]) == 0
    output = capsys.readouterr().out
    if isinstance(expected, str):
        assert output.startswith(f"Result: PASSED (0 errors)\n\n{expected}\n\nSummary: 3 findings")
    else:
        report = json.loads(output)
        assert report["filters_hint"] == expected


@pytest.mark.parametrize(("expression", "expected_annotations", "expected_rules"), [
    ("@deny", ["deny", "deny"], []),
    ("@deny;@fire", ["deny", "deny", "fire"], []),
    ("@deny;^selected$", ["deny", "deny"], ["selected"]),
    ("^selected$", [], ["selected"]),
    ("^absent-rule$", [], []),
])
def test_saved_rule_filter_selects_requested_finding_types(
    tmp_path: Path, gnu_tools: None, capsys: pytest.CaptureFixture[str],
    expression: str, expected_annotations: list[str], expected_rules: list[str],
) -> None:
    settings = make_project(tmp_path)
    saved = json.loads(settings.read_text(encoding="utf-8"))
    settings.write_text(json.dumps({**saved, "no_annotations": False, "filter": expression}), encoding="utf-8")
    write_rules(tmp_path, [{"id": "selected", "engine": "raw", "pattern": "selected-token", "severity": "info"}])
    write_rules(tmp_path, [{"dispatch": {"language": "Python", "deny": "yaml-token"}}], scan=True)
    (tmp_path / "source" / "filtered.py").write_text(
        '# @deny: comment-token\n# @fire: fire-token\n'
        'value = "selected-token yaml-token comment-token fire-token"\n', encoding="utf-8",
    )

    status = cli.main(["--config", str(settings), "--json"])
    report = json.loads(capsys.readouterr().out)
    findings = report["findings"]
    assert sorted(finding["annotation"] for finding in findings if "annotation" in finding) == expected_annotations
    assert [finding["rule_id"] for finding in findings if "annotation" not in finding] == expected_rules
    assert report["summary"]["findings"] == len(expected_annotations) + len(expected_rules)
    assert status == int(bool(expected_annotations))


def test_json_output_switch_suppresses_only_json_filter_counts(tmp_path: Path, gnu_tools: None, capsys) -> None:
    """Request: control filters_hint via json_output -> false hides JSON only."""
    settings = make_project(tmp_path)
    write_rules(tmp_path, [{"id": "selected", "language": "JavaScript", "rule": {"pattern": "foo($A)"}}])
    saved = json.loads(settings.read_text(encoding="utf-8"))
    settings.write_text(json.dumps({
        **saved, "filter": "file:^cases\\.yml$", "json_output": {"filters_hint": False},
    }), encoding="utf-8")
    options = ["--config", str(settings)]

    assert cli.main([*options, "--json"]) == 0
    assert "filters_hint" not in json.loads(capsys.readouterr().out)
    assert cli.main(options) == 0
    assert "\n\nFiltered: 1 rules\n\nSummary:" in capsys.readouterr().out


def _native_project(root: Path, source_name: str = "src", severity: str = "info") -> Path:
    """Write a minimal native project and return its source directory."""
    source = root / source_name
    source.mkdir()
    rules = root / "rules"
    rules.mkdir()
    (root / "sgconfig.yml").write_text("ruleDirs: [rules]\n", encoding="utf-8")
    (rules / "foo.yml").write_text(
        f'id: foo\nlanguage: JavaScript\nseverity: {severity}\nrule: {{pattern: "foo($A)"}}\n',
        encoding="utf-8",
    )
    return source


def _command(root: Path, source: Path, options: list[str]) -> AstGrepCommand:
    return AstGrepCommand(
        root / "sgconfig.yml", [source], working_path=root,
        find_builder=FindBuilder([source], options, working_path=root),
    )


@pytest.mark.parametrize("stage", ["find", "native", "batch"])
def test_external_execution_preserves_argument_lists_and_environment(
    tmp_path: Path, monkeypatch, stage: str,
) -> None:
    """Request: OS-neutral execution -> sibling files cannot change quoting or override the environment."""
    executable = tmp_path / "tool directory" / "tool"
    executable.parent.mkdir()
    (executable.parent / "msys-2.0.dll").touch()
    captured: list[tuple[list[str], dict]] = []

    def run(arguments, **kwargs):
        captured.append((arguments, kwargs))
        return subprocess.CompletedProcess(arguments, 0, "source.py\0" if stage == "find" else "[]", "")

    monkeypatch.setattr(shutil, "which", lambda name: str(executable))
    monkeypatch.setattr(subprocess, "run", run)
    if stage == "find":
        FindCommand(FindBuilder([tmp_path], ["name=file name.py"], working_path=tmp_path)).execute()
    else:
        command = _command(tmp_path, tmp_path / "source folder", []) if stage == "batch" else AstGrepCommand(
            tmp_path / "config.yml", [tmp_path / "source folder"], working_path=tmp_path,
        )
        command.execute(selected_paths=(tmp_path / "file name.py",)) if stage == "batch" else command.execute()

    assert len(captured) == 1
    arguments, options = captured[0]
    assert isinstance(arguments, list)
    assert arguments[0] == str(executable)
    assert options["shell"] is False
    assert "env" not in options
    if stage == "find":
        assert arguments[-2:] == ["file name.py", "-print0"]
    elif stage == "batch":
        assert options["input"] == "file name.py\0"
    else:
        assert arguments[-1] == "source folder"


@pytest.mark.parametrize("stage", ["find", "native"])
def test_real_process_preserves_literal_arguments_and_locale(
    tmp_path: Path, monkeypatch, stage: str,
) -> None:
    """Request: common subprocess execution -> literal raw and inherited locale reach real child processes."""
    literal = "quote'café\\(keep\\|nested\\)"
    probe = (
        "import json, os, pathlib, sys\n"
        "pathlib.Path('received.json').write_text(json.dumps({"
        "'arguments': sys.argv[1:], 'locale': os.environ.get('LC_ALL')}), encoding='utf-8')\n"
    )
    (tmp_path / "probe.py").write_text(probe, encoding="utf-8")
    (tmp_path / "scan").write_text(probe + "print('[]')\n", encoding="utf-8")
    monkeypatch.setenv("LC_ALL", "C")
    if stage == "find":
        FindCommand(FindBuilder(
            [tmp_path / "probe.py"], [f"name={literal}"], working_path=tmp_path, bin_path=Path(sys.executable),
        )).execute()
        expected = ["-type", "f", "-name", literal, "-print0"]
    else:
        AstGrepCommand(
            tmp_path / "config.yml", [], extra_args=[literal], working_path=tmp_path,
            ast_grep_bin_path=Path(sys.executable),
        ).execute()
        expected = ["--config", "config.yml", "--json=compact", "--include-metadata", literal]

    received = json.loads((tmp_path / "received.json").read_text(encoding="utf-8"))
    assert received == {"arguments": expected, "locale": "C"}


@pytest.mark.parametrize("name", [
    "source & folder", "source's folder", "space [1]",
    pytest.param("-source", marks=pytest.mark.detailed),
    pytest.param("!", marks=pytest.mark.detailed),
    pytest.param("(", marks=pytest.mark.detailed),
    pytest.param(")", marks=pytest.mark.detailed),
])
def test_find_literal_roots(tmp_path: Path, gnu_tools: None, name: str) -> None:
    """Request: fix find defects -> special root names are literal through real process execution."""
    source = _native_project(tmp_path, name)
    (source / "file name.js").write_text("foo(1);", encoding="utf-8")
    result = _command(tmp_path, source, ["name=*.js"]).execute()
    assert len(PreTransformer().parse_json(result.stdout)) == 1


@pytest.mark.parametrize("severity", ["info", pytest.param("error", marks=pytest.mark.detailed)])
@pytest.mark.parametrize("verbose", [None, pytest.param(3, marks=pytest.mark.detailed)])
def test_cli_find_combines_native_batches(tmp_path: Path, gnu_tools: None, monkeypatch, capsys, severity: str, verbose: int | None) -> None:
    """Request: fix find defects -> all xargs batches form one public Scan report."""
    source = tmp_path / "src"
    source.mkdir()
    rules = tmp_path / ".sag/.rules"
    rules.mkdir(parents=True)
    (tmp_path / ".sag/sgconfig.yml").write_text("ruleDirs: [.gen]\n", encoding="utf-8")
    (rules / "foo.yml").write_text(
        f'id: foo\nlanguage: JavaScript\nseverity: {severity}\nrule: {{pattern: "foo($A)"}}\n', encoding="utf-8",
    )
    settings = tmp_path / "sag-config.json"
    settings.write_text(json.dumps({"scan_paths": ["src"], "sgconfig_path": ".sag/sgconfig.yml", "find_opts": ["name=*.js"]}), encoding="utf-8")
    for index in range(110):
        (source / f"source_{index:03d}_padding_abcdefghijklmnopqrstuvwxyz_0123456789.js").write_text("foo(1);", encoding="utf-8")
    preparations: list[int] = []
    launches: list[str] = []
    prepare = RuleGenerator.prepare_rules
    run = subprocess.run

    def observe_prepare(generator, *args, **kwargs):
        preparations.append(1)
        return prepare(generator, *args, **kwargs)

    def observe_run(arguments, **kwargs):
        executable = arguments[0] if isinstance(arguments, list) else shlex.split(arguments)[0]
        launches.append(Path(executable).stem.lower())
        return run(arguments, **kwargs)

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(RuleGenerator, "prepare_rules", observe_prepare)
    monkeypatch.setattr(subprocess, "run", observe_run)
    options = ["--config", str(settings), "--json"]
    if verbose is not None:
        options.append(f"--verbose={verbose}")
    assert cli.main(options) == int(severity == "error")
    captured = capsys.readouterr()
    if verbose is None:
        assert captured.err == ""
    else:
        assert "Native inspection ->" in captured.err
        assert "Stage native -> returncode=" in captured.err
        assert "Command output (stdout)" in captured.err
    report = json.loads(captured.out)
    assert report["summary"] == {
        "findings": 110, "files": 110,
        "by_severity": {"error": 110 if severity == "error" else 0, "warning": 0,
                        "info": 110 if severity == "info" else 0, "hint": 0},
    }
    assert all(finding["rule_id"] == "foo" for finding in report["findings"])
    assert preparations == [1]
    assert launches == ["find", "xargs"]
    if verbose is not None:
        inspection = captured.err.split("Native inspection ->\n", 1)[1].split("Stage native ->", 1)[0]
        assert inspection.count("sg: summary|file:") > 1


@pytest.mark.parametrize(("options", "count"), [
    pytest.param([], 3, marks=pytest.mark.detailed), (["name=keep*.js"], 2),
    (["not", "name=skip.js"], 2),
    pytest.param(["not", "not", "name=skip.js"], 1, marks=pytest.mark.detailed), (["path=*/nested/*"], 1),
    ([r"regex=src/.*\.js"], 3), pytest.param([r"iregex=SRC/.*\.JS"], 3, marks=pytest.mark.detailed),
    (["mtime=+1"], 1), pytest.param(["mtime=-1"], 2, marks=pytest.mark.detailed),
    pytest.param(["mmin=+60"], 1, marks=pytest.mark.detailed),
    (["size=+20c"], 1), pytest.param(["size=-20c"], 2, marks=pytest.mark.detailed),
    pytest.param(["newermt=2000-01-01"], 3, marks=pytest.mark.detailed), (["newermt=2100-01-01"], 0),
    (["name=absent.js"], 0),
])
def test_real_find_predicates(tmp_path: Path, gnu_tools: None, options: list[str], count: int) -> None:
    """Request: fill find coverage gaps -> GNU predicates preserve values, order, and empty selections."""
    source = _native_project(tmp_path)
    old = source / "keep.js"
    old.write_text("foo(1); // " + "padding" * 8, encoding="utf-8")
    timestamp = time.time() - 2 * 24 * 60 * 60
    os.utime(old, (timestamp, timestamp))
    (source / "skip.js").write_text("foo(2);", encoding="utf-8")
    (source / "nested").mkdir()
    (source / "nested/keep2.js").write_text("foo(3);", encoding="utf-8")
    response = _command(tmp_path, source, options).execute()
    assert len(PreTransformer().parse_json(response.stdout)) == count


def test_real_find_literal_option_values(tmp_path: Path, gnu_tools: None) -> None:
    """Request: fix find quoting -> filenames and predicate values remain literal at process boundaries."""
    source = _native_project(tmp_path)
    name = "file & name.js"
    (source / name).write_text("foo(1);", encoding="utf-8")
    response = _command(tmp_path, source, [f"name={name}"]).execute()
    assert len(PreTransformer().parse_json(response.stdout)) == 1


@pytest.mark.parametrize(("separate", "expected"), [("0", 110), ("1", 220)])
def test_find_batches_use_the_cli_ast_split_setting(
    tmp_path: Path, gnu_tools: None, separate: str, expected: int, capsys,
) -> None:
    """Request: preserve find batching -> normalize every native array with the effective CLI toggle."""
    make_project(tmp_path)
    for index in range(110):
        (tmp_path / "source" / f"extra{index:03d}.js").write_text('const value = "TOKEN TOKEN";', encoding="utf-8")
    write_rules(tmp_path, [{
        "id": "batch", "language": "JavaScript", "files": ["source/extra*.js"],
        "rule": {"kind": "string", "regex": "TOKEN"},
    }])

    assert cli.main([
        "--config", str(tmp_path / "sag-config.json"), "--find", "name=extra*.js",
        "--separate", separate, "--json",
    ]) == 0

    output = capsys.readouterr()
    assert output.err == ""
    report = json.loads(output.out)
    assert report["summary"] == {
        "findings": expected, "files": 110,
        "by_severity": {"error": 0, "warning": 0, "info": 0, "hint": expected},
    }
    assert all(finding["rule_id"] == "batch" for finding in report["findings"])


@pytest.mark.parametrize("missing", [False, True])
def test_find_failure_is_not_zero_matches(tmp_path: Path, gnu_tools: None, missing: bool) -> None:
    """Request: fix find defects -> an invalid predicate or missing root is an explicit failure."""
    source = _native_project(tmp_path)
    (source / "file.js").write_text("foo(1);", encoding="utf-8")
    command = _command(tmp_path, tmp_path / "missing" if missing else source, [] if missing else ["mtime=invalid"])
    with pytest.raises(SaGrepExecutionError, match="find did not complete") as error:
        command.execute()
    assert error.value.returncode != 0
    assert error.value.stderr


@pytest.mark.parametrize("raw", [
    '[]\n[{"ruleId":"a"}]\n[{"ruleId":"b"}]\n',
    ' [{"ruleId":"a"}]\r\n[]\t[{"ruleId":"b"}] ',
])
def test_find_batch_arrays_preserve_order(raw: str) -> None:
    """Request: fix xargs batching -> empty arrays never discard later findings."""
    assert PreTransformer().parse_json(raw, multiple_arrays=True) == [{"ruleId": "a"}, {"ruleId": "b"}]
    with pytest.raises(SaGrepOutputParseError):
        PreTransformer().parse_json(raw)


@pytest.mark.parametrize("raw", ['[] garbage', '[] [', '[] {}', '[] [1]', '[] null', '[]\u00a0[]'])
def test_find_batch_output_rejects_invalid_tail(raw: str) -> None:
    """Request: fix batch parsing -> malformed later batches fail with the complete captured output."""
    with pytest.raises(SaGrepOutputParseError) as error:
        PreTransformer().parse_json(raw, multiple_arrays=True)
    assert error.value.raw_output == raw


@pytest.mark.parametrize("missing", ["find", "xargs"])
def test_find_requires_both_tools(tmp_path: Path, monkeypatch, missing: str) -> None:
    """Request: check find failures -> missing GNU stages produce a package error."""
    monkeypatch.setattr(shutil, "which", lambda name: None if name == missing else name)
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: subprocess.CompletedProcess(args, 0, "source.py\0", ""))
    with pytest.raises(SaGrepNotFoundError, match=f"GNU {missing}"):
        _command(tmp_path, tmp_path / "src", []).execute()


def test_empty_find_selection_does_not_launch_ast(tmp_path: Path, monkeypatch) -> None:
    """Request: fix empty selections -> no selected files never becomes a scan of the working directory."""
    monkeypatch.setattr(shutil, "which", lambda name: name)
    calls: list[list[str]] = []

    def run(arguments: list[str], **kwargs) -> subprocess.CompletedProcess[str]:
        calls.append(arguments)
        return subprocess.CompletedProcess(arguments, 0, "", "")

    monkeypatch.setattr(subprocess, "run", run)
    result = _command(tmp_path, tmp_path / "src", []).execute()
    assert result.stdout == ""
    assert len(calls) == 1
    assert calls[0][0] == "find"


@pytest.mark.parametrize(("returncode", "stderr", "accepted"), [
    (123, "", False),
    (123, "Error: 1 error(s) found in code.\nHelp: Scan succeeded and found error level diagnostics in the codebase.\n" * 2, True),
    (123, "Error: 1 error(s) found in code.\nHelp: Scan succeeded and found error level diagnostics in the codebase.\nError: invalid rule\n", False),
    (124, "Error: 1 error(s) found in code.\nHelp: Scan succeeded and found error level diagnostics in the codebase.\n", False),
])
def test_find_completion_does_not_hide_errors(tmp_path: Path, returncode: int, stderr: str, accepted: bool) -> None:
    """Request: fix batch completions -> accept diagnostic summaries but reject actual batch failures."""
    command = _command(tmp_path, tmp_path / "src", [])
    assert command._is_successful(subprocess.CompletedProcess([], returncode, "[]", stderr)) is accepted


def _selection_project(root: Path) -> Path:
    """Write deterministic source targets and mixed AST/Raw Scan rules."""
    for name in ("src/keep.py", "src/skip.js", "tests/keep.py"):
        path = root / name
        path.parent.mkdir(exist_ok=True)
        path.write_text("print(1)\n", encoding="utf-8")
    rules = root / ".sag" / ".rules"
    rules.mkdir(parents=True)
    (root / ".sag" / "sgconfig.yml").write_text("ruleDirs: [.gen]\n", encoding="utf-8")
    (rules / "rules.yml").write_text(
        'id: python\nlanguage: Python\nseverity: info\nrule: {pattern: "print($A)"}\n'
        '---\nid: text\nengine: raw\nseverity: info\npattern: "print("\n',
        encoding="utf-8",
    )
    settings = root / "sag-config.json"
    settings.write_text(json.dumps({"scan_paths": ["."], "sgconfig_path": ".sag/sgconfig.yml"}), encoding="utf-8")
    return settings


def _mode_arguments(mode: str) -> list[str]:
    if mode == "scan":
        return []
    if mode == "ast":
        return ["--run", "ast", "--lang", "Python", "--pattern", "print($A)"]
    return ["--run", "raw", "--pattern", "print("]


@pytest.mark.parametrize("mode", ["scan", "ast", "raw"])
@pytest.mark.parametrize("source", ["cli", "json-list", "json-object"])
@pytest.mark.parametrize(("predicates", "native_files", "text_files"), [
    pytest.param(["name=*.py"], {"src/keep.py", "tests/keep.py"}, {"src/keep.py", "tests/keep.py"}, id="name-match"),
    pytest.param(["name=absent.py"], set(), set(), id="name-no-match"),
    pytest.param(["name="], set(), set(), id="name-empty"),
    pytest.param(["path=*/src/*"], {"src/keep.py"}, {"src/keep.py", "src/skip.js"}, id="path-match"),
    pytest.param(["path=*/absent/*"], set(), set(), id="path-no-match"),
    pytest.param(["path="], set(), set(), id="path-empty"),
    pytest.param(["name=*.py", "path=*/src/*"], {"src/keep.py"}, {"src/keep.py"}, id="combined-match"),
    pytest.param(["name=*.py", "path=*/absent/*"], set(), set(), id="combined-no-match"),
    pytest.param(["name=*.py", "not", "path=*/src/*"], {"tests/keep.py"}, {"tests/keep.py"}, id="not-path"),
    pytest.param(["path=*/src/*", "not", "name=*.py"], set(), {"src/skip.js"}, id="not-name"),
    pytest.param(["name=keep.?y"], {"src/keep.py", "tests/keep.py"}, {"src/keep.py", "tests/keep.py"}, id="name-single-character"),
    pytest.param(["path=*/src/[ks]*"], {"src/keep.py"}, {"src/keep.py", "src/skip.js"}, id="path-character-class"),
    pytest.param(["name=*.py", "mtime=+1"], {"src/keep.py"}, {"src/keep.py"}, id="modified-days"),
    pytest.param(["name=*.py", "mmin=-60"], {"tests/keep.py"}, {"tests/keep.py"}, id="modified-minutes"),
    pytest.param(["name=*.py", "size=+40c"], {"src/keep.py"}, {"src/keep.py"}, id="size-larger"),
    pytest.param(["name=*.py", "size=-40c"], {"tests/keep.py"}, {"tests/keep.py"}, id="size-smaller"),
    pytest.param(["name=*.py", "newermt=2000-01-01"], {"src/keep.py", "tests/keep.py"}, {"src/keep.py", "tests/keep.py"}, id="modified-since-date"),
    pytest.param(["regex=.*[/]src[/].*[.]py"], {"src/keep.py"}, {"src/keep.py"}, id="simple-regex"),
    pytest.param(["iregex=.*[/]SRC[/].*[.]PY"], {"src/keep.py"}, {"src/keep.py"}, id="simple-case-insensitive-regex"),
])
def test_find_cli_selects_files_in_every_mode(
    tmp_path: Path, gnu_tools: None, monkeypatch, capsys, mode: str, source: str,
    predicates: list[str], native_files: set[str], text_files: set[str],
) -> None:
    """Request: common patterns on both OSes -> exact findings reflect each selection and branch."""
    settings = _selection_project(tmp_path)
    old = tmp_path / "src" / "keep.py"
    old.write_text("print(1)\n# " + "padding" * 10 + "\n", encoding="utf-8")
    timestamp = time.time() - 2 * 24 * 60 * 60
    os.utime(old, (timestamp, timestamp))
    values = json.loads(settings.read_text(encoding="utf-8"))
    if source == "cli":
        values["find_opts"] = ["name=never-selected"]
    elif source == "json-list":
        values["find_opts"] = predicates
    else:
        values["find_opts"] = {
            name: value if separator else None
            for name, separator, value in (predicate.partition("=") for predicate in predicates)
        }
    settings.write_text(json.dumps(values), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    options = [item for predicate in predicates for item in ("--find", predicate)] if source == "cli" else []

    assert cli.main(["--config", str(settings), *options, "--json", *_mode_arguments(mode)]) == 0

    output = capsys.readouterr()
    assert output.err == ""
    report = json.loads(output.out)
    findings = report["findings"]
    if mode == "scan":
        for rule_id, expected in (("python", native_files), ("text", text_files)):
            matched = [item["location"]["path"] for item in findings if item["rule_id"] == rule_id]
            assert len(matched) == len(expected)
            assert set(matched) == expected
        assert len(findings) == len(native_files) + len(text_files)
    else:
        expected = native_files if mode == "ast" else text_files
        matched = [item["location"]["path"] for item in findings]
        assert len(matched) == len(expected)
        assert set(matched) == expected
    if mode != "scan":
        assert not (tmp_path / ".sag" / ".gen").exists()


@pytest.mark.parametrize("mode", ["scan", "ast", "raw"])
@pytest.mark.parametrize("predicate", ["name", "path"])
def test_common_literal_names_preserve_exact_cli_results(
    tmp_path: Path, gnu_tools: None, monkeypatch, capsys, mode: str, predicate: str,
) -> None:
    """Request: common Windows/Linux patterns -> literal spaces survive selection and search."""
    filename = "space name.py"
    settings = _selection_project(tmp_path)
    target = tmp_path / "src" / filename
    target.write_text("print(1)\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    value = filename if predicate == "name" else f"*/src/{filename}"

    assert cli.main([
        "--config", str(settings), "--find", f"{predicate}={value}", "--json", *_mode_arguments(mode),
    ]) == 0

    output = capsys.readouterr()
    assert output.err == ""
    findings = json.loads(output.out)["findings"]
    assert len(findings) == (2 if mode == "scan" else 1)
    assert {finding["location"]["path"] for finding in findings} == {f"src/{filename}"}


@pytest.mark.parametrize("mode", ["scan", "ast", "raw"])
@pytest.mark.parametrize("source", ["cli", "json-list", "json-object"])
@pytest.mark.parametrize("predicate", ["name", "path"])
@pytest.mark.parametrize("with_following", [False, True])
def test_find_missing_predicate_value_fails_in_every_mode(
    tmp_path: Path, gnu_tools: None, monkeypatch, capsys, mode: str, source: str,
    predicate: str, with_following: bool,
) -> None:
    """Request: abnormal name/path cases per mode -> missing operands cannot produce empty success."""
    settings = _selection_project(tmp_path)
    values = json.loads(settings.read_text(encoding="utf-8"))
    other = "path=*/src/*" if predicate == "name" else "name=*.py"
    predicates = [predicate, other] if with_following else [predicate]
    if source == "json-list":
        values["find_opts"] = predicates
    elif source == "json-object":
        values["find_opts"] = {predicate: None}
        if with_following:
            name, value = other.split("=", 1)
            values["find_opts"][name] = value
    settings.write_text(json.dumps(values), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    options = [item for value in predicates for item in ("--find", value)] if source == "cli" else []

    assert cli.main(["--config", str(settings), *options, "--json", *_mode_arguments(mode)]) == 1

    output = capsys.readouterr()
    assert output.out == ""
    assert f"find option '{predicate}' requires a value" in output.err


@pytest.mark.parametrize("mode", ["scan", "ast", "raw"])
@pytest.mark.parametrize("source", ["cli", "json-list", "json-object"])
@pytest.mark.parametrize("predicates", [
    ["not"], ["name=*.py", "not"], ["path=*/src/*", "not"],
])
def test_find_trailing_not_fails_in_every_mode(
    tmp_path: Path, gnu_tools: None, monkeypatch, capsys, mode: str, source: str, predicates: list[str],
) -> None:
    """Request: abnormal name/path cases -> a trailing not cannot negate output instead of a predicate."""
    settings = _selection_project(tmp_path)
    if source != "cli":
        values = json.loads(settings.read_text(encoding="utf-8"))
        if source == "json-list":
            values["find_opts"] = predicates
        else:
            values["find_opts"] = {
                name: value if separator else None
                for name, separator, value in (predicate.partition("=") for predicate in predicates)
            }
        settings.write_text(json.dumps(values), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    options = [item for predicate in predicates for item in ("--find", predicate)] if source == "cli" else []

    assert cli.main(["--config", str(settings), *options, "--json", *_mode_arguments(mode)]) == 1

    output = capsys.readouterr()
    assert output.out == ""
    assert "find option 'not' requires a following predicate" in output.err


@pytest.mark.parametrize("mode", ["scan", "ast", "raw"])
@pytest.mark.parametrize(("predicate", "argument", "value"), [
    ("name=*.py", "-name", "*.py"),
    ("path=*/src/*", "-path", "*/src/*"),
])
@pytest.mark.parametrize(("stdout", "stderr", "returncode"), [
    ("", "rejected predicate", 7), ("", "", 7),
    ("not-null-delimited", "", 0), ("source.py\0\0", "", 0), ("\0", "", 0),
    ("", "unexpected diagnostic", 0),
    ("", "", 0),
])
def test_configured_find_contract_is_enforced_in_every_mode(
    tmp_path: Path, monkeypatch, capsys, mode: str, predicate: str, argument: str, value: str,
    stdout: str, stderr: str, returncode: int,
) -> None:
    """Request: reliable command boundary -> invalid output and nonzero exits never become no matches."""
    settings = _selection_project(tmp_path)
    probe = tmp_path / "probe.py"
    probe.write_text(
        "import json, pathlib, sys\n"
        "pathlib.Path(__file__).with_name('received.json').write_text(json.dumps(sys.argv[1:]))\n"
        f"sys.stdout.write({stdout!r})\nsys.stderr.write({stderr!r})\nsys.exit({returncode})\n",
        encoding="utf-8",
    )
    settings.write_text(json.dumps({
        "scan_paths": ["probe.py"], "sgconfig_path": ".sag/sgconfig.yml",
        "find_opts": [predicate], "find_bin_path": sys.executable,
        "ast_grep_bin_path": str(tmp_path / "must-not-start"),
    }), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    valid_empty = not stdout and not stderr and returncode == 0

    assert cli.main(["--config", str(settings), "--json", *_mode_arguments(mode)]) == (0 if valid_empty else 1)

    output = capsys.readouterr()
    assert json.loads((tmp_path / "received.json").read_text()) == ["-type", "f", argument, value, "-print0"]
    if valid_empty:
        assert output.err == ""
        assert json.loads(output.out)["summary"]["findings"] == 0
    else:
        assert output.out == ""
        assert str(Path(sys.executable)) in output.err
        if returncode or stderr:
            assert f"return code: {returncode}" in output.err
        else:
            assert "null-delimited" in output.err
        assert stderr in output.err


@pytest.mark.parametrize("mode", ["scan", "ast"])
def test_configured_ast_executable_does_not_fall_back(
    tmp_path: Path, monkeypatch, capsys, mode: str,
) -> None:
    """Request: exact native path -> an invalid explicit executable cannot fall back to PATH."""
    settings = _selection_project(tmp_path)
    missing = tmp_path / "missing-ast-grep"
    settings.write_text(json.dumps({
        "scan_paths": ["src"], "sgconfig_path": ".sag/sgconfig.yml", "ast_grep_bin_path": str(missing),
    }), encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    assert cli.main(["--config", str(settings), "--json", *_mode_arguments(mode)]) == 1

    output = capsys.readouterr()
    assert output.out == ""
    assert str(missing) in output.err


@pytest.mark.parametrize("mode", ["scan", "ast"])
@pytest.mark.parametrize("filtered", [False, True])
def test_configured_native_path_is_used_for_direct_and_batched_execution(
    tmp_path: Path, gnu_tools: None, monkeypatch, capsys, mode: str, filtered: bool,
) -> None:
    """Request: native executable selection -> an explicit valid path works without a PATH fallback."""
    settings = _selection_project(tmp_path)
    which = shutil.which
    executable = which("ast-grep")
    assert executable is not None
    values = json.loads(settings.read_text(encoding="utf-8"))
    values["ast_grep_bin_path"] = executable
    settings.write_text(json.dumps(values), encoding="utf-8")
    monkeypatch.setattr(shutil, "which", lambda name: None if name == "ast-grep" else which(name))
    monkeypatch.chdir(tmp_path)
    predicates = ["--find", "name=*.py"] if filtered else []

    assert cli.main(["--config", str(settings), "--json", *predicates, *_mode_arguments(mode)]) == 0

    output = capsys.readouterr()
    assert output.err == ""
    findings = json.loads(output.out)["findings"]
    native = [finding for finding in findings if mode == "ast" or finding["rule_id"] == "python"]
    assert {finding["location"]["path"] for finding in native} == {"src/keep.py", "tests/keep.py"}


@pytest.mark.parametrize(("kind", "expected"), [("call", {"src/keep.py", "tests/keep.py"}), ("string", set())])
def test_direct_ast_kind_supports_find_batches(
    tmp_path: Path, gnu_tools: None, monkeypatch, capsys, kind: str, expected: set[str],
) -> None:
    """Inline kind rules preserve matching and no-match completions in find batches."""
    settings = _selection_project(tmp_path)
    monkeypatch.chdir(tmp_path)

    assert cli.main([
        "--config", str(settings), "--find", "name=*.py", "--json",
        *_mode_arguments("ast"), "--kind", kind,
    ]) == 0

    output = capsys.readouterr()
    assert output.err == ""
    assert {finding["location"]["path"] for finding in json.loads(output.out)["findings"]} == expected


@pytest.mark.parametrize("configured", [False, True])
@pytest.mark.parametrize(("predicates", "expected"), [
    (["name=*.py"], {"src/keep.py", "tests/keep.py"}),
    (["path=*/src/*"], {"src/keep.py", "src/skip.js"}),
    (["name=*.py", "path=*/src/*"], {"src/keep.py"}),
    (["name=absent.py"], set()),
])
def test_real_find_returns_exact_selected_paths(
    tmp_path: Path, gnu_tools: None, predicates: list[str], expected: set[str], configured: bool,
) -> None:
    """Request: deterministic find matrix -> verify exact file selection with default and explicit tools."""
    _selection_project(tmp_path)
    executable = shutil.which("find")
    assert executable is not None
    builder = FindBuilder(
        [tmp_path], predicates, working_path=tmp_path, bin_path=Path(executable) if configured else None,
    )

    selected = FindCommand(builder).execute()

    assert {path.relative_to(tmp_path).as_posix() for path in selected} == expected


@pytest.mark.parametrize("mode", ["scan", "ast", "raw"])
def test_find_dry_run_identifies_configured_tools_without_launching(
    tmp_path: Path, monkeypatch, capsys, mode: str,
) -> None:
    """Request: configured previews -> show exact paths without resolving or executing them."""
    settings = _selection_project(tmp_path)
    find = tmp_path / "not-installed-find"
    native = tmp_path / "not-installed-ast"
    settings.write_text(json.dumps({
        "scan_paths": ["src"], "sgconfig_path": ".sag/sgconfig.yml",
        "find_bin_path": str(find), "ast_grep_bin_path": str(native), "find_opts": ["name=*.py"],
    }), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PATH", "")

    assert cli.main(["--config", str(settings), "--dry-run", "--write", "unused.json", *_mode_arguments(mode)]) == 0

    output = capsys.readouterr()
    assert output.err == ""
    assert str(find) in output.out
    if mode != "raw":
        assert str(native) in output.out
    assert not (tmp_path / "unused.json").exists()
    assert not (tmp_path / ".sag" / ".gen").exists()


def test_scan_find_restricts_annotation_sources_without_filtering_rules(
    tmp_path: Path, gnu_tools: None, monkeypatch, capsys,
) -> None:
    """Request: shared Scan selection -> YAML and Comment matches use selected files, not selected rule files."""
    settings = _selection_project(tmp_path)
    scan_rules = tmp_path / "src" / ".rules"
    scan_rules.mkdir()
    (scan_rules / "dynamic.yml").write_text(
        'dispatch:\n  language: Python\n  files: ["./keep.py", "../tests/keep.py"]\n  fire: "print"\n',
        encoding="utf-8",
    )
    for path in (tmp_path / "src" / "keep.py", tmp_path / "tests" / "keep.py"):
        path.write_text("# @fire: print\nprint(1)\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    assert cli.main([
        "--config", str(settings), "--find", "path=*/src/*", "--find", "name=*.py", "--json",
    ]) == 0

    output = capsys.readouterr()
    assert output.err == ""
    findings = json.loads(output.out)["findings"]
    annotations = [finding for finding in findings if "annotation" in finding]
    assert len(annotations) == 2
    assert {finding["location"]["path"] for finding in annotations} == {"src/keep.py"}
    assert any(finding["rule_id"] == "python" for finding in findings)


def test_direct_raw_find_uses_no_native_or_xargs(
    tmp_path: Path, gnu_tools: None, monkeypatch, capsys,
) -> None:
    """Request: keep Text in-process -> real selection and matching resolve only find."""
    settings = _selection_project(tmp_path)
    which = shutil.which
    resolved: list[str] = []

    def resolve(name: str) -> str | None:
        resolved.append(name)
        assert name not in {"ast-grep", "xargs"}
        return which(name)

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(shutil, "which", resolve)
    assert cli.main(["--config", str(settings), "--find", "name=*.py", "--json", *_mode_arguments("raw")]) == 0
    assert resolved == ["find"]
    assert json.loads(capsys.readouterr().out)["summary"]["files"] == 2


def test_direct_ast_40000_targets_use_one_selection_and_one_xargs(
    tmp_path: Path, gnu_tools: None, monkeypatch, capsys,
) -> None:
    """Request: 40,000-target batching -> one find/xargs invocation feeds every native batch."""
    probe = tmp_path / "probe.py"
    probe.write_text(
        "import pathlib, sys\n"
        "with pathlib.Path('find-count').open('a') as stream: stream.write('1\\n')\n"
        "sys.stdout.write(''.join(f'selected_{index:05d}.py\\0' for index in range(40000)))\n",
        encoding="utf-8",
    )
    (tmp_path / "run").write_text(
        "import json, pathlib, sys\n"
        "targets = sys.argv[sys.argv.index('--') + 1:]\n"
        "with pathlib.Path('batches.jsonl').open('a') as stream: stream.write(json.dumps(targets) + '\\n')\n"
        "print('[]')\n",
        encoding="utf-8",
    )
    settings = tmp_path / "sag-config.json"
    settings.write_text(json.dumps({
        "scan_paths": ["probe.py"], "find_opts": [],
        "find_bin_path": sys.executable, "ast_grep_bin_path": sys.executable,
    }), encoding="utf-8")
    launches: list[str] = []
    run = subprocess.run

    def observe(arguments, **kwargs):
        executable = arguments[0] if isinstance(arguments, list) else shlex.split(arguments)[0]
        launches.append(Path(executable).stem.lower())
        return run(arguments, **kwargs)

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(subprocess, "run", observe)
    assert cli.main(["--config", str(settings), "--json", *_mode_arguments("ast")]) == 0
    assert (tmp_path / "find-count").read_text().splitlines() == ["1"]
    assert launches.count("xargs") == 1
    assert len(launches) == 2
    batches = [json.loads(line) for line in (tmp_path / "batches.jsonl").read_text().splitlines()]
    assert len(batches) > 1
    assert sum(map(len, batches)) == 40000
    assert {target for batch in batches for target in batch} == {f"selected_{index:05d}.py" for index in range(40000)}
    assert json.loads(capsys.readouterr().out)["summary"]["findings"] == 0
    assert not (tmp_path / ".sag").exists()
