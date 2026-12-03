"""Verify yaml comment route handoff 1 to 5 contracts.

Run: python -m pytest tests/annotation/test_1_to_5_yaml_comment_route_handoff.py -q
Select cases: python -m pytest tests/annotation/test_1_to_5_yaml_comment_route_handoff.py -q -k scope
"""

from pathlib import Path
import pytest
from sagrep.annotation import (
    CommentAnnotationRuleExtractor, CommentMarkerDiscovery, CommentMarkerRouter,
)
from sagrep.config_rule import (
    RuleFileLoader, RuleGroupLoader,
)
from sagrep.extended_directive.comment_apply import CommentApplyResolver
from sagrep.string_search import StringSearcher
from tests.annotation.yaml_support import write_rule_file, make_rule_preparation


def test_yaml_and_comment_preparation_preserve_separate_route_inputs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = tmp_path / "source.js"
    source.write_text(
        "const ordinaryString = '@apply: missing';\n"
        "/* @apply: component\n@fire(warning): needle */\nconst value = 'needle';\n",
        encoding="utf-8",
    )
    common = write_rule_file(
        tmp_path, "components.yml",
        "id: component\ncomponent: true\nlanguage: JavaScript\n"
        "files: ['*.js']\nrule: {pattern: needle}\n",
    )
    scan = write_rule_file(
        tmp_path, ".rules/mixed.yml",
        "base: {language: JavaScript, files: ['*.js']}\n"
        "---\nid: ast\nrule: {pattern: needle}\n"
        "---\nid: text\nengine: text\npattern: needle\noccurs: {eq: 99}\n"
        "---\ndispatch:\n  apply: component\n  require: needle\n  deny: absent\n",
        scan=True,
    )
    loader = RuleGroupLoader(RuleFileLoader())
    prepared = make_rule_preparation(tmp_path, loader).prepare([scan, common], ())

    assert [entry.rule_id for entry in prepared.rule_groups[1].normal_rule_entries()] == ["ast"]
    assert [plan.entry.rule_id for plan in prepared.string_inputs] == ["text"]
    assert [plan.origin.name for plan in prepared.dynamic_inputs] == ["require", "deny"]
    assert all(plan.target_files == (source.resolve(),) for plan in prepared.dynamic_inputs)
    assert all(plan.find_rule.detected_marker is None for plan in prepared.dynamic_inputs)
    assert len({plan.identity for plan in prepared.dynamic_inputs}) == 2

    component = loader.component_registry.components["component"]
    yaml_associations = tuple(component.associated_apply_directives)
    string_results = StringSearcher().search(
        [spec for plan in prepared.string_inputs for spec in plan.path_specs], tmp_path,
    )
    markers = CommentMarkerDiscovery().discover(source)

    def forbidden(*args, **kwargs):
        raise AssertionError("Comment preparation must consume supplied markers without another read")

    monkeypatch.setattr(Path, "read_bytes", forbidden)
    routes = CommentMarkerRouter().route(markers)
    selection = CommentApplyResolver(loader.component_registry).resolve(source, tmp_path, routes.apply_markers)
    directives, find_rules = CommentAnnotationRuleExtractor().extract(source, routes.dynamic_markers)

    assert len(string_results[0][0].matches) == 2  # occurrence evaluation belongs to step 8.1
    assert selection is not None and selection.components[0] is component
    assert selection.apply_directive.files == ("source.js",)
    assert component.data["files"] == ["*.js"]
    assert tuple(component.associated_apply_directives) == yaml_associations
    assert [directive.directive_name for directive in directives] == ["fire"]
    assert [rule.search_pattern for rule in find_rules] == ["needle"]
    assert find_rules[0].detected_marker is markers[0]
    assert not (tmp_path / ".gen").exists()  # final AST YAML is a later stage
