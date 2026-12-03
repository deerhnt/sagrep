"""Verify yaml route models 1 2.

Run: python -m pytest tests/annotation/test_1_2_yaml_route_models.py -q
Select cases: python -m pytest tests/annotation/test_1_2_yaml_route_models.py -q -k scope
"""

from pathlib import Path

import pytest

from sagrep.extended_directive.component import ComponentRegistry
from tests.annotation.support import make_apply_statement
from sagrep.config_rule.rule_loader import RuleFileLoader, RuleGroupLoader
from sagrep.extended_directive.directives import ApplyDirective
from sagrep.config_rule.rule_models import (
    RuleEntry,
    RuleFile,
    RuleGroup,
)


def test_rule_entry_owns_rule_data_without_document_api() -> None:
    data = {
        "id": "component-rule",
        "component": True,
        "language": "Html",
        "rule": {"pattern": "component"},
    }

    rule_entry = RuleEntry(data)

    assert rule_entry.data == data
    assert rule_entry.to_dict() == {
        "id": "component-rule",
        "language": "Html",
        "rule": {"pattern": "component"},
    }

    data["rule"]["pattern"] = "changed input"
    serialized = rule_entry.to_dict()
    serialized["rule"]["pattern"] = "changed output"

    assert rule_entry.data["rule"] == {"pattern": "component"}
    assert rule_entry.occurs is None


def test_loader_creates_rule_entries_from_yaml(tmp_path: Path) -> None:
    rule_path = tmp_path / "components.yml"
    rule_path.write_text(
        "---\n"
        "id: regular-rule\n"
        "language: Html\n"
        "rule: {pattern: regular}\n"
        "---\n"
        "id: component-rule\n"
        "component: true\n"
        "language: Html\n"
        "rule: {pattern: component}\n",
        encoding="utf-8",
    )

    rule_file = RuleFile(
        file_path=rule_path,
        root_path=tmp_path,
        base_path=None,
        is_root=True,
        is_scan_rule=False,
    )
    rule_group = RuleFileLoader().load_group(rule_file)

    assert isinstance(rule_group, RuleGroup)
    assert rule_group.rule_file == rule_file
    assert all(isinstance(rule_entry, RuleEntry) for rule_entry in rule_group.rule_entries)
    assert [rule_entry.rule_id for rule_entry in rule_group.rule_entries] == [
        "regular-rule",
        "component-rule",
    ]
    assert rule_group.rule_entries[0].is_component is False
    assert rule_group.rule_entries[1].is_component is True
    assert rule_group.dispatch_statements == []


def test_loader_creates_dispatch_statement_from_apply_directive(
    tmp_path: Path,
) -> None:
    rule_path = tmp_path / "components.yml"
    rule_path.write_text(
        "---\n"
        "dispatch:\n"
        "  language: Html\n"
        "  files:\n"
        "    - pages/*.html\n"
        "  apply: component-rule\n",
        encoding="utf-8",
    )
    rule_file = RuleFile(
        file_path=rule_path,
        root_path=tmp_path,
        base_path=tmp_path,
        is_root=True,
        is_scan_rule=True,
    )

    rule_group = RuleFileLoader().load_group(rule_file)

    assert rule_group.rule_entries == []
    assert rule_group.dispatch_statements[0].files == ("pages/*.html",)
    assert rule_group.dispatch_statements[0].apply_yaml_annotations[0].value == "component-rule"


def test_loader_rejects_direct_dispatch_extensions(tmp_path: Path) -> None:
    rule_path = tmp_path / "scan.yml"
    rule_path.write_text(
        "dispatch:\n"
        "  language: Html\n"
        "  files: ['*.html']\n"
        "  apply: component-rule\n"
        "  file_extensions: [html]\n",
        encoding="utf-8",
    )
    rule_file = RuleFile(
        file_path=rule_path,
        root_path=tmp_path,
        base_path=tmp_path,
        is_root=True,
        is_scan_rule=True,
    )

    with pytest.raises(ValueError, match="file_extensions.*not allowed"):
        RuleFileLoader().load_group(rule_file)


def test_component_registry_associates_model_groups(tmp_path: Path) -> None:
    components = RuleGroup(
        rule_file=RuleFile(
            file_path=tmp_path / "components.yml",
            root_path=tmp_path,
            base_path=None,
            is_root=True,
            is_scan_rule=False,
        ),
        rule_entries=[
            RuleEntry({
                "id": "component-rule",
                "component": True,
                "language": "Html",
                "rule": {"pattern": "component"},
            })
        ],
    )
    scan_rules = RuleGroup(
        rule_file=RuleFile(
            file_path=tmp_path / "scan.yml",
            root_path=tmp_path,
            base_path=tmp_path,
            is_root=True,
            is_scan_rule=True,
        ),
        dispatch_statements=[make_apply_statement(["component-rule"], ("pages/*.html",))],
    )
    registry = ComponentRegistry()

    registry.register_group(components)
    RuleGroupLoader(RuleFileLoader(), registry).associate_groups([scan_rules])

    applied = registry.associated_component_groups()
    assert applied == [components]
    assert components.associated_apply_directives == [
        ApplyDirective.parse(tmp_path, ["pages/*.html"])
    ]
    assert components.rule_entries[0].associated_apply_directives == components.associated_apply_directives


def test_string_and_component_rules_are_excluded_from_ast_entries(tmp_path: Path) -> None:
    ast_entry = RuleEntry({"id": "ast-rule", "language": "Html", "rule": {}})
    string_entry = RuleEntry({
        "id": "text-rule", "engine": "text", "pattern": "text",
    })
    component_entry = RuleEntry({
        "id": "component-rule", "component": True, "language": "Html", "rule": {},
    })
    group = RuleGroup(
        rule_file=RuleFile(
            file_path=tmp_path / "mixed.yml", root_path=tmp_path,
            base_path=None, is_root=True, is_scan_rule=False,
        ),
        rule_entries=[ast_entry, string_entry, component_entry],
    )

    assert group.normal_rule_entries() == [ast_entry]
    assert group.string_rule_entries() == [string_entry]
    assert group.component_rule_entries() == [component_entry]
    assert string_entry.is_string_rule is True
    assert ast_entry.is_string_rule is False
    assert group.rule_entries == [ast_entry, string_entry, component_entry]


@pytest.mark.parametrize("directive", ["component", "dispatch"])
def test_string_rule_rejects_unsupported_directives(directive: str) -> None:
    with pytest.raises(ValueError, match=rf"rules.yml.*{directive}"):
        RuleEntry(
            {"id": "text-rule", "engine": "text", "pattern": "text", directive: True},
            source_path=Path("rules.yml"),
        )
