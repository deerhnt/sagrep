"""Tests for CommentApplyResolver (step 5.2).

Run: python -m pytest tests/annotation/test_5_2_comment_component_resolution.py -q
Select cases: python -m pytest tests/annotation/test_5_2_comment_component_resolution.py -q -k scope
"""

from pathlib import Path

import pytest

from sagrep.annotation import DetectedMarker
from sagrep.config_rule.rule_models import RuleFile
from sagrep.config_rule.rule_loader import RuleFileLoader, RuleGroupLoader
from sagrep.extended_directive.component import (
    ComponentRegistry,
    UnknownAssociationTargetError,
)
from sagrep.extended_directive.comment_apply import CommentApplyResolver



_COMPONENT_FIXTURE = Path(__file__).parents[1] / "testdata/annotation/rules/components.yml"


def _registry() -> ComponentRegistry:
    registry = ComponentRegistry()
    rule_file = RuleFile(
        file_path=_COMPONENT_FIXTURE, root_path=_COMPONENT_FIXTURE.parent,
        base_path=None, is_root=True, is_scan_rule=False,
    )
    RuleGroupLoader(RuleFileLoader(), registry).load_groups([rule_file])
    return registry


def _marker(source_path: Path, detected_text: str, start_byte: int = 0) -> DetectedMarker:
    return DetectedMarker(
        source_path=source_path,
        start_byte=start_byte,
        end_byte=start_byte + len(detected_text),
        detected_text=detected_text,
    )


def test_no_apply_markers_resolve_to_none(tmp_path: Path) -> None:
    source_path = tmp_path / "source.js"

    selection = CommentApplyResolver(_registry()).resolve(source_path, tmp_path, ())

    assert selection is None


def test_single_component_selector_resolves_to_that_component(tmp_path: Path) -> None:
    source_path = tmp_path / "source.js"
    marker = _marker(source_path, "// @apply: component-1")

    selection = CommentApplyResolver(_registry()).resolve(source_path, tmp_path, (marker,))

    assert selection is not None
    assert selection.source_path == source_path
    assert [component.rule_id for component in selection.components] == ["component-1"]


def test_group_selector_resolves_to_all_group_components(tmp_path: Path) -> None:
    source_path = tmp_path / "source.js"
    marker = _marker(source_path, "/* @apply: {components} */")

    selection = CommentApplyResolver(_registry()).resolve(source_path, tmp_path, (marker,))

    assert selection is not None
    assert [component.rule_id for component in selection.components] == [
        "component-1",
        "component-2",
    ]


def test_group_selection_keeps_merged_components_without_ordinary_entries(tmp_path: Path) -> None:
    """Request: preserve filename-stem merging -> apply selects canonical components across physical files."""
    registry = _registry()
    path = tmp_path / "other/components.yml"
    path.parent.mkdir()
    path.write_text(
        "id: extra-component\ncomponent: true\nlanguage: Html\nrule: {pattern: extra}\n"
        "---\nid: ordinary\nlanguage: Html\nrule: {pattern: ordinary}\n", encoding="utf-8",
    )
    group = RuleFileLoader().load_group(RuleFile(
        file_path=path, root_path=path.parent, base_path=None, is_root=True, is_scan_rule=False,
    ))
    registry.register_group(group)
    source = tmp_path / "source.js"
    selection = CommentApplyResolver(registry).resolve(source, tmp_path, (
        _marker(source, "// @apply: {components}"),
        _marker(source, "// @apply: extra-component", start_byte=40),
    ))

    assert selection is not None
    assert [entry.rule_id for entry in selection.components] == ["component-1", "component-2", "extra-component"]
    assert all(entry is registry.components[entry.rule_id] for entry in selection.components)
    assert selection.components[-1] is group.rule_entries[0]
    assert "ordinary" not in registry.components


def test_components_are_deduplicated_by_rule_id_in_first_seen_order(tmp_path: Path) -> None:
    source_path = tmp_path / "source.js"
    markers = (
        _marker(source_path, "// @apply: component-2", start_byte=0),
        _marker(source_path, "/* @apply: {components} */", start_byte=30),
        _marker(source_path, "// @apply: component-2", start_byte=80),
    )

    selection = CommentApplyResolver(_registry()).resolve(source_path, tmp_path, markers)

    assert selection is not None
    assert [component.rule_id for component in selection.components] == [
        "component-2",
        "component-1",
    ]


@pytest.mark.parametrize(
    "comment",
    [
        pytest.param("// @apply: missing-component", id="component-id"),
        pytest.param("/* @apply: {missing-group} */", id="group"),
    ],
)
def test_unknown_selector_raises(tmp_path: Path, comment: str) -> None:
    source_path = tmp_path / "source.js"
    marker = _marker(source_path, comment)

    with pytest.raises(UnknownAssociationTargetError):
        CommentApplyResolver(_registry()).resolve(source_path, tmp_path, (marker,))


@pytest.mark.parametrize("later", ["// @apply: missing-component", "// @apply: {broken", "// @apply(regex): component-1"])
@pytest.mark.parametrize("same_marker", [False, True])
def test_later_apply_failure_preserves_registry_state(tmp_path: Path, later: str, same_marker: bool) -> None:
    """Request: simplify apply collection -> a later failure never commits partial selections."""
    source = tmp_path / "source.js"
    registry = _registry()
    entries = dict(registry.components)
    groups = dict(registry.component_groups)
    resolver = CommentApplyResolver(registry)
    marker = _marker(source, later, start_byte=40)
    markers = (
        (_marker(source, f"/* @apply: component-1\n{later}\n*/", start_byte=40),)
        if same_marker else (_marker(source, "// @apply: component-1"), marker)
    )
    with pytest.raises(ValueError, match=r"source.js:40-"):
        resolver.resolve(source, tmp_path, markers)
    assert registry.components == entries
    assert registry.component_groups == groups
    assert all(registry.components[key] is value for key, value in entries.items())
    assert all(not entry.associated_apply_directives for entry in entries.values())
    assert all(not group.associated_apply_directives for group in groups.values())
    selection = resolver.resolve(source, tmp_path, (_marker(source, "// @apply: component-2"),))
    assert selection is not None
    assert selection.components == (entries["component-2"],)



def test_apply_rejects_markers_from_another_source_file(tmp_path: Path) -> None:
    marker = _marker(tmp_path / "other.js", "// @apply: component-1", 20)
    with pytest.raises(ValueError, match="other.js:20-.*different source file"):
        CommentApplyResolver(_registry()).resolve(tmp_path / "target.js", tmp_path, (marker,))


def test_apply_reports_first_selector_error_before_later_foreign_marker(tmp_path: Path) -> None:
    source = tmp_path / "source.js"
    markers = (
        _marker(source, "// @apply: missing-component"),
        _marker(tmp_path / "other.js", "// @apply: component-1", 40),
    )
    with pytest.raises(UnknownAssociationTargetError, match="missing-component"):
        CommentApplyResolver(_registry()).resolve(source, tmp_path, markers)


@pytest.mark.parametrize("text", ["// @apply: {broken", "// @apply component-1", "// @apply(regex): component-1"])
def test_apply_syntax_errors_keep_marker_origin(tmp_path: Path, text: str) -> None:
    source_path = tmp_path / "invalid.js"
    marker = _marker(source_path, text, 20)
    with pytest.raises(ValueError, match="invalid.js:20-"):
        CommentApplyResolver(_registry()).resolve(source_path, tmp_path, (marker,))


def test_apply_resolution_keeps_registry_objects_and_associations(tmp_path: Path) -> None:
    registry = _registry()
    original = registry.components["component-1"]
    source_path = tmp_path / "source.js"
    marker = _marker(source_path, "// @apply: component-1")
    selection = CommentApplyResolver(registry).resolve(source_path, tmp_path, (marker,))
    assert selection is not None
    assert selection.components[0] is original
    assert selection.apply_directive.base_path == tmp_path
    assert selection.apply_directive.files == ("source.js",)
    assert original.associated_apply_directives == []
    assert registry.component_groups["components"].associated_apply_directives == []


def test_relative_source_and_absolute_base_use_the_same_file_coordinate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(tmp_path)
    source_path = Path("nested/source.js")
    marker = _marker(tmp_path / source_path, "// @apply: component-1")
    selection = CommentApplyResolver(_registry()).resolve(source_path, tmp_path, (marker,))
    assert selection is not None
    assert selection.apply_directive.files == ("nested/source.js",)



def test_discovered_php_apply_resolves_loaded_yaml_components() -> None:
    from sagrep.annotation import CommentAnnotationRuleExtractor, CommentMarkerDiscovery, CommentMarkerRouter

    source_path = _COMPONENT_FIXTURE.parent.parent / "marker_apply.php"
    routes = CommentMarkerRouter().route(CommentMarkerDiscovery().discover(source_path))
    registry = _registry()
    selection = CommentApplyResolver(registry).resolve(source_path, source_path.parent, routes.apply_markers)
    assert selection is not None
    assert selection.components == (registry.components["component-1"],)
    assert selection.components[0].source_path == _COMPONENT_FIXTURE
    assert selection.components[0].data["files"] == ["*.html"]
    assert selection.apply_directive.files == ("marker_apply.php",)
    directives, rules = CommentAnnotationRuleExtractor().extract(source_path, routes.dynamic_markers)
    assert [directive.directive_name for directive in directives] == ["deny"]
    assert [rule.search_pattern for rule in rules] == ["FORBIDDEN"]


def test_repeated_apply_origins_resolve_each_distinct_path_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    registry = _registry()
    source = tmp_path / "source.js"
    alias = tmp_path / "nested" / ".." / "source.js"
    markers = tuple(_marker(path, "// @apply: component-1", rank * 30) for rank, path in enumerate([source, alias] * 4))
    resolve = Path.resolve
    resolved_paths: list[Path] = []

    def count_resolution(path: Path, *args, **kwargs) -> Path:
        if path in {source, alias}:
            resolved_paths.append(path)
        return resolve(path, *args, **kwargs)

    monkeypatch.setattr(Path, "resolve", count_resolution)
    selection = CommentApplyResolver(registry).resolve(source, tmp_path, markers)

    assert selection is not None
    assert selection.components == (registry.components["component-1"],)
    assert resolved_paths == [source, alias]
    assert registry.components["component-1"].associated_apply_directives == []
