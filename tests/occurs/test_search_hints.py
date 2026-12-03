"""Verify default messages and representative conditions across output routes."""

from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path

import pytest

from sagrep.annotation.models import AnnotationDirective, AnnotationFindRule, AnnotationResult
from sagrep.config_rule.rule_converter import FilePathConverter
from sagrep.config_rule.rule_models import RuleEntry
from sagrep.extended_directive.occurs import OccursFilter, StringRuleResults, ZeroMatchFinding
from sagrep.output_build.renderers import JsonRenderer, TextRenderer
from sagrep.output_build.report_builder import ReportBuilder
from sagrep.output_build.transformer import FindingConverter
from tests.occurs.ast_support import install_ast_rules, install_ast_sources
from tests.occurs.support import make_runner, write_rules


def _native(message: str = "") -> dict:
    return {"ruleId": "check", "message": message, "text": "emit(1)", "file": "source.js",
            "range": {"start": {"line": 0, "column": 0}, "end": {"line": 0, "column": 7},
                      "byteOffset": {"start": 0, "end": 7}}}


@pytest.mark.parametrize("message", [None, "", " \t\n"])
@pytest.mark.parametrize("condition,expression,is_regex", [
    ({"pattern": "TOKEN"}, "TOKEN", False),
    ({"regex": "T.KEN"}, "T.KEN", True),
    ({"regex": "a.b"}, "a.b", True),
    ({"pattern": "TOKEN", "regex": "T.KEN"}, "TOKEN", False),
    ({"regex": "T.KEN", "pattern": "TOKEN"}, "TOKEN", False),
])
def test_empty_string_message_uses_one_configured_expression(tmp_path, message, condition, expression, is_regex):
    # Request A/B: empty messages and one representative condition use the same expression.
    entry = RuleEntry({"id": "check", "engine": "text", "message": message, **condition})
    result = FindingConverter(FilePathConverter(tmp_path)).transform_strings((StringRuleResults(entry, (), "", ZeroMatchFinding(entry.rule_id, "error", message if isinstance(message, str) else "")),))[0]
    assert result["message"] == f"Triggered - {expression}"
    assert result["search_hint"] == {"expression": expression, "regex": is_regex}


@pytest.mark.parametrize("condition,expected", [
    ({"pattern": "emit($A)"}, {"expression": "emit($A)", "regex": False}),
    ({"pattern": {"context": "emit($A)", "selector": "call_expression"}}, {"expression": "emit($A)", "regex": False}),
    ({"regex": "TOKEN"}, {"expression": "TOKEN", "regex": True}),
    ({"all": [{"kind": "call_expression"}, {"pattern": "emit($A)"}]}, {"expression": "emit($A)", "regex": False}),
    ({"any": [{"pattern": "emit($A)"}, {"pattern": "other($A)"}]}, {"expression": "emit($A)", "regex": False}),
    ({"all": [{"pattern": "emit($A)"}, {"inside": {"regex": "OTHER"}}]}, {"expression": "emit($A)", "regex": False}),
    ({"all": [{"kind": "call_expression"}, {"not": {"pattern": "other($A)"}}]}, None),
    ({"kind": "call_expression"}, None),
    ({"all": [{"any": [{"pattern": "emit($A)"}]}]}, None),
    ({"has": {"pattern": "emit($A)"}}, None),
    ({"inside": {"pattern": "emit($A)"}}, None),
])
def test_ast_hint_uses_only_supported_shallow_conditions(tmp_path, condition, expected):
    # Request A/B: common AST cases only, without recursive rule analysis.
    entry = RuleEntry({"id": "check", "rule": condition})
    original = deepcopy(entry.data)
    converter = FindingConverter(FilePathConverter(tmp_path))
    result = converter.transform_branches([_native()], [], (), (), rule_entries=[entry])[0]
    assert result["search_hint"] == expected
    assert result["message"] == f"Triggered - {expected['expression'] if expected else 'check'}"
    assert entry.data == original


@pytest.mark.parametrize("count", [0, 1])
def test_ast_default_message_precedes_occurrence_suffix(tmp_path, count):
    # Request A: count diagnostics must not hide an empty base message.
    entry = RuleEntry({"id": "check", "rule": {"pattern": "emit($A)"}, "occurs": {"eq": count}})
    native, zeros = OccursFilter().process([entry], [_native()] if count else [])
    result = FindingConverter(FilePathConverter(tmp_path)).transform_branches(native, zeros, (), (), rule_entries=[entry])[0]
    word = "match" if count == 1 else "matches"
    assert result["message"] == f"Triggered - emit($A) (Found {count} {word}; Condition: == {count})"
    assert result["search_hint"] == {"expression": "emit($A)", "regex": False}


def test_authored_native_message_keeps_substitutions(tmp_path):
    # Request A: only empty messages receive a default.
    entry = RuleEntry({"id": "check", "rule": {"pattern": "emit($A)"}, "message": "  Check $A\n"})
    result = FindingConverter(FilePathConverter(tmp_path)).transform_branches([_native("  Check 1\n")], [], (), (), rule_entries=[entry])[0]
    assert result["message"] == "  Check 1\n"
    assert result["search_hint"]["expression"] == "emit($A)"


def test_direct_native_output_does_not_guess_expression(tmp_path):
    # Request B: do not infer conditions from matched source text.
    native = _native()
    native.pop("ruleId")
    result = FindingConverter(FilePathConverter(tmp_path)).transform([native])[0]
    assert result["search_hint"] is None
    assert result["message"] == "Triggered."


def test_dynamic_zero_result_retains_expression(tmp_path):
    # Request B: accepted zero-count Annotation results also expose a condition.
    result = AnnotationResult(AnnotationDirective("require"), "JavaScript", None, 0, 0, 0, (),
                              find_rule=AnnotationFindRule("T.KEN", True, "i"))
    finding = FindingConverter(FilePathConverter(tmp_path)).transform_annotations((result,))[0]
    assert finding["message"] == 'Required regex "T.KEN" did not match.'
    assert finding["search_hint"] == {"expression": "T.KEN", "regex": True}
    assert finding["location"] is None
    assert ReportBuilder().build([finding])["findings"][0]["search_hint"] == finding["search_hint"]


def test_real_scan_reuses_hints_without_changing_generated_rules(occurs_project: Path):
    # Request A/B: use effective AST/Text rules without changing native rule storage.
    write_rules(occurs_project, [
        {"id": "check", "languages": ["JavaScript"], "rule": {"kind": "string", "regex": "TOKEN"}, "occurs": {"eq": 3}},
        {"id": "literal", "engine": "text", "pattern": "TOKEN", "files": ["source/*.js"]},
    ])
    runner = make_runner(occurs_project)
    findings = runner.run()["findings"]
    assert len(findings) == 6
    assert all(f["search_hint"] == {"expression": "TOKEN", "regex": f["rule_id"] != "literal"} for f in findings)
    assert all(f["message"].startswith("Triggered - TOKEN") for f in findings)
    snapshot = {p: p.read_bytes() for p in (occurs_project / ".gen").rglob("*.yml")}
    assert all(b"search_hint" not in data for data in snapshot.values())
    runner.config = replace(runner.config, no_rules_gen=True)
    # Native workers can return files in a different order on the next scan.
    assert sorted(map(json.dumps, runner.run()["findings"])) == sorted(map(json.dumps, findings))
    assert {p: p.read_bytes() for p in snapshot} == snapshot


@pytest.mark.parametrize(("rule", "condition"), [
    ({"engine": "text", "pattern": "WORD"}, "WORD"),
    ({"language": "JavaScript", "rule": {"pattern": "missing($A)"}}, "missing($A)"),
    ({"language": "JavaScript", "rule": {"kind": "call_expression"}}, '{"kind":"call_expression"}'),
])
def test_zero_rule_text_report_shows_search_condition(occurs_project, rule, condition):
    write_rules(occurs_project, [{
        "id": "zero", "message": "Required text missing.", "occurs": {"eq": 0}, **rule,
    }])
    report = make_runner(occurs_project).run()
    assert TextRenderer().render(report).endswith(
        "---\n[Error] zero\n  Required text missing. (Found 0 matches; Condition: == 0)\n\n"
        f"  - | {condition}\n\n\nCompleted.\n"
    )
    finding, = json.loads(JsonRenderer().render(report))["findings"]
    assert set(finding) == {
        "rule_id", "language", "severity", "message", "search_hint", "location",
        "matched_text", "source_excerpt",
    }
    assert finding["location"] is None
    assert finding["matched_text"] == finding["source_excerpt"] == ""


@pytest.mark.parametrize("route", ["yaml", "comment"])
@pytest.mark.parametrize("directive,expression,is_regex,expected", [
    ("fire", "TOKEN", False, 1),
    ("fire", "/token/i", True, 1),
    ("require", "ABSENT", False, 1),
])
def test_real_dynamic_results_keep_their_search_hint(occurs_project, route, directive, expression, is_regex, expected):
    # Request B: preserve the condition through both dynamic result handoffs.
    source = 'const value = "TOKEN";\n'
    if route == "yaml":
        write_rules(occurs_project, [{"dispatch": {"language": "JavaScript", "files": ["./dynamic.js"], directive: expression}}], scan=True, rules_dir=".checks")
    else:
        source = f"// @{directive}: {expression}\n" + source
    (occurs_project / "source" / "dynamic.js").write_text(source, encoding="utf-8")
    report = make_runner(occurs_project, annotations=True, rules_dir=".checks").run()
    findings = report["findings"]
    assert len(findings) == expected
    assert findings[0]["search_hint"] == {"expression": "token" if is_regex else expression, "regex": is_regex}
    assert findings[0]["annotation"] == directive
    context = 'in path "source/"' if route == "yaml" else 'in "source/dynamic.js"'
    assert findings[0]["message"] == (
        f'Required text "ABSENT" was not found {context}.' if directive == "require"
        else f'Matched regex "token" {context}.' if is_regex
        else f'Found text "TOKEN" {context}.'
    )
    text = TextRenderer().render(report)
    if directive == "require":
        location = findings[0]["location"]
        assert location is not None and location["kind"] == "origin"
        assert text.endswith(
            f'  declared at {location["path"]}:{location["line"]}:{location["column"]}\n\n'
            "  - | ABSENT\n\n\nCompleted.\n"
        )
    else:
        assert "  - |" not in text


@pytest.mark.parametrize("route", ["yaml", "comment"])
def test_selected_components_expose_positive_and_zero_hints(occurs_project, route):
    # Request B: selected executable components retain their own expression.
    install_ast_sources(occurs_project)
    install_ast_rules(occurs_project, "components.yml")
    if route == "yaml":
        install_ast_rules(occurs_project, "apply.yml", scan=True)
    else:
        path = occurs_project / "source" / "calls.js"
        path.write_text('// @apply: cmp-positive\n// @apply: cmp-zero\n' + path.read_text(encoding="utf-8"), encoding="utf-8")
    findings = make_runner(occurs_project, annotations=route == "comment").run()["findings"]
    assert len(findings) == 4
    for finding in findings:
        expression = "absent($A)" if finding["rule_id"] == "cmp-zero" else "emit($A)"
        assert finding["search_hint"] == {"expression": expression, "regex": False}
        assert finding["message"].startswith("Required component" if finding["rule_id"] == "cmp-zero" else "Selected component")


def test_real_native_substitution_is_preserved(occurs_project):
    # Request A: keep the native engine's substitutions in an authored message.
    install_ast_sources(occurs_project)
    write_rules(occurs_project, [{"id": "check", "language": "JavaScript", "files": ["source/calls.js"],
                                "rule": {"pattern": "emit($A)"}, "message": "Check $A", "occurs": {"eq": 3}}])
    findings = make_runner(occurs_project).run()["findings"]
    assert len(findings) == 3
    for finding in findings:
        assert "$A" not in finding["message"]
        assert finding["message"].startswith("Check ")
        assert finding["message"].endswith(" (Found 3 matches; Condition: == 3)")
        assert finding["search_hint"] == {"expression": "emit($A)", "regex": False}


def test_empty_native_substitution_uses_expression(occurs_project):
    # Request A: an empty rendered message must use the expression, not its template.
    (occurs_project / "source" / "empty.js").write_text("emit();\n", encoding="utf-8")
    write_rules(occurs_project, [{"id": "empty-arguments", "language": "JavaScript", "files": ["source/empty.js"],
                                "rule": {"pattern": "emit($$$ARGS)"}, "message": "$$$ARGS", "occurs": {"eq": 1}}])
    findings = make_runner(occurs_project).run()["findings"]
    assert len(findings) == 1
    assert findings[0]["message"] == "Triggered - emit($$$ARGS) (Found 1 match; Condition: == 1)"
    assert findings[0]["search_hint"] == {"expression": "emit($$$ARGS)", "regex": False}
