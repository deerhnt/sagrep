"""Tests for the component/apply extension rule specification.

Run: python -m pytest tests/annotation/test_2_2_yaml_component_association.py -q
Select cases: python -m pytest tests/annotation/test_2_2_yaml_component_association.py -q -k scope
"""

import os

from tests.annotation.support import make_apply_statement, make_converter, make_generator
from tests.annotation.yaml_support import write_rule_file
from pathlib import Path

import pytest
import yaml

from sagrep.extended_directive.component import (
    ComponentRegistry,
    UnknownAssociationTargetError,
)
from sagrep.config_rule.rule_generator import (
    RuleGenerationError,
    RuleGenerator,
)
from sagrep.config_rule.rule_loader import (
    RuleFileLoader,
    RuleGroupLoader,
)
from sagrep.extended_directive.directives import ApplyDirective, DispatchStatement, YamlAnnotationRule
from sagrep.config_rule.rule_models import (
    RuleEntry,
    RuleFile,
    RuleGroup,
)


def _rule_file(path: Path, root_path: Path, is_scan_rule: bool) -> RuleFile:
    return RuleFile(
        file_path=path,
        root_path=root_path,
        base_path=root_path if is_scan_rule else None,
        is_root=True,
        is_scan_rule=is_scan_rule,
    )


def _component(rule_id: str, **extra) -> dict:
    return {
        "id": rule_id,
        "component": True,
        "language": "Html",
        "rule": {"pattern": rule_id},
        **extra,
    }


def _rule_group(
    rule_group_id: str,
    documents: list[dict],
    base_path: Path | None = None,
    *, dispatch_statements: list[DispatchStatement] | None = None,
) -> RuleGroup:
    return RuleGroup(
        rule_file=RuleFile(
            file_path=Path(f"{rule_group_id}.yml"),
            root_path=base_path or Path.cwd(),
            base_path=base_path,
            is_root=True,
            is_scan_rule=base_path is not None,
        ),
        rule_entries=[RuleEntry(document) for document in documents],
        dispatch_statements=dispatch_statements or [],
    )


def _scope(base_root: Path, scan_root: Path) -> str:
    """Expected files glob for one apply base path."""
    return Path(os.path.relpath(scan_root / "*", base_root)).as_posix()


def _pattern(base_root: Path, scan_root: Path, pattern: str) -> str:
    """Expected files glob for an explicit apply pattern."""
    return Path(os.path.relpath(scan_root / pattern, base_root)).as_posix()


def _dispatch_apply(selector: str, files: list[str] | None = None) -> str:
    values = files or ["*"]
    file_lines = "".join(f"    - '{file}'\n" for file in values)
    return (
        "dispatch:\n"
        "  language: Html\n"
        "  files:\n"
        f"{file_lines}"
        f"  apply: {selector}\n"
    )


class TestComponentRegistry:
    def test_registry_starts_with_empty_indexes(self) -> None:
        registry = ComponentRegistry()

        assert registry.component_groups == {}
        assert registry.components == {}

    def test_register_group_preserves_canonical_object_identity(self) -> None:
        rule_group = _rule_group('components', [{'id': 'regular'}, _component('component-1')])
        component_entry = rule_group.rule_entries[1]
        registry = ComponentRegistry()

        registry.register_group(rule_group)

        assert registry.component_groups["components"] is rule_group
        assert registry.components["component-1"] is component_entry
        assert set(registry.components) == {"component-1"}
        assert registry.get_group_by_id("components") is rule_group
        component_target = registry.get_component_by_id("component-1")
        assert component_target is not None
        found_group, found_entry = component_target
        assert found_group is rule_group
        assert found_entry is component_entry

    def test_register_group_ignores_groups_without_components(self) -> None:
        registry = ComponentRegistry()

        registry.register_group(
            _rule_group('rules', [{'id': 'regular'}])
        )

        assert registry.component_groups == {}
        assert registry.components == {}

    def test_duplicate_group_id_preserves_first_group_and_adds_new_components(
        self,
    ) -> None:
        first_group = _rule_group(
            "components",
            [_component("component-1")],
        )
        second_group = _rule_group(
            "components",
            [_component("component-1"), _component("component-2")],
        )
        first_entry = first_group.rule_entries[0]
        merged_entry = second_group.rule_entries[1]
        registry = ComponentRegistry()

        registry.register_group(first_group)
        registry.register_group(second_group)

        assert registry.component_groups["components"] is first_group
        assert registry.components["component-1"] is first_entry
        assert registry.components["component-2"] is merged_entry
        assert len(first_group.rule_entries) == 2
        assert first_group.rule_entries[0] is first_entry
        assert first_group.rule_entries[1] is merged_entry

    def test_duplicate_component_id_from_merged_group_preserves_first_entry(
        self,
    ) -> None:
        first_group = _rule_group("first", [_component("shared")])
        canonical_group = _rule_group("components", [_component("kept")])
        merged_group = _rule_group(
            "components",
            [_component("new"), _component("shared")],
        )
        kept_entry = canonical_group.rule_entries[0]
        new_entry = merged_group.rule_entries[0]
        shared_entry = first_group.rule_entries[0]
        registry = ComponentRegistry()

        registry.register_group(first_group)
        registry.register_group(canonical_group)
        registry.register_group(merged_group)

        assert len(canonical_group.rule_entries) == 2
        assert canonical_group.rule_entries[0] is kept_entry
        assert canonical_group.rule_entries[1] is new_entry
        assert registry.components["shared"] is shared_entry
        assert registry.get_component_by_id("shared") == (
            first_group,
            shared_entry,
        )

    def test_duplicate_component_id_preserves_first_registered_entry(self) -> None:
        first_group = _rule_group("first", [_component("component-1")])
        second_group = _rule_group("second", [_component("component-1")])
        registry = ComponentRegistry()

        registry.register_group(first_group)
        registry.register_group(second_group)

        assert registry.components["component-1"] is first_group.rule_entries[0]
        component_target = registry.get_component_by_id("component-1")
        assert component_target is not None
        found_group, found_entry = component_target
        assert found_group is first_group
        assert found_entry is first_group.rule_entries[0]

    def test_rule_group_loader_associates_after_loading_all_groups(
        self, tmp_path: Path
    ) -> None:
        component_path = tmp_path / "config" / ".rules" / "components.yml"
        scan_path = tmp_path / "target" / ".rules" / "scan.yml"
        component_path.parent.mkdir(parents=True)
        scan_path.parent.mkdir(parents=True)
        component_path.write_text(
            "id: component-1\n"
            "component: true\n"
            "language: Html\n"
            "rule: {pattern: component-1}\n",
            encoding="utf-8",
        )
        scan_path.write_text(_dispatch_apply("component-1"), encoding="utf-8")

        loader = RuleGroupLoader(RuleFileLoader())
        loaded = loader.load_groups(
            [
                RuleFile(
                    file_path=scan_path,
                    root_path=tmp_path / "target",
                    base_path=tmp_path / "target",
                    is_root=True,
                    is_scan_rule=True,
                ),
                RuleFile(
                    file_path=component_path,
                    root_path=tmp_path / "config",
                    base_path=None,
                    is_root=True,
                    is_scan_rule=False,
                ),
            ]
        )

        assert all(isinstance(item, RuleGroup) for item in loaded)
        component_group = next(
            item
            for item in loaded
            if item.rule_group_id == "components"
        )
        assert loader.associated_component_groups() == [component_group]
        assert component_group.rule_entries[0].is_associated()

    def test_apply_by_rule_id_associates_matching_rule_and_group(
        self, tmp_path: Path
    ) -> None:
        registry = ComponentRegistry()
        registry.register_group(
            _rule_group(
                "components",
                [_component("component-1"), _component("component-2")],
            )
        )

        RuleGroupLoader(RuleFileLoader(), registry).associate_groups([
            _rule_group(
                'scan', [], tmp_path / 'target',
                dispatch_statements=[
                    make_apply_statement(['component-1']),
                ],
            ),
        ])

        groups = registry.associated_component_groups()
        assert len(groups) == 1
        rule_group = groups[0]
        assert isinstance(rule_group, RuleGroup)
        assert rule_group.rule_group_id == "components"
        assert [rule_entry.rule_id for rule_entry in rule_group.rule_entries] == [
            "component-1",
            "component-2",
        ]
        assert rule_group.associated_apply_directives == [ApplyDirective.parse(tmp_path / "target")]
        assert rule_group.rule_entries[0].associated_apply_directives == [ApplyDirective.parse(tmp_path / "target")]
        assert rule_group.rule_entries[1].associated_apply_directives == []
        assert [entry.rule_id for entry in rule_group.component_rule_entries() if entry.is_associated()] == [
            "component-1",
        ]

    @pytest.mark.parametrize("apply_yaml", ["{components: null}", "'{components}'"], ids=["mapping", "braced-string"])
    def test_apply_by_rule_group_associates_every_rule_in_the_group(
        self, tmp_path: Path, apply_yaml: str,
    ) -> None:
        registry = ComponentRegistry()
        registry.register_group(
            _rule_group(
                "components",
                [_component("component-1"), _component("component-2")],
            )
        )
        registry.register_group(_rule_group("other", [_component("other")]))

        scan_file = write_rule_file(
            tmp_path, "scan.yml",
            f"dispatch:\n  language: Html\n  files: []\n  apply: {apply_yaml}\n",
            scan=True, base=tmp_path / "target",
        )
        scan_group = RuleFileLoader().load_group(scan_file)
        RuleGroupLoader(RuleFileLoader(), registry).associate_groups([scan_group])

        groups = registry.associated_component_groups()
        assert [rule_group.rule_group_id for rule_group in groups] == ["components"]
        assert groups[0].associated_apply_directives == [ApplyDirective.parse(tmp_path / "target")]
        assert all(
            rule_entry.associated_apply_directives == [ApplyDirective.parse(tmp_path / "target")]
            for rule_entry in groups[0].rule_entries
        )

    def test_apply_by_rule_group_associates_only_component_entries(
        self, tmp_path: Path
    ) -> None:
        registry = ComponentRegistry()
        rule_group = _rule_group('components', [{'id': 'regular'}, _component('component-1')])
        registry.register_group(rule_group)

        RuleGroupLoader(RuleFileLoader(), registry).associate_groups([
            _rule_group(
                'scan', [], tmp_path / 'target',
                dispatch_statements=[
                    make_apply_statement(['{components}']),
                ],
            ),
        ])

        assert rule_group.associated_apply_directives == [ApplyDirective.parse(tmp_path / "target")]
        assert rule_group.rule_entries[0].associated_apply_directives == []
        assert rule_group.rule_entries[1].associated_apply_directives == rule_group.associated_apply_directives

    def test_dispatch_files_are_kept_on_the_apply_directive(
        self, tmp_path: Path
    ) -> None:
        registry = ComponentRegistry()
        registry.register_group(_rule_group("components", [_component("component-1")]))

        RuleGroupLoader(RuleFileLoader(), registry).associate_groups([
            _rule_group(
                'scan', [], tmp_path / 'target',
                dispatch_statements=[
                    make_apply_statement(['component-1'], ('sub/*.html',)),
                ],
            ),
        ])

        rule_group = registry.associated_component_groups()[0]
        assert rule_group.associated_apply_directives == [
            ApplyDirective.parse(tmp_path / "target", ["sub/*.html"])
        ]

    @pytest.mark.parametrize(
        ("selector", "message"),
        [
            pytest.param("component-unknown", "component-unknown", id="rule-id"),
            pytest.param("{unknown-group}", "unknown-group", id="group"),
        ],
    )
    def test_unknown_selector_raises(self, tmp_path: Path, selector: str, message: str) -> None:
        registry = ComponentRegistry()
        registry.register_group(_rule_group("components", [_component("component-1")]))

        with pytest.raises(UnknownAssociationTargetError, match=message):
            RuleGroupLoader(RuleFileLoader(), registry).associate_groups([
                _rule_group(
                    'scan', [], tmp_path / 'target',
                    dispatch_statements=[
                        make_apply_statement([selector]),
                    ],
                ),
            ])

    def test_identical_applies_are_deduplicated(self, tmp_path: Path) -> None:
        registry = ComponentRegistry()
        registry.register_group(_rule_group("components", [_component("component-1")]))

        RuleGroupLoader(RuleFileLoader(), registry).associate_groups([
            _rule_group(
                'scan', [], tmp_path / 'target',
                dispatch_statements=[
                    make_apply_statement(['component-1']),
                    make_apply_statement(['component-1']),
                ],
            ),
        ])
        RuleGroupLoader(RuleFileLoader(), registry).associate_groups([
            _rule_group(
                'scan', [], tmp_path / 'target',
                dispatch_statements=[
                    make_apply_statement(['component-1']),
                ],
            ),
        ])

        rule_group = registry.associated_component_groups()[0]
        assert rule_group.associated_apply_directives == [ApplyDirective.parse(tmp_path / "target")]

    def test_associated_apply_directives_aggregate_across_locations(self, tmp_path: Path) -> None:
        registry = ComponentRegistry()
        registry.register_group(_rule_group("components", [_component("component-1")]))

        RuleGroupLoader(RuleFileLoader(), registry).associate_groups([
            _rule_group(
                'scan', [], tmp_path / 'foo',
                dispatch_statements=[
                    make_apply_statement(['component-1']),
                ],
            ),
        ])
        RuleGroupLoader(RuleFileLoader(), registry).associate_groups([
            _rule_group(
                'scan', [], tmp_path / 'bar',
                dispatch_statements=[
                    make_apply_statement(['component-1'], ('sub/*.html',)),
                ],
            ),
        ])

        rule_group = registry.associated_component_groups()[0]
        assert rule_group.associated_apply_directives == [
            ApplyDirective.parse(tmp_path / "foo"),
            ApplyDirective.parse(tmp_path / "bar", ["sub/*.html"]),
        ]

    def test_list_form_apply_selectors_are_supported(self, tmp_path: Path) -> None:
        registry = ComponentRegistry()
        registry.register_group(
            _rule_group(
                "components",
                [_component("component-1"), _component("component-2")],
            )
        )

        RuleGroupLoader(RuleFileLoader(), registry).associate_groups([
            _rule_group(
                'scan', [], tmp_path / 'target',
                dispatch_statements=[
                    make_apply_statement(['component-1', 'component-2']),
                ],
            ),
        ])

        rule_group = registry.associated_component_groups()[0]
        assert rule_group.associated_apply_directives == [ApplyDirective.parse(tmp_path / "target")]
        assert all(
            rule_entry.associated_apply_directives == [ApplyDirective.parse(tmp_path / "target")]
            for rule_entry in rule_group.rule_entries
        )

    def test_component_without_apply_is_never_applied(
        self, tmp_path: Path
    ) -> None:
        registry = ComponentRegistry()
        registry.register_group(_rule_group("components", [_component("component-1")]))

        assert registry.associated_component_groups() == []

    def test_clear_discards_groups_and_applies(self, tmp_path: Path) -> None:
        registry = ComponentRegistry()
        rule_group = _rule_group("components", [_component("component-1")])
        registry.register_group(rule_group)
        RuleGroupLoader(RuleFileLoader(), registry).associate_groups([
            _rule_group(
                'scan', [], tmp_path / 'target',
                dispatch_statements=[
                    make_apply_statement(['component-1']),
                ],
            ),
        ])

        registry.clear()

        assert registry.associated_component_groups() == []
        assert registry.component_groups == {}
        assert registry.components == {}
        assert rule_group.associated_apply_directives == []
        assert rule_group.rule_entries[0].associated_apply_directives == []
        registry.register_group(rule_group)
        assert registry.get_component_by_id("component-1") == (
            rule_group,
            rule_group.rule_entries[0],
        )
        with pytest.raises(UnknownAssociationTargetError):
            registry.clear()
            RuleGroupLoader(RuleFileLoader(), registry).associate_groups([
                _rule_group(
                    'scan', [], tmp_path / 'target',
                    dispatch_statements=[
                        make_apply_statement(['component-1']),
                    ],
                ),
            ])


class TestComponentGeneration:
    @staticmethod
    def _generator(tmp_path: Path) -> RuleGenerator:
        return make_generator(
            loader=RuleFileLoader(),
            converter=make_converter(tmp_path, tmp_path),
            component_registry=ComponentRegistry(),
            output_path=tmp_path / ".gen",
        )

    @staticmethod
    def _write_rules(component_path: Path, scan_path: Path, scan_body: str) -> None:
        component_path.parent.mkdir(parents=True, exist_ok=True)
        scan_path.parent.mkdir(parents=True, exist_ok=True)
        component_path.write_text(
            "---\n"
            "id: component-1\n"
            "component: true\n"
            "language: Html\n"
            "rule:\n"
            "  pattern: component-1\n",
            encoding="utf-8",
        )
        scan_path.write_text(scan_body, encoding="utf-8")

    @staticmethod
    def _read_comps(tmp_path: Path, name: str = "components") -> list[dict]:
        return list(
            yaml.safe_load_all(
                (tmp_path / ".gen" / "comps" / f"{name}.yml").read_text(
                    encoding="utf-8"
                )
            )
        )

    def test_applied_component_uses_base_path_scope_without_files(
        self, tmp_path: Path
    ) -> None:
        config_root = tmp_path / "config"
        scan_root = tmp_path / "foo" / "bar"
        component_path = config_root / ".rules" / "components.yml"
        scan_path = scan_root / ".rules" / "scan.yml"
        self._write_rules(
            component_path,
            scan_path,
            _dispatch_apply("component-1"),
        )
        generator = self._generator(tmp_path)

        generator.generate(
            [_rule_file(component_path, config_root, False)],
            is_scan=False,
        )
        written = generator.generate(
            [_rule_file(scan_path, scan_root, True)],
            is_scan=True,
        )

        comps_output = tmp_path / ".gen" / "comps" / "components.yml"
        assert written == [comps_output]
        assert not (tmp_path / ".gen" / "scan").exists()
        documents = self._read_comps(tmp_path)
        assert [document["id"] for document in documents] == ["component-1"]
        assert "component" not in documents[0]
        assert documents[0]["files"] == [_scope(tmp_path, scan_root)]

    def test_component_extensions_narrow_the_apply_scope(
        self, tmp_path: Path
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
            "file_extensions: [html, css]\n"
            "rule: {pattern: component-1}\n",
            encoding="utf-8",
        )
        scan_path.write_text(_dispatch_apply("component-1"), encoding="utf-8")
        generator = self._generator(tmp_path)

        generator.generate([_rule_file(component_path, config_root, False)], is_scan=False)
        generator.generate([_rule_file(scan_path, scan_root, True)], is_scan=True)

        documents = self._read_comps(tmp_path)
        assert documents[0]["files"] == [_scope(tmp_path, scan_root)]

    def test_scan_owned_component_bare_scope_is_preserved(
        self, tmp_path: Path
    ) -> None:
        scan_root = tmp_path / "target"
        component_path = scan_root / ".rules" / "components.yml"
        apply_root = scan_root / "pages"
        scan_path = apply_root / ".rules" / "scan.yml"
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
            _dispatch_apply("component-1", ["*.html"]),
            encoding="utf-8",
        )
        generator = self._generator(tmp_path)

        written = generator.generate(
            [
                _rule_file(component_path, scan_root, True),
                _rule_file(scan_path, apply_root, True),
            ],
            is_scan=True,
        )

        assert written == [tmp_path / ".gen" / "comps" / "components.yml"]
        documents = self._read_comps(tmp_path)
        assert documents[0]["files"] == ["*.html"]

    @pytest.mark.parametrize(("scan_dir", "pattern"), [
        ("foo/bar", "sub/*.html"),
        ("code", "normal/**/*.js"),
    ])
    def test_apply_files_are_resolved_against_the_apply_base_path(
        self, tmp_path: Path, scan_dir: str, pattern: str,
    ) -> None:
        config_root = tmp_path / "config"
        scan_root = tmp_path / scan_dir
        component_path = config_root / ".rules" / "components.yml"
        scan_path = scan_root / ".rules" / "scan.yml"
        self._write_rules(
            component_path,
            scan_path,
            _dispatch_apply("component-1", [pattern]),
        )
        generator = self._generator(tmp_path)

        generator.generate([_rule_file(component_path, config_root, False)], is_scan=False)
        generator.generate([_rule_file(scan_path, scan_root, True)], is_scan=True)

        documents = self._read_comps(tmp_path)
        assert documents[0]["files"] == [_pattern(tmp_path, scan_root, pattern)]

    def test_unapplied_component_is_not_written_anywhere(
        self, tmp_path: Path
    ) -> None:
        config_root = tmp_path / "config"
        scan_root = tmp_path / "target"
        component_path = config_root / ".rules" / "components.yml"
        scan_path = scan_root / ".rules" / "scan.yml"
        self._write_rules(
            component_path,
            scan_path,
            "id: scan-rule\nlanguage: Html\nrule: {pattern: scan}\n",
        )
        generator = self._generator(tmp_path)

        common_written = generator.generate(
            [_rule_file(component_path, config_root, False)],
            is_scan=False,
        )
        scan_written = generator.generate(
            [_rule_file(scan_path, scan_root, True)],
            is_scan=True,
        )

        assert common_written == []
        assert not (tmp_path / ".gen" / "comps").exists()
        assert "component-1" not in scan_written[0].read_text(encoding="utf-8")

    def test_normal_and_component_groups_use_the_shared_write_flow(
        self, tmp_path: Path
    ) -> None:
        config_root = tmp_path / "config"
        scan_root = tmp_path / "target"
        component_path = config_root / ".rules" / "components.yml"
        scan_path = scan_root / ".rules" / "scan.yml"
        self._write_rules(
            component_path,
            scan_path,
            "id: scan-rule\n"
            "language: Html\n"
            "rule: {pattern: scan}\n"
            "---\n"
            + _dispatch_apply("component-1"),
        )
        generator = self._generator(tmp_path)

        generator.group_loader.load_groups(
            [_rule_file(component_path, config_root, False)]
        )
        scan_groups = generator.group_loader.load_groups(
            [_rule_file(scan_path, scan_root, True)]
        )

        written = generator.write_prepared_groups(scan_groups, is_scan=True)

        assert written == [
            tmp_path / ".gen" / "scan" / "scan.yml",
            tmp_path / ".gen" / "comps" / "components.yml",
        ]

    def test_scan_and_component_outputs_may_share_a_filename(
        self, tmp_path: Path
    ) -> None:
        config_root = tmp_path / "config"
        scan_root = tmp_path / "target"
        component_path = config_root / ".rules" / "shared.yml"
        scan_path = scan_root / ".rules" / "shared.yml"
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
            "id: scan-rule\n"
            "language: Html\n"
            "rule: {pattern: scan}\n"
            "---\n"
            + _dispatch_apply("component-1"),
            encoding="utf-8",
        )
        generator = self._generator(tmp_path)

        generator.generate(
            [_rule_file(component_path, config_root, False)],
            is_scan=False,
        )
        written = generator.generate(
            [_rule_file(scan_path, scan_root, True)],
            is_scan=True,
        )

        assert written == [
            tmp_path / ".gen" / "scan" / "shared.yml",
            tmp_path / ".gen" / "comps" / "shared.yml",
        ]

    def test_apply_by_rule_id_writes_only_that_component(
        self, tmp_path: Path
    ) -> None:
        config_root = tmp_path / "config"
        scan_root = tmp_path / "target"
        component_path = config_root / ".rules" / "components.yml"
        scan_path = scan_root / ".rules" / "scan.yml"
        component_path.parent.mkdir(parents=True)
        scan_path.parent.mkdir(parents=True)
        component_path.write_text(
            "---\n"
            "id: component-1\n"
            "component: true\n"
            "language: Html\n"
            "rule: {pattern: component-1}\n"
            "---\n"
            "id: component-2\n"
            "component: true\n"
            "language: Html\n"
            "rule: {pattern: component-2}\n",
            encoding="utf-8",
        )
        scan_path.write_text(_dispatch_apply("component-1"), encoding="utf-8")
        generator = self._generator(tmp_path)

        generator.generate([_rule_file(component_path, config_root, False)], is_scan=False)
        generator.generate([_rule_file(scan_path, scan_root, True)], is_scan=True)

        documents = self._read_comps(tmp_path)
        assert [document["id"] for document in documents] == ["component-1"]

    def test_unknown_apply_target_fails_generation(
        self, tmp_path: Path
    ) -> None:
        config_root = tmp_path / "config"
        scan_root = tmp_path / "target"
        component_path = config_root / ".rules" / "components.yml"
        scan_path = scan_root / ".rules" / "scan.yml"
        self._write_rules(
            component_path,
            scan_path,
            _dispatch_apply("component-unknown"),
        )
        generator = self._generator(tmp_path)

        generator.generate(
            [_rule_file(component_path, config_root, False)],
            is_scan=False,
        )
        with pytest.raises(RuleGenerationError, match="component-unknown"):
            generator.generate(
                [_rule_file(scan_path, scan_root, True)],
                is_scan=True,
            )

    def test_apply_by_rule_group_filename(self, tmp_path: Path) -> None:
        config_root = tmp_path / "config"
        scan_root = tmp_path / "target"
        component_path = config_root / ".rules" / "components.yml"
        scan_path = scan_root / ".rules" / "scan.yml"
        component_path.parent.mkdir(parents=True)
        scan_path.parent.mkdir(parents=True)
        component_path.write_text(
            "---\n"
            "id: component-1\n"
            "component: true\n"
            "language: Html\n"
            "rule: {pattern: component-1}\n"
            "---\n"
            "id: component-2\n"
            "component: true\n"
            "language: Html\n"
            "rule: {pattern: component-2}\n",
            encoding="utf-8",
        )
        scan_path.write_text(_dispatch_apply("{components}"), encoding="utf-8")
        generator = self._generator(tmp_path)

        generator.generate([_rule_file(component_path, config_root, False)], is_scan=False)
        generator.generate([_rule_file(scan_path, scan_root, True)], is_scan=True)

        documents = self._read_comps(tmp_path)
        assert [document["id"] for document in documents] == [
            "component-1",
            "component-2",
        ]

    def test_files_aggregate_every_apply_rule(self, tmp_path: Path) -> None:
        config_root = tmp_path / "config"
        component_path = config_root / ".rules" / "components.yml"
        component_path.parent.mkdir(parents=True)
        component_path.write_text(
            "id: component-1\n"
            "component: true\n"
            "language: Html\n"
            "rule: {pattern: component-1}\n",
            encoding="utf-8",
        )
        generator = self._generator(tmp_path)
        generator.generate(
            [_rule_file(component_path, config_root, False)],
            is_scan=False,
        )

        scan_entries = []
        for name, body in (
            ("bar", _dispatch_apply("component-1")),
            ("xyz", _dispatch_apply("component-1", ["sub/*.html"])),
        ):
            scan_root = tmp_path / "foo" / name
            scan_path = scan_root / ".rules" / "scan.yml"
            scan_path.parent.mkdir(parents=True)
            scan_path.write_text(body, encoding="utf-8")
            scan_entries.append(_rule_file(scan_path, scan_root, True))
        generator.generate(scan_entries, is_scan=True)

        documents = self._read_comps(tmp_path)
        assert documents[0]["files"] == [
            _scope(tmp_path, tmp_path / "foo" / "bar"),
            _pattern(tmp_path, tmp_path / "foo" / "xyz", "sub/*.html"),
        ]

    def test_multi_language_component_expands_per_language(
        self, tmp_path: Path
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
            "languages: [Html, Css]\n"
            "rule: {pattern: component-1}\n",
            encoding="utf-8",
        )
        scan_path.write_text(_dispatch_apply("component-1"), encoding="utf-8")
        generator = self._generator(tmp_path)

        generator.generate([_rule_file(component_path, config_root, False)], is_scan=False)
        generator.generate([_rule_file(scan_path, scan_root, True)], is_scan=True)

        documents = self._read_comps(tmp_path)
        assert [document["id"] for document in documents] == [
            "component-1-html",
            "component-1-css",
        ]
        assert all(
            document["files"] == [_scope(tmp_path, scan_root)]
            for document in documents
        )


@pytest.mark.parametrize("value, expected", [
    ("component-1", ("component-1",)),
    ({"components": None}, ("{components}",)),
    ({"components": "ignored payload"}, ("{components}",)),
    (["component-1", {"components": None}, "component-1"],
     ("component-1", "{components}", "component-1")),
])
def test_loaded_and_direct_apply_inputs_share_normalization(
    tmp_path: Path, value: object, expected: tuple[str, ...],
) -> None:
    """Both construction paths preserve selector order and association scope."""
    annotation = YamlAnnotationRule("apply", value, 1, 1)
    rule_path = tmp_path / "scan.yml"
    rule_path.write_text(yaml.safe_dump({"dispatch": {"language": "Html", "apply": value}}), encoding="utf-8")
    loaded = RuleFileLoader().load_group(_rule_file(rule_path, tmp_path, True))
    loaded_annotation = loaded.dispatch_statements[0].apply_yaml_annotations[0]
    assert annotation.apply_selectors() == expected
    assert loaded_annotation.apply_selectors() == expected
    assert loaded_annotation.value == (list(expected) if isinstance(value, list) else expected[0])

    for source in (annotation, loaded_annotation):
        registry = ComponentRegistry()
        components = _rule_group("components", [_component("component-1"), _component("component-2")])
        registry.register_group(components)
        statement = DispatchStatement(("Html",), (), None, (source,))
        RuleGroupLoader(RuleFileLoader(), registry).associate_groups([
            _rule_group("scan", [], tmp_path, dispatch_statements=[statement]),
        ])
        assert components.rule_entries[0].associated_apply_directives == [ApplyDirective(tmp_path)]
        assert bool(components.rule_entries[1].associated_apply_directives) == ("{components}" in expected)


@pytest.mark.parametrize("value", [[], "", " ", 42, {"": None}, {"a": None, "b": None}])
def test_invalid_apply_inputs_fail_before_association_commit(tmp_path: Path, value: object) -> None:
    """Invalid selectors retain source diagnostics and leave the registry unchanged."""
    rule_path = tmp_path / "scan.yml"
    rule_path.write_text(yaml.safe_dump({"dispatch": {"language": "Html", "apply": value}}), encoding="utf-8")
    with pytest.raises(ValueError, match="apply") as loaded_error:
        RuleFileLoader().load_group(_rule_file(rule_path, tmp_path, True))
    assert "scan.yml document 1" in str(loaded_error.value)

    registry = ComponentRegistry()
    components = _rule_group("components", [_component("component-1")])
    registry.register_group(components)
    annotation = YamlAnnotationRule("apply", value, 1, 1, source_path=rule_path)
    valid = YamlAnnotationRule("apply", "component-1", 1, 1, source_path=rule_path)
    statement = DispatchStatement(("Html",), (), None, (valid, annotation))
    with pytest.raises(ValueError, match="apply") as direct_error:
        RuleGroupLoader(RuleFileLoader(), registry).associate_groups([
            _rule_group("scan", [], tmp_path, dispatch_statements=[statement]),
        ])
    assert "scan.yml document 1" in str(direct_error.value)
    assert not components.associated_apply_directives
    assert not components.rule_entries[0].associated_apply_directives
