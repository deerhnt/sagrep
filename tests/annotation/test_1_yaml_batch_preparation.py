"""Verify yaml batch preparation 1 contracts.

Run: python -m pytest tests/annotation/test_1_yaml_batch_preparation.py -q
Select cases: python -m pytest tests/annotation/test_1_yaml_batch_preparation.py -q -k scope
"""

from pathlib import Path
import re
import pytest
import yaml
from tests.annotation.support import (
    make_converter, make_generator,
)
from sagrep.annotation import AnnotationMatcher
from sagrep.config_rule import (
    PreparedRules, RuleFileLoader, RuleGroupLoader,
)
from sagrep.config_rule.rule_selection import RuleSelector
from sagrep.extended_directive.component import UnknownAssociationTargetError
from sagrep.string_search import StringSearcher
from tests.annotation.yaml_support import write_rule_file, make_rule_preparation


def test_failed_apply_batch_preserves_existing_registry_and_can_retry(tmp_path: Path) -> None:
    common = write_rule_file(tmp_path, "common/components.yml", "id: original\ncomponent: true\nlanguage: JavaScript\nrule: {pattern: a}\n")
    incoming = write_rule_file(tmp_path, "scan/components.yml", "id: incoming\ncomponent: true\nlanguage: JavaScript\nrule: {pattern: b}\n", scan=True)
    scan = write_rule_file(tmp_path, "scan/apply.yml", "dispatch:\n  language: JavaScript\n  apply: [original, incoming, missing]\n", scan=True)
    loader = RuleGroupLoader(RuleFileLoader())
    original_group = loader.load_groups([common])[0]
    original_entry = original_group.rule_entries[0]
    with pytest.raises(UnknownAssociationTargetError):
        loader.load_groups([incoming, scan])
    assert loader.component_registry.components == {"original": original_entry}
    assert original_group.rule_entries == [original_entry]
    assert original_entry.associated_apply_directives == []
    scan.file_path.write_text("dispatch:\n  language: JavaScript\n  apply: [original, incoming]\n", encoding="utf-8")
    loader.load_groups([incoming, scan])
    assert loader.component_registry.components["original"] is original_entry
    assert len(original_entry.associated_apply_directives) == 1


def test_mixed_preparation_filters_ids_without_discarding_dynamics_or_searching(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    common = write_rule_file(tmp_path, "common.yml", "id: component\ncomponent: true\nlanguage: JavaScript\nrule: {pattern: a}\n")
    scan = write_rule_file(tmp_path, "scan.yml", "id: text\nengine: text\npattern: a\n---\nid: excluded\nengine: text\n---\nid: ast\nlanguage: JavaScript\nrule: {pattern: a}\n---\ndispatch:\n  language: JavaScript\n  apply: component\n  require: a\n", scan=True)
    excluded = write_rule_file(tmp_path, "excluded.yml", "invalid: [\n")

    def forbidden(*args, **kwargs):
        raise AssertionError("Preparation invoked source matching")

    monkeypatch.setattr(StringSearcher, "search", forbidden)
    monkeypatch.setattr(AnnotationMatcher, "find_matches", forbidden)
    monkeypatch.setattr("sagrep.annotation.matcher.Parser", forbidden)
    monkeypatch.setattr(Path, "read_bytes", forbidden)
    selector = RuleSelector(rule_filter_files=[re.compile("^(common|scan)\\.yml$")], rule_filter_ids=[re.compile("^text$")])
    loader = RuleGroupLoader(RuleFileLoader())
    prepared = make_rule_preparation(tmp_path, loader, selector).prepare([excluded, scan, common], ("src/**/*",))
    assert isinstance(prepared, PreparedRules)
    assert [plan.entry.rule_id for plan in prepared.string_inputs] == ["text"]
    assert len(prepared.dynamic_inputs) == 1
    assert len(prepared.rule_groups) == 2
    assert len(loader.component_registry.components["component"].associated_apply_directives) == 1


@pytest.mark.parametrize("invalid_route", ["string", "dynamic"])
def test_invalid_later_route_publishes_no_associations_and_retry_succeeds(tmp_path: Path, invalid_route: str) -> None:
    common = write_rule_file(tmp_path, "a.yml", "id: component\ncomponent: true\nlanguage: JavaScript\nrule: {pattern: a}\n")
    invalid = "id: text\nengine: text\nregex: '['\n" if invalid_route == "string" else "dispatch:\n  language: JavaScript\n  require(unknown): text\n"
    later = write_rule_file(tmp_path, "b.yml", "dispatch: {language: JavaScript, apply: component}\n---\n" + invalid, scan=True)
    loader = RuleGroupLoader(RuleFileLoader())
    preparation = make_rule_preparation(tmp_path, loader)
    with pytest.raises(ValueError):
        preparation.prepare([common, later], ("src/**/*",))
    assert loader.component_registry.components == {}
    later.file_path.write_text("dispatch: {language: JavaScript, apply: component, require: text}\n", encoding="utf-8")
    assert len(preparation.prepare([common, later], ()).dynamic_inputs) == 1


def test_preparation_keeps_common_before_scan_and_expansion_reuses_one_id(tmp_path: Path) -> None:
    common = write_rule_file(tmp_path, "z-common.yml", "id: multi\nlanguages: [JavaScript, Python]\nrule: {pattern: a}\n")
    scan = write_rule_file(tmp_path, "a-scan.yml", "id: text\nengine: text\nregex: 'a.*b'\n", scan=True)
    generator = make_generator(loader=RuleFileLoader(), converter=make_converter(tmp_path), output_path=tmp_path / ".gen")
    prepared = make_rule_preparation(tmp_path, generator.group_loader).prepare([scan, common], ("*.js",))
    assert [group.rule_file for group in prepared.rule_groups] == [common, scan]
    assert [rule.rule_id for rule in prepared.string_inputs[0].path_specs[0].rules] == ["text", "text"]
    paths = generator.write_prepared_groups(list(prepared.rule_groups), is_scan=False)
    documents = list(yaml.safe_load_all(paths[0].read_text(encoding="utf-8")))
    assert [document["id"] for document in documents] == ["multi-js", "multi-py"]


@pytest.mark.parametrize("field", ["language", "languages"])
def test_string_language_error_preserves_registry_and_allows_batch_retry(tmp_path: Path, field: str) -> None:
    """An invalid later declaration cannot commit earlier apply selections."""
    existing = write_rule_file(tmp_path, "existing.yml", "id: existing\ncomponent: true\nlanguage: JavaScript\nrule: {pattern: a}\n")
    incoming = write_rule_file(tmp_path, "incoming.yml", "id: incoming\ncomponent: true\nlanguage: JavaScript\nrule: {pattern: a}\n")
    prefix = "base: {languages: [JavaScript], files: ['src/**/*']}\n---\ndispatch: {apply: [existing, incoming]}\n---\n"
    invalid = write_rule_file(tmp_path, "scan.yml", prefix + yaml.safe_dump({"id": "text", "engine": "text", "pattern": "a", field: None}), scan=True)
    loader = RuleGroupLoader(RuleFileLoader())
    existing_group = loader.load_groups([existing])[0]
    existing_entry = existing_group.rule_entries[0]
    preparation = make_rule_preparation(tmp_path, loader)
    with pytest.raises(ValueError, match="Text Search does not support language or languages"):
        preparation.prepare([incoming, invalid], ())
    assert loader.component_registry.components == {"existing": existing_entry}
    assert not existing_entry.associated_apply_directives
    assert not existing_group.associated_apply_directives
    invalid.file_path.write_text(prefix + "id: text\nengine: text\npattern: a\n", encoding="utf-8")
    prepared = preparation.prepare([incoming, invalid], ())
    assert len(prepared.string_inputs) == 1
    assert loader.component_registry.components["existing"] is existing_entry
    assert len(existing_entry.associated_apply_directives) == 1
    assert len(loader.component_registry.components["incoming"].associated_apply_directives) == 1
