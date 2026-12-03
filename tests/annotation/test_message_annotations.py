"""Verify message-only annotations through real Scan preparation and reporting.

Run all: python -m pytest tests/annotation/test_message_annotations.py -q -m "detailed or not detailed"
Languages: python -m pytest tests/annotation/test_message_annotations.py -q -k language -m "detailed or not detailed"
"""

from pathlib import Path
from dataclasses import replace
import json
import shutil

import pytest

from sagrep.config_rule.config_loader import ConfigLoader
from sagrep.process.rule_scan import RuleScan
from sagrep.cli import main


SAMPLES = Path(__file__).parents[2] / "examples/annotations/messages"
SEVERITIES = {"doc": "info", "info": "info", "warning": "warning", "error": "error", "todo": "warning"}


def _runner(root: Path, comment: str = "", yaml: str = "", *, disabled: bool = False) -> RuleScan:
    """Build an isolated Scan project with original YAML and source inputs."""
    (root / ".checks").mkdir()
    (root / "source/.checks").mkdir(parents=True)
    (root / "source/case.js").write_text(comment, encoding="utf-8")
    (root / "source/.checks/messages.yml").write_text(yaml, encoding="utf-8")
    (root / "sgconfig.yml").write_text("ruleDirs: [.gen]\n", encoding="utf-8")
    settings = root / "sag-config.json"
    settings.write_text(json.dumps({
        "env_path": ".", "scan_paths": ["source"], "no_annotations": disabled, "rules_dir": ".checks",
    }), encoding="utf-8")
    loader = ConfigLoader()
    config = loader.load(str(settings))
    return RuleScan(config, loader.initialize(config, working_path=root))


def test_repeated_scan_uses_current_dynamic_matches_and_messages(tmp_path: Path) -> None:
    runner = _runner(tmp_path, '// @fire: TOKEN\n// @doc: First\nconst value = "TOKEN";\n')
    first = runner.run()
    assert [finding["matched_text"] for finding in first["findings"]] == ["TOKEN", ""]
    assert [finding["message"] for finding in first["findings"]] == ['Found text "TOKEN" in "source/case.js".', "First"]

    source = tmp_path / "source/case.js"
    source.write_text('// @require: TOKEN\n// @info: Second\nconst value = "OTHER";\n', encoding="utf-8")
    second = runner.run()
    assert [finding["message"] for finding in second["findings"]] == ['Required text "TOKEN" was not found in "source/case.js".', "Second"]
    assert all(finding["location"]["kind"] == "origin" for finding in second["findings"])

    source.write_text('const value = "OTHER";\n', encoding="utf-8")
    assert runner.run()["summary"] == {
        "findings": 0, "files": 0,
        "by_severity": {"error": 0, "warning": 0, "info": 0, "hint": 0},
    }
    assert first["findings"][1]["message"] == "First"


@pytest.mark.parametrize("route", [pytest.param("comment", marks=pytest.mark.detailed), "yaml"])
@pytest.mark.parametrize("name,severity", SEVERITIES.items())
def test_message_has_literal_content_and_origin(tmp_path: Path, route: str, name: str, severity: str) -> None:
    """Message directives emit once without searching for the message text."""
    message = "/sample/i (literal), Unicode: café"
    runner = _runner(
        tmp_path, f'// @{name}: "{message}"\n' if route == "comment" else "",
        f'dispatch:\n  {name}: "{message}"\n' if route == "yaml" else "",
    )
    report = runner.run()
    assert report["summary"] == {
        "findings": 1, "files": 1,
        "by_severity": {"error": int(severity == "error"), "warning": int(severity == "warning"),
                        "info": int(severity == "info"), "hint": 0},
    }
    finding = report["findings"][0]
    assert finding["message"] == message
    assert finding["annotation"] == name
    assert finding["severity"] == severity
    assert finding["rule_id"] is finding["search_hint"] is finding["language"] is None
    assert finding["matched_text"] == finding["source_excerpt"] == ""
    assert finding["location"]["kind"] == "origin"
    assert finding["location"]["line"] == (1 if route == "comment" else 2)


@pytest.mark.parametrize("route", ["comment", "yaml"])
@pytest.mark.parametrize("value", ["", "   "])
def test_blank_message_is_invalid(tmp_path: Path, route: str, value: str) -> None:
    runner = _runner(tmp_path, f'// @doc: "{value}"\n' if route == "comment" else "",
                     f'dispatch:\n  doc: "{value}"\n' if route == "yaml" else "")
    with pytest.raises(ValueError):
        runner.run()


@pytest.mark.parametrize("route", ["comment", "yaml"])
@pytest.mark.parametrize("option", ["regex", "<5", "error"])
def test_message_rejects_search_and_severity_options(tmp_path: Path, route: str, option: str) -> None:
    runner = _runner(tmp_path, f'// @doc({option}): Message\n' if route == "comment" else "",
                     f'dispatch:\n  doc({option}): Message\n' if route == "yaml" else "")
    with pytest.raises(ValueError, match="options"):
        runner.run()


def test_messages_keep_yaml_and_comment_directive_order(tmp_path: Path) -> None:
    runner = _runner(tmp_path,
        '/* @doc: first @fire: token @warning: last */\nconst value = "token";\n',
        'dispatch:\n  language: JavaScript\n  files: ["./case.js"]\n  items:\n'
        '    - info: yaml first\n    - fire: token\n    - error: yaml last\n')
    findings = runner.run()["findings"]
    assert [f["message"] for f in findings] == [
        "yaml first", 'Found text "token" in path "source/".', "yaml last",
        "first", 'Found text "token" in "source/case.js".', "last",
    ]


def test_comment_disablement_keeps_yaml_messages(tmp_path: Path) -> None:
    runner = _runner(tmp_path, "// @doc: comment\n", "dispatch:\n  doc: yaml\n", disabled=True)
    assert [f["message"] for f in runner.run()["findings"]] == ["yaml"]


def test_yaml_messages_do_not_expand_targets_or_languages(tmp_path: Path) -> None:
    runner = _runner(tmp_path, "", 'dispatch:\n  languages: [JavaScript, Python]\n'
                     '  files: ["./missing/*"]\n  doc: once\n')
    assert [f["message"] for f in runner.run()["findings"]] == ["once"]


@pytest.mark.parametrize("sample", [
    pytest.param("c.c", marks=pytest.mark.detailed),
    pytest.param("css.css", marks=pytest.mark.detailed),
    pytest.param("java.java", marks=pytest.mark.detailed),
    "javascript.js",
    pytest.param("php.php", marks=pytest.mark.detailed),
    "python.py",
    pytest.param("rust.rs", marks=pytest.mark.detailed),
    pytest.param("typescript.ts", marks=pytest.mark.detailed),
])
def test_representative_language_samples_emit_all_message_severities(tmp_path: Path, sample: str) -> None:
    runner = _runner(tmp_path)
    shutil.copyfile(SAMPLES / "source" / sample, tmp_path / "source" / sample)
    report = runner.run()
    assert [f["severity"] for f in report["findings"]] == list(SEVERITIES.values())
    assert [f["message"] for f in report["findings"]] == [
        "Sample documentation.", "Informational message.", "Review this sample.", "Example error message.",
        "Complete this sample.",
    ]
    assert all(f["location"]["path"] == "source/" + sample for f in report["findings"])


def test_message_origin_keeps_unicode_columns_and_crlf(tmp_path: Path) -> None:
    runner = _runner(tmp_path)
    raw = 'const name = "é"; // @doc: first\r\n// @info: second\r\n'.encode("utf-8")
    (tmp_path / "source/case.js").write_bytes(raw)
    findings = runner.run()["findings"]
    assert len(findings) == 2
    for finding, prefix in zip(findings, [b'const name = "\xc3\xa9"; ', raw.split(b"\r\n")[0] + b"\r\n"], strict=True):
        location = finding["location"]
        assert location["byte_offset"] == len(prefix)
        assert location["line"] == prefix.count(b"\n") + 1
        assert location["column"] == len(prefix.decode("utf-8").rsplit("\n", 1)[-1]) + 1


def test_yaml_duplicate_messages_and_multiline_values(tmp_path: Path) -> None:
    runner = _runner(tmp_path, yaml='dispatch:\n  doc: same\n  info: same\n  doc: |-\n    first\n    second\n')
    assert [f["message"] for f in runner.run()["findings"]] == ["same", "same", "first\nsecond"]


@pytest.mark.parametrize("value", ["null", "true", "12", "[]", "{}"])
def test_yaml_message_rejects_non_string_values(tmp_path: Path, value: str) -> None:
    runner = _runner(tmp_path, yaml=f"dispatch:\n  doc: {value}\n")
    with pytest.raises(ValueError, match="message.*string"):
        runner.run()


def test_mixed_yaml_dispatch_still_requires_language(tmp_path: Path) -> None:
    runner = _runner(tmp_path, yaml="dispatch:\n  doc: Message\n  fire: token\n")
    with pytest.raises(ValueError, match="requires language"):
        runner.run()


def test_message_only_scan_does_not_search_sources_again(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    runner = _runner(tmp_path, "// @doc: Message\n")

    def unexpected_search(*args, **kwargs):
        pytest.fail("Message-only directives must not enter source matching")

    monkeypatch.setattr(runner._annotation_matcher, "find_matches", unexpected_search)
    assert runner.run()["findings"][0]["message"] == "Message"
    runner.config = replace(runner.config, no_rules_gen=True)
    assert runner.run()["summary"]["findings"] == 1


def test_python_directive_expression_and_quoted_marker_message(tmp_path: Path) -> None:
    runner = _runner(tmp_path)
    (tmp_path / "source/case.py").write_text(
        "value = 1\n'''@doc: \"Use @fire here.\"'''\n", encoding="utf-8",
    )
    assert [f["message"] for f in runner.run()["findings"]] == ["Use @fire here."]


def test_cli_messages_are_findings_not_execution_errors(tmp_path: Path, capsys, monkeypatch: pytest.MonkeyPatch) -> None:
    _runner(tmp_path, "// @doc: Message\n")
    monkeypatch.chdir(tmp_path)
    assert main(["--config", str(tmp_path), "--json=pretty"]) == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    assert json.loads(captured.out)["findings"][0]["severity"] == "info"

    assert main(["--config", str(tmp_path), "--write", "report.txt"]) == 0
    assert capsys.readouterr().out == ""
    text = (tmp_path / "report.txt").read_text(encoding="utf-8")
    assert text == (
        "Result: PASSED (0 errors)\n\n"
        "Summary: 1 finding in 1 file\n"
        "  Error: 0 / Warning: 0 / Info: 1 / Hint: 0\n\n---\n"
        "[Info] Document(@doc)\n  Message\n"
        "  declared at source/case.js:1:1\n\n\nCompleted.\n"
    )

    assert main(["--config", str(tmp_path), "--dry-run"]) == 0
    assert "Message" not in capsys.readouterr().out
    assert main(["--config", str(tmp_path), "--run", "text", "--run-pattern", "absent-token", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["findings"] == []


def test_messages_merge_after_ast_apply_and_text_results(tmp_path: Path) -> None:
    runner = _runner(tmp_path, "// @doc: Comment\n// @apply: component\ntoken();\n",
                     "dispatch:\n  info: YAML\n")
    (tmp_path / ".checks/components.yml").write_text(
        'id: component\ncomponent: true\nlanguage: JavaScript\nmessage: AST\nrule: {pattern: token()}\n',
        encoding="utf-8",
    )
    (tmp_path / ".checks/text.yml").write_text(
        'id: text\nengine: text\nfiles: ["source/*.js"]\npattern: token()\n', encoding="utf-8",
    )
    findings = runner.run()["findings"]
    assert len(findings) == 4
    assert findings[0]["message"].startswith("AST")
    assert findings[1]["rule_id"] == "text"
    assert [f["message"] for f in findings[2:]] == ["YAML", "Comment"]


@pytest.mark.parametrize("source", [
    'const value = "@doc: ordinary string";\n',
    '// @doc_extra: unsupported token\n',
])
def test_message_lookalikes_are_not_annotations(tmp_path: Path, source: str) -> None:
    assert _runner(tmp_path, source).run()["findings"] == []


def test_empty_message_options_and_quoted_markers(tmp_path: Path) -> None:
    runner = _runner(tmp_path, '// @doc(): "Use @info and /text/."\n')
    assert [f["message"] for f in runner.run()["findings"]] == ["Use @info and /text/."]
