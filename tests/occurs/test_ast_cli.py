"""Exercise CLI output from permanent native AST occurrence YAML.

Run all: python -m pytest tests/occurs/test_ast_cli.py -q -m "detailed or not detailed"
Select cases: python -m pytest tests/occurs/test_ast_cli.py -q -k zero -m "detailed or not detailed"
"""

import json
from pathlib import Path

import pytest

from sagrep import cli
from tests.occurs.ast_support import install_ast_rules, install_ast_sources


@pytest.mark.parametrize(("case", "count"), [("positive", 2), ("zero", 1), ("rejected", 0), ("clean", 0)])
@pytest.mark.parametrize("output_format", ["text", "json"])
@pytest.mark.parametrize("file_output", [False, pytest.param(True, marks=pytest.mark.detailed)], ids=["stdout", "file"])
def test_ast_cli_occurrence_reports(occurs_project: Path, case: str, count: int, output_format: str, file_output: bool, capsys, monkeypatch: pytest.MonkeyPatch) -> None:
    install_ast_sources(occurs_project)
    install_ast_rules(occurs_project, "cli.yml")
    monkeypatch.chdir(occurs_project)
    args = ["--config", str(occurs_project / "sag-config.json"), "--rule-filter", f"^ast-cli-{case}$"]
    if output_format == "json":
        args.append("--json")
    output = occurs_project / "report.txt"
    if file_output:
        args += ["--write", str(output)]
    assert cli.main(args) == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    text = output.read_bytes().decode("utf-8") if file_output else captured.out
    assert text.endswith("\n") and not text.endswith("\n\n")
    if file_output:
        assert captured.out == ""
    if output_format == "json":
        report = json.loads(text)
        assert report["summary"] == {"findings": count, "files": int(case == "positive"),
                                     "by_severity": {"error": 0, "warning": count, "info": 0, "hint": 0}}
        if case == "positive":
            assert [finding["found_hint"] for finding in report["findings"]] == [
                {"occurs": {"pos": 1, "total": 2}}, {"occurs": {"pos": 2, "total": 2}},
            ]
        if case == "zero":
            assert report["findings"][0]["location"] is None
            assert "found_hint" not in report["findings"][0]
    elif count:
        assert "  Check native AST" in text
        headings = [line for line in text.splitlines() if line.startswith("[Warning]")]
        assert headings == (
            ["[Warning] ast-cli-positive (1/2)", "[Warning] ast-cli-positive (2/2)"]
            if case == "positive" else ["[Warning] ast-cli-zero"]
        )
        summary = {"positive": "2 findings in 1 file", "zero": "1 finding in 0 files"}[case]
        assert text.startswith("Result: PASSED (0 errors, ")
        assert f"\nSummary: {summary}\n" in text
        assert text.endswith("\n\n\nCompleted.\n")
        assert ("  at source/more.js:" in text) is (case == "positive")
    else:
        assert text == ("Result: PASSED (0 errors)\n\nFiltered: 1 rules\n\nSummary: 0 findings in 0 files\n"
                        "  Error: 0 / Warning: 0 / Info: 0 / Hint: 0\n\n---\nNo findings.\n\n\nCompleted.\n")
