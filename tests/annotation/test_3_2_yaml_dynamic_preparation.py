"""Verify yaml dynamic preparation 3 2 contracts.

Run: python -m pytest tests/annotation/test_3_2_yaml_dynamic_preparation.py -q
Select cases: python -m pytest tests/annotation/test_3_2_yaml_dynamic_preparation.py -q -k scope
"""

from pathlib import Path
import pytest

from sagrep.annotation.directive_syntax import DirectiveSyntaxHelper, DirectiveSyntaxError
from sagrep.config_rule import (
    RuleFileLoader, RuleGroupLoader,
)
from sagrep.extended_directive.directives import ApplyDirective
from tests.annotation.yaml_support import write_rule_file, make_rule_preparation, prepare_dynamic_inputs


@pytest.mark.parametrize("value", ["123", "true", "null", "[]", "{a: b}", "''"])
def test_dynamic_values_reject_lossy_or_empty_input(tmp_path: Path, value: str) -> None:
    with pytest.raises(ValueError, match="dynamic.yml document 1 directive 1 line 3 column 3"):
        prepare_dynamic_inputs(tmp_path, f"dispatch:\n  language: JavaScript\n  require: {value}\n")


@pytest.mark.parametrize("key,value", [
    ("require(unknown)", "text"), ("fire(warning, error)", "text"),
    ("fire(regex, regex)", "text"), ("fire(1--5)", "text"),
    ("require(regex)", "'['"), ("require", "'/text/z'"), ("require() trailing", "text"),
])
def test_dynamic_grammar_errors_are_source_aware(tmp_path: Path, key: str, value: str) -> None:
    with pytest.raises(ValueError, match="dynamic.yml document 1"):
        prepare_dynamic_inputs(tmp_path, f"dispatch:\n  language: JavaScript\n  {key}: {value}\n")


def test_dynamic_shared_grammar_and_lossless_yaml_value(tmp_path: Path) -> None:
    plans = prepare_dynamic_inputs(
        tmp_path,
        "dispatch:\n  language: JavaScript\n  items:\n"
        "    - require: 'literal // @apply: data /* tail */'\n"
        "    - fire(regex, 1-5, warning): '/a.*b/ims'\n"
        "    - deny: '  spaced  '\n",
    )
    assert plans[0].find_rule.search_pattern == "literal // @apply: data /* tail */"
    assert plans[1].find_rule.search_pattern == "a.*b"
    assert plans[1].find_rule.is_regex and plans[1].find_rule.regex_flags == "ims"
    assert plans[1].directive.severity == "warning"
    assert plans[1].directive.occurrence_options == ("1-5",)
    assert plans[2].find_rule.search_pattern == "  spaced  "
    assert all(plan.find_rule.detected_marker is None for plan in plans)


def test_repeated_directives_expand_per_language_and_keep_origins(tmp_path: Path) -> None:
    plans = prepare_dynamic_inputs(tmp_path, "dispatch:\n  languages: [JavaScript, Python]\n  require: first\n  require: second\n")
    assert [(plan.find_rule.search_pattern, plan.language) for plan in plans] == [
        ("first", "JavaScript"), ("first", "Python"), ("second", "JavaScript"), ("second", "Python"),
    ]
    assert [plan.origin.source_line for plan in plans] == [3, 3, 4, 4]
    assert len({plan.identity for plan in plans}) == 4


@pytest.mark.parametrize("explicit_empty", [False, True])
def test_dynamic_root_uses_scan_base_and_empty_overrides_base(tmp_path: Path, explicit_empty: bool) -> None:
    source_base = tmp_path / "project"
    (source_base / "nested").mkdir(parents=True)
    a = source_base / "a.js"
    b = source_base / "nested" / "b.js"
    a.write_text("a", encoding="utf-8")
    b.write_text("b", encoding="utf-8")
    (tmp_path / "outside.js").write_text("outside", encoding="utf-8")
    base = "base: {language: JavaScript, files: [absent], file_extensions: [js]}\n---\n" if explicit_empty else ""
    context = "  files: []\n" if explicit_empty else ""
    plans = prepare_dynamic_inputs(tmp_path, base + "dispatch:\n  language: JavaScript\n" + context + "  require: text\n", base=source_base)
    assert plans[0].target_files == (a.resolve(), b.resolve())
    assert plans[0].path_globs == (("project/**/*.js",) if explicit_empty else ("project/**",))


def test_dynamic_inherits_scope_and_enumerates_multiple_extensions(tmp_path: Path) -> None:
    source_base = tmp_path / "project"
    source = source_base / "src"
    source.mkdir(parents=True)
    for name in ("a.js", "b.php", "ignored.txt"):
        (source / name).write_text("text", encoding="utf-8")
    plans = prepare_dynamic_inputs(tmp_path, "base: {language: JavaScript, files: [src], file_extensions: [js, php]}\n---\ndispatch:\n  require: text\n", base=source_base)
    assert plans[0].path_globs == ("project/src/**/*.js", "project/src/**/*.php")
    assert plans[0].target_files == ((source / "a.js").resolve(), (source / "b.php").resolve())


def test_dynamic_targets_are_deduplicated_and_empty_plans_survive(tmp_path: Path) -> None:
    (tmp_path / "a.js").write_text("text", encoding="utf-8")
    plans = prepare_dynamic_inputs(tmp_path, "dispatch:\n  language: JavaScript\n  files: ['*.js', a.js]\n  require: text\n---\ndispatch:\n  language: JavaScript\n  files: ['missing/**/*.js']\n  deny: text\n")
    assert plans[0].target_files == ((tmp_path / "a.js").resolve(),)
    assert plans[1].target_files == ()
    assert plans[1].path_globs == ("missing/**/*.js",)
    assert plans[1].origin.document_ordinal == 2


def test_apply_only_dispatch_produces_no_dynamic_inputs(tmp_path: Path) -> None:
    assert prepare_dynamic_inputs(tmp_path, "dispatch: {language: JavaScript, apply: missing}\n") == []


@pytest.mark.parametrize("path_kind", ["absolute", "keep", "bare"])
def test_dynamic_paths_reuse_existing_conversion_coordinates(tmp_path: Path, path_kind: str) -> None:
    source_base = tmp_path / "project"
    source_base.mkdir()
    (tmp_path / "shared").mkdir()
    source = tmp_path / "shared" / "source.js" if path_kind != "bare" else tmp_path / "source.js"
    source.write_text("text", encoding="utf-8")
    pattern = source.as_posix() if path_kind == "absolute" else "=shared/*.js" if path_kind == "keep" else "*.js"
    plans = prepare_dynamic_inputs(tmp_path, f"dispatch:\n  language: JavaScript\n  files: ['{pattern}']\n  require: text\n", base=source_base)
    assert plans[0].path_globs == (("shared/source.js",) if path_kind == "absolute" else ("shared/*.js",) if path_kind == "keep" else ("*.js",))
    assert plans[0].target_files == (source.resolve(),)


@pytest.mark.parametrize("include_apply", [False, True])
def test_dynamics_only_dispatch_does_not_construct_apply_scope(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, include_apply: bool,
) -> None:
    common = write_rule_file(
        tmp_path, "components.yml",
        "id: component\ncomponent: true\nlanguage: JavaScript\nrule: {pattern: text}\n",
    )
    scan = write_rule_file(
        tmp_path, "scan.yml",
        "dispatch: {language: JavaScript, require: text}\n"
        "---\ndispatch: {language: JavaScript, deny: absent}\n" + (
            "---\ndispatch: {language: JavaScript, apply: component, fire: text}\n" if include_apply else ""
        ),
        scan=True,
    )
    parse = ApplyDirective.parse
    scopes: list[Path] = []

    def count_scope(base_path: Path, files: list[str] | None = None, file_extensions: list[str] | None = None):
        scopes.append(base_path)
        return parse(base_path, files, file_extensions)

    monkeypatch.setattr(ApplyDirective, "parse", count_scope)
    loader = RuleGroupLoader(RuleFileLoader())
    prepared = make_rule_preparation(tmp_path, loader).prepare([scan, common], ())

    assert scopes == ([tmp_path] if include_apply else [])
    assert [plan.origin.name for plan in prepared.dynamic_inputs] == (
        ["require", "deny", "fire"] if include_apply else ["require", "deny"]
    )
    assert len(loader.component_registry.components["component"].associated_apply_directives) == int(include_apply)


@pytest.mark.parametrize("value, validate, pattern, flags, literal", [
    ("plain", False, "plain", "", False),
    ("//plain/", True, "//plain/", "", False),
    ("/unfinished", True, "/unfinished", "", False),
    ("[", False, "[", "", False),
    ("/[", False, "/[", "", False),
    (r"/a\/b/ims", False, r"a\/b", "ims", True),
])
def test_regex_fallback_and_literal_validation_contract(
    value: str, validate: bool, pattern: str, flags: str, literal: bool,
) -> None:
    result = DirectiveSyntaxHelper().parse_regex_value(value, validate)
    assert (result.pattern, result.flags, result.is_literal) == (pattern, flags, literal)


@pytest.mark.parametrize("value, validate", [
    ("[", True), ("/[", True), ("/[/", False), ("/a/z", False), ("/a/ii", False),
])
def test_regex_errors_keep_their_validation_boundary(value: str, validate: bool) -> None:
    with pytest.raises(DirectiveSyntaxError):
        DirectiveSyntaxHelper().parse_regex_value(value, validate)
