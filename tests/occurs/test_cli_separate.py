"""Verify the Scan AST splitting override and its CLI boundaries.

Run: python -m pytest tests/occurs/test_cli_separate.py -q
Select native counts: python -m pytest tests/occurs/test_cli_separate.py -q -k native
"""

import json
from pathlib import Path

import pytest

from sagrep import cli
from sagrep.config_rule.config_loader import ConfigLoader
from tests.occurs.ast_support import install_ast_rules, install_ast_sources
from tests.occurs.support import write_rules


@pytest.mark.parametrize(("arguments", "expected"), [
    ([], None), (["--separate", "0"], 0), (["--separate", "1"], 1),
    (["--separate=0"], 0), (["--separate=1"], 1),
    (["--separate", "0", "--separate", "1"], 1),
    (["--separate=1", "--separate=0"], 0),
])
def test_parser_preserves_explicit_separate_values(arguments: list[str], expected: int | None) -> None:
    """Request: implement --separate -> omission stays distinct from an explicit zero."""
    assert cli.build_arg_parser().parse_args(arguments).separate == expected


@pytest.mark.parametrize("arguments", [
    ["--separate"], ["--separate", "2"], ["--separate=-1"],
    ["--separate=true"], ["--separate="], ["--separate", "source"],
])
def test_invalid_separate_values_are_argument_errors(arguments: list[str], capsys) -> None:
    """Request: require 0/1 -> reject invalid input before attempting settings loading."""
    with pytest.raises(SystemExit) as error:
        cli.main(["--config", "does-not-exist.json", *arguments])
    assert error.value.code == 2
    output = capsys.readouterr()
    assert "argument --separate:" in output.err
    assert output.out == ""


@pytest.mark.parametrize(("values", "arguments", "expected"), [
    ({}, [], True), ({"separate": True}, [], True), ({"separate": False}, [], False),
    ({"separate": False}, ["--separate", "1"], True),
    ({"separate": True}, ["--separate", "0"], False),
    ({}, ["--separate=0"], False),
    ({"separate": False}, ["--separate=0", "--separate=1"], True),
])
def test_separate_precedence_uses_the_existing_config_merge(
    tmp_path: Path, values: dict[str, bool], arguments: list[str], expected: bool,
) -> None:
    """Request: reuse JSON separate -> explicit CLI values override JSON, then built-in defaults."""
    settings = tmp_path / "settings.json"
    settings.write_text(json.dumps({"env_path": str(tmp_path), **values}), encoding="utf-8")

    config = ConfigLoader().load(str(settings), args=cli.build_arg_parser().parse_args(arguments))

    assert config.separate is expected


@pytest.mark.parametrize("engine", ["ast", "text"])
@pytest.mark.parametrize("value", ["0", "1"])
@pytest.mark.parametrize("dryrun", [False, True])
def test_run_rejects_the_scan_only_separate_option(engine: str, value: str, dryrun: bool, capsys) -> None:
    """Request: keep Run unsupported -> reject explicit values before reading a missing config."""
    arguments = ["--run", engine, "--run-pattern", "token", "--config", "missing.json", "--separate", value]
    if engine == "ast":
        arguments.extend(["--run-lang", "JavaScript"])
    if dryrun:
        arguments.append("--dry-run")

    with pytest.raises(SystemExit) as error:
        cli.main(arguments)

    assert error.value.code == 2
    output = capsys.readouterr()
    assert "--separate is only available in Scan" in output.err
    assert output.out == ""


@pytest.mark.parametrize(("options", "message"), [
    (["--unexpected"], "unsupported direct-search arguments: --unexpected"),
    (["--find", "mtime=1", "--strictness", "ast"], "--strictness is only available in Scan"),
    (["--rule-filter", "token"], "--rule-filter is only available in Scan"),
    (["--strictness", "ast"], "--strictness is only available in Scan"),
])
def test_run_validation_keeps_the_existing_first_error(options: list[str], message: str, capsys) -> None:
    """Request: preserve validation contracts -> existing Run restrictions keep their precedence."""
    with pytest.raises(SystemExit) as error:
        cli.main(["--run", "text", "--separate", "0", *options])
    assert error.value.code == 2
    assert message in capsys.readouterr().err


@pytest.mark.parametrize("value", ["0", "1"])
@pytest.mark.parametrize(("rule_id", "unsplit", "split"), [
    ("ast-auto-split", 0, 3), ("ast-node-count", 2, 0),
    ("ast-explicit-split", 0, 3), ("ast-unsplit-pattern", 3, 3),
])
def test_cli_separate_controls_real_native_occurrence_counts(
    occurs_project: Path, value: str, rule_id: str, unsplit: int, split: int, capsys,
) -> None:
    """Request: CLI split selection -> actual native results determine occurs and exit status."""
    install_ast_sources(occurs_project)
    install_ast_rules(occurs_project, "splitting.yml")
    expected = split if value == "1" else unsplit

    status = cli.main([
        "--config", str(occurs_project / "sag-config.json"), "--separate", value,
        "--rule-filter", f"^{rule_id}$", "--json",
    ])

    output = capsys.readouterr()
    report = json.loads(output.out)
    assert output.err == ""
    assert status == 0
    assert report["summary"]["findings"] == expected
    assert all(finding["rule_id"] == rule_id for finding in report["findings"])
    if rule_id == "ast-auto-split" and expected:
        assert [finding["matched_text"] for finding in report["findings"]] == ["TOKEN", "TOKEN", '"TOKEN"']


def test_cli_separate_reuses_generated_native_rules(occurs_project: Path, capsys) -> None:
    """Request: preserve generated reuse -> changing normalization needs no native-rule rewrite."""
    install_ast_sources(occurs_project)
    install_ast_rules(occurs_project, "splitting.yml")
    base = ["--config", str(occurs_project / "sag-config.json"), "--rule-filter", "^ast-auto-split$", "--json"]
    assert cli.main([*base, "--separate", "0"]) == 0
    assert json.loads(capsys.readouterr().out)["summary"]["findings"] == 0
    generated = {path: path.read_bytes() for path in (occurs_project / ".gen").rglob("*.yml")}

    assert cli.main([*base, "--separate", "1", "--no-rules-generation"]) == 0

    assert json.loads(capsys.readouterr().out)["summary"]["findings"] == 3
    assert generated
    assert {path: path.read_bytes() for path in generated} == generated


@pytest.mark.parametrize("json_separate", [None, False])
def test_omitted_cli_separate_preserves_the_real_scan_default(
    occurs_project: Path, json_separate: bool | None, capsys,
) -> None:
    """Request: preserve defaults -> omission matches the effective JSON or built-in value."""
    install_ast_sources(occurs_project)
    install_ast_rules(occurs_project, "splitting.yml")
    settings = occurs_project / "sag-config.json"
    if json_separate is not None:
        config = json.loads(settings.read_text(encoding="utf-8"))
        config["separate"] = json_separate
        settings.write_text(json.dumps(config), encoding="utf-8")
    base = ["--config", str(settings), "--rule-filter", "^ast-auto-split$", "--json"]

    status = cli.main(base)
    original = json.loads(capsys.readouterr().out)
    explicit = "0" if json_separate is False else "1"

    assert cli.main([*base, "--separate", explicit]) == status
    assert json.loads(capsys.readouterr().out) == original
    assert original["summary"]["findings"] == (0 if json_separate is False else 3)


@pytest.mark.parametrize("value", ["0", "1"])
def test_cli_separate_leaves_text_and_both_annotation_counts_unchanged(
    occurs_project: Path, value: str, capsys,
) -> None:
    """Request: AST-only toggle -> retain the independent Text/YAML/Comment result routes."""
    install_ast_sources(occurs_project)
    install_ast_rules(occurs_project, "splitting.yml")
    path = occurs_project / "source" / "chunks.js"
    path.write_bytes(b"// @fire(=3): TOKEN\n" + path.read_bytes())
    write_rules(occurs_project, [{
        "id": "text-control", "engine": "text", "pattern": "TOKEN", "files": ["source/chunks.js"],
    }])
    write_rules(occurs_project, [{"dispatch": {
        "language": "JavaScript", "files": ["./chunks.js"], "fire(=3)": "TOKEN",
    }}], scan=True)
    settings = occurs_project / "sag-config.json"
    config = json.loads(settings.read_text(encoding="utf-8"))
    config["no_annotations"] = False
    settings.write_text(json.dumps(config), encoding="utf-8")

    assert cli.main([
        "--config", str(settings), "--separate", value, "--json",
        "--rule-filter", "^(ast-auto-split|text-control)$;@fire",
    ]) == 1

    report = json.loads(capsys.readouterr().out)
    assert sum(finding["rule_id"] == "text-control" for finding in report["findings"]) == 4
    dynamic = [finding for finding in report["findings"] if finding["rule_id"] is None]
    assert [finding["matched_text"] for finding in dynamic] == ["TOKEN"] * 6
    assert sum(finding["rule_id"] == "ast-auto-split" for finding in report["findings"]) == (3 if value == "1" else 0)


def test_separate_dry_run_reports_configuration_without_forwarding(occurs_project: Path, capsys) -> None:
    """Request: command-only dry run -> show the effective toggle without forwarding or generating."""
    destination = occurs_project / "unused-report.json"
    assert cli.main([
        "--config", str(occurs_project / "sag-config.json"), "--separate=0", "--dry-run", "--verbose=1",
        "--write", str(destination),
    ]) == 0

    output = capsys.readouterr()
    assert output.out.startswith("ast-grep scan ")
    assert "--separate" not in output.out
    assert "separate=0" in output.err
    assert not (occurs_project / ".gen").exists()
    assert not destination.exists()


@pytest.mark.parametrize("value", ["0", "1"])
def test_separate_uses_the_existing_text_file_renderer(occurs_project: Path, value: str, capsys) -> None:
    """Request: preserve supported output -> the toggle also works with default Text file reports."""
    install_ast_sources(occurs_project)
    install_ast_rules(occurs_project, "splitting.yml")
    destination = occurs_project / "report.txt"

    status = cli.main([
        "--config", str(occurs_project / "sag-config.json"), "--separate", value,
        "--rule-filter", "^ast-auto-split$", "--write", str(destination),
    ])

    assert capsys.readouterr().out == ""
    assert status == 0
    report = destination.read_text(encoding="utf-8")
    assert ("No findings" if value == "0" else "3 findings") in report
