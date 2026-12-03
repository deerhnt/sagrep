"""Check Gitignore patterns through StringSearcher's public file-search API.

Run: python -m pytest tests/test_string_search_gitignore.py -q
Select cases: python -m pytest tests/test_string_search_gitignore.py -q -k nested
"""

from pathlib import Path

import pytest

from sagrep.string_search import PathSpec, SearchRule, StringSearcher


SOURCE_FILES = (
    "#draft.txt", "build/generated.txt", "keep.txt", "nested/keep.txt",
    "nested/private.txt", "notes.log", "root.txt", "scratch1.txt",
)


def _write_sources(root: Path, ignore_files: dict[str, str]) -> None:
    """Create matching files and directory-scoped ignore rules in an isolated repository."""
    (root / ".git").mkdir()
    for name in SOURCE_FILES:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("needle", encoding="utf-8")
    for name, rules in ignore_files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(rules, encoding="utf-8")


@pytest.mark.parametrize("use_gitignore", [True, False], ids=["enabled", "disabled"])
@pytest.mark.parametrize(
    ("ignore_files", "excluded"),
    [
        ({}, ()),
        ({".gitignore": "*.txt\n"}, tuple(name for name in SOURCE_FILES if name.endswith(".txt"))),
        ({".gitignore": "*.txt\n!keep.txt\n"},
         ("#draft.txt", "build/generated.txt", "nested/private.txt", "root.txt", "scratch1.txt")),
        ({".gitignore": "/root.txt\n"}, ("root.txt",)),
        ({".gitignore": "build/\n"}, ("build/generated.txt",)),
        ({".gitignore": "build/\n!build/generated.txt\n"}, ("build/generated.txt",)),
        ({".gitignore": "*.txt\n", "nested/.gitignore": "!keep.txt\n"},
         ("#draft.txt", "build/generated.txt", "keep.txt", "nested/private.txt", "root.txt", "scratch1.txt")),
        ({".gitignore": "*.txt\n", "nested/.gitignore": "*.log\n"},
         tuple(name for name in SOURCE_FILES if name.endswith(".txt"))),
        ({"nested/.gitignore": "/private.txt\n"}, ("nested/private.txt",)),
        ({".gitignore": "**/private.txt\n"}, ("nested/private.txt",)),
        ({".gitignore": "scratch[0-9].txt\n"}, ("scratch1.txt",)),
        ({".gitignore": "# comment\n\\#draft.txt\n"}, ("#draft.txt",)),
    ],
    ids=[
        "missing-rules", "wildcard", "negation", "anchored", "directory", "ignored-parent",
        "nested-negation", "nested-fallback", "nested-anchor", "double-star", "character-class", "escaped-comment",
    ],
)
def test_public_search_gitignore_patterns(
    tmp_path: Path, ignore_files: dict[str, str], excluded: tuple[str, ...], use_gitignore: bool,
) -> None:
    _write_sources(tmp_path, ignore_files)
    rules = (SearchRule("needle"), SearchRule("missing"))
    specs = [PathSpec(("**/*.txt", "*.log", "keep.txt"), rules)]

    results = StringSearcher(use_gitignore=use_gitignore).search(specs, tmp_path)

    expected = [
        str((tmp_path / name).resolve()) for name in sorted(SOURCE_FILES)
        if not use_gitignore or name not in excluded
    ]
    assert [match.source_path for match in results[0][0].matches] == expected
    assert results[0][0].rule is rules[0]
    assert results[0][1].rule is rules[1]
    assert results[0][1].matches == ()


def test_public_search_enables_gitignore_by_default(tmp_path: Path) -> None:
    _write_sources(tmp_path, {".gitignore": "*.txt\n"})

    results = StringSearcher().search([PathSpec(("**/*.txt",), (SearchRule("needle"),))], tmp_path)

    assert results[0][0].matches == ()


@pytest.mark.parametrize("use_gitignore", [True, False])
@pytest.mark.parametrize("absolute", [True, False])
def test_explicit_file_globs_obey_gitignore(tmp_path: Path, absolute: bool, use_gitignore: bool) -> None:
    _write_sources(tmp_path, {".gitignore": "keep.txt\n"})
    glob = str(tmp_path / "keep.txt") if absolute else "keep.txt"

    results = StringSearcher(use_gitignore=use_gitignore).search(
        [PathSpec((glob,), (SearchRule("needle"),))], tmp_path,
    )

    assert len(results[0][0].matches) == (0 if use_gitignore else 1)


def test_in_memory_search_skips_gitignore_checks(tmp_path: Path) -> None:
    _write_sources(tmp_path, {".gitignore": "*.txt\n"})

    results = StringSearcher().search_text("needle", str(tmp_path / "keep.txt"), [SearchRule("needle")])

    assert len(results[0].matches) == 1
