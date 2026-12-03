"""Verify the approved format-neutral output contract."""

from copy import deepcopy
import json
from pathlib import Path
import shutil
import subprocess

import pytest

from sagrep.config_rule.rule_converter import FilePathConverter
from sagrep.extended_directive.occurs import ZeroMatchFinding
from sagrep.output_build.models import Finding
from sagrep.output_build.transformer import FindingConverter
from sagrep.output_build.report_builder import ReportBuilder
from sagrep.output_build.renderers import JsonRenderer, TextRenderer
from sagrep.annotation.models import AnnotationDirective, AnnotationFindRule, AnnotationResult, FoundMatch
from sagrep.annotation.source import SourceText
from sagrep.string_search.matching import PositionResolver


def test_native_report_uses_only_shared_contract(tmp_path: Path) -> None:
    converter = FindingConverter(FilePathConverter(tmp_path, tmp_path))
    native = {
        "file": "source.js", "language": "JavaScript", "text": "foo()", "lines": "/*é😀*/foo()",
        "range": {"start": {"line": 0, "column": 6}, "end": {"line": 0, "column": 11},
                  "byteOffset": {"start": 10, "end": 15}},
    }
    result = ReportBuilder().build(converter.transform([native]))
    assert result == {
        "result": "passed", "fix_required": 0, "warnings": 0,
        "summary": {"findings": 1, "files": 1,
                    "by_severity": {"error": 0, "warning": 0, "info": 1, "hint": 0}},
        "findings": [{"rule_id": None, "severity": "info", "message": "Triggered.", "language": "JavaScript", "search_hint": None,
                      "location": {"kind": "match", "path": "source.js", "line": 1, "column": 7, "byte_offset": 10},
                      "matched_text": "foo()", "source_excerpt": "/*é😀*/foo()"}],
    }


def test_zero_report_has_no_invented_location(tmp_path: Path) -> None:
    converter = FindingConverter(FilePathConverter(tmp_path, tmp_path))
    result = converter.transform_branches([], [ZeroMatchFinding("missing", "warning", "Required")], (), ())
    assert result == [{"rule_id": "missing", "language": None, "severity": "warning", "message": "Required", "search_hint": None,
                       "location": None, "matched_text": "", "source_excerpt": ""}]


@pytest.mark.parametrize("limit", [-1, 0, 1, 4, 49, 50, 51, 100, 101])
def test_report_limits_do_not_mutate_inputs(limit: int) -> None:
    value = "é😀" * 50
    findings = [{"rule_id": None, "language": None, "severity": "error", "message": "",
                 "location": {"kind": "origin", "path": "rules.yml", "line": 1, "column": 1, "byte_offset": 0},
                 "matched_text": value, "source_excerpt": value}]
    original = deepcopy(findings)
    report = ReportBuilder().build(findings)
    result = json.loads(JsonRenderer(output_text_max=limit, output_lines_max=limit).render(report))
    assert findings == original
    expected = value
    if 0 < limit < len(value):
        if limit < 50:
            expected = " ..."[:limit] if limit <= 4 else value[:limit - 4] + " ..."
        else:
            head = (limit - 7) // 2
            expected = value[:head] + "  ...  " + value[-(limit - 7 - head):]
    assert result["findings"][0]["matched_text"] == expected
    assert result["findings"][0]["source_excerpt"] == expected
    assert result["summary"] == {"findings": 1, "files": 1,
                                "by_severity": {"error": 1, "warning": 0, "info": 0, "hint": 0}}
    report_copy = deepcopy(result)
    assert json.loads(JsonRenderer().render(result)) == result
    assert "\n[Error]\n  declared at rules.yml:1:1\n" in TextRenderer().render(report)
    assert "  1 | " not in TextRenderer().render(report)
    assert result == report_copy
    assert findings == original


def test_annotation_without_origin_remains_locationless(tmp_path: Path) -> None:
    converter = FindingConverter(FilePathConverter(tmp_path, tmp_path))
    result = converter.transform_annotations((AnnotationResult(
        AnnotationDirective("require", message="Required"), "", None, 0, 0, 0, (),
    ),))
    assert result == [{"rule_id": None, "language": None, "severity": "error", "message": "Required", "search_hint": None,
                       "location": None, "matched_text": "", "source_excerpt": "", "annotation": "require"}]


def test_custom_dynamic_message_keeps_text_but_uses_scope_in_title(tmp_path: Path) -> None:
    path = tmp_path / "source.js"
    result = AnnotationResult(
        AnnotationDirective("fire", severity="warning", message="Review this call."),
        "JavaScript", path, 1, 1, 0,
        ((path, FoundMatch("TOKEN", 0, 5, 1, 1)),),
        find_rule=AnnotationFindRule("TOKEN", False),
        scope_kind="method", scope_names=("run",),
    )

    finding = FindingConverter(FilePathConverter(tmp_path, tmp_path)).transform_annotations((result,))[0]
    report = ReportBuilder().build([finding])
    text = TextRenderer().render(report)

    assert finding["message"] == "Review this call."
    assert "Annotation (@fire / method)" in text
    assert "annotation_scope" not in json.loads(JsonRenderer().render(report))["findings"][0]


@pytest.mark.parametrize(("name", "present", "regex", "expected"), [
    ("fire", True, False, 'Found text "TOKEN".'),
    ("require", False, False, 'Required text "TOKEN" was not found.'),
    ("deny", True, False, 'Disallowed text "TOKEN" was found.'),
    ("fire", False, False, 'Text "TOKEN" was not found.'),
    ("require", True, False, 'Required text "TOKEN" was found.'),
    ("deny", False, False, 'Disallowed text "TOKEN" was not found.'),
    ("fire", True, True, 'Matched regex "TOKEN".'),
    ("require", False, True, 'Required regex "TOKEN" did not match.'),
    ("deny", True, True, 'Disallowed regex "TOKEN" matched.'),
])
def test_annotation_messages_describe_expression_and_actual_result(
    tmp_path: Path, name: str, present: bool, regex: bool, expected: str,
) -> None:
    path = tmp_path / "source.js"
    matches = ((path, FoundMatch("TOKEN", 0, 5, 7, 15, lines='emit("TOKEN");')),) if present else ()
    result = AnnotationResult(
        AnnotationDirective(name), "JavaScript", path, 2, 1, 0, matches,
        find_rule=AnnotationFindRule("TOKEN", regex),
    )
    finding = FindingConverter(FilePathConverter(tmp_path, tmp_path)).transform_annotations((result,))[0]
    assert finding["annotation"] == name
    assert finding["message"] == expected
    assert finding["rule_id"] is None
    assert finding["location"]["kind"] == ("match" if present else "origin")
    report = ReportBuilder().build([finding])
    assert ("\n\n  - | TOKEN\n" in TextRenderer().render(report)) == (not present)
    public_finding = finding.copy()
    public_finding.pop("zero_match_condition", None)
    assert json.loads(JsonRenderer().render(report))["findings"][0] == public_finding


@pytest.mark.parametrize("source", [
    '/*ab*/foo();', '/*é😀*/foo();', '/*café*/foo();', '/*e\u0301*/foo();',
    '\t/*é😀*/foo();', '//é😀\n/*é😀*/foo();', '//é😀\r\n/*é😀*/foo();',
    '/*é😀*/foo("é😀");', '/*é😀*/foo(\r\n"é😀"\r\n);',
])
@pytest.mark.parametrize(("mode", "stdin"), [("run", False), ("scan", True)])
def test_native_unicode_coordinates_reach_public_report(tmp_path: Path, source: str, mode: str, stdin: bool) -> None:
    path = tmp_path / "source.js"
    path.write_bytes(source.encode("utf-8"))
    executable = shutil.which("ast-grep")
    assert executable is not None, "Native coordinate regression tests require ast-grep"
    args = [executable, mode, "--json=compact"]
    if mode == "run":
        args += ["--pattern", "foo($$$ARGS)", "--lang", "JavaScript"]
    else:
        rule = tmp_path / "probe.yml"
        rule.write_text('id: probe\nlanguage: JavaScript\nrule:\n  pattern: foo($$$ARGS)\n', encoding="utf-8")
        args += ["--rule", str(rule)]
    args += ["--stdin"] if stdin else [str(path)]
    response = subprocess.run(args, input=source.encode("utf-8") if stdin else None,
                              capture_output=True, cwd=tmp_path, check=False)
    assert response.returncode == 0, response.stderr.decode("utf-8", errors="replace")
    native = json.loads(response.stdout)
    assert len(native) == 1
    start = source.index("foo(")
    end = source.rindex(")") + 1
    indexed = SourceText(source.encode("utf-8"))
    for label, offset in [("start", start), ("end", end)]:
        byte, line, column = PositionResolver().resolve(source, [offset])[0]
        assert indexed.line_column(offset) == (line, column)
        assert native[0]["range"][label] == {"line": line - 1, "column": column - 1}
        assert native[0]["range"]["byteOffset"][label] == byte
    result = FindingConverter(FilePathConverter(tmp_path, tmp_path)).transform(native)[0]
    byte, line, column = PositionResolver().resolve(source, [start])[0]
    assert result["location"] == {"kind": "match", "path": "STDIN" if stdin else "source.js",
                                  "line": line, "column": column, "byte_offset": byte}
    assert result["matched_text"] == source[start:end]


def test_independent_text_and_excerpt_limits() -> None:
    findings: list[Finding] = [{
        "rule_id": "rule-1", "language": None, "severity": "error", "message": "",
        "location": None, "matched_text": "abcdefghij", "source_excerpt": "klmnopqrst",
    }]
    report = ReportBuilder().build(findings)
    result = json.loads(JsonRenderer(output_text_max=7, output_lines_max=8).render(report))

    assert result["findings"][0]["matched_text"] == "abc ..."
    assert result["findings"][0]["source_excerpt"] == "klmn ..."


def test_summary_counts_findings_and_distinct_location_paths() -> None:
    findings: list[Finding] = [
        {"rule_id": "same", "language": None, "severity": "error", "message": "",
         "location": {"kind": "match", "path": "a.js", "line": 0, "column": 0, "byte_offset": 0},
         "matched_text": "", "source_excerpt": ""},
        {"rule_id": "same", "language": None, "severity": "error", "message": "",
         "location": {"kind": "match", "path": "a.js", "line": 0, "column": 0, "byte_offset": 0},
         "matched_text": "", "source_excerpt": ""},
        {"rule_id": None, "language": None, "severity": "error", "message": "",
         "location": {"kind": "origin", "path": "b.js", "line": 0, "column": 0, "byte_offset": 0},
         "matched_text": "", "source_excerpt": ""},
        {"rule_id": None, "language": None, "severity": "error", "message": "",
         "location": None, "matched_text": "", "source_excerpt": ""},
    ]
    result = ReportBuilder().build(findings)

    assert result["summary"] == {
        "findings": 4, "files": 2,
        "by_severity": {"error": 4, "warning": 0, "info": 0, "hint": 0},
    }
    assert result["findings"] == findings
    assert result["findings"] is not findings


def test_report_omits_rule_directory_origins_before_aggregation(tmp_path: Path) -> None:
    excluded: Finding = {
        "rule_id": None, "language": None, "search_hint": None,
        "message": "Excluded YAML message", "matched_text": "", "source_excerpt": "",
        "severity": "error",
        "location": {"kind": "origin", "path": "src/.rules/messages.yml", "line": 1, "column": 1, "byte_offset": 0},
    }
    included: Finding = {
        **excluded, "severity": "info", "message": "Included message",
        "location": {"kind": "origin", "path": "src/.rules-backup/example.js", "line": 1, "column": 1, "byte_offset": 0},
    }
    zero: Finding = {**included, "rule_id": "zero", "location": None}
    report = ReportBuilder(tmp_path).build([excluded, included, included, excluded, zero])

    assert report["findings"] == [included, included, zero]
    assert report["result"] == "passed"
    assert report["fix_required"] == 0
    assert report["summary"] == {
        "findings": 3, "files": 1, "by_severity": {"error": 0, "warning": 0, "info": 3, "hint": 0},
    }
