"""Verify invocation-local reuse without changing dynamic directive results.

Run: python -m pytest tests/annotation/test_3_2_dynamic_batch_reuse.py -q
Select cases: python -m pytest tests/annotation/test_3_2_dynamic_batch_reuse.py -q -k discovery
"""

from pathlib import Path

import pytest

from sagrep.annotation.matcher import AnnotationMatcher
from sagrep.config_rule import RuleFileLoader, RuleGroupLoader
from sagrep.string_search.preparation import FileSelector
from tests.annotation.yaml_support import make_rule_preparation, prepare_dynamic_inputs, write_rule_file


def test_equivalent_dispatch_scopes_share_discovery_only_within_one_batch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = tmp_path / "a.js"
    source.write_text('const value = "token";', encoding="utf-8")
    rule_file = write_rule_file(tmp_path, ".rules/dynamic.yml", "---\n".join(
        "dispatch: {language: JavaScript, files: ['*.js'], fire: token}\n"
        for _ in range(20)
    ), scan=True)
    preparation = make_rule_preparation(tmp_path, RuleGroupLoader(RuleFileLoader()))
    original = FileSelector.select_files
    calls: list[tuple[str, ...]] = []

    def select_files(self: FileSelector, globs: tuple[str, ...], base: Path | None) -> list[str]:
        """Count actual filesystem discoveries while preserving real selection."""
        calls.append(globs)
        return original(self, globs, base)

    monkeypatch.setattr(FileSelector, "select_files", select_files)
    first = preparation.prepare([rule_file], ()).dynamic_inputs
    assert len(first) == 20
    assert len({plan.identity for plan in first}) == 20
    assert all(plan.target_files == (source.resolve(),) for plan in first)
    assert len(calls) == 1

    source.unlink()
    replacement = tmp_path / "b.js"
    replacement.write_text('const value = "token";', encoding="utf-8")
    second = preparation.prepare([rule_file], ()).dynamic_inputs
    assert all(plan.target_files == (replacement.resolve(),) for plan in second)
    assert len(calls) == 2


def test_different_dispatch_scopes_remain_separate(tmp_path: Path) -> None:
    a = tmp_path / "a.js"
    b = tmp_path / "b.js"
    for path in (a, b):
        path.write_text('const value = "token";', encoding="utf-8")
    rule_file = write_rule_file(tmp_path, ".rules/dynamic.yml",
        "dispatch: {language: JavaScript, files: [a.js], fire: token}\n---\n"
        "dispatch: {language: JavaScript, files: [b.js], fire: token}\n", scan=True)
    preparation = make_rule_preparation(tmp_path, RuleGroupLoader(RuleFileLoader()))
    plans = preparation.prepare([rule_file], ()).dynamic_inputs
    assert [plan.target_files for plan in plans] == [(a.resolve(),), (b.resolve(),)]


def test_equal_raw_scopes_use_each_rule_files_base_coordinate(tmp_path: Path) -> None:
    rule_files = []
    sources = []
    for directory in ("first", "second"):
        base = tmp_path / directory
        base.mkdir()
        source = base / "source.js"
        source.write_text('const value = "token";', encoding="utf-8")
        sources.append(source.resolve())
        rule_files.append(write_rule_file(tmp_path, f"{directory}/.rules/dynamic.yml",
            "dispatch: {language: JavaScript, files: ['./*.js'], fire: token}\n",
            scan=True, base=base))
    preparation = make_rule_preparation(tmp_path, RuleGroupLoader(RuleFileLoader()))
    plans = preparation.prepare(rule_files, ()).dynamic_inputs
    assert [plan.target_files for plan in plans] == [(path,) for path in sources]


def test_reused_scope_does_not_skip_directive_validation(tmp_path: Path) -> None:
    rule_file = write_rule_file(tmp_path, ".rules/dynamic.yml",
        "dispatch: {language: JavaScript, files: ['*.js'], fire: token}\n---\n"
        "dispatch: {language: JavaScript, files: ['*.js'], 'fire(regex)': '['}\n", scan=True)
    preparation = make_rule_preparation(tmp_path, RuleGroupLoader(RuleFileLoader()))
    with pytest.raises(ValueError, match=r"dynamic.yml document 2"):
        preparation.prepare([rule_file], ())


def test_matching_resolves_unique_targets_without_repeating_work_per_directive(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    sources = tuple(tmp_path / f"source_{i}.js" for i in range(10))
    for path in sources:
        path.write_text('const value = "token";', encoding="utf-8")
    plans = tuple(prepare_dynamic_inputs(tmp_path, "---\n".join(
        "dispatch: {language: JavaScript, files: ['*.js'], fire: token}\n"
        for _ in range(20)
    )))
    source_set = set(sources)
    original = Path.resolve
    calls: list[Path] = []

    def resolve(path: Path, strict: bool = False) -> Path:
        """Observe real canonicalization only for the selected source files."""
        if path in source_set:
            calls.append(path)
        return original(path, strict=strict)

    monkeypatch.setattr(Path, "resolve", resolve)
    results = AnnotationMatcher().search_batch(plans, (), (tmp_path,))
    assert len(results) == 20
    assert all(tuple(path for path, _ in result.matches) == sources for result in results)
    assert len({result.source_location for result in results}) == 20
    assert len(calls) <= 4 * len(sources)
