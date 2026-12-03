"""Tests for grouped Text Search results (step 4.2) and FileSelector.select_files (D3).

Run: python -m pytest tests/annotation/test_4_2_string_result_grouping.py -q
Select cases: python -m pytest tests/annotation/test_4_2_string_result_grouping.py -q -k scope
"""

from pathlib import Path

import pytest

from sagrep.string_search import PathSpec, SearchRule, StringSearcher
from sagrep.string_search.preparation import FileSelector


def test_results_are_grouped_per_path_spec_and_rule_with_empty_groups_kept(
    tmp_path: Path,
) -> None:
    (tmp_path / "a.py").write_text("PY-CLASS here\n", encoding="utf-8")
    (tmp_path / "b.java").write_text("JAVA-METHOD here\n", encoding="utf-8")
    python_spec = PathSpec(
        path_globs=("*.py",),
        rules=(SearchRule(search_value="PY-CLASS"), SearchRule(search_value="MISSING")),
    )
    java_spec = PathSpec(
        path_globs=("*.java",),
        rules=(SearchRule(search_value="JAVA-"),),
    )

    results = StringSearcher().search([python_spec, java_spec], base_path=tmp_path)

    assert len(results) == 2
    assert [len(group) for group in results] == [2, 1]
    assert len(results[0][0].matches) == 1
    assert results[0][1].matches == ()
    assert len(results[1][0].matches) == 1


@pytest.mark.parametrize(
    ("files", "directories", "globs", "expected"),
    [
        pytest.param(("b.py", "a.py", "c.txt"), (), ("*.py",), ("a.py", "b.py"), id="sorted"),
        pytest.param(("sub/x.js",), ("sub/nested",), ("sub/*",), ("sub/x.js",), id="skips-directories"),
        pytest.param(("a.py",), (), ("*.py", "a.*"), ("a.py",), id="deduplicates"),
    ],
)
def test_select_files_resolves_sorts_and_deduplicates_files(
    tmp_path: Path, files: tuple[str, ...], directories: tuple[str, ...],
    globs: tuple[str, ...], expected: tuple[str, ...],
) -> None:
    for directory in directories:
        (tmp_path / directory).mkdir(parents=True, exist_ok=True)
    for file_name in files:
        path = tmp_path / file_name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("", encoding="utf-8")

    paths = FileSelector().select_files(globs, tmp_path)

    assert paths == [str((tmp_path / name).resolve()) for name in expected]
