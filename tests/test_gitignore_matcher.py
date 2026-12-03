"""Protect Gitignore behavior while optimizing file selection.

Run: python -m pytest tests/test_gitignore_matcher.py -q
Select cases: python -m pytest tests/test_gitignore_matcher.py -q -k nested
"""

from pathlib import Path

import pytest

from sagrep.string_search import PathSpec, SearchRule, StringSearcher
from sagrep.string_search.gitignore import GitIgnoreMatcher


@pytest.mark.parametrize(
    ("rules", "name", "ignored"),
    [
        ("", "source.txt", False),
        ("*.txt\n", "source.txt", True),
        ("*.txt\n!source.txt\n", "source.txt", False),
        ("!source.txt\n*.txt\n", "source.txt", True),
        ("/source.txt\n", "nested/source.txt", False),
        ("/source.txt\n", "source.txt", True),
        ("build/\n", "build/source.txt", True),
        ("build/\n!build/source.txt\n", "build/source.txt", True),
        ("build/\n", "build", False),
        ("**/generated/*.txt\n", "nested/generated/source.txt", True),
        ("# comment\n\\#source.txt\n", "#source.txt", True),
        ("*.txt\n", "nested/source.py", False),
    ],
)
def test_gitignore_patterns(tmp_path: Path, rules: str, name: str, ignored: bool) -> None:
    (tmp_path / ".git").mkdir()
    (tmp_path / ".gitignore").write_text(rules, encoding="utf-8")
    source = tmp_path / name
    source.parent.mkdir(parents=True, exist_ok=True)
    source.write_text("needle", encoding="utf-8")

    assert GitIgnoreMatcher().is_ignored(str(source)) is ignored


def test_nested_rules_preserve_ancestor_fallback(tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()
    (tmp_path / ".gitignore").write_text("*.txt\n", encoding="utf-8")
    nested = tmp_path / "nested/deeper"
    nested.mkdir(parents=True)
    (nested.parent / ".gitignore").write_text("!keep.txt\n", encoding="utf-8")
    (nested / ".gitignore").write_text("keep.txt\n!other.txt\n", encoding="utf-8")
    matcher = GitIgnoreMatcher()

    for name, ignored in (("keep.txt", True), ("other.txt", False), ("fallback.txt", True)):
        source = nested / name
        source.write_text("needle", encoding="utf-8")
        assert matcher.is_ignored(str(source)) is ignored


def test_nested_rules_cannot_restore_ignored_parent(tmp_path: Path) -> None:
    (tmp_path / ".gitignore").write_text("build/\n", encoding="utf-8")
    build = tmp_path / "build"
    build.mkdir()
    (build / ".gitignore").write_text("!source.txt\n", encoding="utf-8")

    assert GitIgnoreMatcher().is_ignored(str(build / "source.txt")) is True


@pytest.mark.parametrize("git_file", [False, True])
def test_repository_boundary(tmp_path: Path, git_file: bool) -> None:
    (tmp_path / ".gitignore").write_text("*.txt\n", encoding="utf-8")
    repository = tmp_path / "repository"
    repository.mkdir()
    if git_file:
        (repository / ".git").write_text("gitdir: elsewhere\n", encoding="utf-8")
    else:
        (repository / ".git").mkdir()

    assert GitIgnoreMatcher().is_ignored(str(repository / "source.txt")) is False


def test_sibling_rules_are_isolated(tmp_path: Path) -> None:
    matcher = GitIgnoreMatcher()
    for directory, ignored in (("first", True), ("second", False)):
        root = tmp_path / directory
        root.mkdir()
        if ignored:
            (root / ".gitignore").write_text("*.txt\n", encoding="utf-8")
        assert matcher.is_ignored(str(root / "source.txt")) is ignored


def test_new_search_reloads_rules(tmp_path: Path) -> None:
    (tmp_path / "source.txt").write_text("needle", encoding="utf-8")
    specs = [PathSpec(("*.txt",), (SearchRule("needle"),))]
    searcher = StringSearcher()
    assert len(searcher.search(specs, tmp_path)[0][0].matches) == 1

    (tmp_path / ".gitignore").write_text("*.txt\n", encoding="utf-8")

    assert searcher.search(specs, tmp_path)[0][0].matches == ()
    assert len(StringSearcher(use_gitignore=False).search(specs, tmp_path)[0][0].matches) == 1
