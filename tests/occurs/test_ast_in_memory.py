"""Keep AST occurrence conditions in memory across generation and cache reuse.

Run: python -m pytest tests/occurs/test_ast_in_memory.py -q
Select cases: python -m pytest tests/occurs/test_ast_in_memory.py -q -k reuse
"""

from dataclasses import replace
from pathlib import Path
import re

import pytest
import yaml

from sagrep.config_rule.rule_generator import RuleGenerationError
from sagrep.config_rule.rule_loader import RuleFileLoader
from sagrep.config_rule.rule_models import RuleEntry, RuleFile, RuleGroup
from tests.annotation.support import make_converter, make_generator
from tests.occurs.ast_support import install_ast_rules, install_ast_sources
from tests.occurs.support import make_runner, write_rules


def _rule() -> dict:
    return {
        "id": "selected", "language": "JavaScript", "files": ["source/*.js"],
        "rule": {"kind": "string", "regex": "TOKEN"}, "occurs": {"eq": 3},
        "message": "Check", "severity": "warning",
    }


def _snapshot(root: Path) -> dict[Path, bytes]:
    return {path: path.read_bytes() for path in (root / ".gen").rglob("*.yml")}


def test_scan_does_not_reload_generated_rules(occurs_project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The approved in-memory handoff must retain filtering without generated loading."""
    write_rules(occurs_project, [_rule()])
    runner = make_runner(occurs_project)

    def forbidden(paths):
        raise AssertionError("Generated rules were reloaded for occurrence evaluation")

    monkeypatch.setattr(runner.rule_loader, "load", forbidden)
    assert runner.run()["summary"]["findings"] == 3
    documents = [doc for data in _snapshot(occurs_project).values() for doc in yaml.safe_load_all(data) if doc["id"] == "selected"]
    assert len(documents) == 1
    assert "occurs" not in documents[0]
    assert documents[0]["metadata"] == {"find": "TOKEN"}


def test_reuse_applies_current_conditions_without_writing(occurs_project: Path) -> None:
    """An occurrence-only edit must take effect for a fresh runner over unchanged cache."""
    document = _rule()
    write_rules(occurs_project, [document])
    assert make_runner(occurs_project).run()["summary"]["findings"] == 3
    generated = _snapshot(occurs_project)
    document["occurs"] = {"eq": 0}
    write_rules(occurs_project, [document])
    runner = make_runner(occurs_project)
    runner.config = replace(runner.config, no_rules_gen=True)

    assert runner.run()["summary"]["findings"] == 0
    assert _snapshot(occurs_project) == generated


@pytest.mark.parametrize("field", ["rule", "files", "language", "message", "severity", "id", "removed"])
def test_reuse_rejects_changed_native_rules(occurs_project: Path, field: str) -> None:
    """Current conditions must never be paired with a different cached native rule."""
    document = _rule()
    write_rules(occurs_project, [document])
    runner = make_runner(occurs_project)
    runner.run()
    generated = _snapshot(occurs_project)
    updates = {
        "rule": {"kind": "string", "regex": "OTHER"}, "files": ["source/first.js"],
        "language": "TypeScript", "message": "Changed", "severity": "error", "id": "changed",
    }
    if field == "removed":
        write_rules(occurs_project, [])
    else:
        document[field] = updates[field]
        write_rules(occurs_project, [document])
    runner.config = replace(runner.config, no_rules_gen=True)

    with pytest.raises(RuleGenerationError, match="[Rr]egenerate"):
        runner.run()
    assert _snapshot(occurs_project) == generated


@pytest.mark.parametrize("damage", ["old-metadata", "duplicate-id", "invalid-yaml", "missing-file"])
def test_reuse_rejects_invalid_cache(occurs_project: Path, damage: str) -> None:
    write_rules(occurs_project, [_rule()])
    runner = make_runner(occurs_project)
    runner.run()
    path = next(iter(_snapshot(occurs_project)))
    if damage == "missing-file":
        path.rename(path.with_suffix(".bak"))
    elif damage == "invalid-yaml":
        path.write_text("[broken", encoding="utf-8")
    else:
        document = next(yaml.safe_load_all(path.read_text(encoding="utf-8")))
        if damage == "old-metadata":
            document.setdefault("metadata", {})["sagrep_occurs"] = {"eq": 3}
        documents = [document, document] if damage == "duplicate-id" else [document]
        path.write_text(yaml.safe_dump_all(documents), encoding="utf-8")
    generated = _snapshot(occurs_project)
    runner.config = replace(runner.config, no_rules_gen=True)

    with pytest.raises(RuleGenerationError, match="[Rr]egenerate"):
        runner.run()
    assert _snapshot(occurs_project) == generated


def test_generator_retains_effective_entries_without_occurrence_metadata(tmp_path: Path) -> None:
    source = RuleEntry({
        "id": "expanded", "languages": ["JavaScript", "Python"], "rule": {"pattern": "absent"},
        "metadata": {"sagrep_occurs": {"eq": 0}, "label": "preserved"},
    }, source_path=tmp_path / "rules.yml", document_ordinal=2)
    file = RuleFile(False, True, tmp_path / "rules.yml", tmp_path, None)
    generator = make_generator(RuleFileLoader(), make_converter(tmp_path), tmp_path / ".gen")

    paths = generator.prepare_rules([RuleGroup(file, [source])])

    entries = generator.executable_entries
    assert isinstance(entries, tuple)
    assert [entry.rule_id for entry in entries] == ["expanded-js", "expanded-py"]
    assert all(entry.occurs == source.occurs and entry.occurs is not None for entry in entries)
    assert all(entry.source_location == source.source_location for entry in entries)
    assert all(entry.data["metadata"] == {"label": "preserved"} for entry in entries)
    assert list(yaml.safe_load_all(paths[0].read_text(encoding="utf-8"))) == [entry.data for entry in entries]
    assert source.data["metadata"] == {"sagrep_occurs": {"eq": 0}, "label": "preserved"}
    generator.prepare_rules([], reuse=False)
    assert generator.executable_entries == ()


@pytest.mark.parametrize("metadata", [{}, {"sagrep_occurs": {"eq": 0}}])
def test_native_output_omits_empty_metadata(tmp_path: Path, metadata: dict) -> None:
    converter = make_converter(tmp_path)
    entry = RuleEntry({"id": "plain", "language": "JavaScript", "rule": {"pattern": "absent"}, "metadata": metadata})
    file = RuleFile(False, True, tmp_path / "rules.yml", tmp_path, None)

    documents = converter.convert([entry.to_dict()], file)

    assert "metadata" not in documents[0]


def test_expanded_id_collision_does_not_publish_entries(tmp_path: Path) -> None:
    file = RuleFile(False, True, tmp_path / "rules.yml", tmp_path, None)
    entries = [
        RuleEntry({"id": "same", "languages": ["JavaScript"], "rule": {"pattern": "a"}}),
        RuleEntry({"id": "same-js", "language": "JavaScript", "rule": {"pattern": "b"}}),
    ]
    generator = make_generator(RuleFileLoader(), make_converter(tmp_path), tmp_path / ".gen")

    with pytest.raises(RuleGenerationError, match="same-js"):
        generator.prepare_rules([RuleGroup(file, entries)])
    assert generator.executable_entries == ()
    assert not generator.output_path.exists()


def test_repeated_scan_drops_removed_zero_rule(occurs_project: Path) -> None:
    document = _rule()
    document.update({"rule": {"pattern": "never_present"}, "occurs": {"eq": 0}})
    write_rules(occurs_project, [document])
    runner = make_runner(occurs_project)
    assert runner.run()["summary"]["findings"] == 1
    write_rules(occurs_project, [])

    assert runner.run()["summary"]["findings"] == 0


def test_reuse_compares_native_mappings_instead_of_yaml_bytes(occurs_project: Path) -> None:
    write_rules(occurs_project, [_rule()])
    runner = make_runner(occurs_project)
    runner.run()
    for path in _snapshot(occurs_project):
        documents = list(yaml.safe_load_all(path.read_text(encoding="utf-8")))
        path.write_text("# equivalent native YAML\n" + yaml.safe_dump_all(documents, sort_keys=True), encoding="utf-8")
    generated = _snapshot(occurs_project)
    runner.config = replace(runner.config, no_rules_gen=True)

    assert runner.run()["summary"]["findings"] == 3
    assert _snapshot(occurs_project) == generated


@pytest.mark.parametrize("scan", [False, True], ids=["common", "scan"])
def test_language_variants_keep_independent_zero_conditions(occurs_project: Path, scan: bool) -> None:
    write_rules(occurs_project, [{
        "id": "expanded", "languages": ["JavaScript", "Python"],
        "rule": {"pattern": "never_present($A)"}, "occurs": {"eq": 0},
    }], scan=scan)
    runner = make_runner(occurs_project)

    for reuse in (False, True):
        runner.config = replace(runner.config, no_rules_gen=reuse)
        report = runner.run()
        assert [finding["rule_id"] for finding in report["findings"]] == ["expanded-js", "expanded-py"]
        assert all(finding["location"] is None for finding in report["findings"])


@pytest.mark.parametrize(("expression", "filename", "expected"), [
    ("^expanded$", None, ["expanded-js", "expanded-py"]),
    ("^expanded-py$", None, ["expanded-py"]),
    ("^expanded-py$", r"^cases\.yml$", ["expanded-py"]),
    ("^expanded-py$", r"^other\.yml$", []),
    ("^absent-rule$", None, []),
])
def test_ast_language_variant_filter_survives_cache_reuse(
    occurs_project: Path, expression: str, filename: str | None, expected: list[str],
) -> None:
    write_rules(occurs_project, [{
        "id": "expanded", "languages": ["JavaScript", "Python"],
        "rule": {"pattern": "never_present($A)"}, "occurs": {"eq": 0},
    }])
    runner = make_runner(occurs_project)
    runner.config = replace(
        runner.config, rule_filter_ids=[re.compile(expression)],
        rule_filter_files=[re.compile(filename)] if filename else [],
    )

    for reuse in (False, True):
        runner.config = replace(runner.config, no_rules_gen=reuse)
        report = runner.run()
        assert report["filters_hint"] == {"rules": len(expected)}
        assert [finding["rule_id"] for finding in report["findings"]] == expected


def test_selected_generated_component_id_still_requires_apply(occurs_project: Path) -> None:
    install_ast_sources(occurs_project)
    write_rules(occurs_project, [{
        "id": "component", "component": True, "languages": ["JavaScript", "Python"],
        "rule": {"pattern": "never_present($A)"}, "occurs": {"eq": 0},
        "message": "Selected component",
    }])
    runner = make_runner(occurs_project, annotations=True)
    runner.config = replace(runner.config, rule_filter_ids=[re.compile("^component-js$")])
    assert runner.run()["findings"] == []

    source = occurs_project / "source" / "calls.js"
    source.write_text(
        "// @apply: component\n// @todo: Unrelated message\n"
        + source.read_text(encoding="utf-8"), encoding="utf-8",
    )
    report = runner.run()
    assert report["filters_hint"] == {"rules": 1}
    assert [finding["rule_id"] for finding in report["findings"]] == ["component-js"]


@pytest.mark.parametrize("selection", ["yaml", "comment"])
def test_reused_components_use_current_conditions(occurs_project: Path, selection: str) -> None:
    install_ast_sources(occurs_project)
    path = install_ast_rules(occurs_project, "components.yml")
    if selection == "yaml":
        install_ast_rules(occurs_project, "apply.yml", scan=True)
    else:
        source = occurs_project / "source" / "calls.js"
        source.write_text(
            '// @apply: cmp-positive\n// @apply: cmp-zero\n// @apply: cmp-rejected\n'
            + source.read_text(encoding="utf-8"), encoding="utf-8",
        )
    assert make_runner(occurs_project, annotations=True).run()["summary"]["findings"] == 4
    generated = _snapshot(occurs_project)
    documents = list(yaml.safe_load_all(path.read_text(encoding="utf-8")))
    documents[0]["occurs"] = {"eq": 0}
    path.write_text(yaml.safe_dump_all(documents), encoding="utf-8")
    runner = make_runner(occurs_project, annotations=True)
    runner.config = replace(runner.config, no_rules_gen=True)

    report = runner.run()

    assert [finding["rule_id"] for finding in report["findings"]] == ["cmp-zero"]
    assert report["findings"][0]["location"] is None
    assert _snapshot(occurs_project) == generated


def test_reuse_keeps_original_zero_result_order(occurs_project: Path) -> None:
    documents = [{**_rule(), "id": name, "rule": {"pattern": "never_present"}, "occurs": {"eq": 0}} for name in ("z", "a")]
    path = write_rules(occurs_project, documents)
    runner = make_runner(occurs_project)
    runner.run()
    cached = occurs_project / ".gen" / path.name
    native = list(yaml.safe_load_all(cached.read_text(encoding="utf-8")))
    cached.write_text(yaml.safe_dump_all(list(reversed(native))), encoding="utf-8")
    runner.config = replace(runner.config, no_rules_gen=True)

    assert [finding["rule_id"] for finding in runner.run()["findings"]] == ["z", "a"]


def test_empty_reuse_does_not_create_output(tmp_path: Path) -> None:
    generator = make_generator(RuleFileLoader(), make_converter(tmp_path), tmp_path / ".gen")

    assert generator.prepare_rules([], reuse=True) == []
    assert generator.executable_entries == ()
    assert not generator.output_path.exists()


def test_scan_conversion_failure_does_not_write_common_batch(tmp_path: Path) -> None:
    common = RuleFile(False, True, tmp_path / "common.yml", tmp_path, None)
    scan = RuleFile(True, True, tmp_path / "scan.yml", tmp_path, tmp_path)
    groups = [
        RuleGroup(common, [RuleEntry({"id": "common", "language": "JavaScript", "rule": {"pattern": "a"}})]),
        RuleGroup(scan, [RuleEntry({"id": "broken", "rule": {"pattern": "b"}})]),
    ]
    generator = make_generator(RuleFileLoader(), make_converter(tmp_path), tmp_path / ".gen")

    with pytest.raises(RuleGenerationError, match="scan.yml"):
        generator.prepare_rules(groups)
    assert generator.executable_entries == ()
    assert not generator.output_path.exists()



@pytest.mark.parametrize("legacy_path", [False, True])
def test_native_path_contract_is_shared_by_generation_and_reuse(tmp_path, legacy_path):
    # Request: native-only alternatives and cache consistency -> Test: one serialized shape, canonical entries intact.
    source = RuleEntry({
        "id": "selected", "language": "JavaScript", "rule": {"pattern": "emit($A)"},
        "files": ["./src/**"], "ignores": ["./src/generated/**"], "occurs": {"eq": 0},
    })
    file = RuleFile(False, True, tmp_path / "rules.yml", tmp_path, None)
    groups = [RuleGroup(file, [source])]
    generator = make_generator(RuleFileLoader(), make_converter(tmp_path), tmp_path / ".gen", legacy_path=legacy_path)
    paths = generator.prepare_rules(groups)
    document = next(yaml.safe_load_all(paths[0].read_text()))
    assert document["files"] == (["src/**", "./src/**"] if legacy_path else ["src/**"])
    assert document["ignores"] == (["src/generated/**", "./src/generated/**"] if legacy_path else ["src/generated/**"])
    assert len(paths) == 1
    assert generator.executable_entries[0].data["files"] == ["src/**"]
    assert generator.executable_entries[0].data["ignores"] == ["src/generated/**"]
    assert generator.executable_entries[0].occurs == source.occurs
    assert source.data["files"] == ["./src/**"]
    snapshot = _snapshot(tmp_path)

    assert generator.prepare_rules(groups, reuse=True) == paths
    assert _snapshot(tmp_path) == snapshot

    incompatible = make_generator(RuleFileLoader(), make_converter(tmp_path), tmp_path / ".gen", legacy_path=not legacy_path)
    with pytest.raises(RuleGenerationError, match="[Rr]egenerate"):
        incompatible.prepare_rules(groups, reuse=True)
    assert _snapshot(tmp_path) == snapshot
    incompatible.prepare_rules(groups)
    regenerated = next(yaml.safe_load_all(paths[0].read_text()))
    assert regenerated["files"] == (["src/**"] if legacy_path else ["src/**", "./src/**"])
