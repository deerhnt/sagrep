"""Execute every maintained Run reference command against real testdata.

Run all examples: python -m pytest tests/test_run_reference.py -q -m "detailed or not detailed"
Select AST examples: python -m pytest tests/test_run_reference.py -q -k ast -m "detailed or not detailed"
"""

import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys

import pytest


PROJECT = Path(__file__).resolve().parents[1]
REFERENCE = PROJECT / "tests/testdata/run_reference.md"
EXAMPLES = re.findall(
    r"<!-- run-example (\S+) exit=(\d+) findings=(\d+|-) files=(\d+|-) -->\n"
    r"```console\n([^\n]+)\n```",
    REFERENCE.read_text(encoding="utf-8"),
)
DETAILED_EXAMPLES = {
    "text-literal-dot", "text-regex-case", "text-comments", "text-directory",
    "text-verbose", "text-system-verbose", "ast-summary-verbose", "ast-calls",
    "ast-console", "ast-json",
    "text-dash", "text-regex-lines", "text-regex-dotall", "text-regex-zero",
    "text-config", "ast-config", "ast-config-override", "ast-no-gitignore",
    "ast-quoted-pattern",
    "text-regex-dot", "text-roots", "text-default-output",
    "ast-preview",
}


def test_run_reference_examples_are_all_checked() -> None:
    """Request: executable documentation -> every command has checked expectations."""
    text = REFERENCE.read_text(encoding="utf-8")
    assert len(EXAMPLES) == text.count("```console\n")
    assert len(EXAMPLES) >= 30
    assert len({example[0] for example in EXAMPLES}) == len(EXAMPLES)


@pytest.mark.parametrize(
    ("case_id", "exit_code", "finding_count", "file_count", "command"),
    [
        pytest.param(*example, id=example[0], marks=pytest.mark.detailed if example[0] in DETAILED_EXAMPLES else ())
        for example in EXAMPLES
    ],
)
def test_documented_run_command(
    tmp_path: Path, case_id: str, exit_code: str, finding_count: str,
    file_count: str, command: str,
) -> None:
    """Request: real runnable samples -> verify commands, statuses, counts, and source preservation."""
    fixture_root = tmp_path / "tests/testdata/run"
    shutil.copytree(PROJECT / "tests/testdata/run", fixture_root)
    (tmp_path / "reports").mkdir(parents=True)
    originals = {file: file.read_bytes() for file in fixture_root.rglob("*") if file.is_file()}
    arguments = shlex.split(command)
    assert arguments[:3] == ["python", "-m", "sagrep"]
    environment = dict(os.environ, PYTHONPATH=str(PROJECT / "src"), PYTHONUTF8="1")
    result = subprocess.run(
        [sys.executable, *arguments[1:]], cwd=tmp_path, env=environment,
        capture_output=True, text=True, encoding="utf-8", check=False, timeout=30,
    )
    assert result.returncode == int(exit_code), f"{case_id}: {result.stderr}"

    if finding_count != "-":
        output_path = next(
            (argument.removeprefix("--write=") for argument in arguments if argument.startswith("--write=")),
            None,
        )
        if output_path is not None:
            assert result.stdout == ""
            destination = tmp_path / output_path
            output = destination.read_text(encoding="utf-8")
        else:
            output = result.stdout
        if any(argument == "--json" or argument.startswith("--json=") for argument in arguments):
            report = json.loads(output)
            assert report["summary"] == {
                "findings": int(finding_count), "files": int(file_count),
                "by_severity": {"error": 0, "warning": 0, "info": int(finding_count), "hint": 0},
            }
        else:
            summary = re.search(r"Summary: (\d+) findings? in (\d+) files?", output)
            assert summary is not None
            assert summary.groups() == (finding_count, file_count)
        assert output.endswith("\n")
        assert "sagrep error:" not in result.stderr
    elif "--dry-run" in arguments:
        assert result.stderr == ""
        assert result.stdout.strip()
        assert not list((tmp_path / "reports").iterdir())
    else:
        assert result.stdout == ""
        assert result.stderr

    for file, original in originals.items():
        assert file.read_bytes() == original
    assert set(originals) == {file for file in fixture_root.rglob("*") if file.is_file()}
    assert not (tmp_path / ".sag").exists()
