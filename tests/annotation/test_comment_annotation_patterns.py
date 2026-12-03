"""Verify Comment Annotation from marker discovery through public findings.

Run: python -m pytest tests/annotation/test_comment_annotation_patterns.py -q
Select scopes: python -m pytest tests/annotation/test_comment_annotation_patterns.py -q -k scope
"""

import json
from pathlib import Path

import pytest

from sagrep.annotation.comment_annotation import CommentAnnotationRuleExtractor
from sagrep.annotation.comment_markers import CommentMarkerDiscovery, CommentMarkerRouter
from sagrep.annotation.matcher import AnnotationMatcher
from sagrep.annotation.models import AnnotationResult
from sagrep.config_rule.rule_converter import FilePathConverter
from sagrep.extended_directive.occurs import AnnotationEvaluator
from sagrep.output_build.models import Finding
from sagrep.output_build.transformer import FindingConverter


def _analyze(path: Path, source: str) -> tuple[tuple[AnnotationResult, ...], list[Finding]]:
    """Write original bytes and execute the real Comment discovery/matching/output path."""
    path.write_bytes(source.encode("utf-8"))
    markers = CommentMarkerDiscovery().discover_files((path,))
    routes = CommentMarkerRouter().route_sources((path,), markers)
    inputs = CommentAnnotationRuleExtractor().extract_sources(routes)
    raw = AnnotationMatcher().search_batch((), inputs, (path.parent,))
    accepted = AnnotationEvaluator().process(raw)
    converter = FindingConverter(FilePathConverter(path.parent, path.parent))
    return raw, converter.transform_annotations(accepted)


@pytest.mark.parametrize(("options", "value", "body", "matches"), [
    pytest.param("", "a.b[0]+?", "aXb0 a.b[0]+? a.b[0]+?", ("a.b[0]+?",) * 2, id="literal-metacharacters"),
    pytest.param("", "snow café", "snow café snow cafe", ("snow café",), id="unicode"),
    pytest.param("", "[broken", "[broken broken", ("[broken",), id="literal-invalid-regex"),
    pytest.param("", "(?i)needle", "(?i)needle NEEDLE", ("(?i)needle",), id="inline-flags-literal"),
    pytest.param("", '"/text/"', "/text/ text", ("/text/",), id="quoted-slashes"),
    pytest.param("regex", '"/text/"', "/text/ text", ("text", "text"), id="explicit-regex-overrides-quotes"),
    pytest.param("regex", r"ID-(\d+)", "ID-12 ID-345 ID-x", ("ID-12", "ID-345"), id="captures"),
    pytest.param("", "/needle/i", "needle NEEDLE Needle", ("needle", "NEEDLE", "Needle"), id="ignore-case"),
    pytest.param("regex", "(?i)needle", "needle NEEDLE", ("needle", "NEEDLE"), id="inline-regex-flags"),
    pytest.param("", r"/a\/b/", "a/b aXb a/b", ("a/b", "a/b"), id="escaped-slash"),
    pytest.param("", "/^NEEDLE$/m", "\r\nNEEDLE\nNEEDLE\n", ("NEEDLE", "NEEDLE"), id="multiline"),
    pytest.param("", "/BEGIN.*?END/s", "BEGIN\r\nEND", ("BEGIN\r\nEND",), id="dotall"),
    pytest.param("regex", r"\bcat\b", "cat scat catfish cat", ("cat", "cat"), id="word-boundaries"),
    pytest.param("regex", r"\b([a-z]+)-\1\b", "echo-echo echo-other", ("echo-echo",), id="backreference"),
    pytest.param("regex", "NEVER_[0-9]+", "other", (), id="absent-regex"),
    pytest.param("", "NEVER_LITERAL", "other", (), id="absent-literal"),
])
def test_comment_patterns_preserve_defaults_and_original_positions(
    tmp_path: Path, options: str, value: str, body: str, matches: tuple[str, ...],
) -> None:
    """Request: specification-based patterns -> check raw matches, default counts, and locations."""
    name = "fire"
    header = f"{name}({options})" if options else name
    source = f"// @{header}: {value}\r\nconst payload = `é🙂 {body}`;\r\n/* {body} */\r\n"

    raw, findings = _analyze(tmp_path / "case.js", source)

    assert len(raw) == 1
    assert [match.text for _, match in raw[0].matches] == list(matches)
    assert [match.groups for _, match in raw[0].matches] == (
        [("12",), ("345",)] if value == r"ID-(\d+)" else
        [("echo",)] if value == r"\b([a-z]+)-\1\b" else [()] * len(matches)
    )
    assert [finding["matched_text"] for finding in findings] == list(matches)
    source_bytes = source.encode("utf-8")
    previous_offset = source_bytes.index(b"const payload") - 1
    for finding in findings:
        assert finding["rule_id"] is None
        assert finding["severity"] == "warning"
        assert finding["annotation"] == name
        expression = raw[0].find_rule.search_pattern
        quoted = json.dumps(expression, ensure_ascii=False)
        assert finding["message"] == (
            f'Matched regex {quoted} in "case.js".'
            if raw[0].find_rule.is_regex
            else f'Found text {quoted} in "case.js".'
        )
        location = finding["location"]
        assert location is not None
        assert location["path"] == "case.js"
        offset = location["byte_offset"]
        text = finding["matched_text"]
        assert previous_offset < offset < source_bytes.index(b"/*")
        assert source_bytes[offset:offset + len(text.encode("utf-8"))].decode("utf-8") == text
        prefix = source_bytes[:offset].decode("utf-8")
        assert location["kind"] == "match"
        assert location["line"] == prefix.count("\n") + 1
        assert location["column"] == len(prefix.rsplit("\n", 1)[-1]) + 1
        previous_offset = offset


@pytest.mark.parametrize(("condition", "body", "expected"), [
    ("=0", "other", 1), ("==0", "token", 0),
    ("!=2", "token token", 0), ("<2", "token", 1),
    ("<=2", "token token", 2), (">2", "token token", 0),
    (">=2", "token token", 2), ("2=>", "token token", 2),
    ("2-", "token", 0), ("1-2", "token token", 2),
    (">=1,<=2", "token token token", 0), ("<1", "other", 1),
])
def test_comment_regex_counts_replace_directive_defaults(
    tmp_path: Path, condition: str, body: str, expected: int,
) -> None:
    """Request: specification-based patterns -> evaluate every count form after actual matching."""
    name = "fire"
    source = f"// @{name}(regex, warning, {condition}): \\btoken\\b\nconst text = `{body}`;\n"

    raw, findings = _analyze(tmp_path / "case.js", source)

    assert len(raw[0].matches) == body.count("token")
    assert len(findings) == expected
    for finding in findings:
        assert finding["severity"] == "warning"
        assert finding["matched_text"] == ("token" if "token" in body else "")
        assert finding["location"] is not None
        assert finding["location"]["kind"] == ("match" if "token" in body else "origin")


@pytest.mark.parametrize("mode", ["literal", "regex"])
@pytest.mark.parametrize("scope", ["file", "next-class", "next-method", "enclosing-method"])
def test_comment_scope_follows_the_marker_syntax(
    tmp_path: Path, mode: str, scope: str,
) -> None:
    """Request: specification-based patterns -> count only the resolved file/class/method."""
    name = "fire"
    count = 4 if scope == "file" else 2 if scope == "next-class" else 1
    options = f"={count}" if mode == "literal" else f"regex, ={count}"
    value = "target.1" if mode == "literal" else r"target\.\d"
    marker = f"// @{name}({options}): {value}\n"
    selected = '  selected() { return "target.1"; }\n'
    if scope == "enclosing-method":
        selected = '  selected() {\n    ' + marker + '    return "target.1";\n  }\n'
    elif scope == "next-method":
        selected = "  " + marker + selected
    source = (
        (marker if scope == "file" else '') + 'const top = "target.1";\n'
        + (marker if scope == "next-class" else '') + 'class Selected {\n'
        + selected + '  other() { return "target.1"; }\n}\n'
        + 'class Outside { value = "target.1"; }\n'
    )

    raw, findings = _analyze(tmp_path / "case.js", source)

    assert len(raw) == 1
    assert len(raw[0].matches) == count
    assert [finding["matched_text"] for finding in findings] == ["target.1"] * count
    scope_start = 0 if scope == "file" else source.index("class Selected") if scope == "next-class" else source.index("  selected()")
    scope_end = len(source) if scope == "file" else source.index("class Outside") if scope == "next-class" else source.index("  other()")
    for finding in findings:
        assert finding["location"] is not None
        assert scope_start <= finding["location"]["byte_offset"] < scope_end


@pytest.mark.parametrize(("scope_source", "context"), [
    (
        "// {marker}\nclass Example {{ const value = \"{body}\"; }}\n",
        'in "Example" class',
    ),
    (
        "class Example {{\n  run() {{\n    // {marker}\n    return \"{body}\";\n  }}\n}}\n",
        'in "run" method',
    ),
])
@pytest.mark.parametrize(("directive", "options", "body", "message"), [
    ("fire", "", "TOKEN", 'Found text "TOKEN"'),
    ("fire", "(=0)", "OTHER", 'Text "TOKEN" was not found'),
    ("require", "", "OTHER", 'Required text "TOKEN" was not found'),
    ("require", "(>=1)", "TOKEN", 'Required text "TOKEN" was found'),
    ("deny", "", "TOKEN", 'Disallowed text "TOKEN" was found'),
    ("deny", "(=0)", "OTHER", 'Disallowed text "TOKEN" was not found'),
])
def test_comment_condition_messages_retain_class_and_method_context(
    tmp_path: Path, scope_source: str, context: str,
    directive: str, options: str, body: str, message: str,
) -> None:
    marker = f"@{directive}{options}: TOKEN"
    raw, findings = _analyze(
        tmp_path / "case.js", scope_source.format(marker=marker, body=body),
    )

    assert len(raw) == 1
    assert len(findings) == 1
    assert findings[0]["message"] == f"{message} {context}."


def test_python_comment_result_retains_the_resolved_method_name(tmp_path: Path) -> None:
    source = (
        "class Example:\n"
        "    def run(self):\n"
        "        # @fire: TOKEN\n"
        "        return \"TOKEN\"\n"
    )

    raw, findings = _analyze(tmp_path / "case.py", source)

    assert raw[0].scope_kind == "method"
    assert raw[0].scope_names == ("run",)
    assert findings[0]["message"] == 'Found text "TOKEN" in "run" method.'


@pytest.mark.parametrize("name", ["fire", "require", "deny"])
def test_comment_method_absence_ignores_matches_outside_the_scope(tmp_path: Path, name: str) -> None:
    """Request: specification-based patterns -> outside matches must not satisfy a method condition."""
    source = (
        f'class Selected {{\n  // @{name}: token\n'
        '  selected() { return "other"; }\n  other() { return "token"; }\n}\n'
        'const outside = "token";\n'
    )

    raw, findings = _analyze(tmp_path / "case.js", source)

    assert raw[0].matches == ()
    assert len(findings) == (1 if name == "require" else 0)
    if findings:
        assert findings[0]["location"] == {
            "kind": "origin", "path": "case.js", "line": 2, "column": 3,
            "byte_offset": source.index("//"),
        }


@pytest.mark.parametrize("name", ["fire", "require", "deny"])
def test_comment_zero_width_regex_matches_keep_match_locations(tmp_path: Path, name: str) -> None:
    """Request: specification-based patterns -> distinguish empty matches from zero-count origins."""
    source = f'// @{name}(regex, =2): (?=aba)\nconst payload = "é🙂 ababa";\n'

    raw, findings = _analyze(tmp_path / "case.js", source)

    assert len(raw[0].matches) == 2
    start = source.encode("utf-8").rindex(b"ababa")
    assert [finding["matched_text"] for finding in findings] == ["", ""]
    assert [finding["location"] for finding in findings] == [
        {"kind": "match", "path": "case.js", "line": 2,
         "column": len('const payload = "é🙂 ') + 1 + displacement, "byte_offset": start + displacement}
        for displacement in (0, 2)
    ]


def test_comment_multiple_directives_preserve_separate_results(tmp_path: Path) -> None:
    """Request: specification-based patterns -> each directive keeps its identity at equal spans."""
    source = (
        '// @fire(=2): token @require(=2): token @deny(=2): token\n'
        'const value = "token token";\n'
    )

    raw, findings = _analyze(tmp_path / "case.js", source)

    assert [result.directive.directive_name for result in raw] == ["fire", "require", "deny"]
    assert [len(result.matches) for result in raw] == [2, 2, 2]
    assert len(findings) == 6
    assert [finding["matched_text"] for finding in findings] == ["token"] * 6
    assert findings[0]["location"] == findings[2]["location"] == findings[4]["location"]
    assert findings[1]["location"] == findings[3]["location"] == findings[5]["location"]


@pytest.mark.parametrize(("options", "value", "message"), [
    ("regex", "[", "invalid regular expression"),
    ("", "/token/z", "invalid regular expression literal flags"),
    ("", "/token/ii", "invalid regular expression literal flags"),
    ("regex, regex", "token", "duplicate option"),
    ("info, warning", "token", "multiple severity options"),
    ("3-1", "token", "invalid occurrence option: 3-1"),
])
def test_comment_invalid_patterns_keep_the_marker_origin(
    tmp_path: Path, options: str, value: str, message: str,
) -> None:
    """Request: specification-based patterns -> invalid conditions retain Comment source context."""
    name = "fire"
    header = f"{name}({options})" if options else name
    path = tmp_path / "invalid.js"

    with pytest.raises(ValueError, match=message) as error:
        _analyze(path, f'// @{header}: {value}\nconst value = "token";\n')

    assert str(path) in str(error.value)
