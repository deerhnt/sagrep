"""Verify the resolved Comment apply handoff into stages 6.1-6.3.

Run: python -m pytest tests/annotation/test_6_comment_component_ast_handoff.py -q
Select cases: python -m pytest tests/annotation/test_6_comment_component_ast_handoff.py -q -k scope
"""

import json
from pathlib import Path
import re

import pytest
import yaml

from tests.annotation.support import make_converter, make_generator
from sagrep.annotation import CommentMarkerDiscovery, CommentMarkerRouter
from sagrep.shared.types import JsonObject
from sagrep.command import AstGrepCommand
from sagrep.config_rule.rule_generator import RuleGenerationError, RuleGenerator, YamlRuleWriter
from sagrep.config_rule.rule_loader import RuleFileLoader
from sagrep.config_rule.rule_models import RuleFile, RuleGroup
from sagrep.config_rule.rule_selection import RuleSelector
from sagrep.extended_directive.comment_apply import CommentApplyResolver, CommentApplySelection
from sagrep.output_build.transformer import FindingConverter, PreTransformer


def _project(
    root: Path,
    components: list[JsonObject],
    scan_body: str = "",
    *,
    working_path: Path | None = None,
) -> tuple[RuleGenerator, list[RuleGroup]]:
    """Load real YAML and register components before resolving Comment selectors."""
    common_path = root / ".rules" / "components.yml"
    common_path.parent.mkdir(parents=True)
    common_path.write_text(yaml.safe_dump_all(components), encoding="utf-8")
    files = [RuleFile(False, True, common_path, root, None)]
    if scan_body:
        scan_path = root / "target" / ".rules" / "scan.yml"
        scan_path.parent.mkdir(parents=True)
        scan_path.write_text(scan_body, encoding="utf-8")
        files.append(RuleFile(True, True, scan_path, root / "target", root / "target"))
    generator = make_generator(
        loader=RuleFileLoader(),
        converter=make_converter(root, working_path if working_path is not None else root),
        output_path=root / ".gen",
    )
    return generator, generator.group_loader.load_groups(files)


def _component(rule_id: str = "selected") -> JsonObject:
    return {
        "id": rule_id, "component": True, "language": "JavaScript",
        "severity": "warning", "message": "Selected component",
        "rule": {"kind": "string", "regex": "needle"},
    }


def _selection(generator: RuleGenerator, path: Path, selector: str = "selected") -> CommentApplySelection:
    """Discover real markers and resolve the stage 5.2 output object."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f'// @apply: {selector}\nconst value = "needle needle";\n', encoding="utf-8", newline="\n")
    markers = CommentMarkerDiscovery().discover_bytes(path, path.read_bytes())
    routes = CommentMarkerRouter().route(markers)
    selection = CommentApplyResolver(generator.component_registry).resolve(path, path.parent, routes.apply_markers)
    assert selection is not None
    return selection


def _documents(paths: list[Path]) -> list[JsonObject]:
    return [document for path in paths for document in yaml.safe_load_all(path.read_text(encoding="utf-8"))]


def test_scan_component_scopes_keep_their_original_base(tmp_path: Path) -> None:
    generator, groups = _project(
        tmp_path, [],
        "id: selected\ncomponent: true\nlanguage: JavaScript\nseverity: warning\n"
        "message: Selected\nfiles: [./sub/*.js]\nignores: [./sub/ignored.js]\n"
        "rule: {kind: string, regex: needle}\n",
    )
    source = tmp_path / "target" / "sub" / "source.js"
    ignored = source.parent / "ignored.js"
    selections = (_selection(generator, source), _selection(generator, ignored))

    documents = _documents(generator.write_prepared_groups(
        groups, is_scan=True, comment_apply_selections=selections,
    ))

    assert len(documents) == 1
    assert documents[0]["files"] == ["target/sub/source.js", "target/sub/ignored.js"]
    assert documents[0]["ignores"] == ["target/sub/ignored.js"]
    config = tmp_path / "sgconfig.yml"
    config.write_text("ruleDirs: [.gen]\n", encoding="utf-8")
    native = json.loads(AstGrepCommand(config, [source.parent], working_path=tmp_path).execute().stdout)
    assert [finding["file"].replace("\\", "/") for finding in native] == ["target/sub/source.js"]


def test_comment_object_generates_component_without_yaml_association(tmp_path: Path) -> None:
    generator, _ = _project(tmp_path, [_component(), _component("unselected")])
    selection = _selection(generator, tmp_path / "target" / "source.js")
    component = selection.components[0]
    original = component.to_dict()

    paths = generator.write_prepared_groups([], is_scan=True, comment_apply_selections=(selection,))

    assert paths == [tmp_path / ".gen" / "comps" / "components.yml"]
    documents = _documents(paths)
    assert [document["id"] for document in documents] == ["selected"]
    assert documents[0]["files"] == ["target/source.js"]
    assert documents[0]["metadata"] == {"find": "needle"}
    assert documents[0]["severity"] == "warning"
    assert documents[0]["message"] == "Selected component"
    assert "component" not in documents[0]
    assert component.to_dict() == original
    assert component.associated_apply_directives == []
    assert generator.component_registry.associated_component_groups() == []


def test_comment_sources_remain_local_to_each_component(tmp_path: Path) -> None:
    generator, _ = _project(tmp_path, [_component("first"), _component("second")])
    first = _selection(generator, tmp_path / "target" / "first.js", "first")
    second = _selection(generator, tmp_path / "target" / "second.js", "second")

    documents = _documents(generator.write_prepared_groups(
        [], is_scan=True, comment_apply_selections=(first, second, first),
    ))

    assert {doc["id"]: doc["files"] for doc in documents} == {
        "first": ["target/first.js"], "second": ["target/second.js"],
    }


@pytest.mark.parametrize(
    ("scope", "name", "included"),
    [
        ({"files": ["target/**/*.js"]}, "source.js", True),
        ({"files": ["other/**"]}, "source.js", False),
        ({"file_extensions": ["js", "php"]}, "source.js", True),
        ({"file_extensions": ["php"]}, "source.js", False),
        ({"files": ["target"], "file_extensions": ["js"]}, "source.js", True),
        ({"files": ["target"], "file_extensions": ["php"]}, "source.js", False),
        ({"files": ["=target/*.js"]}, "source.js", True),
        ({"files": ["target/*.{js,php}"]}, "source.js", True),
        ({"files": ["target/source[12].js"]}, "source1.js", True),
        ({"files": ["target/source[!12].js"]}, "source1.js", False),
    ],
)
def test_comment_targets_intersect_component_scope(
    tmp_path: Path, scope: JsonObject, name: str, included: bool,
) -> None:
    generator, _ = _project(tmp_path, [{**_component(), **scope}])
    selection = _selection(generator, tmp_path / "target" / name)

    documents = _documents(generator.write_prepared_groups(
        [], is_scan=True, comment_apply_selections=(selection,),
    ))

    assert bool(documents) == included
    if included:
        assert documents[0]["files"] == [f"target/{name}"]
    assert selection.components[0].associated_apply_directives == []


def test_yaml_and_comment_selections_emit_one_component_id(tmp_path: Path) -> None:
    generator, groups = _project(
        tmp_path, [_component()],
        "dispatch: {language: JavaScript, files: [yaml/*.js], apply: selected}\n",
    )
    selection = _selection(generator, tmp_path / "target" / "comment.js")
    associations = list(selection.components[0].associated_apply_directives)

    documents = _documents(generator.write_prepared_groups(
        groups, is_scan=True, comment_apply_selections=(selection, selection),
    ))

    assert [document["id"] for document in documents] == ["selected"]
    assert documents[0]["files"] == ["target/yaml/*.js", "target/comment.js"]
    assert selection.components[0].associated_apply_directives == associations


def test_comment_group_selection_uses_existing_id_filter(tmp_path: Path) -> None:
    generator, _ = _project(tmp_path, [_component("first"), _component("second")])
    selection = _selection(generator, tmp_path / "target" / "source.js", "{components}")
    generator.selector = RuleSelector(rule_filter_ids=[re.compile("^second$")])

    documents = _documents(generator.write_prepared_groups(
        [], is_scan=True, comment_apply_selections=(selection,),
    ))

    assert [document["id"] for document in documents] == ["second"]


def test_comment_conversion_failure_writes_no_partial_batch(tmp_path: Path) -> None:
    invalid = _component("invalid")
    del invalid["language"]
    generator, groups = _project(tmp_path, [_component(), invalid])
    selection = _selection(generator, tmp_path / "target" / "source.js", "{components}")

    with pytest.raises(RuleGenerationError, match="language"):
        generator.write_prepared_groups(groups, is_scan=True, comment_apply_selections=(selection,))

    assert not generator.output_path.exists()
    assert all(not component.associated_apply_directives for component in selection.components)


def test_comment_id_filter_precedes_scope_conversion(tmp_path: Path) -> None:
    generator, _ = _project(tmp_path, [_component(), {**_component("excluded"), "file_extensions": ["*.js"]}])
    selection = _selection(generator, tmp_path / "target" / "source.js", "{components}")
    generator.selector = RuleSelector(rule_filter_ids=[re.compile("^selected$")])

    documents = _documents(generator.write_prepared_groups(
        [], is_scan=True, comment_apply_selections=(selection,),
    ))

    assert [document["id"] for document in documents] == ["selected"]


def test_comment_object_loading_api_forwards_selections(tmp_path: Path) -> None:
    generator, _ = _project(tmp_path, [_component()])
    selection = _selection(generator, tmp_path / "target" / "source.js")

    documents = _documents(generator.generate([], is_scan=True, comment_apply_selections=(selection,)))

    assert documents[0]["files"] == ["target/source.js"]


def test_comment_writing_reuses_objects_without_reading_input_files(tmp_path: Path) -> None:
    generator, groups = _project(tmp_path, [_component()])
    selection = _selection(generator, tmp_path / "target" / "source.js")
    groups[0].rule_file.file_path.unlink()
    selection.source_path.unlink()

    documents = _documents(generator.write_prepared_groups(
        [], is_scan=True, comment_apply_selections=(selection,),
    ))

    assert documents[0]["files"] == ["target/source.js"]


def test_comment_components_use_existing_language_expansion(tmp_path: Path) -> None:
    component = _component()
    del component["language"]
    component["languages"] = ["JavaScript", "Php"]
    generator, _ = _project(tmp_path, [component])
    selection = _selection(generator, tmp_path / "target" / "source.js")

    documents = _documents(generator.write_prepared_groups(
        [], is_scan=True, comment_apply_selections=(selection,),
    ))

    assert [(document["id"], document["language"]) for document in documents] == [
        ("selected-js", "JavaScript"), ("selected-php", "Php"),
    ]
    assert all(document["files"] == ["target/source.js"] for document in documents)


@pytest.mark.parametrize(("config_dir", "name"), [
    ("", "source.js"), ("", "source[1]{a}.js"),
    ("config", "source.js"),
])
def test_comment_components_execute_and_normalize_native_ast_results(
    tmp_path: Path, config_dir: str, name: str,
) -> None:
    config_root = tmp_path / config_dir
    ignore_pattern = f"{'../' if config_dir else ''}target/ignored.js"
    generator, groups = _project(
        config_root,
        [{**_component(), "ignores": [ignore_pattern]}],
        working_path=tmp_path,
    )
    source = tmp_path / "target" / name
    ignored = tmp_path / "target" / "ignored.js"
    selections = (_selection(generator, source), _selection(generator, ignored))
    (source.parent / "unselected.js").write_text('const value = "needle needle";', encoding="utf-8")
    generator.write_prepared_groups(groups, is_scan=True, comment_apply_selections=selections)
    config = config_root / "sgconfig.yml"
    config.write_text("ruleDirs: [.gen]\n", encoding="utf-8")
    command = AstGrepCommand(config, [source.parent], working_path=config_root)

    native = json.loads(command.execute().stdout)
    normalized = PreTransformer().transform(native, separate=True, rule_entries=list(generator.executable_entries))
    public = FindingConverter(generator.converter.path_converter).transform(normalized, input_base_path=config_root)

    assert len(native) == 1
    assert len(normalized) == 2
    assert {finding["ruleId"] for finding in normalized} == {"selected"}
    assert {finding["location"]["path"] for finding in public} == {f"target/{name}"}
    assert [finding["text"] for finding in normalized] == ["needle", "needle"]
    source_bytes = source.read_bytes()
    first_offset = source_bytes.index(b"needle")
    assert [finding["range"]["byteOffset"]["start"] for finding in normalized] == [first_offset, first_offset + 7]


@pytest.mark.parametrize("pattern", [
    "target/**/*.js", "**/source.js", "target/*.{js,php}",
    "target/source[]].js", "target/source[[]1].js", "target/source[!]].js",
    "target/source?.js",
])
def test_comment_scope_matches_native_ast_globs(tmp_path: Path, pattern: str) -> None:
    """Compare Comment narrowing with the installed AST engine's file scope."""
    generator, groups = _project(tmp_path, [{**_component(), "files": [pattern]}])
    selections = tuple(_selection(generator, tmp_path / "target" / name) for name in (
        "source.js", "nested/source.js", "source].js", "source[1].js", "source1.js", "sourceé.js", "sourcesample.js",
    ))
    native_document = generator.converter.convert([groups[0].rule_entries[0].to_dict()], groups[0].rule_file)
    YamlRuleWriter().write(native_document, tmp_path / ".native" / "component.yml")
    config = tmp_path / "sgconfig.yml"
    config.write_text("ruleDirs: [.native]\n", encoding="utf-8")
    command = AstGrepCommand(config, [tmp_path / "target"], working_path=tmp_path)
    expected_files = {finding["file"] for finding in json.loads(command.execute().stdout)}
    generator.write_prepared_groups([], is_scan=True, comment_apply_selections=selections)
    generator.output_path.mkdir(exist_ok=True)
    config.write_text("ruleDirs: [.gen]\n", encoding="utf-8")

    actual_files = {finding["file"] for finding in json.loads(command.execute().stdout)}

    assert actual_files == expected_files
