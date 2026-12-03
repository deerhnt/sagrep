"""Verify YAML forms and the distinct YAML/Comment Annotation boundaries.

Run: python -m pytest tests/annotation/test_yaml_comment_patterns.py -q
Select quoting: python -m pytest tests/annotation/test_yaml_comment_patterns.py -q -k quotes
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
from tests.annotation.yaml_support import prepare_dynamic_inputs
from tests.occurs.support import make_project, make_runner, write_rules


def _analyze(
    root: Path, text: str, comment_paths: tuple[Path, ...] = (),
) -> tuple[tuple[AnnotationResult, ...], list[Finding]]:
    """Load real YAML plans and evaluate both Annotation routes in pipeline order."""
    plans = tuple(prepare_dynamic_inputs(root, text))
    markers = CommentMarkerDiscovery().discover_files(comment_paths)
    routes = CommentMarkerRouter().route_sources(comment_paths, markers)
    comments = CommentAnnotationRuleExtractor().extract_sources(routes)
    raw = AnnotationMatcher().search_batch(plans, comments, (root,))
    accepted = AnnotationEvaluator().process(raw)
    return raw, FindingConverter(FilePathConverter(root, root)).transform_annotations(accepted)


@pytest.mark.parametrize("form", ["direct", "items"])
@pytest.mark.parametrize(("options", "value", "body", "expected"), [
    ("", "a.b[0]+?", "aXb0 a.b[0]+?", ("a.b[0]+?",)),
    ("", "snow café", "snow café snow cafe", ("snow café",)),
    ("", "(?i)needle", "(?i)needle NEEDLE", ("(?i)needle",)),
    ("", "/needle/i", "needle NEEDLE", ("needle", "NEEDLE")),
    ("regex", r"ID-(\d+)", "ID-12 ID-x", ("ID-12",)),
    ("", "/^LINE$/m", "\nLINE\nLINE\n", ("LINE", "LINE")),
    ("", "/BEGIN.*?END/s", "BEGIN\r\nEND", ("BEGIN\r\nEND",)),
    ("regex", "MISSING_[0-9]+", "other", ()),
])
def test_yaml_forms_match_decoded_patterns(
    tmp_path: Path, form: str, options: str, value: str, body: str,
    expected: tuple[str, ...],
) -> None:
    """Request: YAML/Comment patterns -> verify both maintained YAML forms through real matching."""
    name = "fire"
    path = tmp_path / "source.txt"
    source = f"const text = `é🙂 {body}`;\r\n/* {body} */\r\n"
    path.write_bytes(source.encode("utf-8"))
    key = f"{name}({options})" if options else name
    declaration = f"{key}: {json.dumps(value, ensure_ascii=False)}\n"
    body_yaml = "  " + declaration if form == "direct" else "  items:\n    - " + declaration
    text = "# snow🙂 provenance\ndispatch:\n  language: JavaScript\n  files: [source.txt]\n" + body_yaml

    raw, findings = _analyze(tmp_path, text)

    assert len(raw) == 1
    assert [match.text for _, match in raw[0].matches] == list(expected)
    assert raw[0].find_rule is not None
    assert raw[0].find_rule.detected_marker is None
    assert [finding["matched_text"] for finding in findings] == list(expected)
    for finding in findings:
        assert finding["rule_id"] is None
        location = finding["location"]
        assert location is not None
        assert location["kind"] == "match"
        assert location["path"] == "source.txt"
        offset = location["byte_offset"]
        matched = finding["matched_text"].encode("utf-8")
        assert offset < source.encode("utf-8").index(b"/*")
        assert source.encode("utf-8")[offset:offset + len(matched)] == matched


@pytest.mark.parametrize("name", ["fire", "require", "deny"])
@pytest.mark.parametrize(("value", "body", "yaml_matches", "comment_matches"), [
    ("/text/", "/text/ text", ("text", "text"), ("/text/",)),
    ("/sample/i", "/sample/i SAMPLE sample", ("sample", "SAMPLE", "sample"), ("/sample/i",)),
    ("(?i)sample", "(?i)sample SAMPLE", ("(?i)sample",), ("(?i)sample",)),
])
def test_yaml_scalar_quotes_and_comment_quotes_keep_distinct_meanings(
    tmp_path: Path, name: str, value: str, body: str,
    yaml_matches: tuple[str, ...], comment_matches: tuple[str, ...],
) -> None:
    """Request: each route's patterns -> YAML decoding must not inherit Comment quote-origin semantics."""
    path = tmp_path / "source.js"
    encoded = json.dumps(value)
    path.write_text(f"// @{name}: {encoded}\nconst value = `{body}`;\n", encoding="utf-8")
    text = f"dispatch:\n  language: JavaScript\n  files: [source.js]\n  {name}: {encoded}\n"

    raw, _ = _analyze(tmp_path, text, (path,))

    assert len(raw) == 2
    assert [tuple(match.text for _, match in result.matches) for result in raw] == [yaml_matches, comment_matches]
    assert [result.origin_path for result in raw] == [tmp_path / ".rules" / "dynamic.yml", path]


@pytest.mark.parametrize("name", ["fire", "require", "deny"])
@pytest.mark.parametrize("mode", ["literal", "regex"])
def test_yaml_whole_file_and_comment_method_scope_remain_separate(
    tmp_path: Path, name: str, mode: str,
) -> None:
    """Request: route-specific patterns -> YAML counts the file while Comment counts its method."""
    path = tmp_path / "source.js"
    options = "regex, " if mode == "regex" else ""
    value = r"target\.\d" if mode == "regex" else "target.1"
    path.write_text(
        f'class Selected {{\n  // @{name}({options}=1): {value}\n'
        '  selected() { return "target.1"; }\n  other() { return "target.1"; }\n}\n'
        'const outside = "target.1";\n', encoding="utf-8",
    )
    text = f"dispatch:\n  language: JavaScript\n  files: [source.js]\n  {name}({options}=3): {json.dumps(value)}\n"

    raw, findings = _analyze(tmp_path, text, (path,))

    assert [len(result.matches) for result in raw] == [3, 1]
    assert [finding["matched_text"] for finding in findings] == ["target.1"] * 4
    assert [finding["location"]["line"] for finding in findings] == [3, 4, 6, 3]


@pytest.mark.parametrize("name", ["fire", "require", "deny"])
@pytest.mark.parametrize(("condition", "pattern", "expected"), [
    ("=2", "/needle/i", 2), ("=1", "/needle/i", 0), ("=0", "/missing/i", 1),
])
def test_yaml_regex_counts_deduplicated_selected_files(
    tmp_path: Path, name: str, condition: str, pattern: str, expected: int,
) -> None:
    """Request: YAML patterns -> aggregate selected files once, retaining a single accepted zero."""
    (tmp_path / "a.js").write_text('const a = "needle";', encoding="utf-8")
    (tmp_path / "b.js").write_text('const b = "NEEDLE";', encoding="utf-8")
    (tmp_path / "excluded.js").write_text('const c = "needle";', encoding="utf-8")
    text = (
        "dispatch:\n  language: JavaScript\n  files: [a.js, b.js, a.*]\n"
        f"  {name}({condition}): '{pattern}'\n"
    )

    raw, findings = _analyze(tmp_path, text)

    assert len(raw[0].matches) == (0 if "missing" in pattern else 2)
    assert len(findings) == expected
    if expected == 2:
        assert [finding["matched_text"] for finding in findings] == ["needle", "NEEDLE"]
        assert [finding["location"]["path"] for finding in findings] == ["a.js", "b.js"]
    elif expected == 1:
        assert findings[0]["location"]["kind"] == "origin"
        assert findings[0]["location"]["path"] == ".rules/dynamic.yml"


@pytest.mark.parametrize("form", ["direct", "items"])
@pytest.mark.parametrize("name", ["fire", "require", "deny"])
def test_repeated_yaml_directives_preserve_identity(tmp_path: Path, form: str, name: str) -> None:
    """Request: YAML patterns -> repeated declarations must keep separate results and origins."""
    (tmp_path / "source.js").write_text('const text = "token";', encoding="utf-8")
    declaration = f"{name}(=1): token\n"
    body = "  " + declaration + "  " + declaration if form == "direct" else "  items:\n    - " + declaration + "    - " + declaration

    raw, findings = _analyze(tmp_path, "dispatch:\n  language: JavaScript\n  files: [source.js]\n" + body)

    assert len(raw) == 2
    assert raw[0].origin_line != raw[1].origin_line
    assert [finding["matched_text"] for finding in findings] == ["token", "token"]
    assert findings[0]["location"] == findings[1]["location"]


def test_yaml_zero_match_retains_each_configured_directory_scope(tmp_path: Path) -> None:
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    (tmp_path / "a" / "one.js").write_text('const value = "other";', encoding="utf-8")
    (tmp_path / "b" / "two.js").write_text('const value = "other";', encoding="utf-8")
    text = (
        "dispatch:\n  language: JavaScript\n  files: [a/*.js, b/*.js]\n"
        "  require: required\n"
    )

    raw, findings = _analyze(tmp_path, text)

    assert raw[0].matches == ()
    assert len(findings) == 1
    assert findings[0]["message"] == (
        'Required text "required" was not found in paths "a/", "b/".'
    )


def test_yaml_regex_message_uses_the_matched_directory_scope(tmp_path: Path) -> None:
    (tmp_path / "src" / "a").mkdir(parents=True)
    (tmp_path / "src" / "b").mkdir()
    (tmp_path / "src" / "a" / "one.js").write_text('const value = "NEEDLE";', encoding="utf-8")
    (tmp_path / "src" / "b" / "two.js").write_text('const value = "needle";', encoding="utf-8")
    text = (
        "dispatch:\n  language: JavaScript\n  files: [src/a/*.js, src/b/*.js]\n"
        "  fire: '/needle/i'\n"
    )

    raw, findings = _analyze(tmp_path, text)

    assert len(raw[0].matches) == 2
    assert [finding["message"] for finding in findings] == [
        'Matched regex "needle" in path "src/a/".',
        'Matched regex "needle" in path "src/b/".',
    ]


@pytest.mark.parametrize("name", ["fire", "require", "deny"])
def test_both_routes_keep_distinct_zero_origins(tmp_path: Path, name: str) -> None:
    """Request: each route's patterns -> empty YAML targets and Comment scopes retain their own origins."""
    path = tmp_path / "source.js"
    path.write_text(f'// @{name}(=0): missing\nconst value = "other";\n', encoding="utf-8")
    text = f"dispatch:\n  language: JavaScript\n  files: [absent.js]\n  {name}(=0): missing\n"

    raw, findings = _analyze(tmp_path, text, (path,))

    assert [result.matches for result in raw] == [(), ()]
    assert [finding["matched_text"] for finding in findings] == ["", ""]
    assert [finding["rule_id"] for finding in findings] == [None, None]
    assert [finding["location"]["path"] for finding in findings] == [".rules/dynamic.yml", "source.js"]
    assert all(finding["location"]["kind"] == "origin" for finding in findings)


@pytest.mark.parametrize("selector", ["id", "group"])
@pytest.mark.parametrize("name", ["fire", "require", "deny"])
def test_apply_and_dynamics_share_the_normal_scan_pipeline(tmp_path: Path, selector: str, name: str) -> None:
    """Request: both Annotation routes -> apply executes once before their separate dynamic results."""
    make_project(tmp_path)
    write_rules(tmp_path, [{
        "id": "selected", "component": True, "language": "JavaScript",
        "rule": {"kind": "string", "regex": "token"},
    }])
    comment_selector = "selected" if selector == "id" else "{cases}"
    path = tmp_path / "source" / "focus.js"
    path.write_text(
        f'// @apply: {comment_selector}\n// @{name}(=1): token\nconst value = "token";\n', encoding="utf-8",
    )
    write_rules(tmp_path, [{"dispatch": {
        "language": "JavaScript", "files": ["./focus.js"],
        "apply": comment_selector, f"{name}(=1)": "token",
    }}], scan=True)

    report = make_runner(tmp_path, annotations=True).run()

    assert report["summary"] == {
        "findings": 3, "files": 1,
        "by_severity": {"error": 0 if name == "fire" else 2, "warning": 2 if name == "fire" else 0,
                        "info": 0, "hint": 1},
    }
    assert [finding["rule_id"] for finding in report["findings"]] == ["selected", None, None]
    assert [finding["matched_text"] for finding in report["findings"]] == ['"token"', "token", "token"]
    assert [finding["location"]["path"] for finding in report["findings"]] == ["source/focus.js"] * 3


@pytest.mark.parametrize("form", ["direct", "items"])
@pytest.mark.parametrize(("options", "value", "message"), [
    ("regex", "[", "invalid regular expression"),
    ("", "/token/ii", "invalid regular expression literal flags"),
    ("3-1", "token", "invalid occurrence option: 3-1"),
])
def test_yaml_invalid_patterns_keep_the_directive_marks(
    tmp_path: Path, form: str, options: str, value: str, message: str,
) -> None:
    """Request: each YAML form's patterns -> extraction/evaluation failures retain YAML marks."""
    name = "fire"
    (tmp_path / "source.js").write_text('const value = "token";', encoding="utf-8")
    key = f"{name}({options})" if options else name
    declaration = f"{key}: {json.dumps(value)}\n"
    body = "  " + declaration if form == "direct" else "  items:\n    - " + declaration

    with pytest.raises(ValueError, match=message) as error:
        _analyze(tmp_path, "dispatch:\n  language: JavaScript\n  files: [source.js]\n" + body)

    assert str(tmp_path / ".rules" / "dynamic.yml") in str(error.value)
    assert "document 1 directive 1" in str(error.value)
    assert ("line 4 column 3" if form == "direct" else "line 5 column 7") in str(error.value)


@pytest.mark.parametrize("name", ["fire", "require", "deny"])
def test_quoted_invalid_regex_literal_is_only_literal_in_comments(tmp_path: Path, name: str) -> None:
    """Request: quote differences -> Comment literal quoting must not disable YAML regex validation."""
    path = tmp_path / "source.js"
    path.write_text(f'// @{name}(=1): "/[/z"\nconst value = "/[/z";\n', encoding="utf-8")
    markers = CommentMarkerDiscovery().discover_files((path,))
    routes = CommentMarkerRouter().route_sources((path,), markers)
    comments = CommentAnnotationRuleExtractor().extract_sources(routes)
    raw = AnnotationMatcher().search_batch((), comments, (tmp_path,))
    assert [match.text for _, match in raw[0].matches] == ["/[/z"]
    assert len(AnnotationEvaluator().process(raw)) == 1

    with pytest.raises(ValueError, match="invalid regular expression literal flags"):
        _analyze(tmp_path, f'dispatch:\n  language: JavaScript\n  files: [source.js]\n  {name}(=1): "/[/z"\n')


@pytest.mark.parametrize("name", ["fire", "require", "deny"])
def test_yaml_language_alias_plans_keep_separate_results(tmp_path: Path, name: str) -> None:
    """Request: YAML patterns -> equivalent grammar aliases retain distinct declared plan identities."""
    (tmp_path / "source.js").write_text('const text = "token";', encoding="utf-8")
    text = f"dispatch:\n  languages: [JavaScript, javascript]\n  files: [source.js]\n  {name}(=1): token\n"

    raw, findings = _analyze(tmp_path, text)

    assert [result.language for result in raw] == ["JavaScript", "javascript"]
    assert [len(result.matches) for result in raw] == [1, 1]
    assert [finding["language"] for finding in findings] == ["JavaScript", "javascript"]
    assert [finding["matched_text"] for finding in findings] == ["token", "token"]
