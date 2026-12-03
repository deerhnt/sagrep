"""Verify dynamic scope and matching 7.

Run: python -m pytest tests/annotation/test_7_dynamic_scope_and_matching.py -q
Select cases: python -m pytest tests/annotation/test_7_dynamic_scope_and_matching.py -q -k scope
"""

from cProfile import Profile
from pathlib import Path

import pytest

from sagrep.annotation import (
    AnnotationDirective,
    AnnotationFoundResult,
    AnnotationFindRule,
    AnnotationMatcher,
    CommentAnnotationRuleExtractor,
)
from tests.annotation.support import to_detected_markers
from sagrep.annotation.search import ScopeTextSearcher


def _write_source(tmp_path: Path, filename: str, source: bytes) -> Path:
    source_path = tmp_path / filename
    source_path.write_bytes(source)
    return source_path


def test_equivalent_conditions_search_once_without_merging_rules(tmp_path: Path) -> None:
    """Measure real search reuse while checking rule identity and flag-specific results."""
    source = _write_source(tmp_path, "equivalent.js", b'const value = "TOKEN token";\n')
    rules = [
        AnnotationFindRule("TOKEN", False),
        AnnotationFindRule("TOKEN", True),
        AnnotationFindRule("TOKEN", False),
        AnnotationFindRule("TOKEN", True, "i"),
    ]
    profile = Profile()

    results = profile.runcall(AnnotationMatcher().find_matches, source, rules)

    assert all(result.find_rule is rule for result, rule in zip(results, rules, strict=True))
    assert [len(result.found_matches) for result in results] == [1, 1, 1, 2]
    assert [match.text for match in results[-1].found_matches] == ["TOKEN", "token"]
    searches = sum(
        entry.callcount for entry in profile.getstats()
        if entry.code is ScopeTextSearcher.search_matches.__code__
    )
    assert searches == 2


def test_equal_patterns_keep_distinct_comment_scopes(tmp_path: Path) -> None:
    """The same pattern in different methods must keep independent matches and origins."""
    from sagrep.annotation.comment_markers import CommentMarkerDiscovery

    source = _write_source(tmp_path, "distinct.js", b'''class Example {
    // @fire: TOKEN
    first() { return "TOKEN"; }
    // @fire: TOKEN
    second() { return "TOKEN TOKEN"; }
}
''')
    markers = CommentMarkerDiscovery().discover(source)
    _directives, rules = CommentAnnotationRuleExtractor().extract(source, markers)

    results = AnnotationMatcher().find_matches(source, rules)

    assert [len(result.found_matches) for result in results] == [1, 2]
    assert [result.origin_line for result in results] == [2, 4]


def _byte_range(start: int, end: int) -> dict[str, dict[str, int]]:
    return {"byteOffset": {"start": start, "end": end}}


def _simple_finding(source: bytes, marker_text: str) -> dict:
    marker_bytes = marker_text.encode("utf-8")
    start = source.index(marker_bytes)
    return {
        "text": marker_text,
        "range": _byte_range(start, start + len(marker_bytes)),
    }


def _file_rule(
    source_path: Path,
    find_value: str,
    is_regex: bool = True,
    flags: str = "",
) -> AnnotationFindRule:
    return AnnotationFindRule(
        search_pattern=find_value,
        is_regex=is_regex,
        regex_flags=flags,
    )


def _extract_annotation_data(
    source_path: Path,
    findings: list[dict],
) -> tuple[list[AnnotationDirective], list[AnnotationFindRule]]:
    markers = to_detected_markers(source_path, findings)
    return CommentAnnotationRuleExtractor().extract(source_path, markers)


def _extract_rules(
    source_path: Path,
    findings: list[dict],
) -> list[AnnotationFindRule]:
    _, find_rules = _extract_annotation_data(source_path, findings)
    return find_rules


def _find_matches(
    source_path: Path,
    rules: list[AnnotationFindRule],
) -> list[AnnotationFoundResult]:
    return AnnotationMatcher().find_matches(source_path, rules)


def test_file_scope_rule_excludes_its_directive_comment(tmp_path: Path) -> None:
    source = b'// @fire: token\nconst value = "token";\n'
    source_path = _write_source(tmp_path, "file-scope.js", source)
    finding = _simple_finding(source, "// @fire: token")

    rules = _extract_rules(source_path, [finding])
    results = _find_matches(source_path, rules)

    assert rules[0].search_pattern == "token"
    assert not rules[0].is_regex
    assert results[0].find_rule is rules[0]
    assert [match.text for match in results[0].found_matches] == ["token"]


@pytest.mark.parametrize(
    ("filename", "source", "class_text", "comment_text"),
    [
        pytest.param(
            "class-scope.js",
            b'// @fire: token\nclass Target { value = "token"; }\nclass Other { value = "token"; }\n',
            b'class Target { value = "token"; }', "// @fire: token", id="javascript",
        ),
        pytest.param(
            "class-scope.py",
            b'# @fire: token\nclass Target:\n    value = "token"\nclass Other:\n    value = "token"\n',
            b'class Target:\n    value = "token"', "# @fire: token", id="python",
        ),
    ],
)
def test_class_scope_comes_from_marker_position(
    tmp_path: Path, filename: str, source: bytes, class_text: bytes, comment_text: str,
) -> None:
    source_path = _write_source(tmp_path, filename, source)
    finding = _simple_finding(source, comment_text)

    rules = _extract_rules(source_path, [finding])
    results = _find_matches(source_path, rules)

    assert [match.start_byte for match in results[0].found_matches] == [
        source.index(b"token", source.index(class_text))
    ]


def test_duplicate_marker_detections_are_removed(
    tmp_path: Path,
) -> None:
    source = b'// @fire: token\nclass Target { value = "token"; }\n'
    source_path = _write_source(tmp_path, "deduplicate.js", source)
    class_text = b'class Target { value = "token"; }'
    first_finding = _simple_finding(source, "// @fire: token")
    second_finding = _simple_finding(source, "// @fire: token")

    rules = _extract_rules(source_path, [first_finding, second_finding])
    results = _find_matches(source_path, rules)

    assert len(rules) == 1
    assert [match.start_byte for match in results[0].found_matches] == [
        source.index(b"token", source.index(class_text))
    ]


def test_method_scope_excludes_sibling_method_matches(tmp_path: Path) -> None:
    source = (
        b'class Target {\n  // @fire: token\n  method() { return "token"; }\n'
        b'  other() { return "token"; }\n}\n'
    )
    method_text = b'method() { return "token"; }'
    source_path = _write_source(tmp_path, "method-scope.js", source)
    finding = _simple_finding(source, "// @fire: token")

    rules = _extract_rules(source_path, [finding])
    results = _find_matches(source_path, rules)

    assert [match.start_byte for match in results[0].found_matches] == [
        source.index(b"token", source.index(method_text))
    ]


def test_object_method_inside_class_does_not_become_class_method_scope(
    tmp_path: Path,
) -> None:
    source = (
        b"class Target {\n"
        b"  object = {\n"
        b"    method() {\n"
        b"      // @fire: token\n"
        b'      return "token";\n'
        b"    }\n"
        b"  };\n"
        b'  value = "token";\n'
        b"}\n"
    )
    source_path = _write_source(tmp_path, "object-method.js", source)
    finding = _simple_finding(source, "// @fire: token")

    rules = _extract_rules(source_path, [finding])
    results = _find_matches(source_path, rules)

    method_match = source.index(b"token", source.index(b"return"))
    class_match = source.rindex(b"token")
    assert [match.start_byte for match in results[0].found_matches] == [
        method_match,
        class_match,
    ]


def test_rule_without_comment_annotation_uses_file_scope(tmp_path: Path) -> None:
    source = b'const first = "token"; const second = "token";\n'
    source_path = _write_source(tmp_path, "implicit-file-scope.js", source)
    rule = _file_rule(source_path, "token", is_regex=False)

    results = _find_matches(source_path, [rule])

    assert rule.detected_marker is None
    assert [match.text for match in results[0].found_matches] == ["token", "token"]


@pytest.mark.parametrize(
    ("extension", "source", "find_value"),
    [
        (
            "php",
            b"<?php\n// @fire: token\n"
            b"interface Target { public function token(); }\n",
            "token",
        ),
        (
            "php",
            b"<?php\n// @fire: token\n"
            b"trait Target { public $value = 'token'; }\n",
            "token",
        ),
        (
            "php",
            b"<?php\n// @fire: Target\n"
            b"enum Target { case ACTIVE; }\n",
            "Target",
        ),
        (
            "js",
            b'// @fire: token\nconst value = class Target { value = "token"; };\n',
            "token",
        ),
    ],
    ids=["php-interface", "php-trait", "php-enum", "js-class-expression"],
)
def test_language_specific_class_node_types(
    tmp_path: Path,
    extension: str,
    source: bytes,
    find_value: str,
) -> None:
    source_path = _write_source(tmp_path, f"class.{extension}", source)
    comment_text = f"// @fire: {find_value}"
    finding = _simple_finding(source, comment_text)

    rules = _extract_rules(source_path, [finding])
    results = _find_matches(source_path, rules)

    assert [match.text for match in results[0].found_matches] == [find_value]


def test_nested_python_function_marker_uses_enclosing_method_scope(
    tmp_path: Path,
) -> None:
    source = (
        b"class Target:\n"
        b"  def outer(self):\n"
        b"    # @fire: token\n"
        b'    def nested():\n      return "token"\n'
    )
    source_path = _write_source(tmp_path, "nested-method.py", source)
    finding = _simple_finding(source, "# @fire: token")

    rules = _extract_rules(source_path, [finding])

    results = _find_matches(source_path, rules)

    assert [match.text for match in results[0].found_matches] == ["token"]


def test_regex_rule_reports_captures_and_unicode_positions(tmp_path: Path) -> None:
    source = (
        '// @fire(regex): ID-(\\d{3})\n'
        'const value = "\u00e9 \u20ac \U0001f600 ID-101 ID-102"; // ID-900\n'
    ).encode("utf-8")
    source_path = _write_source(tmp_path, "regex.js", source)
    comment_text = "// @fire(regex): ID-(\\d{3})"
    finding = _simple_finding(source, comment_text)

    rules = _extract_rules(source_path, [finding])
    results = _find_matches(source_path, rules)
    matches = results[0].found_matches

    assert rules[0].is_regex
    assert [match.text for match in matches] == ["ID-101", "ID-102"]
    assert [match.groups for match in matches] == [("101",), ("102",)]
    assert [match.start_byte for match in matches] == [
        source.index(b"ID-101"),
        source.index(b"ID-102"),
    ]
    code_line = source.decode("utf-8").splitlines()[1]
    assert [match.column for match in matches] == [
        code_line.index("ID-101") + 1,
        code_line.index("ID-102") + 1,
    ]
    assert [match.line for match in matches] == [2, 2]


def test_inline_regex_syntax_is_literal_without_regex_mode(tmp_path: Path) -> None:
    source = (
        b'// @fire: (?i)token\n'
        b'const literal = "(?i)token";\n'
        b'const different = "TOKEN";\n'
    )
    source_path = _write_source(tmp_path, "literal.js", source)
    finding = _simple_finding(source, "// @fire: (?i)token")

    rules = _extract_rules(source_path, [finding])
    results = _find_matches(source_path, rules)

    assert not rules[0].is_regex
    assert rules[0].search_pattern == "(?i)token"
    assert [match.text for match in results[0].found_matches] == ["(?i)token"]


def test_regex_literal_applies_supported_flags(tmp_path: Path) -> None:
    source = (
        b'// @fire: /token/i\n'
        b'const lower = "token";\n'
        b'const upper = "TOKEN";\n'
    )
    source_path = _write_source(tmp_path, "regex-literal.js", source)
    finding = _simple_finding(source, "// @fire: /token/i")

    rules = _extract_rules(source_path, [finding])
    results = _find_matches(source_path, rules)

    assert rules[0].is_regex
    assert rules[0].search_pattern == "token"
    assert rules[0].regex_flags == "i"
    assert [match.text for match in results[0].found_matches] == ["token", "TOKEN"]


def test_pattern_flags_work_without_comment_context(tmp_path: Path) -> None:
    source = b'const lower = "token"; const upper = "TOKEN";\n'
    source_path = _write_source(tmp_path, "yaml-style.js", source)
    rule = _file_rule(source_path, "token", is_regex=True, flags="i")

    results = _find_matches(source_path, [rule])

    assert rule.detected_marker is None
    assert [match.text for match in results[0].found_matches] == ["token", "TOKEN"]


def test_python_matching_excludes_comments_and_only_real_docstrings(
    tmp_path: Path,
) -> None:
    source = (
        b"# comment before module docstring: ID-001\n"
        b'"""ID-002"""\n'
        b"# another comment: ID-003\n"
        b'value = "ID-004 # ID-005"\n'
        b'"""ID-006"""\n'
    )
    source_path = _write_source(tmp_path, "python-scope.py", source)
    rule = _file_rule(source_path, r"ID-\d{3}")

    results = _find_matches(source_path, [rule])

    assert [match.text for match in results[0].found_matches] == [
        "ID-004",
        "ID-005",
        "ID-006",
    ]


def test_python_triple_quoted_directive_is_not_searchable_text(
    tmp_path: Path,
) -> None:
    source = b'value = 0\n"""@fire: token"""\ntarget = "token"\n'
    source_path = _write_source(tmp_path, "python-directive.py", source)
    directive_text = '"""@fire: token"""'
    finding = _simple_finding(source, directive_text)

    rules = _extract_rules(source_path, [finding])
    results = _find_matches(source_path, rules)

    assert len(rules) == 1
    assert rules[0].search_pattern == "token"
    assert [match.text for match in results[0].found_matches] == ["token"]
    assert results[0].found_matches[0].start_byte == source.rindex(b"token")


def test_invalid_utf8_preserves_match_byte_offsets(tmp_path: Path) -> None:
    source = b'value = "\xff ID-001 \xfe\xfd ID-002"\n'
    source_path = _write_source(tmp_path, "invalid-utf8.py", source)
    rule = _file_rule(source_path, r"ID-\d{3}")

    results = _find_matches(source_path, [rule])
    matches = results[0].found_matches

    assert [match.text for match in matches] == ["ID-001", "ID-002"]
    assert [match.start_byte for match in matches] == [
        source.index(b"ID-001"),
        source.index(b"ID-002"),
    ]
    decoded_source = source.decode("utf-8", errors="surrogateescape")
    assert [match.column for match in matches] == [
        decoded_source.index("ID-001") + 1,
        decoded_source.index("ID-002") + 1,
    ]


def test_multiple_directives_are_ordered_and_duplicate_findings_are_removed(
    tmp_path: Path,
) -> None:
    comment_text = (
        "/*\n"
        " * @apply: component\n"
        " * @fire: first\n"
        " * @fire: first\n"
        " * @require: second\n"
        " */"
    )
    source = f'{comment_text}\nconst value = "first"; const other = "second";\n'.encode()
    source_path = _write_source(tmp_path, "multiple.js", source)
    finding = _simple_finding(source, comment_text)

    directives, find_rules = _extract_annotation_data(source_path, [finding, finding])
    results = _find_matches(source_path, find_rules)

    assert len(directives) == len(find_rules) == len(results)
    assert [directive.directive_name for directive in directives] == [
        "fire",
        "fire",
        "require",
    ]
    assert [rule.search_pattern for rule in find_rules] == ["first", "first", "second"]
    assert all(
        result.find_rule is find_rule
        for result, find_rule in zip(results, find_rules, strict=True)
    )
    assert [len(result.found_matches) for result in results] == [1, 1, 1]


def test_zero_matches_keep_the_find_rule_result(tmp_path: Path) -> None:
    source_path = _write_source(tmp_path, "zero-match.js", b'const value = "present";\n')
    rule = _file_rule(source_path, "missing", is_regex=False)

    results = _find_matches(source_path, [rule])

    assert len(results) == 1
    assert results[0].find_rule is rule
    assert results[0].found_matches == ()


def test_empty_finding_and_rule_lists_do_not_read_the_source(tmp_path: Path) -> None:
    missing_path = tmp_path / "missing.unsupported"

    assert _extract_rules(missing_path, []) == []
    assert _find_matches(missing_path, []) == []


def test_stale_comment_position_is_rejected(tmp_path: Path) -> None:
    source = b'// @fire: token\nconst value = "token";\n'
    source_path = _write_source(tmp_path, "stale.js", source)
    finding = _simple_finding(source, "// @fire: token")
    rules = _extract_rules(source_path, [finding])
    source_path.write_bytes(b"const changed = 1;\n" + source)

    with pytest.raises(ValueError, match="stale|does not identify|does not match"):
        _find_matches(source_path, rules)


def test_detected_marker_cannot_be_matched_against_another_file(
    tmp_path: Path,
) -> None:
    source = b'// @fire: token\nconst value = "token";\n'
    source_path = _write_source(tmp_path, "original.js", source)
    other_path = _write_source(tmp_path, "other.js", source)
    finding = _simple_finding(source, "// @fire: token")
    rule = _extract_rules(source_path, [finding])[0]

    with pytest.raises(ValueError, match="different source file"):
        _find_matches(other_path, [rule])


def test_invalid_regex_reports_source_context(tmp_path: Path) -> None:
    source = b"// @fire(regex): [\nconst value = 1;\n"
    source_path = _write_source(tmp_path, "invalid-regex.js", source)
    finding = _simple_finding(source, "// @fire(regex): [")

    with pytest.raises(ValueError, match="invalid dynamic annotation") as error:
        _extract_rules(source_path, [finding])
    assert str(source_path) in str(error.value)
    assert "@fire(regex): [" in str(error.value)


def test_invalid_matcher_regex_reports_source_context(
    tmp_path: Path,
) -> None:
    source_path = _write_source(tmp_path, "invalid-yaml-regex.js", b"const value = 1;\n")
    rule = _file_rule(source_path, "[", is_regex=True)

    with pytest.raises(ValueError, match="invalid regex for search pattern") as error:
        _find_matches(source_path, [rule])

    assert str(source_path) in str(error.value)


def test_detected_marker_and_search_pattern_are_separate(
    tmp_path: Path,
) -> None:
    comment_text = "// @fire: /token/i"
    source = f'{comment_text}\nconst value = "TOKEN";\n'.encode()
    source_path = _write_source(tmp_path, "comment-context.js", source)
    finding = _simple_finding(source, comment_text)

    rule = _extract_rules(source_path, [finding])[0]

    assert rule.detected_marker is not None
    assert rule.detected_marker.start_byte == 0
    assert rule.detected_marker.end_byte == len(comment_text.encode())
    assert rule.detected_marker.detected_text == comment_text
    assert rule.search_pattern == "token"
    assert rule.is_regex
    assert rule.regex_flags == "i"
