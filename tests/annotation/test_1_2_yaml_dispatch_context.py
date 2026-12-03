"""Verify yaml dispatch context 1 2.

Run: python -m pytest tests/annotation/test_1_2_yaml_dispatch_context.py -q
Select cases: python -m pytest tests/annotation/test_1_2_yaml_dispatch_context.py -q -k scope
"""

from pathlib import Path

import pytest
import yaml

from tests.annotation.support import make_converter, make_generator
from sagrep.extended_directive.component import (
    ComponentRegistry,
    UnknownAssociationTargetError,
)
from sagrep.config_rule.rule_converter import RuleConverter
from sagrep.config_rule.rule_loader import RuleFileLoader, RuleGroupLoader, RuleLoadError
from sagrep.extended_directive.directives import ApplyDirective
from sagrep.config_rule.rule_generator import RuleGenerator
from sagrep.config_rule.rule_models import RuleEntry, RuleFile, RuleGroup


def _component(rule_id: str) -> dict:
    return {
        "id": rule_id,
        "component": True,
        "language": "Html",
        "rule": {"pattern": rule_id},
    }


def _component_group(tmp_path: Path) -> RuleGroup:
    return RuleGroup(
        rule_file=RuleFile(
            file_path=tmp_path / "components.yml",
            root_path=tmp_path,
            base_path=None,
            is_root=True,
            is_scan_rule=False,
        ),
        rule_entries=[RuleEntry(_component("component-1"))],
    )


def test_loader_normalizes_repeated_dispatch_apply_directives(
    tmp_path: Path,
) -> None:
    rule_path = tmp_path / "scan.yml"
    rule_path.write_text(
        "---\n"
        "dispatch:\n"
        "  language: Html\n"
        "  files:\n"
        "    - '*.html'\n"
        "  apply: first-component\n"
        "  apply: {component-group}\n",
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
    assert len(rule_group.dispatch_statements) == 1
    dispatch = rule_group.dispatch_statements[0]
    assert dispatch.languages == ("Html",)
    assert dispatch.files == ("*.html",)
    assert [item.name for item in dispatch.yaml_annotations] == [
        "apply",
        "apply",
    ]
    assert [item.value for item in dispatch.yaml_annotations] == [
        "first-component",
        "{component-group}",
    ]


@pytest.mark.parametrize(
    "body",
    [
        pytest.param(
            "---\nbase:\n  language: Html\n  languages: [Css, Html]\n"
            "  files: ['*.html']\n---\ndispatch:\n  apply: component-1\n",
            id="base",
        ),
        pytest.param(
            "dispatch:\n  language: Html\n  languages: [Css, Html]\n"
            "  files: ['*.html']\n  apply: component-1\n",
            id="dispatch",
        ),
    ],
)
def test_loader_combines_language_sources(tmp_path: Path, body: str) -> None:
    rule_path = tmp_path / "scan.yml"
    rule_path.write_text(body, encoding="utf-8")

    statement = RuleFileLoader().load_group(
        RuleFile(
            file_path=rule_path,
            root_path=tmp_path,
            base_path=tmp_path,
            is_root=True,
            is_scan_rule=True,
        )
    ).dispatch_statements[0]

    assert statement.languages == ("Html", "Css")


def test_batch_association_uses_dispatch_scope_and_apply_selectors(
    tmp_path: Path,
) -> None:
    component_group = _component_group(tmp_path)
    scan_path = tmp_path / "scan.yml"
    scan_path.write_text(
        "---\n"
        "base:\n"
        "  languages: [Html]\n"
        "  files: [pages]\n"
        "  file_extensions: [html]\n"
        "---\n"
        "dispatch:\n"
        "  apply: component-1\n",
        encoding="utf-8",
    )
    scan_group = RuleFileLoader().load_group(
        RuleFile(
            file_path=scan_path,
            root_path=tmp_path,
            base_path=tmp_path,
            is_root=True,
            is_scan_rule=True,
        )
    )
    registry = ComponentRegistry()
    registry.register_group(component_group)

    RuleGroupLoader(RuleFileLoader(), registry).associate_groups([scan_group])

    expected = ApplyDirective.parse(
        tmp_path,
        ["pages"],
        ["html"],
    )
    assert component_group.associated_apply_directives == [expected]
    assert component_group.rule_entries[0].associated_apply_directives == [expected]


def test_unknown_dispatch_selector_includes_source_context(
    tmp_path: Path,
) -> None:
    rule_path = tmp_path / "scan.yml"
    rule_path.write_text(
        "dispatch:\n"
        "  language: Html\n"
        "  files: ['*.html']\n"
        "  apply: missing-component\n",
        encoding="utf-8",
    )
    scan_group = RuleFileLoader().load_group(
        RuleFile(
            file_path=rule_path,
            root_path=tmp_path,
            base_path=tmp_path,
            is_root=True,
            is_scan_rule=True,
        )
    )

    with pytest.raises(
        UnknownAssociationTargetError,
        match="missing-component.*scan.yml.*document 1",
    ):
        RuleGroupLoader(RuleFileLoader(), ComponentRegistry()).associate_groups([scan_group])


def test_generator_converts_inherited_dispatch_extensions(
    tmp_path: Path,
) -> None:
    config_root = tmp_path / "config"
    scan_root = tmp_path / "target"
    component_path = config_root / ".rules" / "components.yml"
    scan_path = scan_root / ".rules" / "scan.yml"
    component_path.parent.mkdir(parents=True)
    scan_path.parent.mkdir(parents=True)
    component_path.write_text(
        "id: component-1\n"
        "component: true\n"
        "language: Html\n"
        "rule: {pattern: component-1}\n",
        encoding="utf-8",
    )
    scan_path.write_text(
        "---\n"
        "base:\n"
        "  languages: [Html]\n"
        "  files: [pages]\n"
        "  file_extensions: [html]\n"
        "---\n"
        "dispatch:\n"
        "  apply: component-1\n",
        encoding="utf-8",
    )
    generator = make_generator(
        loader=RuleFileLoader(),
        converter=make_converter(tmp_path),
        component_registry=ComponentRegistry(),
        output_path=tmp_path / ".gen",
    )

    generator.generate(
        [
            RuleFile(
                file_path=component_path,
                root_path=config_root,
                base_path=None,
                is_root=True,
                is_scan_rule=False,
            )
        ],
        is_scan=False,
    )
    generator.generate(
        [
            RuleFile(
                file_path=scan_path,
                root_path=scan_root,
                base_path=scan_root,
                is_root=True,
                is_scan_rule=True,
            )
        ],
        is_scan=True,
    )

    documents = list(
        yaml.safe_load_all(
            (tmp_path / ".gen" / "comps" / "components.yml").read_text(
                encoding="utf-8"
            )
        )
    )
    assert documents[0]["files"][0].endswith("target/pages/**/*.html")


def test_loader_applies_only_the_latest_positional_base(
    tmp_path: Path,
) -> None:
    rule_path = tmp_path / "scan.yml"
    rule_path.write_text(
        "---\n"
        "base:\n"
        "  language: Html\n"
        "  files: [html]\n"
        "---\n"
        "id: html-rule\n"
        "rule: {kind: element}\n"
        "---\n"
        "base:\n"
        "  language: Css\n"
        "  files: [css]\n"
        "---\n"
        "id: css-rule\n"
        "rule: {kind: class_selector}\n",
        encoding="utf-8",
    )
    rule_group = RuleFileLoader().load_group(
        RuleFile(
            file_path=rule_path,
            root_path=tmp_path,
            base_path=tmp_path,
            is_root=True,
            is_scan_rule=True,
        )
    )

    assert [entry.data for entry in rule_group.rule_entries] == [
        {
            "languages": ["Html"],
            "files": ["html"],
            "id": "html-rule",
            "rule": {"kind": "element"},
        },
        {
            "languages": ["Css"],
            "files": ["css"],
            "id": "css-rule",
            "rule": {"kind": "class_selector"},
        },
    ]


def test_loader_normalizes_items_and_selector_lists(
    tmp_path: Path,
) -> None:
    rule_path = tmp_path / "scan.yml"
    rule_path.write_text(
        "dispatch:\n"
        "  languages: [Html]\n"
        "  files: ['*.html']\n"
        "  items:\n"
        "    - apply: [first-component, {component-group: null}]\n"
        "    - apply: second-component\n",
        encoding="utf-8",
    )

    rule_group = RuleFileLoader().load_group(
        RuleFile(
            file_path=rule_path,
            root_path=tmp_path,
            base_path=tmp_path,
            is_root=True,
            is_scan_rule=True,
        )
    )

    assert [rule.value for rule in rule_group.dispatch_statements[0].apply_yaml_annotations] == [
        ["first-component", "{component-group}"],
        "second-component",
    ]


def test_dispatch_values_override_inherited_context_as_a_pair(
    tmp_path: Path,
) -> None:
    rule_path = tmp_path / "scan.yml"
    rule_path.write_text(
        "---\n"
        "base:\n"
        "  languages: [Html, Css]\n"
        "  files: [html]\n"
        "  file_extensions: [html]\n"
        "---\n"
        "dispatch:\n"
        "  language: Php\n"
        "  files: [php]\n"
        "  apply: component-1\n",
        encoding="utf-8",
    )

    statement = RuleFileLoader().load_group(
        RuleFile(
            file_path=rule_path,
            root_path=tmp_path,
            base_path=tmp_path,
            is_root=True,
            is_scan_rule=True,
        )
    ).dispatch_statements[0]

    assert statement.languages == ("Php",)
    assert statement.files == ("php",)
    assert statement.file_extensions == ("html",)


def test_later_base_replaces_unspecified_values_from_earlier_base(
    tmp_path: Path,
) -> None:
    rule_path = tmp_path / "scan.yml"
    rule_path.write_text(
        "---\n"
        "base:\n"
        "  languages: [Html]\n"
        "  files: [html]\n"
        "  file_extensions: [html]\n"
        "---\n"
        "base:\n"
        "  languages: [Php]\n"
        "  files: [php]\n"
        "---\n"
        "dispatch:\n"
        "  apply: component-1\n",
        encoding="utf-8",
    )

    statement = RuleFileLoader().load_group(
        RuleFile(
            file_path=rule_path,
            root_path=tmp_path,
            base_path=tmp_path,
            is_root=True,
            is_scan_rule=True,
        )
    ).dispatch_statements[0]

    assert statement.languages == ("Php",)
    assert statement.files == ("php",)
    assert statement.file_extensions is None


def test_loader_rejects_dispatch_in_common_rule_file(tmp_path: Path) -> None:
    rule_path = tmp_path / "common.yml"
    rule_path.write_text(
        "dispatch:\n"
        "  language: Html\n"
        "  files: ['*.html']\n"
        "  apply: component-1\n",
        encoding="utf-8",
    )

    with pytest.raises(RuleLoadError, match="Common RuleFile"):
        RuleFileLoader().load_group(
            RuleFile(
                file_path=rule_path,
                root_path=tmp_path,
                base_path=None,
                is_root=True,
                is_scan_rule=False,
            )
        )


def test_loader_rejects_duplicate_keys_outside_dispatch_directives(
    tmp_path: Path,
) -> None:
    rule_path = tmp_path / "rules.yml"
    rule_path.write_text(
        "id: first\n"
        "id: second\n"
        "language: Html\n"
        "rule: {kind: element}\n",
        encoding="utf-8",
    )

    with pytest.raises(RuleLoadError, match="duplicate YAML key: id"):
        RuleFileLoader().load_group(
            RuleFile(
                file_path=rule_path,
                root_path=tmp_path,
                base_path=tmp_path,
                is_root=True,
                is_scan_rule=True,
            )
        )


def test_loader_rejects_option_bearing_apply_key(tmp_path: Path) -> None:
    rule_path = tmp_path / "scan.yml"
    rule_path.write_text(
        "dispatch:\n"
        "  language: Html\n"
        "  files: ['*.html']\n"
        "  apply(regex): component-1\n",
        encoding="utf-8",
    )

    with pytest.raises(RuleLoadError, match="unsupported dispatch directive"):
        RuleFileLoader().load_group(
            RuleFile(
                file_path=rule_path,
                root_path=tmp_path,
                base_path=tmp_path,
                is_root=True,
                is_scan_rule=True,
            )
        )


def test_loader_rejects_duplicate_keys_inside_dispatch_values(
    tmp_path: Path,
) -> None:
    rule_path = tmp_path / "scan.yml"
    rule_path.write_text(
        "dispatch:\n"
        "  language: Html\n"
        "  files: ['*.html']\n"
        "  apply: {component-group: null, component-group: null}\n",
        encoding="utf-8",
    )

    with pytest.raises(RuleLoadError, match="duplicate YAML key"):
        RuleFileLoader().load_group(
            RuleFile(
                file_path=rule_path,
                root_path=tmp_path,
                base_path=tmp_path,
                is_root=True,
                is_scan_rule=True,
            )
        )


@pytest.mark.parametrize(
    ("body", "message"),
    [
        ("base: []\n", "base must be a mapping"),
        (
            "dispatch:\n"
            "  language: Html\n"
            "  files: ['*.html']\n"
            "  apply: component-1\n"
            "  items:\n"
            "    - apply: component-2\n",
            "cannot mix direct directives and items",
        ),
        (
            "dispatch:\n"
            "  language: Html\n"
            "  files: ['*.html']\n"
            "  files: ['*.css']\n"
            "  apply: component-1\n",
            "context key is duplicated",
        ),
    ],
)
def test_loader_rejects_invalid_dispatch_boundaries(
    tmp_path: Path,
    body: str,
    message: str,
) -> None:
    rule_path = tmp_path / "scan.yml"
    rule_path.write_text(body, encoding="utf-8")

    with pytest.raises(RuleLoadError, match=message):
        RuleFileLoader().load_group(
            RuleFile(
                file_path=rule_path,
                root_path=tmp_path,
                base_path=tmp_path,
                is_root=True,
                is_scan_rule=True,
            )
        )


@pytest.mark.parametrize(
    "body",
    [
        "dispatch:\n  files: ['*.html']\n  apply: component-1\n",
        "dispatch:\n  languages: [Html]\n  files: ['*.html']\n",
    ],
)
def test_loader_rejects_incomplete_dispatch_context(
    tmp_path: Path,
    body: str,
) -> None:
    rule_path = tmp_path / "scan.yml"
    rule_path.write_text(body, encoding="utf-8")

    with pytest.raises(RuleLoadError):
        RuleFileLoader().load_group(
            RuleFile(
                file_path=rule_path,
                root_path=tmp_path,
                base_path=tmp_path,
                is_root=True,
                is_scan_rule=True,
            )
        )
