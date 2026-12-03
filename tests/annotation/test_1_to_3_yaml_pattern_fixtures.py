"""Verify stages 1.1-3.2 with one on-disk YAML fixture per pattern.

Run: python -m pytest tests/annotation/test_1_to_3_yaml_pattern_fixtures.py -q
Select cases: python -m pytest tests/annotation/test_1_to_3_yaml_pattern_fixtures.py -q -k dynamic
"""

from pathlib import Path
import shutil

import pytest
import yaml

from sagrep.config_rule.rule_converter import FilePathConverter
from sagrep.config_rule.rule_loader import RuleFileDiscover, RuleFileLoader, RuleGroupLoader
from sagrep.config_rule.rule_models import RuleFile
from sagrep.config_rule.rule_preparation import PreparedRules, RulePreparation
from sagrep.config_rule.rule_selection import RuleSelector
from sagrep.config_rule.yaml_dynamics import YamlDynamicInputs
from sagrep.string_search import StringSearcher


FIXTURE_ROOT = Path(__file__).resolve().parents[1] / "testdata" / "annotation_yaml"
VALID_PATTERNS = [
    ("ordinary_ast", 1, 0, 0, 0),
    ("ordinary_sequence", 2, 0, 0, 0),
    ("string_literal", 0, 1, 0, 0),
    ("string_regex", 0, 1, 0, 0),
    ("string_combined", 0, 1, 0, 0),
    ("string_regex_first", 0, 1, 0, 0),
    ("string_omitted_files", 0, 1, 0, 0),
    ("string_empty_files", 0, 1, 0, 0),
    ("base_inheritance", 1, 1, 2, 1),
    ("base_reset", 0, 2, 1, 0),
    ("base_override", 0, 1, 1, 0),
    ("apply_id", 0, 0, 0, 1),
    ("apply_group", 0, 0, 0, 1),
    ("apply_list", 0, 0, 0, 1),
    ("apply_repeated", 0, 0, 0, 3),
    ("dispatch_direct", 0, 0, 4, 1),
    ("dispatch_items", 0, 0, 4, 1),
    ("dynamic_options", 0, 0, 3, 0),
    ("dynamic_regex_flags", 0, 0, 1, 0),
    ("dynamic_lossless_value", 0, 0, 1, 0),
    ("dynamic_empty_targets", 0, 0, 1, 0),
    ("dynamic_multiple_languages", 0, 0, 4, 0),
    ("dispatch_empty_scope", 0, 0, 1, 1),
    ("mixed_routes", 1, 1, 3, 1),
]
INVALID_PATTERNS = [
    ("duplicate_id", "duplicate"),
    ("duplicate_nested_key", "duplicate YAML key"),
    ("duplicate_dispatch_context", "context key is duplicated"),
    ("mixed_dispatch_forms", "cannot mix"),
    ("dispatch_extensions", "not allowed in dispatch"),
    ("dispatch_missing_language", "requires language"),
    ("empty_dynamic_value", "value is required"),
    ("invalid_dynamic_options", "unknown"),
    ("invalid_dynamic_regex", "regex"),
    ("string_language", "does not support language"),
    ("invalid_string_regex", "invalid regex"),
    ("missing_string_condition", "expression"),
    ("unknown_component", "unknown component"),
    ("unknown_group", "unknown rule group"),
    ("dynamic_null", "non-empty string"),
    ("dynamic_number", "non-empty string"),
    ("dynamic_boolean", "non-empty string"),
    ("dynamic_sequence", "non-empty string"),
    ("dynamic_mapping", "non-empty string"),
    ("empty_apply_selectors", "must not be empty"),
    ("invalid_apply_selector", "selector list"),
    ("string_component", "not supported"),
    ("unknown_engine", "engine must be"),
]


def _install_pattern(tmp_path: Path, name: str) -> list[RuleFile]:
    """Copy one pattern and shared fixtures before real Common/Scan discovery."""
    target = tmp_path / "target"
    native = tmp_path / "native"
    shutil.copytree(FIXTURE_ROOT / "sources", target)
    shutil.copytree(FIXTURE_ROOT / "common", native / ".rules")
    rules = target / ".rules"
    rules.mkdir()
    shutil.copyfile(FIXTURE_ROOT / "patterns" / f"{name}.yml", rules / f"{name}.yml")
    discover = RuleFileDiscover(".rules")
    return [*discover.discover([native]), *discover.discover([target], is_scan=True)]


def _preparation(tmp_path: Path, loader: RuleGroupLoader) -> RulePreparation:
    return RulePreparation(loader, RuleSelector(), FilePathConverter(tmp_path / "native", tmp_path))


def _prepare_pattern(tmp_path: Path, name: str) -> tuple[PreparedRules, RuleGroupLoader]:
    """Prepare the discovered pattern with a fallback targeting only src files."""
    files = _install_pattern(tmp_path, name)
    loader = RuleGroupLoader(RuleFileLoader())
    prepared = _preparation(tmp_path, loader).prepare(files, ("../target/src/*.js",))
    return prepared, loader


def _assert_origin(plan: YamlDynamicInputs) -> None:
    """Check source marks against the physical UTF-8 YAML bytes."""
    origin = plan.origin
    assert origin.source_path is not None
    assert origin.source_byte_offset is not None
    data = origin.source_path.read_bytes()
    offset = origin.source_byte_offset
    assert data[offset:].startswith(origin.name.encode("utf-8"))
    prefix = data[:offset].decode("utf-8")
    assert origin.source_line == prefix.count("\n") + 1
    assert origin.source_column == len(prefix.rsplit("\n", 1)[-1]) + 1
    assert plan.find_rule.detected_marker is None


@pytest.mark.parametrize(("name", "ast_count", "string_count", "dynamic_count", "apply_count"), VALID_PATTERNS)
def test_pattern_fixture_prepares_only_its_declared_routes(
    tmp_path: Path, name: str, ast_count: int, string_count: int,
    dynamic_count: int, apply_count: int,
) -> None:
    prepared, loader = _prepare_pattern(tmp_path, name)
    common, scan = prepared.rule_groups

    assert common.rule_file.file_path.name == "components.yml"
    assert not common.rule_file.is_scan_rule
    assert scan.rule_file.file_path.name == f"{name}.yml"
    assert scan.rule_file.is_scan_rule
    assert scan.rule_file.base_path == tmp_path / "target"
    assert len(scan.normal_rule_entries()) == ast_count
    assert len(scan.string_rule_entries()) == len(prepared.string_inputs) == string_count
    assert len(prepared.dynamic_inputs) == dynamic_count
    assert sum(len(statement.apply_yaml_annotations) for statement in scan.dispatch_statements) == apply_count
    assert set(loader.component_registry.components) == {"first", "second"}
    assert not common.normal_rule_entries()[0].associated_apply_directives
    assert len({plan.identity for plan in prepared.dynamic_inputs}) == dynamic_count
    for plan in prepared.string_inputs:
        assert plan.search_base_path == tmp_path / "native"
        assert plan.entry is next(entry for entry in scan.rule_entries if entry.rule_id == plan.entry.rule_id)
    for plan in prepared.dynamic_inputs:
        _assert_origin(plan)


def test_ordinary_ast_fixture_retains_native_rule_data(tmp_path: Path) -> None:
    prepared, _loader = _prepare_pattern(tmp_path, "ordinary_ast")
    entry = prepared.rule_groups[1].normal_rule_entries()[0]
    expected = yaml.safe_load((FIXTURE_ROOT / "patterns" / "ordinary_ast.yml").read_text(encoding="utf-8"))

    assert entry.data == expected
    assert entry.to_dict() == expected
    assert entry.document_ordinal == 1
    assert (entry.source_line, entry.source_column) == (1, 1)
    assert entry.occurs is not None
    assert entry.occurs.comparisons == (("gte", 1), ("lte", 3))
    assert entry.data["files"] == ["./src/*.js"]
    assert not (tmp_path / ".gen").exists()


def test_nested_yaml_sequence_fixture_preserves_entry_marks(tmp_path: Path) -> None:
    prepared, _loader = _prepare_pattern(tmp_path, "ordinary_sequence")
    entries = prepared.rule_groups[1].rule_entries

    assert [(entry.rule_id, entry.document_ordinal, entry.source_line, entry.source_column) for entry in entries] == [
        ("first-ast", 2, 4, 3), ("second-ast", 2, 7, 5),
    ]


@pytest.mark.parametrize(("name", "selected"), [
    ("apply_id", {"first"}), ("apply_group", {"first", "second"}),
    ("apply_list", {"first", "second"}), ("apply_repeated", {"first", "second"}),
])
def test_apply_fixture_associates_canonical_components_once(
    tmp_path: Path, name: str, selected: set[str],
) -> None:
    prepared, loader = _prepare_pattern(tmp_path, name)
    common = prepared.rule_groups[0]

    assert {entry.rule_id for entry in common.component_rule_entries() if entry.is_associated()} == selected
    for entry in common.component_rule_entries():
        assert loader.component_registry.components[entry.rule_id] is entry
        assert entry.data["language"] == "JavaScript"
        assert len(entry.associated_apply_directives) == (1 if entry.rule_id in selected else 0)
        if entry.rule_id in selected:
            association = entry.associated_apply_directives[0]
            assert association.base_path == tmp_path / "target"
            assert association.files == ("./src/*.js",)
    assert prepared.string_inputs == prepared.dynamic_inputs == ()


@pytest.mark.parametrize(("name", "conditions", "matches"), [
    ("string_literal", (("a.b", False),), [["a.b"]]),
    ("string_regex", (("a.b", False), ("a.b", True)), [["a.b"], ["a.b", "aXb"]]),
    ("string_combined", (("needle", False), ("a.b", False), ("a.b", True)), [["needle"], ["a.b"], ["a.b", "aXb"]]),
    ("string_regex_first", (("a.b", False), ("a.b", True), ("needle", False)), [["a.b"], ["a.b", "aXb"], ["needle"]]),
])
def test_string_fixture_keeps_condition_order_through_real_search(
    tmp_path: Path, name: str, conditions: tuple[tuple[str, bool], ...], matches: list[list[str]],
) -> None:
    prepared, _loader = _prepare_pattern(tmp_path, name)
    plan = prepared.string_inputs[0]
    spec = plan.path_specs[0]

    assert spec.path_globs == ("../target/src/*.js",)
    assert tuple((rule.search_value, rule.is_regex) for rule in spec.rules) == conditions
    results = StringSearcher().search(list(plan.path_specs), base_path=plan.search_base_path)
    assert [[match.matched_text for match in result.matches] for result in results[0]] == matches
    assert all(Path(match.source_path) == (tmp_path / "target" / "src" / "source.js").resolve()
               for result in results[0] for match in result.matches)


@pytest.mark.parametrize(("name", "glob", "paths"), [
    ("string_omitted_files", "../target/**", {"src/source.js", "src/extra.txt", "other/source.js"}),
    ("string_empty_files", "../target/**", {"src/source.js", "src/extra.txt", "other/source.js"}),
])
def test_string_fixture_uses_owner_for_omitted_and_empty_files(
    tmp_path: Path, name: str, glob: str, paths: set[str],
) -> None:
    prepared, _loader = _prepare_pattern(tmp_path, name)
    plan = prepared.string_inputs[0]

    assert plan.path_specs[0].path_globs == (glob,)
    results = StringSearcher().search(list(plan.path_specs), base_path=plan.search_base_path)
    actual = {Path(match.source_path).relative_to(tmp_path / "target").as_posix() for match in results[0][0].matches}
    assert actual == paths


@pytest.mark.parametrize("name", ["dispatch_direct", "dispatch_items"])
def test_dispatch_fixture_preserves_repeated_directives_and_origins(tmp_path: Path, name: str) -> None:
    prepared, _loader = _prepare_pattern(tmp_path, name)
    statement = prepared.rule_groups[1].dispatch_statements[0]

    assert [annotation.name for annotation in statement.yaml_annotations] == ["apply", "fire", "fire", "require", "deny"]
    assert [annotation.directive_ordinal for annotation in statement.yaml_annotations] == [1, 2, 3, 4, 5]
    assert [plan.origin.directive_ordinal for plan in prepared.dynamic_inputs] == [2, 3, 4, 5]
    assert [plan.find_rule.search_pattern for plan in prepared.dynamic_inputs] == ["needle", "needle", "missing", "needle"]
    assert all(plan.target_files == ((tmp_path / "target" / "src" / "source.js").resolve(),) for plan in prepared.dynamic_inputs)


def test_dynamic_options_fixture_normalizes_evaluation_metadata(tmp_path: Path) -> None:
    prepared, _loader = _prepare_pattern(tmp_path, "dynamic_options")

    assert [(plan.directive.directive_name, plan.directive.severity, plan.directive.occurrence_options,
             plan.find_rule.search_pattern, plan.find_rule.is_regex) for plan in prepared.dynamic_inputs] == [
        ("fire", "warning", ("1-3",), "a.b", True),
        ("require", "info", ("=0",), "missing", False),
        ("deny", "error", (">=1",), "needle", False),
    ]


@pytest.mark.parametrize(("name", "pattern", "regex", "flags"), [
    ("dynamic_regex_flags", r"a\/b", True, "ims"),
    ("dynamic_lossless_value", "  literal // @apply: first /* tail */  ", False, ""),
])
def test_dynamic_fixture_preserves_decoded_value_semantics(
    tmp_path: Path, name: str, pattern: str, regex: bool, flags: str,
) -> None:
    prepared, _loader = _prepare_pattern(tmp_path, name)
    find_rule = prepared.dynamic_inputs[0].find_rule

    assert (find_rule.search_pattern, find_rule.is_regex, find_rule.regex_flags) == (pattern, regex, flags)


def test_dynamic_multilanguage_fixture_keeps_directive_identity(tmp_path: Path) -> None:
    prepared, _loader = _prepare_pattern(tmp_path, "dynamic_multiple_languages")

    assert [(plan.origin.directive_ordinal, plan.language) for plan in prepared.dynamic_inputs] == [
        (1, "JavaScript"), (1, "Python"), (2, "JavaScript"), (2, "Python"),
    ]
    assert all(plan.target_files == ((tmp_path / "target" / "src" / "source.js").resolve(),)
               for plan in prepared.dynamic_inputs)


def test_empty_dynamic_fixture_retains_the_unmatched_directive(tmp_path: Path) -> None:
    prepared, _loader = _prepare_pattern(tmp_path, "dynamic_empty_targets")
    plan = prepared.dynamic_inputs[0]

    assert plan.target_files == ()
    assert plan.path_globs == ("../target/absent/*.js",)
    assert plan.directive.directive_name == "require"
    assert plan.origin.directive_ordinal == plan.origin.document_ordinal == 1
    _assert_origin(plan)


def test_base_fixture_inherits_only_route_supported_defaults(tmp_path: Path) -> None:
    prepared, loader = _prepare_pattern(tmp_path, "base_inheritance")
    group = prepared.rule_groups[1]
    ast = group.normal_rule_entries()[0]
    string = prepared.string_inputs[0]
    expected_globs = ("../target/src/**/*.js", "../target/src/**/*.txt")

    assert ast.data["languages"] == ["JavaScript", "Python"]
    assert ast.data["files"] == ["./src"]
    assert string.entry.data["file_extensions"] == ["js", "txt"]
    assert "language" not in string.entry.data and "languages" not in string.entry.data
    assert string.path_specs[0].path_globs == expected_globs
    assert [plan.language for plan in prepared.dynamic_inputs] == ["JavaScript", "Python"]
    for plan in prepared.dynamic_inputs:
        assert plan.path_globs == expected_globs
        assert set(plan.target_files) == {tmp_path / "target" / "src" / "source.js", tmp_path / "target" / "src" / "extra.txt"}
    association = loader.component_registry.components["first"].associated_apply_directives[0]
    assert association.files == ("./src",)
    assert association.file_extensions == ("js", "txt")


def test_base_reset_fixture_clears_defaults_for_later_routes(tmp_path: Path) -> None:
    prepared, _loader = _prepare_pattern(tmp_path, "base_reset")
    before, after = prepared.string_inputs
    statement = prepared.rule_groups[1].dispatch_statements[0]

    assert before.path_specs[0].path_globs == ("../target/src/**/*.js",)
    assert after.path_specs[0].path_globs == ("../target/other/*.js",)
    assert "file_extensions" not in after.entry.data
    assert statement.languages == ("Python",)
    assert statement.file_extensions is None
    assert prepared.dynamic_inputs[0].path_globs == ("../target/src/*.js",)


def test_dispatch_empty_scope_fixture_overrides_inherited_files(tmp_path: Path) -> None:
    prepared, loader = _prepare_pattern(tmp_path, "dispatch_empty_scope")
    statement = prepared.rule_groups[1].dispatch_statements[0]
    plan = prepared.dynamic_inputs[0]

    assert statement.files == ()
    assert plan.path_globs == ("../target/**/*.js",)
    assert set(plan.target_files) == {tmp_path / "target" / "src" / "source.js", tmp_path / "target" / "other" / "source.js"}
    association = loader.component_registry.components["first"].associated_apply_directives[0]
    assert association.files == ()
    assert association.file_extensions == ("js",)


@pytest.mark.parametrize(("name", "message", "existing_registry"), [
    (name, message, True) for name, message in INVALID_PATTERNS
] + [
    (name, message, False) for name, message in INVALID_PATTERNS
    if name in {"duplicate_id", "unknown_component", "invalid_dynamic_regex"}
])
def test_invalid_pattern_fixture_reports_its_source_without_committing(
    tmp_path: Path, name: str, message: str, existing_registry: bool,
) -> None:
    files = _install_pattern(tmp_path, name)
    loader = RuleGroupLoader(RuleFileLoader())
    if existing_registry:
        loader.load_groups(files[:1])
        files = files[1:]
    components = dict(loader.component_registry.components)
    groups = dict(loader.component_registry.component_groups)

    with pytest.raises(ValueError, match=message) as error:
        _preparation(tmp_path, loader).prepare(files, ("../target/src/*.js",))

    assert f"{name}.yml" in str(error.value)
    assert "document" in str(error.value)
    assert loader.component_registry.components == components
    assert loader.component_registry.component_groups == groups
    for rule_id, entry in components.items():
        assert loader.component_registry.components[rule_id] is entry
        assert entry.associated_apply_directives == []
    for group_id, group in groups.items():
        assert loader.component_registry.component_groups[group_id] is group
        assert group.associated_apply_directives == []


def test_discovery_fixture_keeps_common_scan_and_nested_rule_bases(tmp_path: Path) -> None:
    root = tmp_path / "discovery"
    shutil.copytree(FIXTURE_ROOT / "discovery", root)
    discover = RuleFileDiscover(".rules", skip_dir=root / "scan" / "generated")

    common = discover.discover([root / "common"])
    scan = discover.discover([root / "scan", root / "scan"], is_scan=True)

    assert [(file.file_path.relative_to(root).as_posix(), file.base_path, file.is_scan_rule) for file in common] == [
        ("common/.rules/common.yaml", None, False),
    ]
    assert [(file.file_path.relative_to(root).as_posix(), file.base_path, file.is_scan_rule) for file in scan] == [
        ("scan/.rules/root.yml", root / "scan", True),
        ("scan/nested/.rules/nested.yaml", root / "scan" / "nested", True),
    ]
    assert [RuleFileLoader().load_group(file).rule_entries[0].rule_id for file in [*common, *scan]] == [
        "common", "root", "nested",
    ]


def test_base_override_fixture_replaces_files_and_dispatch_languages(tmp_path: Path) -> None:
    prepared, _loader = _prepare_pattern(tmp_path, "base_override")
    statement = prepared.rule_groups[1].dispatch_statements[0]
    string = prepared.string_inputs[0]
    dynamic = prepared.dynamic_inputs[0]

    assert string.path_specs[0].path_globs == ("../target/other/**/*.js",)
    assert "language" not in string.entry.data and "languages" not in string.entry.data
    assert statement.languages == ("Python",)
    assert statement.files == ("./other/*.js",)
    assert dynamic.language == "Python"
    assert dynamic.path_globs == ("../target/other/*.js",)
    assert dynamic.target_files == (tmp_path / "target" / "other" / "source.js",)


@pytest.mark.parametrize("name", ["dispatch_direct", "dispatch_items"])
@pytest.mark.parametrize("line_ending", [b"\n", b"\r\n"], ids=["lf", "crlf"])
@pytest.mark.parametrize("bom", [b"", b"\xef\xbb\xbf"], ids=["no-bom", "utf8-bom"])
def test_dispatch_fixture_origins_use_original_bytes(
    tmp_path: Path, name: str, line_ending: bytes, bom: bytes,
) -> None:
    files = _install_pattern(tmp_path, name)
    path = files[1].file_path
    path.write_bytes(bom + path.read_bytes().replace(b"\n", line_ending))
    loader = RuleGroupLoader(RuleFileLoader())

    prepared = _preparation(tmp_path, loader).prepare(files, ())

    assert len(prepared.dynamic_inputs) == 4
    for plan in prepared.dynamic_inputs:
        _assert_origin(plan)


@pytest.mark.parametrize("name", ["apply_id", "dispatch_direct", "dispatch_items"])
def test_dispatch_fixture_is_rejected_in_a_common_rule_file(tmp_path: Path, name: str) -> None:
    rules = tmp_path / ".rules"
    rules.mkdir()
    shutil.copyfile(FIXTURE_ROOT / "patterns" / f"{name}.yml", rules / f"{name}.yml")
    files = RuleFileDiscover(".rules").discover([tmp_path])
    loader = RuleGroupLoader(RuleFileLoader())

    with pytest.raises(ValueError, match="not supported in a Common RuleFile") as error:
        _preparation(tmp_path, loader).prepare(files, ())

    assert f"{name}.yml" in str(error.value)
    assert loader.component_registry.components == {}


def test_every_yaml_pattern_fixture_has_a_preparation_case() -> None:
    expected = {case[0] for case in VALID_PATTERNS} | {case[0] for case in INVALID_PATTERNS}

    assert {path.stem for path in (FIXTURE_ROOT / "patterns").glob("*.yml")} == expected
