"""Check CLI startup with the installed grammar dependencies."""

from pathlib import Path
import subprocess
import sys


def test_cli_help_loads_installed_grammars() -> None:
    """The module entry point must start before any search is selected."""
    result = subprocess.run(
        [sys.executable, "-m", "sagrep", "--help"],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        encoding="utf-8",
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert "--config" in result.stdout
    assert result.stderr == ""
