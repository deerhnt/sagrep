"""Verify occurrence report meaning and exit codes through the actual CLI.

Run all: python -m pytest tests/occurs/test_cli_results.py -q -m "detailed or not detailed"
Select cases: python -m pytest tests/occurs/test_cli_results.py -q -k zero -m "detailed or not detailed"
"""

import json
from pathlib import Path

import pytest

from sagrep import cli
from sagrep.shared.types import JsonObject
from tests.occurs.support import write_rules


@pytest.mark.parametrize("route", ["ast", "string"])
@pytest.mark.parametrize("output_format", ["text", pytest.param("json", marks=pytest.mark.detailed)])
@pytest.mark.parametrize(("pattern", "occurs_count", "expected"), [
    pytest.param("TOKEN", 3, 3, id="positive"),
    pytest.param("TOKEN", None, 3, id="no-occurs"),
    pytest.param("ABSENT", 0, 1, id="accepted-zero"),
    pytest.param("TOKEN", 1, 0, id="rejected-positive"),
    pytest.param("ABSENT", None, 0, id="clean"),
])
def test_cli_reports_findings_instead_of_raw_match_status(
    occurs_project: Path, route: str, output_format: str, pattern: str,
    occurs_count: int | None, expected: int, capsys: pytest.CaptureFixture[str],
) -> None:
    """Warning diagnostics retain accepted zero results without failing the report."""
    document: JsonObject = {"id": "check", "files": ["source/*.js"], "message": "Check", "severity": "warning"}
    if occurs_count is not None:
        document["occurs"] = {"eq": occurs_count}
    if route == "ast":
        document.update({"language": "JavaScript", "rule": {"kind": "string", "regex": pattern}})
    else:
        document.update({"engine": "text", "pattern": pattern})
    write_rules(occurs_project, [document])

    options = ["--json"] if output_format == "json" else []
    assert cli.main(["--config", str(occurs_project / "sag-config.json"), *options]) == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    if output_format == "json":
        report = json.loads(captured.out)
        assert report["summary"]["findings"] == expected
        assert report["result"] == "passed"
        assert report["fix_required"] == 0
        assert report["warnings"] == expected
        assert len(report["findings"]) == expected
        assert all(finding["rule_id"] == "check" and "has_occurs" not in finding
                   for finding in report["findings"])
        if occurs_count and expected:
            assert [finding["found_hint"] for finding in report["findings"]] == [
                {"occurs": {"pos": number, "total": expected}}
                for number in range(1, expected + 1)
            ]
        else:
            assert all("found_hint" not in finding for finding in report["findings"])
        if occurs_count == 0:
            assert report["findings"][0]["location"] is None
    elif expected:
        assert "  Check" in captured.out
        headers = [line for line in captured.out.splitlines() if line.startswith("[Warning]")]
        assert headers == (
            [f"[Warning] check ({number}/{expected})" for number in range(1, expected + 1)]
            if occurs_count else ["[Warning] check"] * expected
        )
        assert captured.out.startswith("Result: PASSED (0 errors, ")
        assert f"\nSummary: {expected} " in captured.out
        assert captured.out.endswith("\n\n\nCompleted.\n")
        assert ("Found " in captured.out) is (occurs_count is not None)
        assert ("  at" in captured.out) is (pattern == "TOKEN")
    else:
        assert captured.out == ("Result: PASSED (0 errors)\n\nSummary: 0 findings in 0 files\n"
                                "  Error: 0 / Warning: 0 / Info: 0 / Hint: 0\n\n---\nNo findings.\n\n\nCompleted.\n")


def test_invalid_occurs_is_a_cli_error(occurs_project: Path, capsys) -> None:
    write_rules(occurs_project, [{"id": "invalid", "engine": "text", "pattern": "TOKEN", "occurs": {"eq": True}}])
    assert cli.main(["--config", str(occurs_project / "sag-config.json"), "--json"]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "sagrep error:" in captured.err
    assert "cases.yml" in captured.err
    assert "non-negative integer" in captured.err


@pytest.mark.parametrize("disabled", [
    {"search_hint": False}, {"found_hint": False},
    {"search_hint": False, "found_hint": False},
    {"matched_text": False}, {"source_excerpt": False},
    {"search_hint": False, "found_hint": False, "matched_text": False, "source_excerpt": False},
])
@pytest.mark.parametrize("output_format", ["--json", "--json=pretty"])
def test_scan_json_output_settings_omit_only_disabled_fields(
    occurs_project: Path, capsys, disabled, output_format: str,
) -> None:
    write_rules(occurs_project, [{
        "id": "check", "engine": "text", "pattern": "TOKEN", "files": ["source/*.js"],
        "severity": "warning", "occurs": {"eq": 3},
    }])
    settings_path = occurs_project / "sag-config.json"
    settings = json.loads(settings_path.read_text(encoding="utf-8"))
    settings["json_output"] = disabled
    settings_path.write_text(json.dumps(settings), encoding="utf-8")

    assert cli.main(["--config", str(settings_path), output_format]) == 0
    output = json.loads(capsys.readouterr().out)
    assert len(output["findings"]) == 3
    fields = ("search_hint", "found_hint", "matched_text", "source_excerpt")
    for index, finding in enumerate(output["findings"], 1):
        assert all((field in finding) == (field not in disabled) for field in fields)
        if "found_hint" in finding:
            assert finding["found_hint"] == {"occurs": {"pos": index, "total": 3}}
