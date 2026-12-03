"""Tests for OccursDirective-backed rule entries and rule loading.

Run: python -m pytest tests/annotation/test_1_1_yaml_rule_loading.py -q
Select cases: python -m pytest tests/annotation/test_1_1_yaml_rule_loading.py -q -k scope
"""

from __future__ import annotations

from pathlib import Path

import pytest

from sagrep.config_rule.rule_loader import RuleFileLoader, RuleLoadError
from sagrep.config_rule.rule_models import RuleEntry, RuleFile, RuleGroup
from sagrep.extended_directive.directives import OccursDirective


def test_rule_entry_does_not_serialize_typed_occurs_object() -> None:
    entry = RuleEntry({"id": "rule-1", "occurs": {"eq": 0}})

    assert isinstance(entry.occurs, OccursDirective)
    assert entry.occurs.comparisons == (("eq", 0),)
    assert entry.to_dict()["occurs"] == {"eq": 0}
    assert not isinstance(entry.to_dict()["occurs"], OccursDirective)


@pytest.mark.parametrize(
    "data",
    [
        {},
        {"id": ""},
        {"id": 0},
    ],
)
def test_rule_entry_rejects_invalid_ids(data: dict[str, object]) -> None:
    with pytest.raises(ValueError, match="non-empty string rule ID"):
        RuleEntry(data)


def test_rule_loader_returns_entries_with_source_context(tmp_path: Path) -> None:
    config = tmp_path / "rules.yaml"
    config.write_text(
        "id: limited-rule\n"
        "message: Required sample.\n"
        "occurs: {eq: 0}\n",
        encoding="utf-8",
    )

    entries = RuleFileLoader().load([config])

    assert len(entries) == 1
    assert entries[0].rule_id == "limited-rule"
    assert entries[0].occurs == OccursDirective((("eq", 0),), "and")
    assert entries[0].source_path == config


def test_rule_loader_rejects_duplicate_effective_rule_ids(tmp_path: Path) -> None:
    first = tmp_path / "first.yaml"
    second = tmp_path / "second.yaml"
    first.write_text("id: duplicate\n", encoding="utf-8")
    second.write_text("id: duplicate\n", encoding="utf-8")

    with pytest.raises(RuleLoadError, match="duplicate rule id"):
        RuleFileLoader().load([first, second])


def test_rule_loader_flattens_nested_rule_entries(tmp_path: Path) -> None:
    config = tmp_path / "rules.yaml"
    config.write_text(
        "- - id: first-rule\n"
        "    language: Html\n"
        "    rule: first\n"
        "  - id: second-rule\n"
        "    language: Html\n"
        "    rule: second\n",
        encoding="utf-8",
    )

    entries = RuleFileLoader().load([config])

    assert [entry.rule_id for entry in entries] == [
        "first-rule",
        "second-rule",
    ]


def test_rule_loader_skips_documents_without_an_id(tmp_path: Path) -> None:
    config = tmp_path / "rules.yaml"
    config.write_text(
        "---\n"
        "# id: disabled-rule\n"
        "language: Html\n"
        "rule: comment\n"
        "---\n"
        "id: enabled-rule\n"
        "language: Html\n"
        "rule: comment\n",
        encoding="utf-8",
    )

    entries = RuleFileLoader().load([config])

    assert [entry.rule_id for entry in entries] == ["enabled-rule"]


def test_rule_loader_reads_a_rule_group(tmp_path: Path) -> None:
    config = tmp_path / "rules.yaml"
    config.write_text("rules: []\n", encoding="utf-8")
    rule_file = RuleFile(
        file_path=config,
        root_path=tmp_path,
        base_path=None,
        is_root=True,
        is_scan_rule=False,
    )

    rule_group = RuleFileLoader().load_group(rule_file)

    assert isinstance(rule_group, RuleGroup)
    assert rule_group.rule_entries == []
