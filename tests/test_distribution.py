"""Check public package artifacts against the source release and CLI."""

import configparser
import os
import shutil
import subprocess
import sys
import tarfile
import zipfile
from email.parser import Parser
from pathlib import Path

import pytest

from sagrep.constant import VERSION


@pytest.fixture(scope="module")
def distribution_dir(tmp_path_factory) -> Path:
    """Build artifacts in a copy so release tests leave the checkout untouched."""
    source = Path(__file__).resolve().parents[1]
    project = tmp_path_factory.mktemp("distribution")
    for filename in ("pyproject.toml", "README.md", "LICENSE", "MANIFEST.in"):
        shutil.copy2(source / filename, project / filename)
    (project / "tests").mkdir()
    shutil.copy2(source / "tests" / "test_distribution.py", project / "tests")
    for package in ("sagrep", "sagrep_report"):
        shutil.copytree(
            source / "src" / package,
            project / "src" / package,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
    artifacts = project / "dist"
    subprocess.run(
        [
            sys.executable, "-c",
            "from setuptools.build_meta import build_sdist, build_wheel; "
            "build_sdist('dist'); build_wheel('dist')",
        ],
        cwd=project,
        check=True,
        capture_output=True,
        text=True,
    )
    return artifacts


def test_distribution_metadata(distribution_dir: Path) -> None:
    # Request: improve public project settings -> Test: publish the README and release metadata.
    wheel = next(distribution_dir.glob("*.whl"))
    with zipfile.ZipFile(wheel) as archive:
        metadata_path = next(name for name in archive.namelist() if name.endswith(".dist-info/METADATA"))
        metadata = Parser().parsestr(archive.read(metadata_path).decode("utf-8"))
        assert metadata["Name"] == "sagrep"
        assert metadata["Version"] == VERSION
        assert metadata["Summary"] == "Lint, search, and validate source code with static analysis via ast-grep, regex rules, and annotations."
        assert metadata["Description-Content-Type"] == "text/markdown"
        assert metadata["License-Expression"] == "MIT"
        assert metadata.get_all("License-File") == ["LICENSE"]
        readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
        assert metadata.get_payload().strip().splitlines() == readme.strip().splitlines()
        assert set(metadata.get_all("Provides-Extra", [])) == {"test", "release"}
        assert metadata["Requires-Python"] == ">=3.10"
        assert "ast-grep-cli>=0.35.0" in metadata.get_all("Requires-Dist", [])


def test_source_distribution_contains_release_inputs(distribution_dir: Path) -> None:
    # Request: define the version once -> Test: source archives carry its definition and build inputs.
    with tarfile.open(next(distribution_dir.glob("*.tar.gz"))) as archive:
        names = {name.split("/", 1)[1] for name in archive.getnames() if "/" in name}
        assert {
            "pyproject.toml", "README.md", "LICENSE",
            "src/sagrep/constant.py", "src/sagrep_report/templates/report.html",
        } <= names
        checkout_only = {"docs", "examples", "experiments", "skills", "tests"}
        assert not ({name.split("/", 1)[0] for name in names} & checkout_only)
        assert not any(name.startswith(".") for name in names)
        metadata_file = archive.extractfile(f"sagrep-{VERSION}/PKG-INFO")
        assert metadata_file is not None
        metadata = Parser().parsestr(metadata_file.read().decode("utf-8"))
        assert metadata["Version"] == VERSION
        assert metadata["License-Expression"] == "MIT"


def test_wheel_entry_point_runs_outside_checkout(distribution_dir: Path, tmp_path: Path) -> None:
    # Request: improve public distribution -> Test: the shipped CLI runs independently of source paths.
    wheel = next(distribution_dir.glob("*.whl"))
    with zipfile.ZipFile(wheel) as archive:
        entries_path = next(name for name in archive.namelist() if name.endswith(".dist-info/entry_points.txt"))
        entries = configparser.ConfigParser()
        entries.read_string(archive.read(entries_path).decode("utf-8"))
        assert entries["console_scripts"]["sagrep"] == "sagrep.cli:main"
        assert entries["console_scripts"]["sagrep-report"] == "sagrep_report.cli:main"
        assert "sagrep_report/templates/report.html" in archive.namelist()
        assert any(name.endswith(".dist-info/licenses/LICENSE") for name in archive.namelist())
        archive.extractall(tmp_path / "installed")
    environment = dict(os.environ, PYTHONPATH=str(tmp_path / "installed"))
    version = subprocess.run(
        [sys.executable, "-m", "sagrep", "--version"],
        cwd=tmp_path, env=environment, capture_output=True, text=True, check=True,
    )
    assert version.stdout == f"sagrep {VERSION}\n"
    sample = tmp_path / "sample.txt"
    sample.write_text("Needle\n", encoding="utf-8")
    search = subprocess.run(
        [sys.executable, "-m", "sagrep", "--run", "raw", "--pattern", "Needle", str(sample)],
        cwd=tmp_path, env=environment, capture_output=True, text=True,
    )
    assert search.returncode == 0
    assert search.stdout.startswith("Result: PASSED (0 errors)\n")
    assert "Summary: 1 finding in 1 file" in search.stdout


def test_installed_html_report_commands(distribution_dir: Path, tmp_path: Path) -> None:
    # Request: Ship both invocations -> Test: Install and convert outside the checkout.
    wheel = next(distribution_dir.glob("*.whl"))
    installed = tmp_path / "installed"
    subprocess.run(
        [sys.executable, "-m", "pip", "install", "--no-index", "--no-deps", "--target", str(installed), str(wheel)],
        cwd=tmp_path, capture_output=True, check=True,
    )
    executable = installed / "bin" / ("sagrep-report.exe" if os.name == "nt" else "sagrep-report")
    env = dict(os.environ, PYTHONPATH=str(installed))
    report = b'{"meta":{"title":"Installed"},"findings":[]}'
    html_path = tmp_path / "report.html"
    for command in ([str(executable)], [sys.executable, "-m", "sagrep_report"]):
        output = subprocess.run(command, cwd=tmp_path, env=env, input=report, capture_output=True, check=True)
        assert (output.stdout, output.stderr) == (b"", b"")
        assert b"<title>sagrep report: Installed</title>" in html_path.read_bytes()
        html_path.unlink()
