"""Verify the Gitignore option from CLI parsing through Text Search results.

Run: python -m pytest tests/test_cli_gitignore.py -q
Select cases: python -m pytest tests/test_cli_gitignore.py -q -k results
"""

import json
from pathlib import Path
import subprocess

import pytest

from sagrep import cli
from sagrep.command.ast_grep_command import AstGrepCommand
from sagrep.config_rule.config_loader import ConfigLoader


@pytest.mark.parametrize(
    ("options", "enabled"),
    [([], True), (["--gitignore"], True), (["--gitignore=1"], True),
     (["--gitignore=0"], False), (["--gitignore", "0"], False),
     (["--gitignore=true"], True), (["--gitignore=false"], False),
     (["--gitignore=yes"], True), (["--gitignore=no"], False),
     (["--gitignore=on"], True), (["--gitignore=off"], False),
     (["--gitignore=y"], True), (["--gitignore=n"], False),
     (["--gitignore=t"], True), (["--gitignore=f"], False),
     (["--gitignore=TRUE"], True), (["--gitignore=FaLsE"], False)],
)
def test_gitignore_option_resolves_to_boolean(tmp_path: Path, options: list[str], enabled: bool) -> None:
    settings = tmp_path / "sag-config.json"
    settings.write_text("{}", encoding="utf-8")
    args, extras = cli.build_arg_parser().parse_known_args(options)

    config = ConfigLoader().load(str(settings), args=args, extra_args=extras)

    assert extras == []
    assert config.use_gitignore is enabled


@pytest.mark.parametrize("configured", [True, False])
@pytest.mark.parametrize("override", [None, 0, 1])
def test_explicit_cli_gitignore_overrides_configuration(
    tmp_path: Path, configured: bool, override: int | None,
) -> None:
    settings = tmp_path / "sag-config.json"
    settings.write_text(json.dumps({"use_gitignore": configured}), encoding="utf-8")
    options = [] if override is None else [f"--gitignore={override}"]
    args = cli.build_arg_parser().parse_args(options)

    config = ConfigLoader().load(str(settings), args=args)

    assert config.use_gitignore is (configured if override is None else bool(override))


@pytest.mark.parametrize("value", ["2", "-1", "invalid", ""])
def test_invalid_gitignore_values_are_rejected(value: str) -> None:
    with pytest.raises(SystemExit) as error:
        cli.build_arg_parser().parse_args([f"--gitignore={value}"])

    assert error.value.code == 2


@pytest.mark.parametrize(
    ("options", "expected"),
    [([], ["source/visible.txt"]), (["--gitignore"], ["source/visible.txt"]),
     (["--gitignore=1"], ["source/visible.txt"]),
     (["--gitignore=0"], ["source/ignored.txt", "source/visible.txt"]),
     (["--gitignore=true"], ["source/visible.txt"]),
     (["--gitignore=false"], ["source/ignored.txt", "source/visible.txt"])],
)
def test_cli_gitignore_changes_text_results(
    tmp_path: Path, options: list[str], expected: list[str],
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    (tmp_path / ".git").mkdir()
    rules = tmp_path / ".rules"
    rules.mkdir()
    (rules / "text.yml").write_text(
        "id: tokens\nengine: text\nfiles: ['source/**/*.txt']\npattern: needle\n", encoding="utf-8",
    )
    sources = tmp_path / "source"
    sources.mkdir()
    for name in ("visible.txt", "ignored.txt"):
        (sources / name).write_text("needle", encoding="utf-8")
    (tmp_path / ".gitignore").write_text("source/ignored.txt\n", encoding="utf-8")
    (tmp_path / "sgconfig.yml").write_text("ruleDirs: [.gen]\n", encoding="utf-8")
    settings = tmp_path / "sag-config.json"
    settings.write_text(json.dumps({"env_path": ".", "scan_paths": ["source"]}), encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    def execute(self: AstGrepCommand) -> subprocess.CompletedProcess[str]:
        """Isolate native execution while retaining real Text preparation and reporting."""
        command = self.create()
        assert "--gitignore" not in command
        return subprocess.CompletedProcess(command, 0, "[]", "")

    monkeypatch.setattr(AstGrepCommand, "execute", execute)

    result = cli.main(["--config", str(settings), "--json", *options])

    assert result == 1
    output = capsys.readouterr()
    assert output.err == ""
    report = json.loads(output.out)
    assert report["summary"]["findings"] == len(expected)
    assert [finding["location"]["path"] for finding in report["findings"]] == expected
