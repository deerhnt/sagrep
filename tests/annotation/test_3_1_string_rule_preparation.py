"""Verify string rule preparation 3 1.

Run: python -m pytest tests/annotation/test_3_1_string_rule_preparation.py -q
Select cases: python -m pytest tests/annotation/test_3_1_string_rule_preparation.py -q -k scope
"""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest
import yaml

from sagrep.config_rule import StringRuleConverter, StringRuleInputs
from tests.annotation.support import make_converter, make_generator
from sagrep.shared.types import JsonObject
from sagrep.config_rule.rule_converter import FilePathConverter
from sagrep.config_rule.rule_loader import RuleFileLoader, RuleGroupLoader
from sagrep.config_rule.rule_models import RuleEntry, RuleFile
from sagrep.string_search import StringSearcher
from tests.annotation.yaml_support import make_rule_preparation, write_rule_file
from sagrep.string_search.models import PathSpec, SearchRule


def _prepare(
    data: JsonObject,
    rule_file: RuleFile,
    configured_path_globs: tuple[str, ...] = ("configured/**/*",),
) -> StringRuleInputs:
    """Prepare one rule using a real converter and explicit candidate targets."""
    entry = RuleEntry(
        {"id": "text-rule", "engine": "text", **data},
        source_path=rule_file.file_path,
    )
    return StringRuleConverter(FilePathConverter(rule_file.root_path)).convert(
        entry, rule_file, configured_path_globs,
    )


@pytest.fixture
def rule_file(tmp_path: Path) -> RuleFile:
    return RuleFile(
        file_path=tmp_path / ".rules" / "text-rules.yml",
        root_path=tmp_path, base_path=None, is_root=True, is_scan_rule=False,
    )


@pytest.mark.parametrize(
    ("expressions", "conditions"),
    [
        ({"pattern": "literal"}, (("literal", False),)),
        ({"regex": "a.*b"}, (("a.*b", False), ("a.*b", True))),
        (
            {"pattern": "literal", "regex": "a.*b"},
            (("literal", False), ("a.*b", False), ("a.*b", True)),
        ),
        (
            {"regex": "a.*b", "pattern": "literal"},
            (("a.*b", False), ("a.*b", True), ("literal", False)),
        ),
    ],
)
def test_string_converter_expands_expressions_in_input_order(
    rule_file: RuleFile,
    expressions: JsonObject,
    conditions: tuple[tuple[str, bool], ...],
) -> None:
    plan = _prepare({**expressions, "files": ["src/**/*"]}, rule_file)

    assert isinstance(plan, StringRuleInputs)
    assert plan.entry.source_path == rule_file.file_path
    assert plan.search_base_path == rule_file.root_path
    assert plan.path_specs == (
        PathSpec(
            path_globs=("src/**/*",),
            native_scope=True,
            rules=tuple(
                SearchRule(value, is_regex=is_regex, rule_id="text-rule")
                for value, is_regex in conditions
            ),
        ),
    )


@pytest.mark.parametrize(
    "data",
    [{}, {"pattern": ""}, {"regex": ""}, {"pattern": ["text"]},
     {"pattern": 1}, {"regex": None}, {"pattern": "text", "regex": []}],
)
def test_string_converter_rejects_invalid_expressions(rule_file: RuleFile, data: JsonObject) -> None:
    with pytest.raises(ValueError, match=r"text-rules.yml.*text-rule.*expression"):
        _prepare(data, rule_file)


def test_string_converter_validates_regex_before_returning_a_plan(rule_file: RuleFile) -> None:
    with pytest.raises(ValueError, match=r"text-rules.yml.*text-rule.*regex"):
        _prepare({"pattern": "literal", "regex": "["}, rule_file)


def test_string_converter_preserves_literal_expression_exactly(rule_file: RuleFile) -> None:
    plan = _prepare({"pattern": " [ "}, rule_file)

    assert plan.path_specs[0].rules == (SearchRule(" [ ", rule_id="text-rule"),)


def test_string_converter_uses_configured_fallback_scope(rule_file: RuleFile) -> None:
    plan = _prepare(
        {"pattern": "text", "file_extensions": ["js", "php"]},
        rule_file, ("configured/**/*", "other/*"),
    )

    assert plan.path_specs[0].path_globs == (
        "configured/**/*.js", "configured/**/*.php", "other/*.js", "other/*.php",
    )


def test_string_converter_requires_fallback_targets_when_files_are_omitted(rule_file: RuleFile) -> None:
    with pytest.raises(ValueError, match=r"text-rules.yml.*configured.*targets"):
        _prepare({"pattern": "text"}, rule_file, ())


@pytest.mark.parametrize("fields", [
    {"language": "JavaScript"}, {"language": None}, {"language": ""},
    {"languages": ["JavaScript"]}, {"languages": []}, {"languages": None},
    {"language": 123, "languages": ["unsupported"]},
])
def test_string_rules_reject_explicit_language_fields(rule_file: RuleFile, fields: JsonObject) -> None:
    with pytest.raises(ValueError, match="Text Search does not support language or languages") as error:
        _prepare({"pattern": "text", **fields}, rule_file)
    assert str(rule_file.file_path) in str(error.value)
    assert "text-rule" in str(error.value)


@pytest.mark.parametrize(
    "data",
    [{"files": "src"}, {"files": [1]}, {"files": None}, {"file_extensions": [1]}],
)
def test_string_converter_reports_invalid_scope_with_source_context(
    rule_file: RuleFile, data: JsonObject,
) -> None:
    with pytest.raises(ValueError, match=r"text-rules.yml.*text-rule"):
        _prepare({"pattern": "text", **data}, rule_file)


def test_scan_rule_paths_and_fallback_use_source_base(rule_file: RuleFile) -> None:
    scan_file = RuleFile(
        file_path=rule_file.root_path / "project" / ".rules" / "text-rules.yml",
        root_path=rule_file.root_path, base_path=rule_file.root_path / "project",
        is_root=True, is_scan_rule=True,
    )

    scoped = _prepare({"pattern": "text", "files": ["src"]}, scan_file)
    fallback = _prepare({"pattern": "text"}, scan_file)

    assert scoped.path_specs[0].path_globs == ("project/src",)
    assert fallback.path_specs[0].path_globs == ("project/**",)
    assert scoped.search_base_path == rule_file.root_path


def test_string_converter_reuses_keep_relative_absolute_and_bare_path_semantics(rule_file: RuleFile) -> None:
    plan = _prepare(
        {"pattern": "text", "files": ["=shared/**/*", "*.js", str(rule_file.root_path / "src" / "*")]},
        rule_file,
    )

    assert plan.path_specs[0].path_globs == ("shared/**/*", "*.js", "src/*")


def test_string_converter_resolves_explicit_empty_files_to_scope_root(rule_file: RuleFile) -> None:
    plan = _prepare({"pattern": "text", "files": []}, rule_file, ())

    assert plan.path_specs[0].path_globs == ("**",)


def test_string_converter_requires_scan_base_for_explicit_scopes(rule_file: RuleFile) -> None:
    scan_file = RuleFile(
        file_path=rule_file.file_path, root_path=rule_file.root_path,
        base_path=None, is_root=True, is_scan_rule=True,
    )
    with pytest.raises(ValueError, match=r"text-rules.yml.*base_path"):
        _prepare({"pattern": "text", "files": ["src"]}, scan_file)


def test_string_converter_retains_metadata_without_source_io(rule_file: RuleFile) -> None:
    plan = _prepare(
        {"pattern": "text", "occurs": {"gte": 3}, "message": "required", "severity": "error"},
        rule_file,
    )

    assert plan.entry.source_path == rule_file.file_path
    assert plan.entry.occurs is not None
    assert plan.entry.occurs.comparisons == (("gte", 3),)
    assert plan.entry.data["message"] == "required"
    assert plan.entry.data["severity"] == "error"
    assert not rule_file.file_path.exists()
    assert not (rule_file.root_path / "configured").exists()
    with pytest.raises(FrozenInstanceError):
        plan.search_base_path = Path("other")


def test_mixed_yaml_prepares_string_scope_and_generates_only_ast(tmp_path: Path) -> None:
    rule_path = tmp_path / "mixed.yml"
    rule_path.write_text(
        "base:\n  languages: [JavaScript]\n  files: [src]\n  file_extensions: [js]\n"
        "---\nid: text-rule\nengine: text\nregex: 'a.*b'\n"
        "---\nid: ast-rule\nrule: {pattern: console.log($A)}\n",
        encoding="utf-8",
    )
    common_file = RuleFile(
        file_path=rule_path, root_path=tmp_path, base_path=None,
        is_root=True, is_scan_rule=False,
    )
    group = RuleFileLoader().load_group(common_file)
    string_entry = group.string_rule_entries()[0]
    original = string_entry.to_dict()

    plan = StringRuleConverter(FilePathConverter(tmp_path)).convert(string_entry, common_file, ())
    paths = make_generator(
        loader=RuleFileLoader(), converter=make_converter(tmp_path),
        output_path=tmp_path / ".gen",
    ).generate([common_file], is_scan=False)

    assert plan.entry is string_entry
    assert plan.path_specs[0].path_globs == ("src/**/*.js",)
    assert string_entry.to_dict() == original
    assert len(paths) == 1
    documents = list(yaml.safe_load_all(paths[0].read_text(encoding="utf-8")))
    assert [document["id"] for document in documents] == ["ast-rule-js"]
    assert all("engine" not in document for document in documents)


@pytest.mark.parametrize("with_base", [False, True])
@pytest.mark.parametrize("fields", [
    {"language": "JavaScript"}, {"language": None}, {"language": ""},
    {"languages": ["JavaScript"]}, {"languages": []}, {"languages": None},
    {"language": "JavaScript", "languages": ["Python"]},
])
def test_loaded_string_language_errors_retain_declaration_origin(
    tmp_path: Path, with_base: bool, fields: JsonObject,
) -> None:
    prefix = "base: {languages: [JavaScript], files: [src]}\n---\n" if with_base else ""
    text = prefix + yaml.safe_dump({"id": "text-rule", "engine": "text", "pattern": "text", **fields})
    rule_file = write_rule_file(tmp_path, "text.yml", text)
    with pytest.raises(ValueError, match="Text Search does not support language or languages") as error:
        RuleFileLoader().load_group(rule_file)
    ordinal = 2 if with_base else 1
    assert f"text.yml document {ordinal} line" in str(error.value)
    assert "text-rule" in str(error.value)


@pytest.mark.parametrize("scan", [False, True])
@pytest.mark.parametrize("override", ["inherit", "replace", "empty"])
def test_string_search_uses_base_files_without_language_or_extensions(
    tmp_path: Path, scan: bool, override: str,
) -> None:
    """Execute inherited/overridden scopes with distinct configuration and Scan roots."""
    source_base = tmp_path / "project" if scan else tmp_path
    selected = source_base / "src" / "selected.txt"
    other = source_base / "other" / "other.txt"
    for path in (selected, other):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("needle", encoding="utf-8")
    entry_data: JsonObject = {"id": "text-rule", "engine": "text", "pattern": "needle"}
    if override == "replace":
        entry_data["files"] = ["other/**/*"]
    elif override == "empty":
        entry_data["files"] = []
    rule_file = write_rule_file(tmp_path, "rules.yml", "base: {files: ['src/**/*']}\n---\n" + yaml.safe_dump(entry_data), scan=scan, base=source_base)
    entry = RuleFileLoader().load_group(rule_file).string_rule_entries()[0]
    original = entry.to_dict()
    plan = StringRuleConverter(FilePathConverter(tmp_path)).convert(entry, rule_file, ("missing/**/*",))
    matches = StringSearcher().search(plan.path_specs, plan.search_base_path)
    found_paths = {Path(match.source_path) for group in matches for result in group for match in result.matches}
    expected = {selected} if override == "inherit" else {other} if override == "replace" else {selected, other}
    if override == "empty" and not scan:
        # Pure StringSearcher searches all matching files, including the rule YAML.
        expected.add(rule_file.file_path)
    assert found_paths == expected
    assert entry.to_dict() == original
    assert "language" not in entry.data and "languages" not in entry.data
    assert entry.data["files"] == (["src/**/*"] if override == "inherit" else entry_data["files"])


def test_string_base_defaults_follow_document_order_and_reset_per_file(tmp_path: Path) -> None:
    rule_file = write_rule_file(tmp_path, "ordered.yml",
        "id: before\nengine: text\npattern: needle\n---\n"
        "base: {files: [src], languages: [JavaScript]}\n---\n"
        "id: first\nengine: text\npattern: needle\n---\n"
        "base: {file_extensions: [js]}\n---\n"
        "id: second\nengine: text\npattern: needle\n")
    loader = RuleFileLoader()
    before, first, second = loader.load_group(rule_file).string_rule_entries()
    separate = loader.load_group(write_rule_file(tmp_path, "separate.yml", "id: separate\nengine: text\npattern: needle\n")).string_rule_entries()[0]
    assert "files" not in before.data
    assert first.data["files"] == ["src"]
    assert "languages" not in first.data
    assert "files" not in second.data
    assert second.data["file_extensions"] == ["js"]
    assert "files" not in separate.data and "file_extensions" not in separate.data


def test_string_extension_scopes_select_real_files(tmp_path: Path) -> None:
    for name in ("a.js", "b.php", "c.txt"):
        (tmp_path / name).write_text("needle", encoding="utf-8")
    file = write_rule_file(
        tmp_path, "text.yml",
        "id: text\nengine: text\npattern: needle\nfile_extensions: [js, php]\n",
    )
    prepared = make_rule_preparation(tmp_path, RuleGroupLoader(RuleFileLoader())).prepare([file], ("./*",))
    plan = prepared.string_inputs[0]
    results = StringSearcher().search(list(plan.path_specs), base_path=plan.search_base_path)
    assert [Path(match.source_path).name for match in results[0][0].matches] == ["a.js", "b.php"]
