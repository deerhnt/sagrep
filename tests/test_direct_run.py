"""Exercise the approved direct AST/Raw CLI against real files and engines.

Run: python -m pytest tests/test_direct_run.py -q
Select Text cases: python -m pytest tests/test_direct_run.py -q -k text
"""

import json
from pathlib import Path

import pytest

from sagrep import cli
from sagrep.arguments import CliArgumentParser
from sagrep.shared.types import JsonObject


def test_bare_run_matches_explicit_ast(tmp_path: Path, monkeypatch, capsys) -> None:
    (tmp_path / "calls.js").write_text("emit(1);", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    reports = []
    for run in ("--run", "--run=ast", "-R", "-R=ast", "--ast"):
        assert cli.main([run, "--pattern=emit($A)", "calls.js", "--json"]) == 0
        reports.append(json.loads(capsys.readouterr().out))
    assert reports == [reports[0]] * len(reports)


@pytest.mark.parametrize("mode", [("--raw",), ("-R", "raw"), ("--run=raw", "--raw")])
@pytest.mark.parametrize("json_option, expected", [("-j", "compact"), ("-j=pretty", "pretty")])
def test_raw_aliases_preserve_paths_and_json_format(mode, json_option, expected) -> None:
    args, forwarded, rule = CliArgumentParser().parse([*mode, "-e", "a.b", json_option, "source.txt", "--", "-j"])
    assert args.run == "raw"
    assert args.json == expected
    assert args.paths == ["source.txt", "-j"]
    assert forwarded == []
    assert rule is not None and rule.is_regex and rule.search_value == "a.b"


@pytest.mark.parametrize(
    "options", [("--ast", "--raw"), ("--run=ast", "--raw"), ("--raw", "-R"), ("-R=raw", "--ast"),
                ("--run=raw", "--run=ast")],
)
def test_direct_run_rejects_conflicting_engines(options, capsys) -> None:
    with pytest.raises(SystemExit) as error:
        CliArgumentParser().parse([*options, "-p", "needle"])
    assert error.value.code == 2
    assert "conflicting Direct Run engines" in capsys.readouterr().err


@pytest.mark.parametrize(("options", "expected"), [
    (["-p", "foo($A)", "-l", "JavaScript"], ["foo(1)", "foo(2)"]),
    (["--pattern", "const value = foo($A);", "--selector", "call_expression", "--lang", "JavaScript"], ["foo(1)", "foo(2)"]),
    (["-k", "call_expression", "-l", "JavaScript"], ["foo(1)", "foo(2)"]),
    (["--kind", "call_expression", "--pattern", "foo(1)", "--lang", "JavaScript"], ["foo(1)"]),
])
def test_direct_ast_match_options(options: list[str], expected: list[str], tmp_path: Path, monkeypatch, capsys) -> None:
    (tmp_path / "calls.js").write_text("const result = foo(1); foo(2);", encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    assert cli.main(["--run=ast", *options, "calls.js", "--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert sorted(item["matched_text"] for item in report["findings"]) == expected


@pytest.mark.parametrize("language_option", [[], ["--lang=auto"]])
def test_auto_language_searches_mixed_directory(language_option: list[str], tmp_path: Path, monkeypatch, capsys) -> None:
    (tmp_path / "calls.js").write_text("emit(1);\nother(2);", encoding="utf-8")
    (tmp_path / "calls.py").write_text("emit(1)\nother(2)", encoding="utf-8")
    (tmp_path / "calls.txt").write_text("emit(1)", encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    assert cli.main(["--run=ast", *language_option, "--pattern=emit($A)", "--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["summary"]["files"] == 2
    assert sorted((item["language"], item["matched_text"]) for item in report["findings"]) == [
        ("JavaScript", "emit(1)"), ("Python", "emit(1)"),
    ]


def test_auto_language_dry_run_defers_detection(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PATH", "")

    assert cli.main(["--run=ast", "--pattern=emit($A)", "--find=name=*.js", "--dry-run"]) == 0
    preview = capsys.readouterr().out
    assert "--lang" not in preview
    assert "ast-grep run" in preview


def test_auto_language_batches_long_target_lists_without_find(tmp_path: Path, monkeypatch, capsys) -> None:
    for index in range(220):
        name = f"calls-{index:03d}-{'x' * 108}.js"
        (tmp_path / name).write_text("emit(1);", encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    assert cli.main(["--run=ast", "--pattern=emit($A)", "--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["summary"]["findings"] == report["summary"]["files"] == 220


def test_ast_rejects_regex(capsys):
    with pytest.raises(SystemExit) as error:
        cli.main(["--run=ast", "--pattern=emit($A)", "--regex=1"])
    assert error.value.code == 2
    assert "--regex is only available with --run raw" in capsys.readouterr().err


def _source(root: Path) -> Path:
    """Write a Unicode/CRLF fixture without creating sagrep settings."""
    source = root / "src" / "main.js"
    source.parent.mkdir()
    source.write_bytes("const é = foo(1);\r\nfoo(2);\r\n".encode("utf-8"))
    return source


@pytest.mark.parametrize("auto", [False, True])
@pytest.mark.parametrize(("language", "file_name", "source"), [
    ("Php", "sample.php", "<?php\nemit(1);\n"),
    ("Elixir", "sample.ex", "emit(1)\n"),
])
def test_required_ast_languages(language: str, file_name: str, source: str, auto: bool, tmp_path: Path, monkeypatch, capsys) -> None:
    (tmp_path / file_name).write_text(source, encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    language_option = [] if auto else [f"--lang={language}"]
    assert cli.main(["--run=ast", *language_option, "--pattern=emit($A)", file_name, "--json"]) == 0
    output = capsys.readouterr()
    assert output.err == ""
    finding, = json.loads(output.out)["findings"]
    assert finding["language"] == language
    assert finding["matched_text"] == "emit(1)"


@pytest.mark.parametrize("engine", ["ast", "raw", "regex"])
def test_direct_search_without_settings(tmp_path: Path, monkeypatch, capsys, engine: str) -> None:
    """Request: implement Run plan -> direct engines work without JSON or managed rules."""
    source = _source(tmp_path)
    before = source.read_bytes()
    monkeypatch.chdir(tmp_path)
    expression = "foo($A)" if engine == "ast" else r"(?i)FOO\([0-9]+\)" if engine == "regex" else "foo"
    search_options = ["--lang", "JavaScript"] if engine == "ast" else []
    assert cli.main(["--run", "raw" if engine == "regex" else engine, "--regex" if engine == "regex" else "--pattern", expression, *search_options, "src", "--json"]) == 0
    observed = capsys.readouterr()
    assert observed.err == ""
    report = json.loads(observed.out)
    assert report["summary"] == {"findings": 2, "files": 1,
                                 "by_severity": {"error": 0, "warning": 0, "info": 2, "hint": 0}}
    first = report["findings"][0]
    assert first["rule_id"] is None
    assert first["search_hint"] == {"expression": expression, "regex": engine == "regex"}
    assert first["language"] == ("JavaScript" if engine == "ast" else "raw")
    assert first["location"] == {"kind": "match", "path": "src/main.js", "line": 1, "column": 11, "byte_offset": 11}
    assert source.read_bytes() == before
    assert not (tmp_path / ".sag").exists()


@pytest.mark.parametrize("options", [
    ["--run"], ["--run", "unknown"], ["--run", "regex"],
    ["--run", "ast", "--pattern", "foo", "--lang="], ["--run", "ast", "--lang", "JavaScript"],
    ["--run=ast", "--run-pattern=foo"], ["--run=raw", "--run-regex=foo"],
    ["--run=raw", "--pattern=foo", "--lang=auto"], ["--lang=auto"],
    ["--run", "ast", "--lang", "JavaScript", "--regex", "foo"],
    ["--run", "raw"], ["--run", "raw", "--pattern="], ["--run", "raw", "--regex="],
    ["--run", "raw", "--regex", "["], ["--run", "raw", "--regex", "(?z)foo"],
    ["--run", "raw", "--pattern", "foo", "--regex", "foo"],
    ["--run", "raw", "--pattern", "foo", "--lang", "JavaScript"],
    ["--run", "raw", "--regex", "foo", "--lang", "JavaScript"],
    ["--run", "raw", "--pattern", "foo", "--find", "name=*.js", "--strictness", "ast"],
    ["--run", "raw", "--pattern", "foo", "--rule-filter", "foo"],
    ["--run", "ast", "--lang", "JavaScript", "--pattern", "foo", "--rewrite", "bar"],
    ["--run", "ast", "--lang", "JavaScript", "--pattern", "foo", "--no-ignore"],
    ["--pattern", "foo"], ["--lang", "JavaScript"], ["--regex", "foo"],
    ["--kind", "call_expression"], ["--selector", "call_expression"],
    ["--run=raw", "--pattern=foo", "--kind=call_expression"],
    ["--run=raw", "--pattern=foo", "--selector=call_expression"],
    ["--run=ast", "--kind="], ["--run=ast", "--kind=call_expression", "--selector=identifier"],
    ["--run=ast", "--pattern=foo", "--selector="], ["--run=ast", "--pattern=foo", "--run-lang=JavaScript"],
])
def test_direct_invalid_arguments_are_syntax_errors(options: list[str], capsys) -> None:
    """Request: implement Run plan -> reject missing/invalid engine conditions before execution."""
    with pytest.raises(SystemExit) as error:
        cli.main(options)
    assert error.value.code == 2
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize(("mode", "pattern", "count"), [
    ("raw", "a.b", 1), ("regex", "a.b", 2),
    ("regex", "(?i)needle", 2), ("regex", r"(?im)^needle\r?$", 2),
    ("regex", "(?s)start.*end", 1), ("regex", "(?=needle)", 1),
    ("raw", "-flag", 1),
])
def test_raw_conditions_reuse_existing_semantics(tmp_path: Path, monkeypatch, capsys, mode: str, pattern: str, count: int) -> None:
    """Request: fewer Run controls -> inline regex modifiers preserve Raw matching semantics."""
    source = tmp_path / "data.json"
    source.write_bytes(b"a.b axb\r\nNEEDLE\r\nneedle\r\nstart\r\nend\r\n-flag\r\n")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PATH", "")
    assert cli.main(["--run", "raw", f"{'--regex' if mode == 'regex' else '--pattern'}={pattern}", "data.json", "--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["summary"]["findings"] == count
    assert all(finding["rule_id"] is None and finding["language"] == "raw" for finding in report["findings"])
    assert all(finding["search_hint"] == {"expression": pattern, "regex": mode == "regex"} for finding in report["findings"])


def test_direct_settings_only_consume_relevant_keys(tmp_path: Path, monkeypatch, capsys) -> None:
    """Request: implement Run plan -> CLI targets replace settings paths and unused Scan keys are ignored."""
    _source(tmp_path)
    settings_dir = tmp_path / "config"
    settings_dir.mkdir()
    settings = settings_dir / "sag-config.json"
    settings.write_text(json.dumps({
        "scan_paths": ["../src"], "filter": "[", "find_opts": None,
        "env_path": [], "rules_dir": {}, "append_rules_paths": ["missing"],
    }), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert cli.main(["--run", "raw", "--pattern", "foo", "--config", str(settings), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["summary"]["findings"] == 2
    other = tmp_path / "other.txt"
    other.write_text("foo", encoding="utf-8")
    assert cli.main(["--run", "raw", "--pattern", "foo", "--config", str(settings), "other.txt", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["summary"]["findings"] == 1


def test_raw_ignores_implicit_settings_and_literal_path_globs(tmp_path: Path, monkeypatch, capsys) -> None:
    """Request: implement Run plan -> ignore implicit settings and treat brackets/leading hyphens as paths."""
    (tmp_path / "sag-config.json").write_text("invalid JSON", encoding="utf-8")
    directory = tmp_path / "-src[1]"
    directory.mkdir()
    (directory / "sample.txt").write_text("needle", encoding="utf-8")
    (tmp_path / "-src1").mkdir()
    (tmp_path / "-src1" / "other.txt").write_text("needle needle", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert cli.main(["--run", "raw", "--pattern", "needle", "--json", "--", "-src[1]"]) == 0
    assert json.loads(capsys.readouterr().out)["summary"] == {
        "findings": 1, "files": 1, "by_severity": {"error": 0, "warning": 0, "info": 1, "hint": 0},
    }


@pytest.mark.parametrize("engine", ["ast", "raw", "regex"])
def test_direct_dry_run_does_not_search(tmp_path: Path, monkeypatch, capsys, engine: str) -> None:
    """Request: implement Run plan -> retain command-only dry run without engines, source reads, or writes."""
    import builtins
    import os

    source = _source(tmp_path)
    before = source.read_bytes()
    original_open = builtins.open

    def guarded_open(path, *args, **kwargs):
        if str(path) == str(source):
            raise AssertionError("dry run read a source file")
        return original_open(path, *args, **kwargs)

    def forbidden_scandir(*args, **kwargs):
        raise AssertionError("dry run enumerated a directory")

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PATH", "")
    monkeypatch.setattr(builtins, "open", guarded_open)
    monkeypatch.setattr(os, "scandir", forbidden_scandir)
    options = ["--lang", "JavaScript"] if engine == "ast" else []
    assert cli.main(["--run", "raw" if engine == "regex" else engine, "--regex" if engine == "regex" else "--pattern", "foo", *options, "src", "--dry-run", "--write", "report.json"]) == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    assert "foo" in captured.out and "src" in captured.out and captured.out.count("\n") == 1
    assert source.read_bytes() == before
    assert not (tmp_path / "report.json").exists()


@pytest.mark.parametrize("engine", ["ast", "raw", "regex"])
@pytest.mark.parametrize("flag", ["--no-rules-generation", "--no-annotations"])
def test_protected_flags_keep_direct_results_unchanged(tmp_path: Path, monkeypatch, capsys, engine: str, flag: str) -> None:
    """Request: preserve both protected flags -> accepted with identical direct reports."""
    _source(tmp_path)
    monkeypatch.chdir(tmp_path)
    expression = "foo($A)" if engine == "ast" else "foo"
    options = ["--run", "raw" if engine == "regex" else engine, "--regex" if engine == "regex" else "--pattern", expression, "src", "--json"]
    if engine == "ast":
        options += ["--lang", "JavaScript"]
    assert cli.main(options) == 0
    baseline = capsys.readouterr().out
    assert cli.main([*options, flag]) == 0
    assert capsys.readouterr().out == baseline
    assert not (tmp_path / ".sag").exists()


@pytest.mark.parametrize("engine", ["ast", "raw"])
@pytest.mark.parametrize("name", ["-data[1].json", "café space [1].json", " leading.json"])
def test_direct_json_and_literal_option_like_paths(tmp_path: Path, monkeypatch, capsys, engine: str, name: str) -> None:
    """Request: literal paths and native Json remain independent of Annotation language support."""
    source = tmp_path / name
    source.write_text('{"name":"needle"}', encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    options = ["--run", "raw" if engine == "regex" else engine, "--regex" if engine == "regex" else "--pattern", '"needle"', "--json"]
    if engine == "ast":
        options += ["--lang", "Json"]
    assert cli.main([*options, "--", source.name]) == 0
    observed = capsys.readouterr()
    assert observed.err == ""
    assert json.loads(observed.out)["summary"]["findings"] == 1


@pytest.mark.parametrize("settings", ["missing.json", "invalid.json", "bad-values.json"])
def test_explicit_direct_settings_errors_are_reported(tmp_path: Path, monkeypatch, capsys, settings: str) -> None:
    """Request: optional JSON -> explicit missing/malformed/consumed-value errors remain failures."""
    (tmp_path / "invalid.json").write_text("[", encoding="utf-8")
    (tmp_path / "bad-values.json").write_text('{"use_gitignore":"false"}', encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert cli.main(["--run", "raw", "--pattern", "needle", "--config", settings]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "sagrep error:" in captured.err


@pytest.mark.parametrize("engine", ["ast", "raw"])
def test_missing_direct_target_is_not_zero_matches(tmp_path: Path, monkeypatch, capsys, engine: str) -> None:
    """Request: missing explicit targets -> fail before searching instead of an empty report."""
    monkeypatch.chdir(tmp_path)
    options = ["--run", "raw" if engine == "regex" else engine, "--regex" if engine == "regex" else "--pattern", "needle", "missing.txt"]
    if engine == "ast":
        options += ["--lang", "JavaScript"]
    assert cli.main(options) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "search target" in captured.err


def test_raw_defaults_to_cwd_and_deduplicates_roots(tmp_path: Path, monkeypatch, capsys) -> None:
    """Request: cwd fallback and overlapping literal targets -> preserve Text deduplication and single read."""
    import builtins

    source = _source(tmp_path)
    original_open = builtins.open
    reads: list[str] = []

    def counted_open(path, *args, **kwargs):
        if str(path) == str(source):
            reads.append(str(path))
        return original_open(path, *args, **kwargs)

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(builtins, "open", counted_open)
    options = ["--run", "raw", "--pattern", "foo", "--json"]
    assert cli.main(options) == 0
    baseline = capsys.readouterr().out
    reads.clear()
    assert cli.main([*options, "src", str(source), "src"]) == 0
    assert capsys.readouterr().out == baseline
    assert reads == [str(source)]
    assert cli.main(["--run", "raw", "--pattern", "absent", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["summary"]["findings"] == 0


@pytest.mark.parametrize("output_option", ["--output", "-o", "--write"])
def test_raw_invalid_utf8_positions_can_be_written_as_json(tmp_path: Path, monkeypatch, capsys, output_option: str) -> None:
    """Request: preserve invalid-UTF8 Text positions -> write valid UTF-8 JSON with escaped source bytes."""
    (tmp_path / "source.txt").write_bytes(b"\xff needle\r\n")
    monkeypatch.chdir(tmp_path)
    assert cli.main(["--run", "raw", "--pattern", "needle", "source.txt", "--json", output_option, "report.json"]) == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    assert captured.out == ""
    report = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    assert report["findings"][0]["location"] == {"kind": "match", "path": "source.txt", "line": 1, "column": 3, "byte_offset": 2}


@pytest.mark.parametrize("engine", ["ast", "raw", "regex"])
def test_direct_verbose_keeps_reports_identical(tmp_path: Path, monkeypatch, capsys, engine: str) -> None:
    """Request: direct diagnostics -> preserve reports across levels and raw-output choices."""
    _source(tmp_path)
    monkeypatch.chdir(tmp_path)
    options = ["--run", "raw" if engine == "regex" else engine, "--regex" if engine == "regex" else "--pattern", "foo($A)" if engine == "ast" else "foo", "src", "--json"]
    if engine == "ast":
        options += ["--lang", "JavaScript"]
    assert cli.main(options) == 0
    baseline = capsys.readouterr().out
    for level in (1, 2, 3):
        assert cli.main([*options, f"--verbose={level}", "--log-output", "none"]) == 0
        captured = capsys.readouterr()
        assert captured.out == baseline
        execution_engine = "ast" if engine == "ast" else "raw"
        assert f"Stage direct.{execution_engine}" in captured.err


def test_raw_verbose_counts_unmatched_target_files(tmp_path: Path, monkeypatch, capsys) -> None:
    """Request: measured direct target counts -> include selected files that have no matches."""
    _source(tmp_path)
    (tmp_path / "src" / "clean.txt").write_text("absent", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert cli.main(["--run", "raw", "--pattern", "foo", "src", "--verbose", "--json"]) == 0
    captured = capsys.readouterr()
    assert "Stage source_selection -> candidates=2, selected=2, excluded=0" in captured.err
    assert json.loads(captured.out)["summary"] == {
        "findings": 2, "files": 1, "by_severity": {"error": 0, "warning": 0, "info": 2, "hint": 0},
    }


def test_ast_missing_native_executable_is_reported(tmp_path: Path, monkeypatch, capsys) -> None:
    """Request: native dependency boundary -> AST fails clearly while Text remains usable."""
    _source(tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PATH", "")
    assert cli.main(["--run", "ast", "--lang", "JavaScript", "--pattern", "foo($A)", "src"]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "executable not found" in captured.err


def test_raw_read_error_is_reported(tmp_path: Path, monkeypatch, capsys) -> None:
    """Request: direct read failures -> propagate an I/O error instead of a zero-match report."""
    import builtins

    source = _source(tmp_path)
    original_open = builtins.open

    def guarded_open(path, *args, **kwargs):
        if str(path) == str(source):
            raise PermissionError("direct fixture read denied")
        return original_open(path, *args, **kwargs)

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(builtins, "open", guarded_open)
    assert cli.main(["--run", "raw", "--pattern", "foo", "src"]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "direct fixture read denied" in captured.err


@pytest.mark.parametrize("engine", ["ast", "auto", "raw"])
@pytest.mark.parametrize("ignore", [True, False])
def test_direct_nested_ignore_and_explicit_file_policy(tmp_path: Path, monkeypatch, capsys, engine: str, ignore: bool) -> None:
    """Request: detailed Run tests -> preserve nested negation and each engine's explicit-file policy."""
    (tmp_path / ".git").mkdir()
    nested = tmp_path / "src" / "nested"
    nested.mkdir(parents=True)
    (tmp_path / ".gitignore").write_text("ignored.js\n", encoding="utf-8")
    (nested / ".gitignore").write_text("*.js\n!keep.js\n", encoding="utf-8")
    for name in ("src/main.js", "src/ignored.js", "src/nested/skip.js", "src/nested/keep.js"):
        (tmp_path / name).write_text("foo(1);", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    options = ["--run", "raw" if engine == "raw" else "ast", "--pattern",
               "foo" if engine == "raw" else "foo($A)", "--json", f"--gitignore={int(ignore)}"]
    if engine == "ast":
        options += ["--lang", "JavaScript"]
    assert cli.main([*options, "src"]) == 0
    paths = {finding["location"]["path"] for finding in json.loads(capsys.readouterr().out)["findings"]}
    expected = {"src/main.js", "src/nested/keep.js"}
    if not ignore:
        expected |= {"src/ignored.js", "src/nested/skip.js"}
    assert paths == expected
    status = cli.main([*options, "src/ignored.js"])
    assert status == 0
    assert json.loads(capsys.readouterr().out)["summary"]["findings"] == (0 if engine == "raw" and ignore else 1)


@pytest.mark.parametrize("engine", ["ast", "raw"])
def test_direct_paths_from_other_working_directory(tmp_path: Path, monkeypatch, capsys, engine: str) -> None:
    """Request: relative coordinates -> settings targets keep their base when invocation cwd changes."""
    _source(tmp_path)
    (tmp_path / "sag-config.json").write_text('{"scan_paths":["src"]}', encoding="utf-8")
    invocation = tmp_path / "invocation"
    invocation.mkdir()
    monkeypatch.chdir(invocation)
    options = ["--run", "raw" if engine == "regex" else engine, "--regex" if engine == "regex" else "--pattern", "foo($A)" if engine == "ast" else "foo", "--config", "../sag-config.json", "--json"]
    if engine == "ast":
        options += ["--lang", "JavaScript"]
    assert cli.main(options) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["summary"]["findings"] == 2
    assert report["findings"][0]["location"] == {"kind": "match", "path": "../src/main.js", "line": 1, "column": 11, "byte_offset": 11}


def test_ast_option_like_pattern_is_a_value(tmp_path: Path, monkeypatch, capsys) -> None:
    """Request: option-like values -> retain the pattern through native argument parsing."""
    _source(tmp_path)
    monkeypatch.chdir(tmp_path)
    assert cli.main(["--run", "ast", "--lang", "JavaScript", "--pattern=-flag", "src", "--json"]) == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    assert json.loads(captured.out)["summary"]["findings"] == 0


@pytest.mark.parametrize("mode", ["raw", "regex"])
def test_raw_dry_run_preview_preserves_option_like_condition(tmp_path: Path, monkeypatch, capsys, mode: str) -> None:
    """Request: equivalent Text preview -> option-like conditions survive command reconstruction."""
    import shlex

    source = tmp_path / "source.txt"
    source.write_text("-flag", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert cli.main(["--run", "raw", f"{'--regex' if mode == 'regex' else '--pattern'}=-flag", str(source), "--dry-run"]) == 0
    command = shlex.split(capsys.readouterr().out)
    assert cli.main(["--json", *command[1:]]) == 0
    assert json.loads(capsys.readouterr().out)["summary"]["findings"] == 1


@pytest.mark.parametrize(("values", "overrides", "expected"), [
    ({}, False, ()),
    ({"filter": "["}, False, ("filter",)),
    ({"scan_paths": 42, "use_gitignore": "invalid", "filter": "["}, True,
     ("filter", "scan_paths", "use_gitignore")),
])
def test_direct_ignored_settings_report_only_unused_explicit_keys(tmp_path: Path, values: JsonObject, overrides: bool, expected: tuple[str, ...]) -> None:
    """Request: resolve Run omissions -> ignored diagnostics reflect explicit unused JSON values."""
    from sagrep.config_rule.config_loader import ConfigLoader

    settings = tmp_path / "settings.json"
    settings.write_text(json.dumps(values), encoding="utf-8")
    result = ConfigLoader().load_direct_run(
        str(settings), paths=[str(tmp_path)] if overrides else [], working_path=tmp_path,
        use_gitignore=False if overrides else None,
    )
    assert result.ignored_settings == expected


@pytest.mark.parametrize("engine", ["ast", "raw"])
@pytest.mark.parametrize("path_first", [True, False])
def test_direct_interspersed_options_preserve_literal_paths(tmp_path: Path, monkeypatch, capsys, engine: str, path_first: bool) -> None:
    """Request: simplify Run parsing -> keep paths before options and option-like paths after the separator."""
    (tmp_path / "first.js").write_text("foo(1);", encoding="utf-8")
    (tmp_path / "--run.js").write_text("foo(2);", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    options = ["--run", "raw" if engine == "regex" else engine, "--regex" if engine == "regex" else "--pattern", "foo($A)" if engine == "ast" else "foo", "--json"]
    if engine == "ast":
        options += ["--lang", "JavaScript"]
    arguments = ["first.js", *options] if path_first else [*options, "first.js"]
    assert cli.main([*arguments, "--", "--run.js"]) == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    assert json.loads(captured.out)["summary"] == {
        "findings": 2, "files": 2, "by_severity": {"error": 0, "warning": 0, "info": 2, "hint": 0},
    }


def test_scan_native_forwarding_survives_cli_parse_simplification(tmp_path: Path, monkeypatch, capsys) -> None:
    """Request: simplify Run structure -> preserve restricted native Scan forwarding."""
    import shlex

    (tmp_path / ".sag" / ".rules").mkdir(parents=True)
    (tmp_path / "settings.json").write_text("{}", encoding="utf-8")
    (tmp_path / "sgconfig.yml").write_text("ruleDirs: [.sag/.gen]\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert cli.main(["--no-ignore", "vcs", "--config", "settings.json", "--strictness", "signature", "--dry-run"]) == 0
    command = shlex.split(capsys.readouterr().out)
    assert command[command.index("--no-ignore") + 1] == "vcs"
    assert command[command.index("--strictness") + 1] == "signature"


@pytest.mark.parametrize("engine", ["ast", "raw"])
def test_direct_json_flags_and_unlimited_output(tmp_path: Path, monkeypatch, capsys, engine: str) -> None:
    """Request: recheck omissions -> protected JSON names remain accepted and direct limits take effect."""
    source = _source(tmp_path)
    settings = tmp_path / "settings.json"
    settings.write_text(json.dumps({
        "scan_paths": ["src"], "no_rules_gen": True, "no_annotations": True,
        "output_text_max": 0, "output_lines_max": -1,
    }), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    options = ["--run", "raw" if engine == "regex" else engine, "--regex" if engine == "regex" else "--pattern", "foo($A)" if engine == "ast" else "foo", "--config", "settings.json", "--json=pretty"]
    if engine == "ast":
        options += ["--lang", "JavaScript"]
    assert cli.main(options) == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    assert '\n  "summary"' in captured.out
    findings = json.loads(captured.out)["findings"]
    assert findings[0]["matched_text"] == ("foo(1)" if engine == "ast" else "foo")
    expected_excerpt = source.read_bytes().split(b"\n")[0].decode("utf-8")
    assert findings[0]["source_excerpt"] == (expected_excerpt if engine == "ast" else expected_excerpt.rstrip("\r"))
    assert not (tmp_path / ".sag").exists()


@pytest.mark.parametrize("key", ["output_text_max", "output_lines_max"])
@pytest.mark.parametrize("value", [None, True, "10", []])
def test_direct_invalid_consumed_limits_fail(tmp_path: Path, monkeypatch, capsys, key: str, value) -> None:
    """Request: recheck Run omissions -> consumed limits reject null, bool, string, and array values."""
    settings = tmp_path / "settings.json"
    settings.write_text(json.dumps({key: value}), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert cli.main(["--run", "raw", "--pattern", "foo", "--config", "settings.json"]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert f"{key} must be an integer" in captured.err


@pytest.mark.parametrize("engine", ["ast", "raw"])
def test_direct_configured_limits_preserve_hints_and_coordinates(tmp_path: Path, monkeypatch, capsys, engine: str) -> None:
    """Request: recheck direct output -> limits shorten text without changing hints or positions."""
    _source(tmp_path)
    (tmp_path / "settings.json").write_text('{"output_text_max":5,"output_lines_max":6}', encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    expression = "foo($A)" if engine == "ast" else "foo(1)"
    options = ["--run", "raw" if engine == "regex" else engine, "--regex" if engine == "regex" else "--pattern", expression, "--config", "settings.json", "src", "--json"]
    if engine == "ast":
        options += ["--lang", "JavaScript"]
    assert cli.main(options) == 0
    finding = json.loads(capsys.readouterr().out)["findings"][0]
    assert finding["matched_text"] == "f ..."
    assert finding["source_excerpt"] == "co ..."
    assert finding["search_hint"] == {"expression": expression, "regex": False}
    assert finding["location"]["column"] == 11
    assert finding["location"]["byte_offset"] == 11


def test_help_describes_run_options(capsys) -> None:
    """Request: add run-regex -> help exposes four Run options and two engines."""
    import re

    with pytest.raises(SystemExit) as error:
        cli.main(["--help"])
    assert error.value.code == 0
    help_text = capsys.readouterr().out
    assert set(re.findall(r"--run(?:-[a-z]+)?", help_text)) == {"--run"}
    assert re.search(r"-p(?: PATTERN)?, --pattern PATTERN\s+Direct Run only", help_text)
    assert re.search(r"-e(?: EXPRESSION)?, --regex EXPRESSION\s+For --raw only", help_text)
    assert re.search(r"-o(?: FILE)?, --output FILE\s+Write the report", help_text)
    assert "--write" not in help_text
    assert re.search(r"-l(?: LANG)?, --lang LANG\s+For --ast only", help_text)
    assert re.search(r"--selector KIND\s+For --ast only", help_text)
    assert re.search(r"-k(?: KIND)?, --kind KIND\s+For --ast only", help_text)


def test_ast_kind_preserves_source_and_reports_matching_node(tmp_path: Path, monkeypatch, capsys) -> None:
    """Match a node using an inline kind rule without writing project files."""
    source = _source(tmp_path)
    original = source.read_bytes()
    monkeypatch.chdir(tmp_path)
    expression = "foo(1)"
    assert cli.main([
        "--run", "ast", "--lang", "JavaScript", "--pattern", expression,
        "--kind", "call_expression", "src", "--json",
    ]) == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    report = json.loads(captured.out)
    assert report["summary"] == {"findings": 1, "files": 1,
                                 "by_severity": {"error": 0, "warning": 0, "info": 1, "hint": 0}}
    finding = report["findings"][0]
    assert finding["matched_text"] == "foo(1)"
    assert finding["rule_id"] is None
    assert finding["search_hint"] == {"expression": expression, "regex": False}
    assert finding["location"] == {"kind": "match", "path": "src/main.js", "line": 1, "column": 11, "byte_offset": 11}
    assert source.read_bytes() == original
    assert not (tmp_path / ".sag").exists()



@pytest.mark.parametrize("kind_options", [[], ["--kind", "call_expression"]])
def test_direct_ast_reports_invalid_native_project_config(tmp_path: Path, monkeypatch, capsys, kind_options: list[str]) -> None:
    """Direct AST uses the discovered native project configuration."""
    _source(tmp_path)
    native_config = tmp_path / "sgconfig.yml"
    native_config.write_text("invalid: [", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    options = ["--run", "ast", "--lang", "JavaScript", "--pattern", "foo($A)", "src", "--json"]
    assert cli.main([*options, *kind_options]) == 1
    captured = capsys.readouterr()
    assert "configuration" in captured.err.lower()
    assert native_config.read_text(encoding="utf-8") == "invalid: ["
