"""Run the maintained Common/Scan Annotation samples through the actual CLI.

Run all: python -m pytest tests/annotation/test_annotation_command_samples.py -q -m "detailed or not detailed"
Select cases: python -m pytest tests/annotation/test_annotation_command_samples.py -q -k comment -m "detailed or not detailed"
"""

from functools import cache
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest


@pytest.fixture(scope="module")
def sample_run(tmp_path_factory: pytest.TempPathFactory):
    """Run each copied Annotation sample once while keeping test directories isolated."""
    examples = Path(__file__).resolve().parents[2] / "examples" / "annotations"

    @cache
    def run(mode: str, declaration: str) -> tuple[Path, subprocess.CompletedProcess[str]]:
        sample = examples / ("comments" if mode == "comment" else "yaml") / declaration
        assert sample.is_dir(), f"Missing runnable sample: {sample}"
        project = tmp_path_factory.mktemp("annotation-sample") / "project"
        shutil.copytree(sample, project, ignore=shutil.ignore_patterns(".gen"))
        result = subprocess.run(
            [sys.executable, "-m", "sagrep", "--config", ".", "--json"],
            cwd=project, capture_output=True, text=True, encoding="utf-8", check=False,
        )
        return project, result

    return run


@pytest.mark.parametrize(("mode", "declaration", "count", "file_count", "errors", "warnings"), [
    ("comment", "common", 8, 1, 2, 5),
    pytest.param("comment", "scan", 5, 1, 0, 4, marks=pytest.mark.detailed),
    ("yaml", "common", 5, 2, 1, 4),
    pytest.param("yaml", "scan", 5, 2, 1, 4, marks=pytest.mark.detailed),
])
def test_annotation_sample_runs_with_selected_component_location(
    sample_run, mode: str, declaration: str, count: int, file_count: int, errors: int, warnings: int,
) -> None:
    project, result = sample_run(mode, declaration)
    common_component = project / ".rules" / "components.yml"
    scan_component = project / "source" / ".rules" / "components.yml"
    assert common_component.exists() is (declaration == "common")
    assert scan_component.exists() is (declaration == "scan")

    assert result.returncode == int(errors > 0), result.stderr
    assert result.stderr == ""
    report = json.loads(result.stdout)
    assert report["summary"] == {
        "findings": count, "files": file_count,
        "by_severity": {"error": errors, "warning": warnings, "info": int(mode == "comment"), "hint": 0},
    }
    assert sum(finding["rule_id"] == "sample-emit" for finding in report["findings"]) == 1
    assert sum(finding["rule_id"] is None for finding in report["findings"]) == count - 1


def test_common_comment_sample_reports_method_scoped_annotations(sample_run) -> None:
    _project, result = sample_run("comment", "common")
    assert result.returncode == 1, result.stderr
    assert result.stderr == ""
    findings = json.loads(result.stdout)["findings"]
    method_findings = {(finding["annotation"], finding["message"]) for finding in findings
                       if 'in "run" method.' in finding["message"]}
    assert method_findings == {
        ("fire", 'Found text "method-value" in "run" method.'),
        ("require", 'Required text "method-missing" was not found in "run" method.'),
        ("deny", 'Disallowed text "method-value" was found in "run" method.'),
    }
