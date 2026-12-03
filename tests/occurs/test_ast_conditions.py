"""Verify individual native AST conditions at each count boundary.

Run all: python -m pytest tests/occurs/test_ast_conditions.py -q -m "detailed or not detailed"
Select cases: python -m pytest tests/occurs/test_ast_conditions.py -q -k scan -m "detailed or not detailed"
"""

import pytest

from sagrep.output_build.models import Report
from tests.occurs.ast_support import AST_FIXTURES, ast_entries, install_ast_rules
from tests.occurs.support import accepted_counts, make_project, make_runner


@pytest.fixture(scope="module", params=[
    pytest.param((scan, count), marks=pytest.mark.detailed if scan else ())
    for scan in (False, True) for count in range(5)
],
                ids=[f'{"scan" if scan else "common"}-count-{count}' for scan in (False, True) for count in range(5)])
def ast_condition_report(request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory) -> tuple[Report, int]:
    """Scan all native declarations once per source count and discovery scope."""
    scan, count = request.param
    root = tmp_path_factory.mktemp("ast-condition")
    make_project(root)
    installed = install_ast_rules(root, "conditions.yml", scan=scan)
    assert installed.read_bytes() == (AST_FIXTURES / "rules" / "conditions.yml").read_bytes()
    source = "\n".join(f"emit({value});" for value in range(count))
    source += '\nconst decoy = "emit(99)";\n// emit(100);\n'
    (root / "source" / "calls.js").write_text(source, encoding="utf-8")
    return make_runner(root).run(), count


def test_ast_condition_boundary(ast_condition_report: tuple[Report, int]) -> None:
    """Each condition is checked independently against a fixed expected count list."""
    report, count = ast_condition_report
    for entry in ast_entries("conditions.yml"):
        expected = max(count, 1) if count in accepted_counts(entry) else 0
        findings = [finding for finding in report["findings"] if finding["rule_id"] == entry.rule_id]
        assert len(findings) == expected, entry.rule_id
        for finding in findings:
            assert finding["severity"] == "warning"
            assert finding["message"].startswith("AST occurrence check")
            assert ("Found " in finding["message"]) is (entry.occurs is not None)
            if count:
                assert finding["location"] is not None
                assert finding["location"]["path"] == "source/calls.js"
                assert finding["matched_text"].startswith("emit(")
            else:
                assert finding["location"] is finding["language"] is None
                assert finding["matched_text"] == finding["source_excerpt"] == ""
