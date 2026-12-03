"""Verify representative four-route Scan usage with JavaScript and Python.

Run all: python -m pytest tests/annotation/test_pipeline_usage_patterns.py -q -m "detailed or not detailed"
Select reuse: python -m pytest tests/annotation/test_pipeline_usage_patterns.py -q -k reuse -m "detailed or not detailed"
"""

from dataclasses import replace
from pathlib import Path
from subprocess import CompletedProcess
import json

import pytest

from sagrep.shared.types import JsonObject
from sagrep.output_build.models import Finding
from sagrep.output_build.renderers import JsonRenderer, TextRenderer
from sagrep.process.runner import SagrepRunner
from tests.occurs.support import make_runner, write_rules


LANGUAGES = {"JavaScript": ("js", "//"), "Python": ("py", "#")}


def _project(
    root: Path, language: str, source: str, ordinary: list[JsonObject], dispatch: list[JsonObject],
    *, rules_dir: str = ".rules",
) -> SagrepRunner:
    """Create an isolated real Scan project without modifying shared fixture data."""
    extension, _ = LANGUAGES[language]
    (root / "source").mkdir()
    (root / "source" / f"case.{extension}").write_bytes(source.encode("utf-8"))
    write_rules(root, ordinary, rules_dir=rules_dir)
    write_rules(root, dispatch, scan=True, rules_dir=rules_dir)
    (root / "sgconfig.yml").write_text("ruleDirs: [.gen]\n", encoding="utf-8")
    (root / "sag-config.json").write_text(json.dumps({
        "env_path": ".", "scan_paths": ["source"], "output_text_max": 0, "output_lines_max": 0, "rules_dir": rules_dir,
    }), encoding="utf-8")
    return make_runner(root, annotations=True)


def _ordinary_rules(language: str, count: int) -> list[JsonObject]:
    extension, _ = LANGUAGES[language]
    return [
        {"id": "ast", "language": language, "severity": "warning", "message": "AST",
         "rule": {"pattern": "token()"}, "occurs": {"eq": count}},
        {"id": "text", "engine": "text", "severity": "warning", "message": "Text",
         "files": [f"source/*.{extension}"], "pattern": "token()", "occurs": {"eq": count}},
    ]


def _dispatch(language: str, key: str, value: str = "token", *, form: str = "direct") -> JsonObject:
    extension, _ = LANGUAGES[language]
    context: JsonObject = {"language": language, "files": [f"./*.{extension}"]}
    if form == "items":
        context["items"] = [{key: value}]
    else:
        context[key] = value
    return {"dispatch": context}


def _assert_match_positions(root: Path, findings: list[Finding]) -> None:
    """Check public positions against the original UTF-8 source bytes."""
    for finding in findings:
        location = finding["location"]
        if location is None or location["kind"] != "match":
            continue
        raw = (root / location["path"]).read_bytes()
        offset = location["byte_offset"]
        matched = finding["matched_text"].encode("utf-8")
        assert raw[offset:offset + len(matched)] == matched
        prefix = raw[:offset].decode("utf-8")
        assert location["line"] == prefix.count("\n") + 1
        assert location["column"] == len(prefix.rsplit("\n", 1)[-1]) + 1


@pytest.mark.parametrize("count", [0, 1])
def test_warning_reports_share_one_severity_across_routes(
    tmp_path: Path, count: int,
) -> None:
    key = "fire" if count else "fire(=0)"
    ordinary = _ordinary_rules("JavaScript", count)
    for rule in ordinary:
        rule["severity"] = "warning"
    runner = _project(
        tmp_path, "JavaScript", f"// @{key}: token\n" + "token()\n" * count,
        ordinary, [_dispatch("JavaScript", key)], rules_dir=".checks",
    )

    report = runner.run()

    assert [finding["rule_id"] for finding in report["findings"]] == ["ast", "text", None, None]
    assert [finding["severity"] for finding in report["findings"]] == ["warning"] * 4
    assert report["summary"] == {
        "findings": 4, "files": 1 if count else 2,
        "by_severity": {"error": 0, "warning": 4, "info": 0, "hint": 0},
    }
    assert [finding["severity"] for finding in json.loads(JsonRenderer().render(report))["findings"]] == ["warning"] * 4
    text = TextRenderer().render(report)
    assert text.count("\n[Warning]") == 4
    assert "---\n[Warning]" in text
    assert text.count("\n\n[Warning]") == 3


@pytest.mark.parametrize("language", list(LANGUAGES))
@pytest.mark.parametrize(("directive", "count", "options", "accepted"), [
    ("fire", 0, "", False), ("fire", 1, "", True), ("fire", 2, "", True),
    ("require", 0, "", True), ("require", 1, "", False), ("require", 2, "", False),
    ("deny", 0, "", False), ("deny", 1, "", True), ("deny", 2, "", True),
    ("fire", 0, "=0", True), ("require", 2, "=2", True), ("deny", 2, "=1", False),
    ("fire", 2, "1-2", True), ("fire", 3, "1-2", False),
    ("fire", 2, ">=1, <=2", True), ("fire", 3, ">=1, <=2", False),
])
def test_four_route_counts_origins_and_order(
    tmp_path: Path, language: str, directive: str, count: int, options: str, accepted: bool,
) -> None:
    """Request P03-P05: same source -> independent counts, origins, and four-branch ordering."""
    extension, comment = LANGUAGES[language]
    key = f"{directive}({options})" if options else directive
    source = f"{comment} @{key}: token\n" + "token()\n" * count
    runner = _project(tmp_path, language, source, _ordinary_rules(language, count), [_dispatch(language, key)], rules_dir=".checks")

    report = runner.run()

    ordinary_count = max(1, count)
    dynamic_count = max(1, count) if accepted else 0
    findings = report["findings"]
    assert [item["rule_id"] for item in findings] == ["ast"] * ordinary_count + ["text"] * ordinary_count + [None] * (2 * dynamic_count)
    assert [item["language"] for item in findings] == [language if count else None] * ordinary_count + ["raw"] * ordinary_count + [language] * (2 * dynamic_count)
    dynamic_severity = "warning" if directive == "fire" else "error"
    assert [item["severity"] for item in findings] == ["warning"] * (2 * ordinary_count) + [dynamic_severity] * (2 * dynamic_count)
    expected_files = 1 if count else (2 if accepted else 0)
    assert report["summary"] == {
        "findings": 2 * ordinary_count + 2 * dynamic_count, "files": expected_files,
        "by_severity": {
            "error": 2 * dynamic_count if dynamic_severity == "error" else 0,
            "warning": 2 * ordinary_count + (2 * dynamic_count if dynamic_severity == "warning" else 0),
            "info": 0, "hint": 0,
        },
    }
    if count:
        assert [item["matched_text"] for item in findings] == ["token()"] * (2 * count) + ["token"] * (2 * dynamic_count)
        assert all(item["location"]["path"] == f"source/case.{extension}" for item in findings)
    else:
        assert findings[0]["location"] is None and findings[1]["location"] is None
        assert all(item["matched_text"] == "" for item in findings)
        if accepted:
            yaml_location, comment_location = (item["location"] for item in findings[2:])
            assert yaml_location["kind"] == comment_location["kind"] == "origin"
            assert yaml_location["path"] == "source/.checks/cases.yml"
            assert yaml_location["byte_offset"] == (tmp_path / yaml_location["path"]).read_bytes().index(key.encode())
            assert comment_location == {"kind": "origin", "path": f"source/case.{extension}", "line": 1, "column": 1, "byte_offset": 0}
    _assert_match_positions(tmp_path, findings)


@pytest.mark.parametrize("language", list(LANGUAGES))
def test_scan_stage_order_matches_flow(
    tmp_path: Path, language: str, capsys: pytest.CaptureFixture[str],
) -> None:
    """Preserve native-before-dynamic matching and condition-before-output ordering."""
    _, comment = LANGUAGES[language]
    runner = _project(
        tmp_path, language, f"{comment} @fire: token\ntoken()\n",
        _ordinary_rules(language, 1), [_dispatch(language, "fire")],
    )
    with runner.diagnostics.configure(1, None):
        report = runner.run()

    stages = [
        line.split("Stage ", 1)[1].split(" ->", 1)[0]
        for line in capsys.readouterr().err.splitlines() if "Stage " in line
    ]
    expected = [
        "yaml_loading", "source_processing", "association.comment", "conversion",
        "native", "matching.ast", "yaml_dynamic", "comment_dynamic", "matching.annotation",
        "conditions", "conditions", "conditions.annotation", "output.routes", "output",
    ]
    remaining = iter(stages)
    for stage in expected:
        assert stage in remaining, f"Missing or out-of-order stage {stage}: {stages}"
    assert stages.count("native") == 1
    assert [finding["rule_id"] for finding in report["findings"]] == ["ast", "text", None, None]


@pytest.mark.parametrize("language", list(LANGUAGES))
def test_multifile_counts_keep_comment_identity(tmp_path: Path, language: str) -> None:
    """Request P06/P14: YAML aggregates files while Comments retain their own directive identity."""
    extension, comment = LANGUAGES[language]
    source = f"{comment} @fire(=1): token\ntoken()\n"
    runner = _project(tmp_path, language, source, _ordinary_rules(language, 2), [_dispatch(language, "fire(=2)")])
    (tmp_path / "source" / f"second.{extension}").write_text(source, encoding="utf-8")

    report = runner.run()

    findings = report["findings"]
    assert [item["rule_id"] for item in findings] == ["ast"] * 2 + ["text"] * 2 + [None] * 4
    assert report["summary"] == {
        "findings": 8, "files": 2,
        "by_severity": {"error": 0, "warning": 8, "info": 0, "hint": 0},
    }
    assert [item["location"]["path"] for item in findings[4:]] == [f"source/case.{extension}", f"source/second.{extension}"] * 2
    assert findings[4]["location"] == findings[6]["location"]
    assert findings[5]["location"] == findings[7]["location"]
    _assert_match_positions(tmp_path, findings)


@pytest.mark.parametrize("language", ["JavaScript"])
@pytest.mark.parametrize("selection", ["yaml", "comment", "both"])
@pytest.mark.parametrize("selector", ["id", pytest.param("group", marks=pytest.mark.detailed)])
@pytest.mark.parametrize("no_annotations", [False, pytest.param(True, marks=pytest.mark.detailed)])
def test_apply_routes_with_all_search_branches(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, language: str, selection: str, selector: str, no_annotations: bool,
) -> None:
    """Request P07/P08: apply selects whole files once and Comment disablement leaves YAML active."""
    _, comment = LANGUAGES[language]
    target = "selected" if selector == "id" else "{cases}"
    marker = f"    {comment} @apply: {target}\n" if selection in {"comment", "both"} else ""
    if language == "JavaScript":
        source = "selected();\nclass Example {\n" + marker + "    // @fire(=1): token\n    method() { token(); }\n    other() { token(); }\n}\n"
    else:
        source = "selected()\nclass Example:\n" + marker + "    # @fire(=1): token\n    def method(self):\n        token()\n    def other(self):\n        token()\n"
    documents = _ordinary_rules(language, 2) + [{
        "id": "selected", "component": True, "language": language,
        "severity": "warning", "rule": {"pattern": "selected()"},
    }]
    dispatch = _dispatch(language, "fire(=2)")
    if selection in {"yaml", "both"}:
        dispatch["dispatch"]["apply"] = target
    runner = _project(tmp_path, language, source, documents, [dispatch])
    runner.config = replace(runner.config, no_annotations=no_annotations)
    native_ids: list[str] = []
    assert runner._scan is not None
    execute = runner._scan._command.execute

    def observed_execute() -> CompletedProcess[str]:
        """Capture native ordering without replacing the real process execution."""
        response = execute()
        native_ids.extend(item["ruleId"] for item in json.loads(response.stdout))
        return response

    monkeypatch.setattr(runner._scan._command, "execute", observed_execute)

    report = runner.run()

    findings = report["findings"]
    component_count = int(selection in {"yaml", "both"} or not no_annotations)
    expected_ast = ["ast"] * 2 + ["selected"] * component_count
    assert sorted(native_ids) == sorted(expected_ast)
    assert [item["rule_id"] for item in findings] == native_ids + ["text"] * 2 + [None] * (2 + int(not no_annotations))
    assert report["summary"] == {
        "findings": 6 + component_count + int(not no_annotations), "files": 1,
        "by_severity": {"error": 0, "warning": 6 + component_count + int(not no_annotations), "info": 0, "hint": 0},
    }
    if component_count:
        component = next(item for item in findings if item["rule_id"] == "selected")
        assert component["matched_text"] == "selected()"
        assert component["location"]["line"] == 1
    _assert_match_positions(tmp_path, findings)


@pytest.mark.parametrize("language", list(LANGUAGES))
@pytest.mark.parametrize("separate", [True, False])
def test_ast_normalization_does_not_change_other_route_counts(tmp_path: Path, language: str, separate: bool) -> None:
    """Request P09: AST count changes at normalization without changing Text or Annotation results."""
    extension, comment = LANGUAGES[language]
    statement = 'const value = "token token";' if language == "JavaScript" else 'value = "token token"'
    source = f"{comment} @fire(=2): token\n{statement}\n"
    documents: list[JsonObject] = [
        {"id": "ast", "language": language, "severity": "warning", "rule": {"kind": "string", "regex": "token"}, "metadata": {"find": "token"}, "occurs": {"eq": 2}},
        {"id": "text", "engine": "text", "files": [f"source/*.{extension}"], "pattern": "token token", "occurs": {"eq": 1}},
    ]
    runner = _project(tmp_path, language, source, documents, [_dispatch(language, "fire(=2)")])
    runner.config = replace(runner.config, separate=separate)

    report = runner.run()

    assert [item["rule_id"] for item in report["findings"]] == ["ast"] * (2 if separate else 0) + ["text"] + [None] * 4
    assert report["summary"] == {
        "findings": 7 if separate else 5, "files": 1,
        "by_severity": {"error": 1, "warning": 6 if separate else 4, "info": 0, "hint": 0},
    }
    _assert_match_positions(tmp_path, report["findings"])


@pytest.mark.parametrize("language", list(LANGUAGES))
def test_text_regex_slots_count_equal_spans_with_other_routes(tmp_path: Path, language: str) -> None:
    """Request P10: literal and regex slots remain separate even when all routes match the same span."""
    extension, comment = LANGUAGES[language]
    source = f"{comment} @fire(=1): token\ntoken()\n"
    documents = _ordinary_rules(language, 1)
    documents[1].pop("pattern")
    documents[1]["regex"] = "token"
    documents[1]["occurs"] = {"eq": 4}
    runner = _project(tmp_path, language, source, documents, [_dispatch(language, "fire(=1)")])

    report = runner.run()

    assert [item["rule_id"] for item in report["findings"]] == ["ast"] + ["text"] * 4 + [None] * 2
    assert report["summary"] == {
        "findings": 7, "files": 1,
        "by_severity": {"error": 0, "warning": 7, "info": 0, "hint": 0},
    }
    text = report["findings"][1:5]
    assert [item["matched_text"] for item in text] == ["token"] * 4
    assert [item["location"]["line"] for item in text] == [1, 2, 1, 2]
    assert text[0]["location"] == text[2]["location"]
    assert text[1]["location"] == text[3]["location"]
    assert all(item["location"]["path"] == f"source/case.{extension}" for item in text)
    _assert_match_positions(tmp_path, report["findings"])


@pytest.mark.parametrize("language", list(LANGUAGES))
def test_four_routes_reuse_native_cache_with_fresh_source(tmp_path: Path, language: str) -> None:
    """Request P12: reuse executes current sources and conditions without rewriting native cache."""
    extension, comment = LANGUAGES[language]
    source = f"{comment} @fire: token\ntoken()\n"
    runner = _project(tmp_path, language, source, _ordinary_rules(language, 1), [_dispatch(language, "fire")])
    first = runner.run()
    assert [item["rule_id"] for item in first["findings"]] == ["ast", "text", None, None]
    cache = {path: path.read_bytes() for path in runner.env.gen_path.rglob("*.yml")}
    assert cache
    (tmp_path / "source" / f"case.{extension}").write_text(source + "token()\n", encoding="utf-8")
    reused = make_runner(tmp_path, annotations=True)
    reused.config = replace(reused.config, no_rules_gen=True)

    report = reused.run()

    assert [item["rule_id"] for item in report["findings"]] == [None] * 4
    assert report["summary"] == {
        "findings": 4, "files": 1,
        "by_severity": {"error": 0, "warning": 4, "info": 0, "hint": 0},
    }
    assert {path: path.read_bytes() for path in reused.env.gen_path.rglob("*.yml")} == cache
    _assert_match_positions(tmp_path, report["findings"])


@pytest.mark.parametrize("language", list(LANGUAGES))
@pytest.mark.parametrize("route", ["yaml", "comment"])
def test_dynamic_range_errors_keep_origin_in_normal_scan(tmp_path: Path, language: str, route: str) -> None:
    """Request P13: full Scan propagates invalid dynamic conditions with their physical origin."""
    extension, comment = LANGUAGES[language]
    key = "fire(3-1)" if route == "comment" else "fire"
    source = f"{comment} @{key}: token\ntoken()\n"
    runner = _project(tmp_path, language, source, _ordinary_rules(language, 1), [_dispatch(language, "fire(3-1)" if route == "yaml" else "fire")])

    with pytest.raises(ValueError, match="invalid occurrence option: 3-1") as error:
        runner.run()

    origin = "source/.rules/cases.yml" if route == "yaml" else f"source/case.{extension}"
    assert str(tmp_path / origin) in str(error.value)


@pytest.mark.parametrize("language", ["JavaScript"])
@pytest.mark.parametrize("ast_enabled", [False, True])
@pytest.mark.parametrize("text_enabled", [False, True])
@pytest.mark.parametrize("yaml_enabled", [False, pytest.param(True, marks=pytest.mark.detailed)])
@pytest.mark.parametrize("comment_enabled", [False, True])
def test_route_presence_combinations(
    tmp_path: Path, language: str, ast_enabled: bool, text_enabled: bool,
    yaml_enabled: bool, comment_enabled: bool,
) -> None:
    """Request P17: route absence must not prevent independent source matching in another branch."""
    _, comment = LANGUAGES[language]
    rules = _ordinary_rules(language, 1)
    ordinary = ([rules[0]] if ast_enabled else []) + ([rules[1]] if text_enabled else [])
    dispatch = [_dispatch(language, "fire")] if yaml_enabled else []
    runner = _project(tmp_path, language, f"{comment} @fire: token\ntoken()\n", ordinary, dispatch)
    runner.config = replace(runner.config, no_annotations=not comment_enabled)

    report = runner.run()

    ids: list[str | None] = (["ast"] if ast_enabled else []) + (["text"] if text_enabled else [])
    ids += [None] * (int(yaml_enabled) + int(comment_enabled))
    assert [item["rule_id"] for item in report["findings"]] == ids
    assert report["summary"] == {
        "findings": len(ids), "files": int(bool(ids)),
        "by_severity": {"error": 0, "warning": len(ids), "info": 0, "hint": 0},
    }
    if not ast_enabled:
        assert list(runner.env.gen_path.rglob("*.yml")) == []
    _assert_match_positions(tmp_path, report["findings"])


@pytest.mark.parametrize("language", list(LANGUAGES))
def test_four_routes_keep_yaml_and_comment_quote_semantics(tmp_path: Path, language: str) -> None:
    """Request P18: scalar decoding must not copy Comment literal-quote semantics into YAML."""
    extension, comment = LANGUAGES[language]
    statement = 'const value = "/text/ text";' if language == "JavaScript" else 'value = "/text/ text"'
    source = f'{comment} @fire(=1): "/text/"\n{statement}\n'
    documents: list[JsonObject] = [
        {"id": "ast", "language": language, "severity": "warning", "rule": {"pattern": "value"}, "occurs": {"eq": 1}},
        {"id": "text", "engine": "text", "files": [f"source/*.{extension}"], "pattern": "/text/ text", "occurs": {"eq": 1}},
    ]
    runner = _project(tmp_path, language, source, documents, [_dispatch(language, "fire(=2)", "/text/")])

    report = runner.run()

    assert [item["rule_id"] for item in report["findings"]] == ["ast", "text", None, None, None]
    assert [item["matched_text"] for item in report["findings"]] == ["value", "/text/ text", "text", "text", "/text/"]
    assert report["summary"] == {
        "findings": 5, "files": 1,
        "by_severity": {"error": 1, "warning": 4, "info": 0, "hint": 0},
    }
    _assert_match_positions(tmp_path, report["findings"])
