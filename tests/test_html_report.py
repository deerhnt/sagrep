"""Exercise the HTML converter through its module command."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
ENV = dict(os.environ, PYTHONPATH=str(ROOT / "src"))


@pytest.mark.parametrize(("report", "title", "expected"), [
    (b'{"meta":{"title":"Configured"},"findings":[]}', "Custom", b"<title>Custom</title>"),
    (b'{"findings":[]}', "Custom & safe", b"<title>Custom &amp; safe</title>"),
], ids=["overrides-configured", "without-configured"])
def test_title_option_sets_escaped_document_title(
    tmp_path: Path, report: bytes, title: str, expected: bytes,
) -> None:
    result = _convert("--title", title, data=report, cwd=tmp_path)
    assert result.returncode == 0
    assert expected in (tmp_path / "report.html").read_bytes()


def test_default_output_from_json_file(tmp_path: Path) -> None:
    source = tmp_path / "result.json"
    source.write_bytes(b'{"meta":{"title":"File input"},"findings":[]}')

    result = _convert(source.name, cwd=tmp_path)

    assert (result.returncode, result.stdout, result.stderr) == (0, b"", b"")
    assert b"<title>sagrep report: File input</title>" in (tmp_path / "report.html").read_bytes()


def _convert(*args: str, data: bytes = b"", cwd: Path) -> subprocess.CompletedProcess[bytes]:
    """Run with real stdin and stdout streams from outside the checkout."""
    return subprocess.run(
        [sys.executable, "-m", "sagrep_report", *args],
        cwd=cwd, env=ENV, input=data, capture_output=True,
    )


def _payload(page: bytes) -> dict:
    return json.loads(page.split(b'<script type="application/json" id="data">', 1)[1].split(b"</script>", 1)[0])


def test_metadata_and_locationless_findings(tmp_path: Path) -> None:
    # Request: Read nested metadata and preserve locationless findings -> Test: Render both safely.
    markup = "<b>Review</b></script> & __DATA__"
    match = {"message": markup, "location": {"kind": "match", "path": "src/app.py", "line": 3},
             "found_hint": {"occurs": {"pos": 1, "total": 2}}}
    report = {"result": "failed", "fix_required": 1, "warnings": 0,
              "meta": {"title": markup, "description": markup},
              "findings": [match, match, {"message": "No match", "location": None},
                           {"annotation": "deny", "location": {"kind": "origin", "path": "rules.yml"},
                            "found_hint": {"occurs": {"conditions": ["=0"], "total": 0}}}]}
    source = tmp_path / "result.json"
    source.write_text(json.dumps(report), encoding="utf-8")
    output = tmp_path / "report.html"

    result = _convert(str(source), "-o", str(output), cwd=tmp_path)

    assert (result.returncode, result.stdout, result.stderr) == (0, b"", b"")
    page = output.read_bytes()
    browser_data = _payload(page)
    assert b"sagrep report: &lt;b&gt;Review&lt;/b&gt;&lt;/script&gt; &amp; __DATA__" in page
    assert markup.encode() not in page

    legacy_html = _convert(
        "-o", "-",
        data=b'{"title":"Legacy","project":"Legacy","name":"Legacy","findings":[]}',
        cwd=tmp_path,
    )
    assert (legacy_html.returncode, legacy_html.stderr) == (0, b"")
    assert b"<title>sagrep report</title>" in legacy_html.stdout
    assert "description" not in browser_data
    assert browser_data["result"] == "failed" and browser_data["fixRequired"] == 1
    assert browser_data["notes"] == []
    first, second, zero, origin = browser_data["findings"]
    assert first["id"] != second["id"] and first["occTotal"] == 2
    assert zero["path"] == "" and zero["line"] is None
    assert origin["kind"] == "origin" and origin["rule"] == "@deny"
    assert origin["occCondition"] == "=0" and origin["occTotal"] == 0


@pytest.mark.parametrize("encoding", ["utf-8-sig", "utf-16"])
def test_stdin_accepts_terminal_paste(tmp_path: Path, encoding: str) -> None:
    # Request: Preserve prototype input recovery -> Test: Both BOM encodings with terminal noise.
    pasted = '\x1b[32m$ sagrep --json\x1b[0m\n{"other":true} {"findings":[]}\n$ '
    result = _convert(data=pasted.encode(encoding), cwd=tmp_path)
    assert (result.returncode, result.stderr) == (0, b"")
    assert result.stdout == b""
    html = (tmp_path / "report.html").read_bytes()
    assert b"<title>sagrep report</title>" in html
    assert _payload(html)["findings"] == []


def test_conversion_notes_are_reported(tmp_path: Path) -> None:
    report = b'{"summary":{"findings":2},"findings":[{"message":"One"}]}'
    normal = _convert("--output=-", "-", data=report, cwd=tmp_path)
    assert normal.returncode == 0
    assert b"summary.findings is 2" in normal.stderr
    assert _payload(normal.stdout)["notes"] == ["summary.findings is 2 but 1 findings were parsed"]
    assert not (tmp_path / "report.html").exists()


@pytest.mark.parametrize(("args", "data", "status", "message"), [
    (("-q",), b"{}", 2, b"unrecognized arguments"),
    (("--quiet",), b"{}", 2, b"unrecognized arguments"),
    (("--description", "Override"), b"{}", 2, b"unrecognized arguments"),
    (("missing.json",), b"", 1, b"cannot read"),
    ((), b'{"findings": [', 1, b"invalid JSON"),
    ((), b'{"findings": false}', 1, b'missing "findings" array'),
    ((), b'[{"findings": []}]', 1, b"top-level JSON value must be an object"),
    (("-o", "missing/report.html"), b'{"findings": []}', 1, b"cannot write"),
])
def test_conversion_errors(tmp_path: Path, args, data, status, message) -> None:
    result = _convert(*args, data=data, cwd=tmp_path)
    assert result.returncode == status
    assert result.stdout == b""
    assert message in result.stderr


def test_closed_stdout_pipe_is_quiet(tmp_path: Path) -> None:
    # Request: Keep quiet handling of closed downstream pipes -> Test: Close the reader before conversion.
    with subprocess.Popen(
        [sys.executable, "-m", "sagrep_report", "--output=-"], cwd=tmp_path, env=ENV,
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    ) as process:
        assert process.stdout is not None and process.stdin is not None and process.stderr is not None
        process.stdout.close()
        process.stdin.write(b'{"findings": []}')
        process.stdin.close()
        assert process.wait(timeout=10) == 0, process.stderr.read()
        assert process.stderr.read() == b""


@pytest.mark.parametrize(("sample", "scan_status", "kind"), [
    ("basics/ast", 0, "match"), ("basics/text", 0, "match"),
    ("basics/yaml", 1, "match"), ("basics/comment", 0, "origin"),
    ("configuration/report-metadata", 0, "match"),
])
def test_convert_sagrep_example(tmp_path: Path, sample: str, scan_status: int, kind: str) -> None:
    # Request: Convert existing Scan reports -> Test: Actual JSON from each pattern, including errors.
    project = tmp_path / "example"
    shutil.copytree(ROOT / "examples" / sample, project, ignore=shutil.ignore_patterns(".gen"))
    config = project / "sag-config.json"
    scan = subprocess.run(
        [sys.executable, "-m", "sagrep", "--config", str(config), "--json=pretty"],
        cwd=tmp_path, env=ENV, capture_output=True,
    )
    assert scan.returncode == scan_status, scan.stderr
    result = _convert(data=scan.stdout, cwd=tmp_path)
    assert (result.returncode, result.stdout, result.stderr) == (0, b"", b"")
    html = (tmp_path / "report.html").read_bytes()
    data = _payload(html)
    assert data["result"] == json.loads(scan.stdout)["result"]
    finding, = data["findings"]
    assert finding["kind"] == kind
    if sample == "basics/yaml":
        assert (project / "source/.rules/check.yml").is_file()
        assert json.loads(scan.stdout)["findings"][0]["location"]["path"].endswith("source/example.py")
    if sample == "configuration/report-metadata":
        assert b"sagrep report: Release checks" in html
