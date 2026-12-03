"""Exact presentation contracts for the shared report."""

from copy import deepcopy
import json

import pytest

from sagrep.output_build import renderers
from sagrep.output_build.report_builder import ReportBuilder
from sagrep.output_build.models import FiltersHint, Finding, Report


def _finding(
    *, rule_id: str | None = "rule-1", severity: str = "error",
    message: str = "Use a stylesheet.", source_excerpt: str = '<p style="color: red;">',
) -> Finding:
    return {"rule_id": rule_id, "severity": severity, "message": message, "language": "Html",
            "location": {"kind": "match", "path": "sample.html", "line": 3, "column": 4, "byte_offset": 10},
            "matched_text": 'style="color: red;"', "source_excerpt": source_excerpt}


def _report(*findings: Finding) -> Report:
    return ReportBuilder().build(list(findings))


def _summary(errors: int = 0, warnings: int = 0, info: int = 0, hint: int = 0, files: int = 1) -> str:
    count = errors + warnings + info + hint
    result = f"Result: {'FAILED' if errors else 'PASSED'} ({errors} {'error' if errors == 1 else 'errors'}"
    if errors:
        result += " to fix"
    if warnings:
        result += f", {warnings} {'warning' if warnings == 1 else 'warnings'}"
    return (result + ")\n\n"
            f"Summary: {count} {'finding' if count == 1 else 'findings'} in {files} {'file' if files == 1 else 'files'}\n"
            f"  Error: {errors} / Warning: {warnings} / Info: {info} / Hint: {hint}\n\n---\n")


@pytest.mark.parametrize("pretty", [False, True])
def test_json_exact_layout(pretty: bool) -> None:
    report = _report(_finding())
    original = deepcopy(report)
    renderer = renderers.JsonRenderer(pretty=pretty)
    assert isinstance(renderer, renderers.ReportRenderer)
    text = renderer.render(report)
    assert text == json.dumps(report, ensure_ascii=False, indent=2 if pretty else None,
                              separators=None if pretty else (",", ":")) + "\n"
    assert report == original


def test_text_exact_diagnostic_block() -> None:
    report = _report(_finding())
    original = deepcopy(report)
    renderer = renderers.TextRenderer()
    assert isinstance(renderer, renderers.ReportRenderer)
    assert renderer.render(report) == (
        _summary(errors=1) +
        '[Error] rule-1\n  Use a stylesheet.\n  at sample.html:3:4\n\n'
        '  3 | <p style="color: red;">\n\n\nCompleted.\n'
    )
    assert report == original


@pytest.mark.parametrize(("hint", "expected"), [
    ({"files": 1, "rules": 3}, "Filtered: 1 files, 3 rules"),
    ({"files": 0}, "Filtered: 0 files"),
    ({"rules": 1}, "Filtered: 1 rules"),
    ({"files": 2, "rules": 0}, "Filtered: 2 files, 0 rules"),
])
def test_text_filter_counts_use_count_first_format(hint: FiltersHint, expected: str) -> None:
    report = _report()
    report["filters_hint"] = hint

    text = renderers.TextRenderer().render(report)

    assert f"\n\n{expected}\n\nSummary:" in text


@pytest.mark.parametrize("pretty", [False, True])
def test_occurs_position_uses_report_order_within_each_rule(pretty: bool) -> None:
    first = _finding()
    first["has_occurs"] = True
    first["search_hint"] = None
    singleton = _finding(rule_id="rule-2")
    singleton["has_occurs"] = True
    singleton["search_hint"] = None
    second = deepcopy(first)
    location = second["location"]
    assert location is not None
    location["path"] = "other.html"
    report = _report(first, singleton, _finding(), second)
    original = deepcopy(report)

    text = renderers.TextRenderer().render(report)
    assert [line for line in text.splitlines() if line.startswith("[Error]")] == [
        "[Error] rule-1 (1/2)", "[Error] rule-2 (1/1)", "[Error] rule-1", "[Error] rule-1 (2/2)",
    ]

    findings = json.loads(renderers.JsonRenderer(pretty=pretty).render(report))["findings"]
    assert [item.get("found_hint") for item in findings] == [
        {"occurs": {"pos": 1, "total": 2}},
        {"occurs": {"pos": 1, "total": 1}},
        None,
        {"occurs": {"pos": 2, "total": 2}},
    ]
    assert "found_hint" not in findings[2]
    for item in (findings[0], findings[1], findings[3]):
        assert item["search_hint"] is None
        keys = list(item)
        assert keys[keys.index("search_hint") + 1] == "found_hint"
        assert "has_occurs" not in item
    assert report == original


def test_text_restores_blank_lines_before_excerpts_and_between_findings() -> None:
    finding = _finding(
        rule_id="string-combined", message="Triggered - TOKEN",
        source_excerpt="TOKEN a.b aXb",
    )
    finding["location"] = {
        "kind": "match", "path": "source/first.txt",
        "line": 1, "column": 11, "byte_offset": 10,
    }
    block = (
        "[Error] string-combined\n"
        "  Triggered - TOKEN\n"
        "  at source/first.txt:1:11\n\n"
        "  1 | TOKEN a.b aXb"
    )
    assert renderers.TextRenderer().render(_report(finding, finding)) == (
        _summary(errors=2) + block + "\n\n" + block + "\n\n\nCompleted.\n"
    )


@pytest.mark.parametrize(("severity", "color"), [
    ("error", "31"), ("warning", "93"), ("info", "36"), ("hint", "94"),
])
def test_color_renderer_colors_status_severity_and_excerpt(severity: str, color: str) -> None:
    finding = _finding(severity=severity)
    text = renderers.TextRenderer(color=True).render(_report(finding))
    status = "FAILED" if severity == "error" else "PASSED"
    status_color = "31" if status == "FAILED" else "32"
    assert text.startswith(f"Result: \x1b[{status_color}m{status}\x1b[0m (")
    assert f"\x1b[{color}m[{severity.capitalize()}] rule-1\x1b[0m" in text
    assert "\n  Use a stylesheet.\n" in text
    assert text.count("\x1b[2m") == 1
    colored_parts = (
        f"\x1b[{status_color}m{status}\x1b[0m",
        f"\x1b[{color}m[{severity.capitalize()}] rule-1\x1b[0m",
        '\x1b[2m  3 | <p style="color: red;">\x1b[0m',
    )
    for part in colored_parts:
        text = text.replace(part, "")
    assert "\x1b[" not in text


def test_text_origin_multiline_unknown_id_preserves_order_and_duplicates() -> None:
    finding = _finding(rule_id=None, message="First\r\nSecond\n", source_excerpt="é😀\r\nline\n")
    finding["location"] = {"kind": "origin", "path": "rules.yml", "line": 1, "column": 1, "byte_offset": 0}
    block = '[Error]\n  First\\nSecond\n  declared at rules.yml:1:1'
    assert renderers.TextRenderer().render(_report(finding, finding)) == (
        _summary(errors=2) + block + '\n\n' + block + '\n\n\nCompleted.\n'
    )


@pytest.mark.parametrize(("name", "severity", "title"), [
    ("fire", "warning", "Annotation (@fire)"),
    ("require", "error", "Annotation (@require)"),
    ("deny", "error", "Annotation (@deny)"),
    ("doc", "info", "Document(@doc)"),
    ("todo", "warning", "Message(@todo)"),
    ("warning", "warning", "Message(@warning)"),
])
def test_annotation_headers_retain_directive_identity(name: str, severity: str, title: str) -> None:
    finding = _finding(rule_id=None, severity=severity, message="Sample documentation.", source_excerpt="")
    finding["annotation"] = name
    finding["location"] = {"kind": "origin", "path": "source.js", "line": 1, "column": 1, "byte_offset": 0}
    assert renderers.TextRenderer().render(_report(finding)) == (
        _summary(errors=int(severity == "error"), warnings=int(severity == "warning"), info=int(severity == "info")) +
        f"[{severity.capitalize()}] {title}\n"
            "  Sample documentation.\n  declared at source.js:1:1\n\n\nCompleted.\n"
    )


def test_numbered_multiline_excerpt_preserves_original_start_line() -> None:
    finding = _finding(source_excerpt="first\r\nsecond\nthird")
    finding["location"]["line"] = 7
    assert "  7 | first\n  8 | second\n  9 | third\n" in renderers.TextRenderer().render(_report(finding))


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_excerpt_layout_counts_only_source_newlines(newline: str) -> None:
    """Request: refactor the line-number fix -> preserve blank lines without splitting controls."""
    finding = _finding(source_excerpt=newline.join(["    first\vpart\u2028tail", "", "    third"]))

    text = renderers.TextRenderer().render(_report(finding))

    assert "  3 | first\\x0bpart\\u2028tail\n  4 |\n  5 | third\n" in text


def test_character_truncated_excerpt_retains_tail_line_numbers() -> None:
    source = "\n".join(f"line{index} " + "x" * 20 for index in range(6))
    finding = _finding(source_excerpt=source)
    finding["location"]["line"] = 7
    report = ReportBuilder().build([finding])
    assert renderers.TextRenderer(output_lines_max=70).render(report) == (
        _summary(errors=1) + "[Error] rule-1\n"
            "  Use a stylesheet.\n  at sample.html:7:4\n\n"
        "  7 | line0 xxx ...\n  8 | line1 xxx ...\n  9 | line2 xxx ...\n"
        "  ...\n  11 | line4 xxx ...\n  12 | line5 xxxx ...\n\n\nCompleted.\n"
    )
    assert finding["source_excerpt"] == source


def test_exhausted_character_budget_retains_selected_line_numbers() -> None:
    """Request: prevent similar numbering problems -> retain coordinates when all selected text is empty."""
    finding = _finding(source_excerpt="\n".join(f"    line{index}" for index in range(7)))
    finding["location"]["line"] = 10

    text = renderers.TextRenderer(output_lines_max=2).render(_report(finding))

    assert text.endswith(
        "  10 |\n  11 |\n  12 |\n  ...\n  15 |\n  16 |\n\n\nCompleted.\n"
    )


def test_text_locationless_empty_message() -> None:
    finding = _finding(rule_id=None, message="", source_excerpt="")
    finding["location"] = None
    assert renderers.TextRenderer().render(_report(finding)) == (
        _summary(errors=1, files=0) + '[Error]\n\n\nCompleted.\n'
    )


def test_text_escapes_controls_in_all_fields() -> None:
    finding = _finding(rule_id="id\x1b\n", severity="err\x00", message="é😀\x1b[31m\t\x85\u202e",
                       source_excerpt="a\x08\x7f\r\nb")
    finding["location"] = {"kind": "match", "path": "p\n\t\x1b", "line": 1, "column": 1, "byte_offset": 0}
    report = _report(_finding())
    report["findings"] = [finding]
    text = renderers.TextRenderer().render(report)
    assert text == (_summary(errors=1) +
                    '[Err\\x00] id\\x1b\\n\n  é😀\\x1b[31m\\t\\x85\\u202e\n'
                    '  at p\\n\\t\\x1b:1:1\n\n  1 | a\\x08\\x7f\n  2 | b\n\n\nCompleted.\n')


def test_empty_renderers() -> None:
    assert renderers.TextRenderer().render(_report()) == (
        _summary(files=0) + "No findings.\n\n\nCompleted.\n"
    )
    assert renderers.JsonRenderer().render(_report()) == (
        '{"result":"passed","fix_required":0,"warnings":0,"summary":{"findings":0,"files":0,'
        '"by_severity":{"error":0,"warning":0,"info":0,"hint":0}},"findings":[]}\n'
    )


def test_renderer_base_is_abstract() -> None:
    with pytest.raises(TypeError):
        renderers.ReportRenderer()


def test_known_id_empty_message_has_only_id_and_location() -> None:
    report = _report(_finding(message="", source_excerpt=""))
    assert renderers.TextRenderer().render(report) == (
        _summary(errors=1) + "[Error] rule-1\n  at sample.html:3:4\n\n\nCompleted.\n"
    )


def test_zero_result_displays_rule_id_above_occurrence_message() -> None:
    finding = _finding(rule_id="string-zero", source_excerpt="",
                       message="Required text missing. (Found 0 matches; Condition: == 0)")
    finding["location"] = None
    assert renderers.TextRenderer().render(_report(finding)) == (
        _summary(errors=1, files=0) + "[Error] string-zero\n"
        "  Required text missing. (Found 0 matches; Condition: == 0)\n\n\nCompleted.\n"
    )


@pytest.mark.parametrize(("severities", "status", "errors", "warnings"), [
    ([], "passed", 0, 0),
    (["warning", "info", "hint"], "passed", 0, 1),
    (["error", "error", "hint"], "failed", 2, 0),
])
def test_report_result_counts_all_four_severities(severities, status, errors, warnings) -> None:
    findings = [_finding(severity=severity) for severity in severities]
    if findings:
        findings[0]["location"]["kind"] = "origin"
    report = ReportBuilder().build(findings)
    assert report["result"] == status
    assert report["fix_required"] == errors
    assert report["warnings"] == warnings
    assert report["summary"]["by_severity"] == {
        severity: severities.count(severity) for severity in ("error", "warning", "info", "hint")
    }
    assert sum(report["summary"]["by_severity"].values()) == len(findings)


def test_text_excerpt_defaults_to_five_dedented_original_lines() -> None:
    finding = _finding(source_excerpt="\n".join(f"    line{index}" for index in range(1, 8)))
    finding["location"]["line"] = 10
    report = ReportBuilder().build([finding])
    assert renderers.TextRenderer().render(report) == (
        "Result: FAILED (1 error to fix)\n\n"
        "Summary: 1 finding in 1 file\n"
        "  Error: 1 / Warning: 0 / Info: 0 / Hint: 0\n\n---\n"
            "[Error] rule-1\n  Use a stylesheet.\n  at sample.html:10:4\n\n"
        "  10 | line1\n  11 | line2\n  12 | line3\n"
        "  ...\n  15 | line6\n  16 | line7\n\n\nCompleted.\n"
    )
    assert finding["source_excerpt"].startswith("    line1")


@pytest.mark.parametrize(("maximum", "expected"), [
    (1, "  10 | first\n  ...\n"),
    (2, "  10 | first\n  ...\n  12 | third\n"),
    (3, "  10 | first\n  11 |\n  12 | third\n"),
    (4, "  10 | first\n  11 |\n  12 | third\n"),
])
def test_excerpt_limit_boundaries_preserve_blank_source_lines(maximum, expected):
    finding = _finding(source_excerpt="    first\n\n    third")
    finding["location"]["line"] = 10
    text = renderers.TextRenderer(output_excerpt_lines_max=maximum).render(_report(finding))
    assert text.endswith(expected + "\n\nCompleted.\n")
    assert "\n  \n" not in text


def test_multiline_message_preserves_json_crlf_and_escapes_text_without_mutation():
    finding = _finding(message="First\r\n\r\nSecond \t", source_excerpt="")
    report = _report(finding)
    original = deepcopy(report)
    assert "  First\\n\\nSecond\n" in renderers.TextRenderer().render(report)
    assert json.loads(renderers.JsonRenderer().render(report))["findings"][0]["message"] == "First\r\n\r\nSecond \t"
    assert report == original


def test_character_budget_does_not_shorten_an_excerpt_already_within_limit():
    finding = _finding(source_excerpt="a" * 60 + "\nx\ny")
    text = renderers.TextRenderer(output_lines_max=65).render(_report(finding))
    assert f"  3 | {'a' * 60}\n  4 | x\n  5 | y\n" in text


def test_invalid_finding_severity_is_an_explicit_error():
    with pytest.raises(ValueError, match="Unsupported finding severity"):
        ReportBuilder().build([_finding(severity="unknown")])


@pytest.mark.parametrize(("limit", "head", "tail"), [(20, 16, 0), (60, 26, 27)])
def test_one_long_text_source_line_is_shortened_without_losing_its_number(
    limit: int, head: int, tail: int,
) -> None:
    source = "0123456789" * 20
    report = _report(_finding(source_excerpt=source))
    expected = source[:head] + ("  ...  " + source[-tail:] if tail else " ...")
    text = renderers.TextRenderer(output_lines_max=limit).render(report)
    assert text.endswith(f"  3 | {expected}\n\n\nCompleted.\n")
    assert len(expected) == limit
    assert report["findings"][0]["source_excerpt"] == source
    assert json.loads(renderers.JsonRenderer().render(report))["findings"][0]["source_excerpt"] == source
