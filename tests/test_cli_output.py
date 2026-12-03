"""Exercise report selection and delivery through the real CLI pipeline."""

import io
import json
from pathlib import Path
import shlex
import subprocess

import pytest

from sagrep import cli
from sagrep.command.ast_grep_command import AstGrepCommand


@pytest.mark.parametrize("direct", [False, True])
@pytest.mark.parametrize("metadata", [
    {},
    {"title": ""},
    {"title": "Project checks"},
    {"title": "Project checks", "description": "Do not display this description"},
])
def test_report_metadata(tmp_path, monkeypatch, capsys, direct, metadata):
    # Request: Nest metadata in JSON -> Test: Text header and nested JSON fields.
    monkeypatch.chdir(tmp_path)
    (tmp_path / "source.txt").write_text("token\n", encoding="utf-8")
    (tmp_path / "sgconfig.yml").write_text("ruleDirs: [.gen]\n", encoding="utf-8")
    rules = tmp_path / ".rules"
    rules.mkdir()
    (rules / "check.yml").write_text(
        "id: check\nengine: text\nseverity: info\nmessage: Match\npattern: token\n",
        encoding="utf-8",
    )
    config = tmp_path / "sag-config.json"
    config_values = {"env_path": ".", "scan_paths": ["source.txt"]}
    if metadata:
        config_values["meta"] = metadata
    config.write_text(json.dumps(config_values), encoding="utf-8")
    arguments = ["--config", str(config)]
    if direct:
        arguments += ["--run", "text", "--run-pattern", "token", "source.txt"]
    expected = {key: metadata[key] for key in ("title",) if metadata.get(key, "").strip()}

    assert cli.main(arguments) == 0
    prefix = "\n".join(expected.values()) + "\n\n" if expected else ""
    assert capsys.readouterr().out.startswith(prefix + "Result: PASSED")

    assert cli.main([*arguments, "--json=pretty"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report.get("meta") == (expected or None)
    assert ("meta" in report) == bool(expected)
    assert "description" not in report.get("meta", {})
    assert {"title", "description"}.isdisjoint(report)
    assert report["summary"]["findings"] == 1


@pytest.mark.parametrize(("meta", "error"), [
    ([], "meta must be an object"),
    ({"title": 1}, "meta.title must be a string"),
])
def test_invalid_report_metadata(tmp_path, capsys, meta, error):
    # Request: Nest metadata in JSON -> Test: Reject invalid metadata types.
    config = tmp_path / "sag-config.json"
    config.write_text(json.dumps({"meta": meta}), encoding="utf-8")
    source = tmp_path / "source.txt"
    source.write_text("token\n", encoding="utf-8")

    assert cli.main(["--config", str(config), "--run", "text", "--run-pattern", "token", str(source)]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert error in captured.err


def test_text_dry_run_uses_posix_target_paths(tmp_path: Path, capsys) -> None:
    source = tmp_path / "source file.py"
    source.write_text("token\n", encoding="utf-8")

    assert cli.main([
        "--run", "text", "--run-pattern", "token", "--dry-run", str(source),
    ]) == 0

    captured = capsys.readouterr()
    assert shlex.split(captured.out)[-1] == source.as_posix()


@pytest.mark.parametrize("output_format", ["text", "json"])
@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_stdout_reports_use_utf8_with_a_legacy_stream(project, output_format, newline, monkeypatch) -> None:
    """Unicode samples must run without interpreter encoding options."""
    buffer = io.BytesIO()
    stream = io.TextIOWrapper(buffer, encoding="cp932", newline=newline)
    monkeypatch.setattr(cli.sys, "stdout", stream)

    options = ["--json"] if output_format == "json" else []
    assert cli.main(["--config", str(project), "--run", "ast", "--run-pattern", "token", "--run-lang", "JavaScript", *options]) == 0

    stream.flush()
    raw = buffer.getvalue()
    assert b"\r\n" not in raw
    text = raw.decode("utf-8")
    assert "const é" in text
    if output_format == "json":
        assert json.loads(text)["summary"]["findings"] == 1


@pytest.fixture
def project(tmp_path: Path, monkeypatch) -> Path:
    (tmp_path / ".rules").mkdir()
    (tmp_path / "source.js").write_text('const é = "token";', encoding="utf-8")
    settings = tmp_path / "settings.json"
    settings.write_text(json.dumps({"env_path": str(tmp_path)}), encoding="utf-8")
    native = [{"file": "source.js", "language": "JavaScript", "text": "token", "lines": 'const é = "token";',
               "range": {"start": {"line": 0, "column": 11}, "end": {"line": 0, "column": 16},
                         "byteOffset": {"start": 12, "end": 17}}}]
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(AstGrepCommand, "execute", lambda self: subprocess.CompletedProcess(
        self.create(), 0, json.dumps(native), ""))
    return settings


@pytest.mark.parametrize(("destination", "format_name", "diagnostics"), [
    pytest.param(
        destination, format_name, diagnostics,
        id=f"{destination}-{format_name}-diagnostics{index}",
        marks=pytest.mark.detailed if destination == "redirect" and index >= 3 else (),
    )
    for destination in ("stdout", "redirect", "file")
    for index, (format_name, diagnostics) in enumerate([
        (None, []), ("compact", []), ("json", []),
        ("json", ["--verbose=1"]), ("json", ["--verbose=2"]), ("json", ["--verbose=3"]),
        ("pretty", []),
    ])
])
def test_formats_are_identical_across_destinations(project, format_name, destination, diagnostics, monkeypatch, capsys) -> None:
    options = ["--config", str(project), "--run", "ast", "--run-pattern", "token", "--run-lang", "JavaScript", *diagnostics]
    if format_name:
        options += ["--json" if format_name == "json" else f"--json={format_name}"]
    target = project.parent / "output.json"
    stream = io.StringIO()
    if destination == "file":
        options += ["--write", str(target)]
    elif destination == "redirect":
        monkeypatch.setattr(cli.sys, "stdout", stream)
    assert cli.main(options) == 0
    captured = capsys.readouterr()
    if destination == "file":
        raw = target.read_bytes()
        assert b"\r\n" not in raw
        text = raw.decode("utf-8")
        assert captured.out == ""
    else:
        text = stream.getvalue() if destination == "redirect" else captured.out
    if format_name:
        compact = ('{"result":"passed","fix_required":0,"warnings":0,'
                   '"summary":{"findings":1,"files":1,"by_severity":{"error":0,"warning":0,"info":1,"hint":0}},'
                   '"findings":[{"rule_id":null,'
                        '"language":"JavaScript","severity":"info","message":"Triggered - token",'
                        '"search_hint":{"expression":"token","regex":false},"location":{"kind":"match",'
                        '"path":"source.js","line":1,"column":12,"byte_offset":12},"matched_text":"token",'
                   '"source_excerpt":"const é = \\"token\\";"}]}\n')
        expected = json.dumps(json.loads(compact), ensure_ascii=False, indent=2) + "\n" if format_name == "pretty" else compact
        assert text == expected
        assert json.loads(text)["findings"][0]["rule_id"] is None
    else:
        assert text == ('Result: PASSED (0 errors)\n\nSummary: 1 finding in 1 file\n'
                        '  Error: 0 / Warning: 0 / Info: 1 / Hint: 0\n\n---\n'
                        '[Info]\n  Triggered - token\n  at source.js:1:12\n\n  1 | const é = "token";\n\n\nCompleted.\n')


def test_color_option_colors_text_output(project, capsys) -> None:
    assert cli.main([
        "--config", str(project), "--run", "ast", "--run-pattern", "token",
        "--run-lang", "JavaScript", "--color",
    ]) == 0
    text = capsys.readouterr().out
    assert text.startswith("Result: \x1b[32mPASSED\x1b[0m (")
    assert "\x1b[36m[Info]\x1b[0m" in text
    assert "\x1b[36mTriggered - token\x1b[0m" not in text


@pytest.mark.parametrize("disabled", [
    {"search_hint": False}, {"found_hint": False},
    {"matched_text": False}, {"source_excerpt": False},
])
def test_direct_json_output_settings_omit_disabled_field(tmp_path, monkeypatch, capsys, disabled):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "source.txt").write_text("token", encoding="utf-8")
    settings = tmp_path / "settings.json"
    settings.write_text(json.dumps({"json_output": disabled}), encoding="utf-8")
    assert cli.main(["--config", str(settings), "--run", "text", "--run-pattern", "token", "--json", "source.txt"]) == 0
    finding = json.loads(capsys.readouterr().out)["findings"][0]
    for field in ("search_hint", "matched_text", "source_excerpt"):
        assert (field in finding) == (field not in disabled)


@pytest.mark.parametrize("value", [None, [], {"search_hint": "false"}, {"found_hint": 0}, {"unknown": False}])
@pytest.mark.parametrize("direct", [True, False])
def test_invalid_json_output_settings_are_reported(tmp_path, monkeypatch, capsys, value, direct):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "source.txt").write_text("token", encoding="utf-8")
    settings = tmp_path / "settings.json"
    settings.write_text(json.dumps({"json_output": value}), encoding="utf-8")
    options = ["--run", "text", "--run-pattern", "token", "source.txt"] if direct else []
    assert cli.main(["--config", str(settings), "--json", *options]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "json_output" in captured.err


def test_json_output_settings_do_not_change_text_output(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "source.txt").write_text("token", encoding="utf-8")
    settings = tmp_path / "settings.json"
    settings.write_text("{}", encoding="utf-8")
    args = ["--config", str(settings), "--run", "text", "--run-pattern", "token", "source.txt"]
    assert cli.main(args) == 0
    expected = capsys.readouterr().out
    settings.write_text(json.dumps({"json_output": {
        "search_hint": False, "found_hint": False, "matched_text": False, "source_excerpt": False,
    }}), encoding="utf-8")
    assert cli.main(args) == 0
    assert capsys.readouterr().out == expected


def test_color_option_does_not_change_json_output(project, capsys) -> None:
    assert cli.main([
        "--config", str(project), "--run", "ast", "--run-pattern", "token",
        "--run-lang", "JavaScript", "--json", "--color",
    ]) == 0
    text = capsys.readouterr().out
    assert "\x1b[" not in text
    assert json.loads(text)["findings"][0]["severity"] == "info"


def test_json_color_setting_colors_text_when_cli_flag_is_omitted(project, capsys) -> None:
    settings = json.loads(project.read_text(encoding="utf-8"))
    settings["color"] = True
    project.write_text(json.dumps(settings), encoding="utf-8")
    assert cli.main([
        "--config", str(project), "--run", "ast", "--run-pattern", "token",
        "--run-lang", "JavaScript",
    ]) == 0
    assert "\x1b[36m[Info]\x1b[0m" in capsys.readouterr().out


@pytest.mark.parametrize("options", [
    ["--json=yaml"], ["--json="], ["--unknown-output-option"],
])
@pytest.mark.parametrize("search_options", [[], ["--run", "text", "--run-pattern", "token"]])
def test_invalid_output_options_fail_explicitly(options, search_options, tmp_path, monkeypatch, capsys) -> None:
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit) as error:
        cli.main([*search_options, *options])
    assert error.value.code == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "error:" in captured.err
    assert list(tmp_path.iterdir()) == []


def test_pretty_json_is_independent_of_verbose(project, capsys) -> None:
    assert cli.main(["--config", str(project), "--run", "ast", "--run-pattern", "token", "--run-lang", "JavaScript", "--json=pretty", "--verbose=1"]) == 0
    text = capsys.readouterr().out
    assert text == json.dumps(json.loads(text), ensure_ascii=False, indent=2) + "\n"


def test_bare_json_preserves_the_following_path(tmp_path, monkeypatch, capsys) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "source.txt").write_text("token", encoding="utf-8")
    assert cli.main(["--run", "text", "--run-pattern", "token", "--json", "source.txt"]) == 0
    text = capsys.readouterr().out
    assert text.count("\n") == 1
    assert json.loads(text)["findings"][0]["location"]["path"] == "source.txt"


def test_removed_option_after_boundary_is_a_literal_path(tmp_path, monkeypatch, capsys) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "--format").write_text("token", encoding="utf-8")
    assert cli.main(["--run", "text", "--run-pattern", "token", "--json", "--", "--format"]) == 0
    assert json.loads(capsys.readouterr().out)["findings"][0]["location"]["path"] == "--format"


def test_write_failure_is_reported(project, capsys) -> None:
    assert cli.main(["--config", str(project), "--run", "ast", "--run-pattern", "token", "--run-lang", "JavaScript", "--write", str(project.parent / "missing" / "output.txt")]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "sagrep error:" in captured.err


def test_stdout_encoding_failure_is_reported(project, monkeypatch, capsys) -> None:
    class AsciiStream(io.StringIO):
        def write(self, text: str) -> int:
            text.encode("ascii")
            return super().write(text)

    monkeypatch.setattr(cli.sys, "stdout", AsciiStream())
    assert cli.main(["--config", str(project), "--run", "ast", "--run-pattern", "token", "--run-lang", "JavaScript"]) == 1
    assert "sagrep error:" in capsys.readouterr().err


def test_serialization_failure_is_reported(project, monkeypatch, capsys) -> None:
    def fail(*args, **kwargs):
        raise TypeError("Cannot serialize report")

    # Inject failure at serialization, after native execution has produced valid JSON.
    from sagrep.output_build import renderers
    monkeypatch.setattr(renderers.JsonRenderer, "render", fail)
    assert cli.main(["--config", str(project), "--run", "ast", "--run-pattern", "token", "--run-lang", "JavaScript", "--json"]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "Cannot serialize report" in captured.err


@pytest.mark.parametrize(("severity", "expected_exit"), [
    ("error", 1), ("warning", 0), ("info", 0), ("hint", 0),
])
@pytest.mark.parametrize("json_output", [False, True])
def test_scan_summary_and_exit_follow_severity(tmp_path, monkeypatch, capsys, severity, expected_exit, json_output):
    rules = tmp_path / ".rules"
    rules.mkdir()
    (rules / "check.yml").write_text(
        f"id: check\nlanguage: JavaScript\nseverity: {severity}\n"
        "message: |-\n  First\n  Second\nrule:\n  pattern: foo($A)\n",
        encoding="utf-8",
    )
    (tmp_path / "source.js").write_text("foo(1);", encoding="utf-8")
    (tmp_path / "sgconfig.yml").write_text("ruleDirs: [.gen]\n", encoding="utf-8")
    settings = tmp_path / "sag-config.json"
    settings.write_text('{"env_path":".","scan_paths":["source.js"]}', encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    options = ["--json"] if json_output else []
    assert cli.main(["--config", str(settings), *options]) == expected_exit
    captured = capsys.readouterr()
    assert captured.err == ""
    if json_output:
        report = json.loads(captured.out)
        assert report["result"] == ("failed" if expected_exit else "passed")
        assert report["fix_required"] == int(severity == "error")
        assert report["warnings"] == int(severity == "warning")
        assert report["summary"]["by_severity"] == {
            name: int(name == severity) for name in ("error", "warning", "info", "hint")
        }
        assert report["findings"][0]["severity"] == severity
        assert report["findings"][0]["message"] == "First\nSecond"
        assert '"message":"First\\nSecond"' in captured.out
    else:
        assert captured.out.startswith(f"Result: {'FAILED' if expected_exit else 'PASSED'} (")
        assert f"[{severity.capitalize()}] check\n  First\\nSecond\n" in captured.out
        assert captured.out.endswith("\n\n\nCompleted.\n")


def test_direct_excerpt_config_limits_only_text_lines(tmp_path, monkeypatch, capsys):
    source = "\n".join(f"    line{number}" for number in range(1, 8))
    (tmp_path / "source.txt").write_bytes(source.encode("utf-8"))
    (tmp_path / "settings.json").write_text(
        '{"output_excerpt_lines_max":3,"output_lines_max":0,"output_text_max":0}', encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
    options = ["--run", "text", "--run-regex", "(?s)line1.*line7", "--config", "settings.json", "source.txt"]
    assert cli.main(options) == 0
    text = capsys.readouterr().out
    assert "  1 | line1\n  2 | line2\n  ...\n  7 | line7\n" in text
    assert "  3 |" not in text
    assert cli.main([*options, "--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["findings"][0]["source_excerpt"] == source
