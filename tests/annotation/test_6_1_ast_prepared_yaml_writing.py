"""Verify ast prepared yaml writing 6 1 contracts.

Run: python -m pytest tests/annotation/test_6_1_ast_prepared_yaml_writing.py -q
Select cases: python -m pytest tests/annotation/test_6_1_ast_prepared_yaml_writing.py -q -k scope
"""

from pathlib import Path
import pytest
import yaml
from tests.annotation.support import (
    make_converter, make_generator,
)
from sagrep.config_rule import (
    RuleFile, RuleFileLoader, RuleGroupLoader,
)
from sagrep.config_rule.rule_generator import RuleGenerationError
from tests.annotation.yaml_support import write_rule_file, make_rule_preparation


def test_prepared_writer_reuses_loaded_groups_and_keeps_ast_output(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    file = write_rule_file(tmp_path, "mixed.yml", "id: text\nengine: text\npattern: hello\n---\nid: ast\nengine: ast\nlanguage: JavaScript\nseverity: warning\nrule: {pattern: hello}\n")
    generator = make_generator(loader=RuleFileLoader(), converter=make_converter(tmp_path), output_path=tmp_path / ".gen")
    prepared = make_rule_preparation(tmp_path, generator.group_loader).prepare([file], ("*.js",))

    def forbidden(*args, **kwargs):
        raise AssertionError("Prepared writing reloaded YAML")

    monkeypatch.setattr(generator.group_loader.file_loader, "load_group", forbidden)
    paths = generator.write_prepared_groups(list(prepared.rule_groups), is_scan=False)
    documents = list(yaml.safe_load_all(paths[0].read_text(encoding="utf-8")))
    assert [document["id"] for document in documents] == ["ast"]
    assert documents[0]["severity"] == "warning"
    assert all("engine" not in document and "source_line" not in document for document in documents)


@pytest.mark.parametrize("failure", ["conversion", "collision"])
def test_prepared_writer_validates_entire_batch_before_writing_and_can_retry(tmp_path: Path, failure: str) -> None:
    first = write_rule_file(tmp_path, "first/same.yml", "id: first\nlanguage: JavaScript\nrule: {pattern: a}\n")
    second = write_rule_file(tmp_path, "second/same.yml" if failure == "collision" else "second.yml", "id: second\n" + ("language: JavaScript\n" if failure == "collision" else "") + "rule: {pattern: b}\n")
    # Flat contexts intentionally collide when the physical basenames match.
    first = RuleFile(False, True, first.file_path, first.file_path.parent, None)
    second = RuleFile(False, True, second.file_path, second.file_path.parent, None)
    groups = RuleGroupLoader(RuleFileLoader()).load_groups([first, second])
    generator = make_generator(loader=RuleFileLoader(), converter=make_converter(tmp_path), output_path=tmp_path / ".gen")
    with pytest.raises(RuleGenerationError):
        generator.write_prepared_groups(groups, is_scan=False)
    assert not generator.output_path.exists()
    assert generator.write_prepared_groups(groups[:1], is_scan=False) == [tmp_path / ".gen" / "same.yml"]


def test_component_output_retains_declaration_metadata(tmp_path: Path) -> None:
    common = write_rule_file(
        tmp_path, "components.yml",
        "---\n# empty first document\n---\nid: component\ncomponent: true\n"
        "language: JavaScript\nrule: {pattern: hello}\noccurs: {eq: 0}\n",
    )
    scan = write_rule_file(
        tmp_path, "scan.yml", "dispatch: {language: JavaScript, apply: component}\n", scan=True,
    )
    generator = make_generator(
        loader=RuleFileLoader(), converter=make_converter(tmp_path), output_path=tmp_path / ".gen",
    )
    prepared = make_rule_preparation(tmp_path, generator.group_loader).prepare([common, scan], ())
    original = prepared.rule_groups[0].component_rule_entries()[0]
    output = generator._component_output_group(prepared.rule_groups[0], {}).rule_entries[0]

    assert output.source_location == original.source_location
    assert output.document_ordinal == 2
    assert output.occurs == original.occurs
    assert output.associated_apply_directives == []
    assert original.is_associated()
    assert "document_ordinal" not in output.to_dict()


def test_component_conversion_failure_does_not_write_normal_scan_output(tmp_path: Path) -> None:
    common = write_rule_file(tmp_path, "components.yml", "id: component\ncomponent: true\nrule: {pattern: a}\n")
    scan = write_rule_file(tmp_path, "scan.yml", "id: ast\nlanguage: JavaScript\nrule: {pattern: a}\n---\ndispatch: {language: JavaScript, apply: component}\n", scan=True)
    generator = make_generator(loader=RuleFileLoader(), converter=make_converter(tmp_path), output_path=tmp_path / ".gen")
    prepared = make_rule_preparation(tmp_path, generator.group_loader).prepare([common, scan], ())
    with pytest.raises(RuleGenerationError, match="components.yml"):
        generator.write_prepared_groups(list(prepared.rule_groups), is_scan=True)
    assert not generator.output_path.exists()
