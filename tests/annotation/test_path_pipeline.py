"""Verify selected sources and public paths through real search pipelines.

Run all: python -m pytest tests/annotation/test_path_pipeline.py -q -m "detailed or not detailed"
Select cases: python -m pytest tests/annotation/test_path_pipeline.py -q -k dispatch -m "detailed or not detailed"
"""

from dataclasses import replace
import json
import os
from pathlib import Path
import subprocess

import pytest
import yaml

from sagrep.shared.types import JsonObject
from sagrep.config_rule.config_loader import ConfigLoader
from tests.annotation.support import ObservedRunner


def _write(path: Path, text: str) -> None:
    """Write a fixture with any required parent directories."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _runner(
    root: Path, targets: list[Path], working: Path, *, legacy_path: bool = False, rules_dir: str = ".rules",
) -> ObservedRunner:
    """Load settings with distinct settings, environment, native, and public bases."""
    _write(root / "config" / "sgconfig.yml", "ruleDirs: [../environment/.gen]\n")
    _write(root / "environment" / rules_dir / "control.yml",
           "id: control\nlanguage: JavaScript\nseverity: warning\nmessage: Control\n"
           "rule: {kind: string, regex: never-present}\n")
    settings = root / "settings" / "settings.json"
    _write(settings, json.dumps({
        "env_path": "../environment", "sgconfig_path": "../config/sgconfig.yml",
        "scan_paths": [os.path.relpath(path, settings.parent) for path in targets],
        "output_text_max": 0, "output_lines_max": 0, "separate": True, "legacy_path": legacy_path,
        "rules_dir": rules_dir,
    }))
    loader = ConfigLoader()
    config = loader.load(str(settings))
    return ObservedRunner(config, loader.initialize(config, working_path=working))


def _documents(runner: ObservedRunner) -> list[JsonObject]:
    """Read the native YAML emitted by the completed pipeline."""
    return [document for path in runner.env.gen_path.rglob("*.yml")
            for document in yaml.safe_load_all(path.read_text(encoding="utf-8"))]


def _search_rule(route: str) -> JsonObject:
    """Build the minimal rule for the requested real search engine."""
    if route == "ast":
        return {
            "id": "selected", "language": "JavaScript", "severity": "warning",
            "message": "Selected", "rule": {"kind": "string", "regex": "needle"},
        }
    return {"id": "selected", "engine": "text", "pattern": "needle"}


@pytest.mark.parametrize("route", ["ast", "string"])
@pytest.mark.parametrize("scan", [False, True], ids=["common", "scan"])
@pytest.mark.parametrize(("inside", "form"), [
    pytest.param(False, form, marks=pytest.mark.detailed if form in {"dot-child", "parent", "traversal", "keep"} else ())
    for form in ("child", "dot-child", "parent", "traversal", "keep", "absolute")
] + [(True, "child"), (True, "absolute")])
def test_search_path_forms_select_only_the_expected_source(
    tmp_path: Path, route: str, scan: bool, inside: bool, form: str,
) -> None:
    target = tmp_path / ("config/target" if inside else "target")
    source = target / "src" / "source.js"
    _write(source, 'const value = "needle";\n')
    _write(target / "src" / "ignored.js", 'const value = "needle";\n')
    _write(target / "other" / "source.js", 'const value = "needle";\n')
    _write(tmp_path / "config" / "decoy" / "source.js", 'const value = "needle";\n')
    owner = target if scan else tmp_path / "config"
    prefix = Path(os.path.relpath(target, owner)).as_posix()
    patterns = {
        "child": f"{prefix}/src/source.js",
        "dot-child": f"./{prefix}/src/source.js",
        "parent": f"{prefix}/other/../src/source.js",
        "traversal": f"{prefix}/src/../../{target.name}/src/source.js",
        "keep": "=" + Path(os.path.relpath(source, tmp_path / "config")).as_posix(),
        "absolute": source.as_posix(),
    }
    rule = {**_search_rule(route), "files": [patterns[form]]}
    if route == "ast":
        rule["ignores"] = [f"{prefix}/src/ignored.js"]
    rule_path = (target if scan else tmp_path / "environment") / ".rules" / "selected.yml"
    _write(rule_path, yaml.safe_dump(rule))
    working = tmp_path / "invocation"
    working.mkdir()
    runner = _runner(tmp_path, [target, tmp_path / "config" / "decoy"], working)

    result = runner.run()

    expected = Path(os.path.relpath(source, working)).as_posix()
    expected_text = '"needle"' if route == "ast" else "needle"
    assert result["summary"] == {
        "findings": 1, "files": 1,
        "by_severity": {"error": int(route == "string"), "warning": int(route == "ast"), "info": 0, "hint": 0},
    }
    assert [(item["rule_id"], item["location"]["path"], item["matched_text"]) for item in result["findings"]] == [
        ("selected", expected, expected_text),
    ]
    native_path = Path(os.path.relpath(source, tmp_path / "config")).as_posix()
    if route == "ast":
        document = next(doc for doc in _documents(runner) if doc["id"] == "selected")
        assert document["files"] == [native_path]
        assert document["ignores"] == [Path(os.path.relpath(target / "src" / "ignored.js", tmp_path / "config")).as_posix()]
    else:
        plan = next(plan for plan in runner.inputs.rules.string_inputs if plan.entry.rule_id == "selected")
        assert plan.search_base_path == tmp_path / "config"
        assert plan.path_specs[0].path_globs == (native_path,)


@pytest.mark.parametrize("route", ["ast", "string"])
@pytest.mark.parametrize("scan", [False, pytest.param(True, marks=pytest.mark.detailed)], ids=["common", "scan"])
@pytest.mark.parametrize("pattern", ["source.js", "*.js", "=./*.js"])
def test_bare_scopes_keep_the_native_base_in_real_search(
    tmp_path: Path, route: str, scan: bool, pattern: str,
) -> None:
    source = tmp_path / "config" / "source.js"
    decoy = tmp_path / "target" / "source.js"
    _write(source, 'const value = "needle";')
    _write(decoy, 'const value = "needle";')
    rule = {**_search_rule(route), "files": [pattern]}
    _write((decoy.parent if scan else tmp_path / "environment") / ".rules" / "selected.yml", yaml.safe_dump(rule))
    # Scan discovery needs a directory root to find its .rules files.
    runner = _runner(tmp_path, [source, decoy.parent if scan else decoy], tmp_path)

    result = runner.run()

    expected = {("selected", "config/source.js")}
    if pattern != "source.js":
        expected.add(("selected", "target/source.js"))
    assert {(item["rule_id"], item["location"]["path"]) for item in result["findings"]} == expected
    assert result["summary"]["findings"] == len(expected)


@pytest.mark.parametrize("route", ["apply", "dynamic"])
@pytest.mark.parametrize("form", ["dot", "parent", "keep", "absolute", "empty"])
@pytest.mark.parametrize("working_dir", [".", pytest.param("config", marks=pytest.mark.detailed)])
def test_dispatch_scope_reaches_the_public_path(
    tmp_path: Path, route: str, form: str, working_dir: str,
) -> None:
    target = tmp_path / "target"
    source = target / "src" / "source.js"
    _write(source, 'const value = "needle";')
    _write(tmp_path / "config" / "src" / "source.js", 'const value = "needle";')
    _write(tmp_path / "environment" / ".rules" / "component.yml", yaml.safe_dump({
        "id": "selected", "component": True, "language": "JavaScript",
        "severity": "warning", "message": "Selected",
        "files": ["=../target/**/*.js"], "ignores": ["=../target/src/ignored.js"],
        "rule": {"kind": "string", "regex": "needle"},
    }))
    scopes = {
        "dot": ["./src/*.js"], "parent": ["../target/src/*.js"],
        "keep": ["=../target/src/*.js"], "absolute": [(target / "src" / "*.js").as_posix()],
        "empty": [],
    }
    directive = "apply" if route == "apply" else "fire"
    dispatch = {"language": "JavaScript", "files": scopes[form], directive: "selected" if route == "apply" else "needle"}
    # Empty dispatch files must override an inherited nonmatching Base scope.
    _write(target / ".rules" / "dispatch.yml", yaml.safe_dump_all([
        {"base": {"files": ["absent/**/*.js"]}}, {"dispatch": dispatch},
    ]))
    runner = _runner(tmp_path, [target], tmp_path / working_dir)

    result = runner.run()

    expected = ("../" if working_dir == "config" else "") + "target/src/source.js"
    assert [item["location"]["path"] for item in result["findings"]] == [expected]
    assert [item["matched_text"] for item in result["findings"]] == ['"needle"' if route == "apply" else "needle"]
    if route == "apply":
        document = next(doc for doc in _documents(runner) if doc["id"] == "selected")
        assert document["files"] == (["../target/*"] if form == "empty" else ["../target/src/*.js"])
        assert document["ignores"] == ["../target/src/ignored.js"]
    else:
        assert runner.inputs.rules.dynamic_inputs[0].target_files == (source.resolve(),)


@pytest.mark.parametrize("location", ["config", pytest.param("target", marks=pytest.mark.detailed)])
@pytest.mark.parametrize("name", ["source.js", "source[1]{a}.js", "space café.js"])
def test_comment_routes_preserve_exact_source_identity(
    tmp_path: Path, location: str, name: str,
) -> None:
    source = tmp_path / location / name
    _write(source, '// @apply: selected\n// @fire: needle\nconst value = "needle";\n')
    _write(source.parent / "decoy.js", 'const value = "needle";')
    _write(tmp_path / "environment" / ".rules" / "component.yml", yaml.safe_dump({
        "id": "selected", "component": True, "language": "JavaScript",
        "severity": "warning", "message": "Selected", "rule": {"kind": "string", "regex": "needle"},
    }))
    runner = _runner(tmp_path, [source.parent], tmp_path)

    result = runner.run()

    assert [(item["rule_id"], item["location"]["path"]) for item in result["findings"]] == [
        ("selected", f"{location}/{name}"), (None, f"{location}/{name}"),
    ]
    assert [item["matched_text"] for item in result["findings"]] == ['"needle"', "needle"]


@pytest.mark.parametrize("route", ["yaml", "comment"])
@pytest.mark.parametrize("working_dir", [".", pytest.param("config", marks=pytest.mark.detailed),
                                         pytest.param("target", marks=pytest.mark.detailed)])
def test_annotation_zero_result_uses_the_public_origin_path(
    tmp_path: Path, route: str, working_dir: str,
) -> None:
    source = tmp_path / "target" / "source.js"
    _write(source, '// @require: missing\nconst value = "other";' if route == "comment" else 'const value = "other";')
    origin = source
    if route == "yaml":
        origin = source.parent / ".checks" / "dispatch.yml"
        _write(origin, 'dispatch:\n  language: JavaScript\n  files: [./absent.js]\n  require: missing\n')
    runner = _runner(tmp_path, [source.parent], tmp_path / working_dir, rules_dir=".checks")

    result = runner.run()

    assert result["summary"]["findings"] == 1
    assert result["findings"][0]["location"]["path"] == Path(os.path.relpath(origin, tmp_path / working_dir)).as_posix()
    assert result["findings"][0]["matched_text"] == ""


@pytest.mark.parametrize("scan", [False, True], ids=["common", "scan"])
@pytest.mark.parametrize("ignore_form", ["relative", pytest.param("keep", marks=pytest.mark.detailed),
                                         pytest.param("absolute", marks=pytest.mark.detailed)])
def test_ast_ignores_exclude_a_source_selected_by_files(
    tmp_path: Path, scan: bool, ignore_form: str,
) -> None:
    target = tmp_path / "target"
    source = target / "src" / "source.js"
    ignored = target / "src" / "ignored.js"
    _write(source, 'const value = "needle";')
    _write(ignored, 'const value = "needle";')
    owner = target if scan else tmp_path / "config"
    prefix = Path(os.path.relpath(target, owner)).as_posix()
    ignores = {
        "relative": f"./{prefix}/src/ignored.js",
        "keep": "=../target/src/ignored.js",
        "absolute": ignored.as_posix(),
    }
    _write((target if scan else tmp_path / "environment") / ".rules" / "selected.yml", yaml.safe_dump({
        "id": "selected", "language": "JavaScript", "severity": "warning", "message": "Selected",
        "files": [f"./{prefix}/src/*.js"], "ignores": [ignores[ignore_form]],
        "rule": {"kind": "string", "regex": "needle"},
    }))
    runner = _runner(tmp_path, [target], tmp_path)

    result = runner.run()

    assert [(item["rule_id"], item["location"]["path"]) for item in result["findings"]] == [("selected", "target/src/source.js")]
    document = next(doc for doc in _documents(runner) if doc["id"] == "selected")
    assert document["files"] == ["../target/src/*.js"]
    assert document["ignores"] == ["../target/src/ignored.js"]


@pytest.mark.parametrize("route", ["ast", "string"])
@pytest.mark.parametrize("scan", [False, pytest.param(True, marks=pytest.mark.detailed)], ids=["common", "scan"])
@pytest.mark.parametrize("recursive", [False, True])
def test_extension_scopes_keep_each_search_engines_glob_semantics(
    tmp_path: Path, route: str, scan: bool, recursive: bool,
) -> None:
    target = tmp_path / "target"
    for name in ("source.js", "nested/source.js", "ignored.txt"):
        _write(target / "src" / name, 'const value = "needle";')
    prefix = "." if scan else "../target"
    rule = {
        **_search_rule(route), "files": [f"{prefix}/src" + ("" if recursive else "/*")],
        "file_extensions": ["js", "php"],
    }
    _write((target if scan else tmp_path / "environment") / ".rules" / "selected.yml", yaml.safe_dump(rule))
    runner = _runner(tmp_path, [target], tmp_path)

    result = runner.run()

    expected = {"target/src/source.js"}
    expected.add("target/src/nested/source.js")
    assert {item["location"]["path"] for item in result["findings"]} == expected
    assert result["summary"]["findings"] == len(expected)
    native_prefix = "../target/src/" + ("**/" if recursive else "")
    if route == "ast":
        document = next(doc for doc in _documents(runner) if doc["id"] == "selected")
        assert document["files"] == [native_prefix + "*.{js,php}"]
    else:
        assert runner.inputs.rules.string_inputs[0].path_specs[0].path_globs == (
            native_prefix + "*.js", native_prefix + "*.php",
        )


@pytest.mark.parametrize("route", ["ast", "string"])
@pytest.mark.parametrize("explicit_empty", [False, True])
def test_nested_scan_root_does_not_select_its_sibling(
    tmp_path: Path, route: str, explicit_empty: bool,
) -> None:
    target = tmp_path / "target"
    nested = target / "nested"
    _write(nested / "source.js", 'const value = "needle";')
    _write(target / "source.js", 'const value = "needle";')
    rule = _search_rule(route)
    if explicit_empty:
        rule["files"] = []
    _write(nested / ".rules" / "selected.yml", yaml.safe_dump(rule))
    runner = _runner(tmp_path, [target], tmp_path)

    result = runner.run()

    expected = {"target/nested/source.js"}
    assert {item["location"]["path"] for item in result["findings"]} == expected
    assert result["summary"]["findings"] == len(expected)


@pytest.mark.parametrize("route", ["ast", "string"])
@pytest.mark.parametrize("scope", [{}, {"files": []}, {"files": ["./*.js"]}])
def test_parent_and_child_rules_keep_independent_scopes(tmp_path, route, scope):
    target = tmp_path / "target"
    paths = ("source.js", "child/source.js", "child/grand/source.js", "sibling/source.js")
    for path in paths:
        _write(target / path, 'const value = "needle";')
    for name, owner in (("parent", target), ("child", target / "child")):
        _write(owner / ".rules" / f"{name}.yml", yaml.safe_dump({
            **_search_rule(route), **scope, "id": name,
        }))
    findings = _runner(tmp_path, [target], tmp_path).run()["findings"]
    assert {(item["rule_id"], item["location"]["path"]) for item in findings} == {
        *(("parent", f"target/{path}") for path in paths),
        *(("child", f"target/{path}") for path in paths if path.startswith("child/")),
    }


@pytest.mark.parametrize("route", ["ast", "string"])
@pytest.mark.parametrize("scan", [False, True])
@pytest.mark.parametrize(("pattern", "expected"), [
    ("./source/*.js", ("a.js", "c.js", "child/a.js", "child/grand/b.js", "\u00e9.js")),
    ("./source/**/*.js", ("a.js", "c.js", "child/a.js", "child/grand/b.js", "\u00e9.js")),
    ("./source/?.js", ("a.js", "c.js")),
    ("./source/??.js", ("\u00e9.js",)),
    ("./source/[ab].js", ("a.js",)),
    ("./source/{a,c}.js", ("a.js", "c.js")),
    ("./source/{a,{c,z}}.js", ("a.js", "c.js")),
    ("./source/{**/a,c}.js", ("a.js", "child/a.js", "c.js")),
    ("./source/{,a}*.js", ("a.js",)),
    ("./source/absent.js", ()),
])
def test_inherited_files_match_native_glob_scope(tmp_path, route, scan, pattern, expected):
    target = tmp_path / "target"
    for path in ("a.js", "c.js", "child/a.js", "child/grand/b.js", "d.txt", "\u00e9.js"):
        _write(target / "source" / path, 'const value = "needle";')
    owner = target if scan else tmp_path / "environment"
    if not scan:
        pattern = pattern.replace("./source/", "../target/source/", 1)
    _write(owner / ".rules/selected.yml", yaml.safe_dump_all([{"base": {"files": [pattern]}}, _search_rule(route)]))
    findings = _runner(tmp_path, [target], tmp_path).run()["findings"]
    assert {item["location"]["path"] for item in findings} == {
        f"target/source/{path}" for path in expected
    }


@pytest.mark.parametrize("expression", ["pattern", "regex"])
@pytest.mark.parametrize("has_files", [False, True])
def test_child_text_count_uses_eligible_files_only(tmp_path, expression, has_files):
    target = tmp_path / "target"
    child = target / "child[1]"
    paths = ("src/first.js", "src/grand/second.js", "src/ignored.js", "src/wrong.txt")
    for path in paths:
        _write(child / path, "needle")
    for path in ("source.js", "child1/src/decoy.js", "sibling/decoy.js"):
        _write(target / path, "needle")
    _write(target / ".gitignore", "ignored.js\n")
    subprocess.run(["git", "init", "-q", str(target)], check=True, capture_output=True)
    rule = {"id": "child", "engine": "text", expression: "needl[e]" if expression == "regex" else "needle",
            "file_extensions": ["js"], "occurs": {"eq": 2}}
    if has_files:
        rule["files"] = ["./src/*.js"]
    _write(child / ".rules/selected.yml", yaml.safe_dump(rule))
    findings = _runner(tmp_path, [target], tmp_path).run()["findings"]
    assert {item["location"]["path"] for item in findings} == {
        f"target/{child.name}/src/first.js", f"target/{child.name}/src/grand/second.js",
    }


@pytest.mark.parametrize("route", ["ast", "string"])
@pytest.mark.parametrize("scope", [{}, {"files": []}, {"files": ["./*.js"]}, {"file_extensions": ["js"]}])
def test_source_local_scope_treats_owner_brackets_literally(tmp_path, route, scope):
    target = tmp_path / "target"
    for name in ("child[1]", "child1"):
        _write(target / name / "source.js", 'const value = "needle";')
    _write(target / "child[1]/.rules/selected.yml", yaml.safe_dump({**_search_rule(route), **scope}))
    findings = _runner(tmp_path, [target], tmp_path).run()["findings"]
    assert [item["location"]["path"] for item in findings] == ["target/child[1]/source.js"]


@pytest.mark.parametrize("route", ["ast", "string"])
def test_explicit_child_rule_can_select_parent_file(tmp_path, route):
    target = tmp_path / "target"
    for name in ("source.js", "child/source.js"):
        _write(target / name, 'const value = "needle";')
    _write(target / "child/.rules/selected.yml", yaml.safe_dump({
        **_search_rule(route), "files": ["../source.js"],
    }))
    findings = _runner(tmp_path, [target], tmp_path).run()["findings"]
    assert [item["location"]["path"] for item in findings] == ["target/source.js"]


def test_inherited_text_glob_finds_child_token_without_count_condition(tmp_path):
    target = tmp_path / "target"
    _write(target / "child/source.txt", "MISSING")
    _write(target / "source.txt", "present")
    _write(target / "child/.rules/child.yml", yaml.safe_dump({
        "id": "child", "engine": "text", "pattern": "present",
    }))
    _write(tmp_path / "environment/.rules/selected.yml", yaml.safe_dump_all([
        {"base": {"files": ["../target/*.txt"]}},
        {"id": "parent", "engine": "text", "pattern": "MISSING"},
        {"id": "absent", "engine": "text", "pattern": "ABSENT"},
        {"base": {}},
        {"id": "common-default", "engine": "text", "pattern": "MISSING"},
    ]))
    findings = _runner(tmp_path, [target], tmp_path).run()["findings"]
    assert {(item["rule_id"], item["location"]["path"]) for item in findings} == {
        ("parent", "target/child/source.txt"), ("common-default", "target/child/source.txt"),
    }


@pytest.mark.parametrize("route", ["ast", "string"])
def test_same_named_sources_inside_and_outside_config_remain_distinct(
    tmp_path: Path, route: str,
) -> None:
    inside = tmp_path / "config" / "src" / "source.js"
    outside = tmp_path / "src" / "source.js"
    for path in (inside, outside):
        _write(path, 'const value = "needle";')
    rule = {**_search_rule(route), "files": ["./src/*.js", "../src/*.js"]}
    _write(tmp_path / "environment" / ".rules" / "selected.yml", yaml.safe_dump(rule))
    runner = _runner(tmp_path, [inside.parent, outside.parent], tmp_path)

    result = runner.run()

    assert {item["location"]["path"] for item in result["findings"]} == {"config/src/source.js", "src/source.js"}
    assert result["summary"] == {
        "findings": 2, "files": 2,
        "by_severity": {"error": 2 if route == "string" else 0, "warning": 2 if route == "ast" else 0,
                        "info": 0, "hint": 0},
    }



@pytest.mark.parametrize("legacy_path", [False, True])
@pytest.mark.parametrize("scan", [False, True], ids=["common", "scan"])
def test_native_scope_alternatives_leave_canonical_routes_and_commands_unchanged(tmp_path, legacy_path, scan):
    # Request: final AST copies only -> Test: AST generation, Text, dynamic targets and argv retain their owners.
    source = tmp_path / "target/src/source.js"
    _write(source, 'const value = "needle";')
    owner = source.parent if scan else tmp_path / "environment"
    _write(owner / ".rules/selected.yml", yaml.safe_dump_all([
        {"id": "selected", "language": "JavaScript", "rule": {"kind": "string"},
         "files": ["=../target/src"], "file_extensions": ["js"], "ignores": ["=../target/src/ignored.js"]},
        {"id": "text", "engine": "text", "pattern": "needle", "files": ["=../target/src/*.js"]},
    ]))
    _write(source.parent / ".rules/dispatch.yml", yaml.safe_dump({
        "dispatch": {"language": "JavaScript", "files": ["=../target/src/*.js"], "fire": "needle"},
    }))
    runner = _runner(tmp_path, [source.parent], tmp_path / "invocation", legacy_path=legacy_path)
    entries = runner._prepare_scan().rule_entries
    native = next(doc for doc in _documents(runner) if doc["id"] == "selected")
    assert native["files"] == (["../target/src/**/*.js", "./../target/src/**/*.js"] if legacy_path else ["../target/src/**/*.js"])
    assert native["ignores"] == (["../target/src/ignored.js", "./../target/src/ignored.js"] if legacy_path else ["../target/src/ignored.js"])
    canonical = next(entry for entry in entries if entry.rule_id == "selected")
    assert canonical.data["files"] == ["../target/src/**/*.js"]
    assert canonical.data["ignores"] == ["../target/src/ignored.js"]
    assert runner.inputs.rules.string_inputs[0].path_specs[0].path_globs == ("../target/src/*.js",)
    assert runner.inputs.rules.dynamic_inputs[0].target_files == (source.resolve(),)
    for find_options in (None, ["name=*.js"]):
        current = ObservedRunner(replace(runner.config, find_opts=find_options), runner.env)
        plain = ObservedRunner(replace(runner.config, find_opts=find_options, legacy_path=False), runner.env)
        assert current.get_command() == plain.get_command()
        assert current._command.working_path == tmp_path / "config"


@pytest.mark.parametrize("route", ["yaml", "comment"])
@pytest.mark.parametrize("legacy_path", [False, True])
def test_apply_native_scope_alternatives_preserve_component_selection(tmp_path, route, legacy_path):
    # Request: shared Apply boundary -> Test: both routes use final formatting without canonical re-conversion.
    source = tmp_path / "target/src/source.js"
    _write(source, '// @apply: selected\nconst value = "needle";' if route == "comment" else 'const value = "needle";')
    _write(tmp_path / "environment/.rules/component.yml", yaml.safe_dump({
        "id": "selected", "component": True, "language": "JavaScript",
        "rule": {"kind": "string"}, "files": ["=../target/**/*.js"], "ignores": ["=../target/src/ignored.js"],
    }))
    if route == "yaml":
        _write(source.parent / ".rules/dispatch.yml", yaml.safe_dump({
            "dispatch": {"language": "JavaScript", "files": ["./*.js"], "apply": "selected"},
        }))
    runner = _runner(tmp_path, [source.parent], tmp_path, legacy_path=legacy_path)
    entries = runner._prepare_scan().rule_entries
    document = next(doc for doc in _documents(runner) if doc["id"] == "selected")
    expected = "../target/src/*.js" if route == "yaml" else "../target/src/source.js"
    assert document["files"] == ([expected, "./" + expected] if legacy_path else [expected])
    assert document["ignores"] == (["../target/src/ignored.js", "./../target/src/ignored.js"] if legacy_path else ["../target/src/ignored.js"])
    assert next(entry for entry in entries if entry.rule_id == "selected").data["files"] == [expected]
    assert sum(doc["id"] == "selected" for doc in _documents(runner)) == 1



@pytest.mark.parametrize("target", ["default", "root", "child", "file", "parent"])
def test_legacy_path_keeps_each_native_target_form(tmp_path, target):
    # Request: keep commands unchanged -> Test: default, dot, named, and outside targets use the same argv.
    source = tmp_path / "config/src/source.js"
    _write(source, 'const value = "needle";')
    _write(tmp_path / "target/source.js", 'const value = "needle";')
    targets = {
        "default": [], "root": [tmp_path / "config"], "child": [source.parent],
        "file": [source], "parent": [tmp_path / "target"],
    }
    runner = _runner(tmp_path, targets[target], tmp_path / "invocation", legacy_path=True)
    plain = ObservedRunner(replace(runner.config, legacy_path=False), runner.env)
    expected_suffixes = {
        "default": "--include-metadata", "root": " .", "child": " src",
        "file": " src/source.js", "parent": " ../target",
    }
    assert runner.get_command() == plain.get_command()
    assert runner.get_command().endswith(expected_suffixes[target])
    assert runner._command.working_path == tmp_path / "config"



@pytest.mark.parametrize("legacy_path", [False, True], ids=["normal", "legacy"])
@pytest.mark.parametrize("inside", [False, True], ids=["outside-config", "inside-config"])
@pytest.mark.parametrize("spelling", ["plain", "dot", "absolute"])
def test_native_path_fixtures_reach_full_report_without_version_detection(tmp_path, monkeypatch, legacy_path, inside, spelling):
    # Request: verify both path contracts -> Test: native fixture paths survive preparation, counting and reporting.
    source = tmp_path / ("config/src/source.js" if inside else "target/source.js")
    _write(source, "needle\n")
    prefix = "src" if inside else "../target"
    _write(tmp_path / "environment/.rules/selected.yml", yaml.safe_dump({
        "id": "selected", "language": "JavaScript", "rule": {"pattern": "needle"},
        "files": ["=" + prefix + "/**"], "occurs": {"eq": 1},
    }))
    raw_path = prefix + "/source.js"
    if spelling == "dot":
        raw_path = "./" + raw_path
    elif spelling == "absolute":
        raw_path = source.as_posix()
    native = {
        "ruleId": "selected", "language": "JavaScript", "file": raw_path,
        "text": "needle", "lines": "needle", "severity": "warning", "message": "Check",
        "metadata": {"find": "needle"}, "range": {
            "start": {"line": 0, "column": 0}, "end": {"line": 0, "column": 6},
            "byteOffset": {"start": 0, "end": 6},
        },
    }
    runner = _runner(tmp_path, [source.parent], tmp_path / "invocation", legacy_path=legacy_path)
    response = subprocess.CompletedProcess(args=[], returncode=0, stdout=json.dumps([native]), stderr="")
    monkeypatch.setattr(runner._command, "execute", lambda: response)
    monkeypatch.setenv("PATH", "")

    report = runner.run()

    assert report["summary"] == {
        "findings": 1, "files": 1,
        "by_severity": {"error": 0, "warning": 1, "info": 0, "hint": 0},
    }
    finding = report["findings"][0]
    expected_path = "../config/src/source.js" if inside else "../target/source.js"
    assert finding["location"] == {"kind": "match", "path": expected_path, "line": 1, "column": 1, "byte_offset": 0}
    assert (finding["rule_id"], finding["matched_text"]) == ("selected", "needle")
    document = next(doc for doc in _documents(runner) if doc["id"] == "selected")
    expected_scope = prefix + "/**"
    assert document["files"] == ([expected_scope, "./" + expected_scope] if legacy_path else [expected_scope])
