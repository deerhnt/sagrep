"""Verify occurrence decisions across filtering, splitting, and generated reuse.

Run: python -m pytest tests/occurs/test_execution_modes.py -q
Select cases: python -m pytest tests/occurs/test_execution_modes.py -q -k reuse
"""

from dataclasses import replace
from pathlib import Path
import re

import pytest

from sagrep.shared.types import JsonObject
from tests.occurs.support import make_runner, write_rules


def _document(route: str, condition: dict[str, int]) -> JsonObject:
    document: JsonObject = {"id": "selected", "files": ["source/*.js"], "occurs": condition, "message": "Check"}
    if route == "ast":
        document.update({"language": "JavaScript", "rule": {"kind": "string", "regex": "TOKEN"}})
    else:
        document.update({"engine": "text", "pattern": "TOKEN"})
    return document


@pytest.mark.parametrize("route", ["ast", "string"])
@pytest.mark.parametrize(("bound", "expected"), [(0, (0, 0, 1)), (3, (3, 0, 0))])
def test_generation_disabled_reuses_conditions_after_source_changes(occurs_project: Path, route: str, bound: int, expected: tuple[int, ...]) -> None:
    """Repeated scans must recompute counts while leaving generated YAML intact."""
    write_rules(occurs_project, [_document(route, {"eq": bound})])
    runner = make_runner(occurs_project)
    assert runner.run()["summary"]["findings"] == expected[0]
    generated = {path: path.read_bytes() for path in (occurs_project / ".gen").rglob("*.yml")}
    runner.config = replace(runner.config, no_rules_gen=True)
    (occurs_project / "source" / "first.js").write_text('const first = "clean";\n', encoding="utf-8")
    assert runner.run()["summary"]["findings"] == expected[1]
    (occurs_project / "source" / "second.js").write_text('const second = "clean";\n', encoding="utf-8")
    report = runner.run()
    assert report["summary"]["findings"] == expected[2]
    assert all(finding["location"] is None for finding in report["findings"])
    assert {path: path.read_bytes() for path in generated} == generated


@pytest.mark.parametrize(("separate", "count"), [(True, 3), (False, 2)])
def test_ast_counts_after_configured_splitting(occurs_project: Path, separate: bool, count: int) -> None:
    """With splitting disabled, count native string nodes rather than regex pieces."""
    write_rules(occurs_project, [_document("ast", {"eq": count})])
    runner = make_runner(occurs_project)
    runner.config = replace(runner.config, separate=separate)
    report = runner.run()
    assert report["summary"] == {
        "findings": count, "files": 2,
        "by_severity": {"error": 0, "warning": 0, "info": 0, "hint": count},
    }
    assert all(f"Found {count} matches" in finding["message"] for finding in report["findings"])


@pytest.mark.parametrize("route", ["ast", "string"])
def test_rule_filter_does_not_emit_unselected_zero_findings(occurs_project: Path, route: str) -> None:
    selected = _document(route, {"eq": 0})
    excluded = {**selected, "id": "excluded"}
    if route == "ast":
        selected["rule"] = excluded["rule"] = {"kind": "string", "regex": "ABSENT"}
    else:
        selected["pattern"] = excluded["pattern"] = "ABSENT"
    write_rules(occurs_project, [selected, excluded])
    runner = make_runner(occurs_project)
    runner.config = replace(runner.config, rule_filter_ids=[re.compile("^selected$")])
    report = runner.run()
    assert [finding["rule_id"] for finding in report["findings"]] == ["selected"]
    assert report["findings"][0]["location"] is None


@pytest.mark.parametrize("route", ["ast", "string"])
def test_empty_target_scope_emits_one_accepted_zero(occurs_project: Path, route: str) -> None:
    document = _document(route, {"lte": 0})
    document["files"] = ["source/absent/*.js"]
    write_rules(occurs_project, [document])
    report = make_runner(occurs_project).run()
    assert report["summary"] == {
        "findings": 1, "files": 0,
        "by_severity": {"error": 1, "warning": 0, "info": 0, "hint": 0},
    }
    assert report["findings"][0]["location"] is None
    assert report["findings"][0]["message"] == "Check (Found 0 matches; Condition: <= 0)"


@pytest.mark.parametrize("route", ["ast", "string"])
def test_occurrence_counts_keep_original_unicode_crlf_positions(occurs_project: Path, route: str) -> None:
    """Count both pieces without deriving coordinates from shortened excerpts."""
    raw = '// é😀\r\n\tconst first = "dayTOKEN TOKEN";\r\n'.encode("utf-8")
    (occurs_project / "source" / "first.js").write_bytes(raw)
    document = _document(route, {"eq": 2})
    document["files"] = ["source/first.js"]
    write_rules(occurs_project, [document])
    report = make_runner(occurs_project).run()
    findings = report["findings"]
    assert len(findings) == 2
    starts = [raw.index(b"TOKEN"), raw.index(b"TOKEN", raw.index(b"TOKEN") + 1)]
    for finding, start in zip(findings, starts, strict=True):
        prefix = raw[:start].decode("utf-8")
        assert finding["location"] == {"kind": "match", "path": "source/first.js", "line": 2,
                                      "column": len(prefix.rsplit("\n", 1)[-1]) + 1, "byte_offset": start}
        assert finding["matched_text"] == "TOKEN"
