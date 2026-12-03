"""Verify yaml loading validation 1 1 contracts.

Run: python -m pytest tests/annotation/test_1_1_yaml_loading_validation.py -q
Select cases: python -m pytest tests/annotation/test_1_1_yaml_loading_validation.py -q -k scope
"""

from pathlib import Path
import re
import pytest
import yaml
from sagrep.config_rule import (
    RuleFileLoader, RuleGroupLoader, RuleLoadError,
)
from sagrep.config_rule.rule_selection import RuleSelector
from tests.annotation.yaml_support import write_rule_file, make_rule_preparation


def test_one_read_and_one_composition_per_document(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    rule_file = write_rule_file(
        tmp_path, "mixed.yml",
        "base: {language: JavaScript, files: [src]}\n"
        "---\nid: ast\nrule: {pattern: hello}\n"
        "---\nid: text\nengine: text\npattern: hello\n"
        "---\ndispatch: {require: hello}\n", scan=True,
    )
    reads: list[Path] = []
    compositions: list[int] = []
    original_read = Path.open
    original_loader = yaml.SafeLoader

    class CountingLoader(original_loader):
        def compose_document(self):
            compositions.append(1)
            return super().compose_document()

    def read(path: Path, *args, **kwargs):
        reads.append(path)
        return original_read(path, *args, **kwargs)

    def forbidden(*args, **kwargs):
        raise AssertionError("A second YAML parser was invoked")

    monkeypatch.setattr(Path, "open", read)
    monkeypatch.setattr(yaml, "SafeLoader", CountingLoader)
    monkeypatch.setattr(yaml, "safe_load_all", forbidden)
    monkeypatch.setattr(yaml, "compose_all", forbidden)
    prepared = make_rule_preparation(tmp_path, RuleGroupLoader(RuleFileLoader())).prepare([rule_file], ())
    assert reads == [rule_file.file_path]
    assert len(compositions) == 4
    assert len(prepared.string_inputs) == len(prepared.dynamic_inputs) == 1


def test_nested_entries_keep_document_and_declaration_marks(tmp_path: Path) -> None:
    rule_file = write_rule_file(
        tmp_path, "nested.yml",
        "---\n# empty document\n---\n- id: first\n  language: JavaScript\n"
        "  rule: {pattern: a}\n- - id: second\n    language: JavaScript\n    rule: {pattern: b}\n",
    )
    entries = RuleFileLoader().load_group(rule_file).rule_entries
    assert [(entry.rule_id, entry.document_ordinal, entry.source_line, entry.source_column) for entry in entries] == [
        ("first", 2, 4, 3), ("second", 2, 7, 5),
    ]
    assert all("document_ordinal" not in entry.to_dict() and "source_line" not in entry.to_dict() for entry in entries)


@pytest.mark.parametrize("first_route", ["ast", "component", "string"])
@pytest.mark.parametrize("second_route", ["ast", "component", "string"])
def test_duplicate_ids_across_all_routes_fail_before_registration(
    tmp_path: Path, first_route: str, second_route: str,
) -> None:
    def document(route: str) -> str:
        if route == "string":
            return "id: repeated\nengine: text\npattern: text\n"
        return "id: repeated\nlanguage: JavaScript\nrule: {pattern: a}\n" + (
            "component: true\n" if route == "component" else ""
        )
    files = [write_rule_file(tmp_path, "common.yml", document(first_route)),
             write_rule_file(tmp_path, "scan.yml", document(second_route), scan=True)]
    loader = RuleGroupLoader(RuleFileLoader())
    with pytest.raises(RuleLoadError) as error:
        loader.load_groups(files)
    message = str(error.value)
    assert "common.yml document 1 line 1 column 1" in message
    assert "scan.yml document 1 line 1 column 1" in message
    assert loader.component_registry.components == {}


def test_duplicate_ids_survive_common_scan_calls_and_clear_resets_them(tmp_path: Path) -> None:
    common = write_rule_file(tmp_path, "common.yml", "id: same\nlanguage: JavaScript\nrule: {pattern: a}\n")
    scan = write_rule_file(tmp_path, "scan.yml", "id: same\nengine: text\npattern: a\n", scan=True)
    loader = RuleGroupLoader(RuleFileLoader())
    loader.load_groups([common])
    with pytest.raises(RuleLoadError, match="common.yml.*scan.yml"):
        loader.load_groups([scan])
    loader.clear()
    assert loader.load_groups([scan])[0].string_rule_entries()[0].rule_id == "same"


def test_id_filter_cannot_hide_duplicate_declarations(tmp_path: Path) -> None:
    file = write_rule_file(tmp_path, "duplicate.yml", "id: hidden\nengine: text\npattern: a\n---\nid: hidden\nengine: text\npattern: b\n")
    preparation = make_rule_preparation(tmp_path, RuleGroupLoader(RuleFileLoader()), RuleSelector(rule_filter_ids=[re.compile("other")]))
    with pytest.raises(RuleLoadError, match="document 1.*document 2"):
        preparation.prepare([file], ("src/**/*",))


@pytest.mark.parametrize("engine", ["text", "unsupported", "null", "123", "[text]"])
def test_idless_explicit_search_routes_fail_before_registration(tmp_path: Path, engine: str) -> None:
    component = write_rule_file(
        tmp_path, "common.yml",
        "id: component\ncomponent: true\nlanguage: JavaScript\nrule: {pattern: hello}\n",
    )
    malformed = write_rule_file(
        tmp_path, "invalid.yml", f"engine: {engine}\npattern: hello\n",
    )
    loader = RuleGroupLoader(RuleFileLoader())

    with pytest.raises(RuleLoadError, match="invalid.yml document 1 line 1 column 1.*rule ID"):
        make_rule_preparation(tmp_path, loader).prepare([component, malformed], ("*.js",))

    assert not loader.component_registry.components


def test_base_languages_only_enter_ast_entries(tmp_path: Path) -> None:
    file = write_rule_file(
        tmp_path, "base.yml",
        "base: {language: JavaScript, files: [src], file_extensions: [js]}\n"
        "---\nid: text\nengine: text\npattern: a\n"
        "---\nid: ast\nrule: {pattern: a}\n"
        "---\nid: explicit\nengine: text\npattern: b\nfiles: []\n",
    )
    group = RuleFileLoader().load_group(file)
    text, ast, explicit = group.rule_entries
    assert "languages" not in text.data and "language" not in text.data
    assert text.data["files"] == ["src"] and text.data["file_extensions"] == ["js"]
    assert ast.data["languages"] == ["JavaScript"]
    assert "language" not in explicit.data and explicit.data["files"] == []
    with file.file_path.open("a", encoding="utf-8") as source:
        source.write("---\nid: invalid-language\nengine: text\npattern: b\nlanguage: 123\n")
    with pytest.raises(RuleLoadError, match="base.yml document 5.*Text Search does not support"):
        RuleFileLoader().load_group(file)


@pytest.mark.parametrize("text", [
    "id: unsafe\nrule: !!python/object:builtins.dict {}\n",
    "!!python/name:builtins.dict ''\n", "\0",
])
def test_single_safe_constructor_rejects_unsafe_or_invalid_input(tmp_path: Path, text: str) -> None:
    file = write_rule_file(tmp_path, "unsafe.yml", text)
    with pytest.raises(RuleLoadError, match="not valid YAML"):
        RuleFileLoader().load_group(file)


def test_entry_list_loader_also_rejects_component_string_id_conflicts(tmp_path: Path) -> None:
    common = write_rule_file(tmp_path, "common.yml", "id: repeated\ncomponent: true\nlanguage: JavaScript\nrule: {pattern: a}\n")
    string = write_rule_file(tmp_path, "string.yml", "id: repeated\nengine: text\npattern: a\n")
    with pytest.raises(RuleLoadError, match="common.yml document 1.*string.yml document 1"):
        RuleFileLoader().load([common.file_path, string.file_path])


@pytest.mark.parametrize("scan", [False, True])
@pytest.mark.parametrize("sequence", [False, True])
def test_idless_engine_declarations_are_not_silently_skipped(
    tmp_path: Path, scan: bool, sequence: bool,
) -> None:
    text = "engine: text\npattern: TOKEN\n"
    if sequence:
        text = "- " + text.replace("\n", "\n  ").rstrip() + "\n"
    file = write_rule_file(tmp_path, "idless.yml", text, scan=scan)

    with pytest.raises(RuleLoadError, match="idless.yml document 1.*rule ID"):
        RuleFileLoader().load_group(file)


def test_duplicate_engine_keys_are_rejected(tmp_path: Path) -> None:
    file = write_rule_file(
        tmp_path, "duplicate.yml", "id: duplicate\nengine: ast\nengine: text\npattern: TOKEN\n",
    )
    with pytest.raises(RuleLoadError, match="duplicate YAML key: engine"):
        RuleFileLoader().load_group(file)
