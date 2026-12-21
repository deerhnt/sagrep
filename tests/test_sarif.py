"""Verify SARIF through sagrep's public command-line entry point."""

import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import shutil

import pytest

from sagrep import cli
from sagrep.output_build.models import Finding
from sagrep.output_build.report_builder import ReportBuilder
from sagrep.output_build.sarif_renderer import SarifRenderer
from sagrep.process.direct_run import DirectRun


PROJECT = Path(__file__).resolve().parents[1]
RAW_TARGET = "examples/basics/raw/source/example.txt"


def _copy_scan_example(tmp_path: Path, project: str) -> None:
    shutil.copytree(PROJECT / project, tmp_path / project, ignore=shutil.ignore_patterns(".gen"))


@pytest.mark.parametrize(("mode", "pattern", "target"), [
    ("ast", "print($A)", "examples/basics/ast/source/example.py"),
    ("raw", "TODO", RAW_TARGET),
])
def test_direct_sarif_reports_informational_matches(monkeypatch, capsys, mode, pattern, target):
    monkeypatch.chdir(PROJECT)
    assert cli.main([f"--{mode}", f"--pattern={pattern}", "--sarif", target]) == 0
    log = json.loads(capsys.readouterr().out)
    assert log["version"] == "2.1.0"
    run, = log["runs"]
    assert run["columnKind"] == "unicodeCodePoints"
    rule, = run["tool"]["driver"]["rules"]
    result, = run["results"]
    assert result == {
        "ruleId": f"sagrep/direct-{mode}", "ruleIndex": 0, "kind": "informational", "level": "none",
        "message": {"text": f"Triggered - {pattern}"},
        "locations": [{"physicalLocation": {
            "artifactLocation": {"uri": target, "uriBaseId": "WORKDIR"},
            "region": {"startLine": 1, "startColumn": 1, "endColumn": 1},
        }}],
    }
    assert rule == {"id": result["ruleId"]}
    assert run["originalUriBaseIds"] == {"WORKDIR": {"uri": PROJECT.as_uri() + "/"}}


@pytest.mark.parametrize(("example", "status", "rule_id", "level", "line", "column"), [
    ("raw", 0, "rules/no-todo", "warning", 1, 1),
    ("ast", 0, "rules/no-debug-print", "warning", 1, 1),
    ("comment", 0, "sagrep/scan", "warning", 1, 1),
    ("yaml", 1, "sagrep/scan", "error", 2, 5),
])
def test_scan_sarif_preserves_findings(tmp_path, monkeypatch, capsys, example, status, rule_id, level, line, column):
    project = f"examples/basics/{example}"
    _copy_scan_example(tmp_path, project)
    monkeypatch.chdir(tmp_path)
    assert cli.main(["--config", project, "--sarif"]) == status
    run, = json.loads(capsys.readouterr().out)["runs"]
    result, = run["results"]
    assert (result["ruleId"], result["ruleIndex"], result["kind"], result["level"]) == (rule_id, 0, "fail", level)
    physical = result["locations"][0]["physicalLocation"]
    assert physical["artifactLocation"]["uri"].startswith(f"examples/basics/{example}/source/")
    assert physical["region"] == {"startLine": line, "startColumn": column, "endColumn": column}


def test_empty_sarif_still_has_one_run(monkeypatch, capsys):
    monkeypatch.chdir(PROJECT)
    assert cli.main(["--raw", "--pattern=missing-token", "--sarif", RAW_TARGET]) == 0
    run, = json.loads(capsys.readouterr().out)["runs"]
    assert run["results"] == run["tool"]["driver"]["rules"] == []
    assert "originalUriBaseIds" not in run


def test_sarif_keeps_locationless_findings(tmp_path, monkeypatch, capsys):
    project = "examples/engines/raw"
    _copy_scan_example(tmp_path, project)
    monkeypatch.chdir(tmp_path)
    assert cli.main(["--config", project, "--rule-id=^string-zero$", "--sarif"]) == 1
    run, = json.loads(capsys.readouterr().out)["runs"]
    result, = run["results"]
    assert result["ruleId"] == "rules/string-zero"
    assert result["level"] == "error"
    assert result["locations"] == []
    assert "originalUriBaseIds" not in run


@pytest.mark.parametrize("json_option", ["--json", "--json=pretty", "-j", "-j=compact"])
@pytest.mark.parametrize("reverse", [False, True])
def test_sarif_conflicts_with_json(tmp_path, monkeypatch, capsys, json_option, reverse):
    monkeypatch.chdir(tmp_path)
    formats = [json_option, "--sarif"]
    if reverse:
        formats.reverse()
    with pytest.raises(SystemExit) as error:
        cli.main([*formats, "--output", "report.sarif"])
    assert error.value.code == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "not allowed with argument" in captured.err
    assert list(tmp_path.iterdir()) == []


def test_sarif_file_matches_stdout(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "a #%.txt").write_text("TODO", encoding="utf-8")
    args = ["--raw", "--pattern=TODO", "--verbose=3", "--sarif", "a #%.txt"]
    assert cli.main(args) == 0
    captured = capsys.readouterr()
    assert captured.err
    run, = json.loads(captured.out)["runs"]
    assert run["results"][0]["locations"][0]["physicalLocation"]["artifactLocation"]["uri"] == "a%20%23%25.txt"
    assert cli.main([*args, "--output", "report.data"]) == 0
    assert capsys.readouterr().out == ""
    data = (tmp_path / "report.data").read_bytes()
    assert data == captured.out.encode("utf-8")
    assert data.endswith(b"\n") and not data.endswith(b"\n\n")


@pytest.mark.parametrize("mode", ["ast", "raw"])
def test_sarif_columns_exclude_bom(tmp_path, monkeypatch, capsys, mode):
    monkeypatch.chdir(tmp_path)
    target = tmp_path / "日本.py"
    target.write_bytes('\ufeffprint("😀"); print("é")\r\nprint(1)\r\n'.encode("utf-8"))
    pattern = "print($A)" if mode == "ast" else "print"
    args = [f"--{mode}", f"--pattern={pattern}", target.name]
    assert cli.main([*args, "--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert [f["location"]["column"] for f in report["findings"]] == [2, 14, 1]
    assert cli.main([*args, "--sarif"]) == 0
    run, = json.loads(capsys.readouterr().out)["runs"]
    locations = [result["locations"][0]["physicalLocation"] for result in run["results"]]
    assert [loc["region"] for loc in locations] == [
        {"startLine": 1, "startColumn": 1, "endColumn": 1},
        {"startLine": 1, "startColumn": 13, "endColumn": 13},
        {"startLine": 2, "startColumn": 1, "endColumn": 1},
    ]
    assert locations[0]["artifactLocation"]["uri"] == "%E6%97%A5%E6%9C%AC.py"


def test_sarif_dry_run_preserves_existing_destination(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "source.txt").write_text("TODO", encoding="utf-8")
    destination = tmp_path / "report.sarif"
    destination.write_bytes(b"previous report")
    assert cli.main(["--raw", "--pattern=TODO", "source.txt", "--sarif", "--dry-run", "-o", str(destination)]) == 0
    assert capsys.readouterr().out.startswith("sagrep --run raw")
    assert destination.read_bytes() == b"previous report"


def test_sarif_write_failure_uses_existing_output_error(monkeypatch, capsys):
    monkeypatch.chdir(PROJECT)
    assert cli.main(["--raw", "--pattern=TODO", RAW_TARGET, "--sarif", "-o", "."]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "sagrep error:" in captured.err


def test_double_dash_keeps_sarif_as_literal_target(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "--sarif").write_text("TODO", encoding="utf-8")
    assert cli.main(["--raw", "--pattern=TODO", "--sarif", "--", "--sarif"]) == 0
    run, = json.loads(capsys.readouterr().out)["runs"]
    artifact = run["results"][0]["locations"][0]["physicalLocation"]["artifactLocation"]
    assert artifact["uri"] == "--sarif"


def test_sarif_preserves_rule_indexes_and_message_order(tmp_path):
    finding: Finding = {
        "rule_id": "sagrep/scan", "language": None, "severity": "error", "message": "Found {0}",
        "location": None, "search_hint": None, "matched_text": "", "source_excerpt": "",
    }
    report = ReportBuilder().build([
        finding,
        {**finding, "severity": "hint", "message": ""},
        {**finding, "rule_id": None, "severity": "info", "message": "Invalid \udcff"},
        {**finding, "rule_id": "a/%", "severity": "warning"},
    ])
    run, = json.loads(SarifRenderer(tmp_path, "1.2.3", None).render(report))["runs"]
    assert run["tool"]["driver"] == {
        "name": "sagrep", "version": "1.2.3",
        "rules": [
            {"id": "rules/sagrep%2Fscan", "name": "sagrep/scan"},
            {"id": "sagrep/scan"},
            {"id": "rules/a%2F%25", "name": "a/%"},
        ],
    }
    assert [(f["ruleIndex"], f["level"], f["message"]["text"]) for f in run["results"]] == [
        (0, "error", "Found {{0}}"), (0, "note", "Triggered."), (1, "note", "Invalid \ufffd"),
        (2, "warning", "Found {{0}}"),
    ]
    assert all(run["tool"]["driver"]["rules"][f["ruleIndex"]]["id"] == f["ruleId"] for f in run["results"])
    assert report["findings"][0]["message"] == "Found {0}"


@pytest.mark.parametrize(("path", "uri"), [
    (PurePosixPath("/work/a b.py"), "file:///work/a%20b.py"),
    (PureWindowsPath("D:/work/a b.py"), "file:///D:/work/a%20b.py"),
    (PureWindowsPath("//server/share/a b.py"), "file://server/share/a%20b.py"),
])
def test_sarif_absolute_artifact_uri(tmp_path, path, uri):
    if isinstance(path, PureWindowsPath) != (os.name == "nt"):
        pytest.skip("The artifact uses the other platform's path syntax")
    finding: Finding = {
        "rule_id": None, "language": None, "severity": "info", "message": "Match",
        "location": {"kind": "match", "path": path.as_posix(), "line": 2, "column": 1, "byte_offset": 1},
        "search_hint": None, "matched_text": "", "source_excerpt": "",
    }
    run, = json.loads(SarifRenderer(tmp_path, "1.2.3", "raw").render(ReportBuilder().build([finding])))["runs"]
    assert run["results"][0]["locations"][0]["physicalLocation"]["artifactLocation"] == {"uri": uri}
    assert "originalUriBaseIds" not in run


def test_sarif_resolves_parent_relative_artifact(tmp_path, monkeypatch, capsys):
    (tmp_path / "source.txt").write_text("  TODO", encoding="utf-8")
    working_path = tmp_path / "subdir"
    working_path.mkdir()
    monkeypatch.chdir(working_path)
    assert cli.main(["--raw", "--pattern=TODO", "../source.txt", "--sarif"]) == 0
    run, = json.loads(capsys.readouterr().out)["runs"]
    artifact = run["results"][0]["locations"][0]["physicalLocation"]["artifactLocation"]
    assert artifact == {"uri": "../source.txt", "uriBaseId": "WORKDIR"}


def test_sarif_reports_source_removed_before_bom_read(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    source = tmp_path / "source.txt"
    source.write_text("  TODO", encoding="utf-8")
    run_raw = DirectRun.run_raw

    def run_then_remove(self, *args, **kwargs):
        report = run_raw(self, *args, **kwargs)
        source.unlink()
        return report

    monkeypatch.setattr(DirectRun, "run_raw", run_then_remove)
    assert cli.main(["--raw", "--pattern=TODO", source.name, "--sarif", "-o", "report.sarif"]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "sagrep error:" in captured.err and source.name in captured.err
    assert not (tmp_path / "report.sarif").exists()
