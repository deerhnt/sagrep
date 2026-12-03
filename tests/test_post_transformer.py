import os
from pathlib import Path

import pytest

from sagrep.config_rule.rule_converter import FilePathConverter
from sagrep.output_build.models import Report
from sagrep.output_build.report_builder import ReportBuilder
from sagrep.output_build.renderers import JsonRenderer, TextRenderer
from sagrep.output_build.transformer import FindingConverter, PreTransformer
from sagrep.extended_directive.occurs import ZeroMatchFinding


def _finding_converter(working_path: Path | None = None) -> FindingConverter:
    base_path = working_path if working_path is not None else Path.cwd()
    return FindingConverter(FilePathConverter(base_path, base_path))


def test_transforms_ast_grep_finding_to_sagrep_format():
    finding = {
        "ruleId": "rule-1",
        "language": "Html",
        "severity": "error",
        "message": "Use a stylesheet.",
        "file": "sample.html",
        "text": "style=\"color: red;\"",
        "lines": "<p style=\"color: red;\">",
        "range": {
            "byteOffset": {"start": 10, "end": 28},
            "start": {"line": 2, "column": 3},
            "end": {"line": 2, "column": 21},
        },
    }

    result = _finding_converter().transform([finding])

    assert result == [
        {
            "rule_id": "rule-1",
            "language": "Html",
            "severity": "error",
            "message": "Use a stylesheet.",
            "search_hint": None,
            "location": {"kind": "match", "path": "sample.html", "line": 3, "column": 4, "byte_offset": 10},
            "matched_text": "style=\"color: red;\"",
            "source_excerpt": "<p style=\"color: red;\">",
        }
    ]


def test_split_ast_result_excerpt_starts_at_each_match_line() -> None:
    """Request: fix excerpt lines after AST result splitting -> show each match at its actual source line."""
    source = (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n'
        '<section class="w-[37rem]">First</section>\n'
        '<div class="bg-[#0f172a]">Second</div>\n'
    )
    finding = {
        "ruleId": "tailwind-arbitrary-value-html",
        "language": "Html",
        "severity": "warning",
        "message": "An arbitrary Tailwind value was found.",
        "file": "source/errors/css-tailwind.html",
        "text": source,
        "lines": source,
        "metadata": {"find": r'class="[^\"]+"'},
        "range": {
            "byteOffset": {"start": 0, "end": len(source.encode("utf-8"))},
            "start": {"line": 0, "column": 0},
            "end": {"line": 4, "column": 0},
        },
    }
    pieces = PreTransformer().transform([finding])
    report = ReportBuilder().build(_finding_converter().transform(pieces))

    rendered = TextRenderer().render(report)

    assert "  3 | <section class=\"w-[37rem]\">First</section>" in rendered
    assert "  4 | <div class=\"bg-[#0f172a]\">Second</div>" in rendered
    assert "  3 | <!DOCTYPE html>" not in rendered


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
@pytest.mark.parametrize("pattern", [
    r"first\(\)|second\(\)",
    r"(?=first|second)",
    r"first\(\),\r?\n|second\(\)\r?\n",
])
def test_split_excerpt_numbers_reach_rendering_without_rebasing(newline: str, pattern: str) -> None:
    """Request: review the line-number fix -> retain source coordinates through rendering."""
    text = "wrap(\n        first(),\n        second()\n    )".replace("\n", newline)
    source = "    const calls = " + text + ";"
    finding = {
        "file": "source.js", "text": text, "lines": source, "metadata": {"find": pattern},
        "range": {
            "byteOffset": {"start": 100, "end": 100 + len(text.encode("utf-8"))},
            "start": {"line": 5, "column": 18},
            "end": {"line": 8, "column": 5},
        },
    }

    pieces = PreTransformer().transform([finding])
    report = ReportBuilder().build(_finding_converter().transform(pieces))
    rendered = TextRenderer().render(report)

    assert [piece["lines"] for piece in pieces] == ["        first(),", "        second()"]
    assert [item["location"] for item in report["findings"]] == [
        {"kind": "match", "path": "source.js", "line": line, "column": 9,
         "byte_offset": 100 + text.index(name)}
        for line, name in [(7, "first"), (8, "second")]
    ]
    assert "  7 | first(),\n" in rendered
    assert "  8 | second()\n" in rendered
    assert finding["lines"] == source


def test_split_multiline_excerpt_limits_preserve_each_match_source_numbers() -> None:
    """Request: prevent similar numbering problems -> retain split coordinates through both excerpt limits."""
    source = "header\nBEGIN\none\ntwo\nthree\nEND\nbetween\nBEGIN\nfour\nfive\nsix\nEND\nfooter"
    finding = {
        "file": "source.txt", "text": source, "lines": source,
        "metadata": {"find": "(?s)BEGIN.*?END"},
        "range": {
            "byteOffset": {"start": 100, "end": 100 + len(source)},
            "start": {"line": 4, "column": 0},
            "end": {"line": 16, "column": 6},
        },
    }

    pieces = PreTransformer().transform([finding])
    report = ReportBuilder().build(_finding_converter().transform(pieces))
    rendered = TextRenderer(output_excerpt_lines_max=3, output_lines_max=9).render(report)

    numbered_lines = [line.split(" |", 1) for line in rendered.splitlines() if " |" in line]
    assert [int(number) for number, _ in numbered_lines] == [6, 7, 10, 12, 13, 16]
    contents = [content.removeprefix(" ") for _, content in numbered_lines]
    assert all(sum(map(len, contents[start:start + 3])) + 2 <= 9 for start in (0, 3))
    assert rendered.count("  ...\n") == 2
    assert [item["source_excerpt"] for item in report["findings"]] == [
        "BEGIN\none\ntwo\nthree\nEND", "BEGIN\nfour\nfive\nsix\nEND",
    ]


@pytest.mark.parametrize(("line", "column", "byte_offset"), [(0, 0, 0), (9, 15, 155)])
def test_native_positions_are_one_based_in_json_and_text(line: int, column: int, byte_offset: int) -> None:
    finding = {
        "file": "source.py",
        "text": "TOKEN",
        "range": {
            "start": {"line": line, "column": column},
            "end": {"line": line, "column": column + 5},
            "byteOffset": {"start": byte_offset, "end": byte_offset + 5},
        },
    }
    findings = _finding_converter().transform([finding])
    report: Report = ReportBuilder().build(findings)

    assert findings[0]["location"] == {
        "kind": "match", "path": "source.py",
        "line": line + 1, "column": column + 1, "byte_offset": byte_offset,
    }
    assert f'"line":{line + 1},"column":{column + 1}' in JsonRenderer().render(report)
    assert f"source.py:{line + 1}:{column + 1}" in TextRenderer().render(report)
    assert finding["range"]["start"] == {"line": line, "column": column}


def test_transform_branches_places_native_findings_before_zero_matches():
    finding = {
        "ruleId": "native-rule",
        "file": "sample.html",
        "range": {
            "byteOffset": {"start": 10, "end": 15},
            "start": {"line": 2, "column": 3},
            "end": {"line": 2, "column": 8},
        },
    }
    zero_match = ZeroMatchFinding("zero-rule", "warning", "Missing.")
    transformer = _finding_converter()

    result = transformer.transform_branches([finding], [zero_match], (), ())

    assert result[0] == transformer.transform([finding])[0]
    assert [item["rule_id"] for item in result] == ["native-rule", "zero-rule"]
    assert result[1]["severity"] == "warning"
    assert result[1]["message"] == "Missing."
    assert result[1]["location"] is result[1]["language"] is None
    assert result[1]["matched_text"] == result[1]["source_excerpt"] == ""


def test_transform_branches_returns_no_findings_for_empty_lists():
    assert _finding_converter().transform_branches([], [], (), ()) == []


@pytest.mark.parametrize(("native_path", "expected"), [
    ("../code_samples/apply/apply_test1.html", "../code_samples/apply/apply_test1.html"),
    (
        r"../code_samples\apply\apply_test1.html",
        "../code_samples/apply/apply_test1.html" if os.name == "nt" else r"../code_samples\apply\apply_test1.html",
    ),
])
def test_renders_finding_path_using_host_separators(native_path: str, expected: str):
    finding = {
        "file": native_path,
        "range": {
            "byteOffset": {"start": 0, "end": 1},
            "start": {"line": 1, "column": 1},
            "end": {"line": 1, "column": 2},
        },
    }

    result = _finding_converter().transform([finding])

    assert result[0]["location"]["path"] == expected


def test_renders_absolute_finding_path_relative_to_working_path(tmp_path):
    working_path = tmp_path / "work"
    finding = {
        "file": str(tmp_path / "target" / "sample.php"),
        "range": {
            "byteOffset": {"start": 0, "end": 1},
            "start": {"line": 1, "column": 1},
            "end": {"line": 1, "column": 2},
        },
    }

    result = _finding_converter(working_path).transform([finding])

    assert result[0]["location"]["path"] == "../target/sample.php"
