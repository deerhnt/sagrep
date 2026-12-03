"""python -m pytest tests/annotation/test_4_1_string_search_execution.py -q

Run: python -m pytest tests/annotation/test_4_1_string_search_execution.py -q
Select cases: python -m pytest tests/annotation/test_4_1_string_search_execution.py -q -k scope
"""

import builtins
from importlib import import_module
from pathlib import Path
from threading import Barrier, get_ident

import pytest
import regex

from sagrep.string_search import (
    PathSpec,
    SearchMatch,
    SearchResult,
    SearchResults,
    SearchRule,
    StringSearcher,
)


def _path_spec(path_globs: tuple[str, ...], *rules: SearchRule) -> PathSpec:
    return PathSpec(path_globs=path_globs, rules=rules)


@pytest.mark.parametrize(
    ("name", "message"),
    [
        pytest.param("StringSearcher", "Text Search must expose its reusable search service", id="searcher"),
        pytest.param("SearchRule", "Text Search must expose normalized search conditions", id="rule"),
        pytest.param("PathSpec", "Text Search must expose path selection specifications", id="path-spec"),
        pytest.param("SearchResults", "Text Search must expose its result collection", id="results"),
    ],
)
def test_string_search_package_exposes_public_types(name: str, message: str) -> None:
    search_module = import_module("sagrep.string_search")

    assert hasattr(search_module, name), message


def test_sagrep_package_exposes_string_searcher() -> None:
    sagrep_module = import_module("sagrep")

    assert sagrep_module.StringSearcher is StringSearcher


def test_search_results_stores_groups_in_a_list() -> None:
    result = SearchResult(
        SearchRule(search_value="needle"),
        (),
    )

    results = SearchResults([result])

    assert isinstance(results.results, list)
    assert results.results == [result]
    assert SearchResults().results == []


def test_search_results_counts_groups_and_matches() -> None:
    first_rule = SearchRule(search_value="first")
    empty_rule = SearchRule(search_value="empty")
    last_rule = SearchRule(search_value="last")
    matches = (
        SearchMatch("first", "a.txt", 0, 5, 1, 1),
        SearchMatch("first", "a.txt", 6, 11, 1, 7),
        SearchMatch("last", "b.txt", 0, 4, 1, 1),
    )
    results = SearchResults(
        [
            SearchResult(first_rule, matches[:2]),
            SearchResult(empty_rule, ()),
            SearchResult(last_rule, matches[2:]),
        ]
    )

    assert results.count_results() == 2
    assert results.count_matches() == 3


def test_search_results_exists_only_when_matches_exist() -> None:
    rule = SearchRule(search_value="needle")
    match = SearchMatch("needle", "source.txt", 0, 6, 1, 1)

    assert SearchResults().exists() is False
    assert SearchResults(
        [SearchResult(rule, ())]
    ).exists() is False
    assert SearchResults(
        [SearchResult(rule, (match,))]
    ).exists() is True


def test_search_results_finds_first_group_by_rule_id() -> None:
    first_rule = SearchRule(search_value="first", rule_id="shared")
    other_rule = SearchRule(search_value="other", rule_id="other")
    second_rule = SearchRule(search_value="second", rule_id="shared")
    first_match = SearchMatch("first", "a.txt", 0, 5, 1, 1)
    second_match = SearchMatch("second", "b.txt", 0, 6, 1, 1)
    first_result = SearchResult(first_rule, (first_match,))
    other_result = SearchResult(other_rule, ())
    second_result = SearchResult(second_rule, (second_match,))
    results = SearchResults([first_result, other_result, second_result])

    assert results.find_by_rule_id("shared") is first_result
    assert results.find_by_rule_id("missing") is None


def test_search_results_finds_first_group_by_rule_value() -> None:
    rule = SearchRule(search_value="needle", rule_id="rule-a")
    equivalent_rule = SearchRule(search_value="needle", rule_id="rule-a")
    other_rule = SearchRule(search_value="needle", rule_id="rule-b")
    first_result = SearchResult(rule, ())
    second_result = SearchResult(equivalent_rule, ())
    other_result = SearchResult(other_rule, ())
    results = SearchResults([first_result, other_result, second_result])

    assert results.find_by_rule(equivalent_rule) is first_result
    assert results.find_by_rule(SearchRule(search_value="missing")) is None


def test_file_search_resolves_relative_glob_from_base_path(
    tmp_path: Path,
) -> None:
    base_path = tmp_path / "project"
    target_path = base_path / "src" / "target.txt"
    other_path = tmp_path / "other" / "src" / "target.txt"
    target_path.parent.mkdir(parents=True)
    other_path.parent.mkdir(parents=True)
    target_path.write_text("needle", encoding="utf-8")
    other_path.write_text("decoy", encoding="utf-8")
    rule = SearchRule(search_value="needle")
    path_spec = _path_spec(("src/target.txt",), rule)

    results = StringSearcher(max_workers=2).search(
        [path_spec], base_path=base_path
    )

    assert len(results) == 1
    assert results[0][0].rule == rule
    assert [match.matched_text for match in results[0][0].matches] == ["needle"]
    assert [match.source_path for match in results[0][0].matches] == [
        str(target_path.resolve())
    ]


def test_file_search_resolves_relative_base_path_from_current_directory(
    tmp_path: Path,
    monkeypatch,
) -> None:
    target_path = tmp_path / "project" / "src" / "target.txt"
    target_path.parent.mkdir(parents=True)
    target_path.write_text("needle", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    rule = SearchRule(search_value="needle")
    path_spec = _path_spec(("src/target.txt",), rule)

    results = StringSearcher().search([path_spec], base_path=Path("project"))

    assert [match.source_path for match in results[0][0].matches] == [
        str(target_path.resolve())
    ]


@pytest.mark.parametrize(
    ("files", "glob", "expected"),
    [
        pytest.param(
            ("nested/a.txt", "nested/b.txt", "nested/c.txt"),
            "**/[ab].txt",
            ("nested/a.txt", "nested/b.txt"),
            id="recursive-character-class",
        ),
        pytest.param(
            ("a.txt", "nested/b.txt"),
            "**/*.txt",
            ("a.txt", "nested/b.txt"),
            id="recursive-base-and-nested",
        ),
        pytest.param(
            ("a.txt", "ab.txt"),
            "?.txt",
            ("a.txt",),
            id="single-character-wildcard",
        ),
        pytest.param(
            ("directory/target.txt",),
            "directory",
            (),
            id="ignores-matched-directory",
        ),
        pytest.param(
            ("[broken.txt",),
            "[broken.txt",
            ("[broken.txt",),
            id="unclosed-character-class",
        ),
    ],
)
def test_file_search_glob_matching(
    tmp_path: Path, files: tuple[str, ...], glob: str, expected: tuple[str, ...],
) -> None:
    for relative in files:
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("needle", encoding="utf-8")
    path_spec = _path_spec((glob,), SearchRule(search_value="needle"))

    results = StringSearcher().search([path_spec], base_path=tmp_path)

    assert [match.source_path for match in results[0][0].matches] == [
        str((tmp_path / relative).resolve()) for relative in expected
    ]


def test_file_search_preserves_offsets_for_invalid_utf8_bytes(
    tmp_path: Path,
) -> None:
    source_path = tmp_path / "source.bin"
    source_path.write_bytes(b"\xffneedle")
    rule = SearchRule(search_value="needle")
    path_spec = _path_spec(("source.bin",), rule)

    results = StringSearcher().search([path_spec], base_path=tmp_path)

    match = results[0][0].matches[0]
    assert (match.start_byte, match.end_byte) == (1, 7)
    assert (match.line_number, match.column_number) == (1, 2)


def test_file_search_raises_when_relative_base_path_does_not_exist(
    tmp_path: Path,
) -> None:
    rule = SearchRule(search_value="needle")
    path_spec = _path_spec(("source.txt",), rule)

    with pytest.raises(FileNotFoundError, match="base_path does not exist"):
        StringSearcher().search([path_spec], base_path=tmp_path / "missing")


def test_file_search_raises_when_base_path_is_not_a_directory(
    tmp_path: Path,
) -> None:
    base_path = tmp_path / "base.txt"
    base_path.write_text("not a directory", encoding="utf-8")
    rule = SearchRule(search_value="needle")
    path_spec = _path_spec(("source.txt",), rule)

    with pytest.raises(NotADirectoryError, match="base_path is not a directory"):
        StringSearcher().search([path_spec], base_path=base_path)


def test_file_search_propagates_file_read_errors(
    tmp_path: Path,
    monkeypatch,
) -> None:
    source_path = tmp_path / "source.txt"
    source_path.write_text("needle", encoding="utf-8")
    original_open = builtins.open

    def raise_read_error(path: str, *args, **kwargs):
        if Path(path).resolve() == source_path.resolve():
            raise PermissionError("access denied")
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", raise_read_error)
    rule = SearchRule(search_value="needle")
    path_spec = _path_spec(("source.txt",), rule)

    with pytest.raises(PermissionError, match="access denied"):
        StringSearcher().search([path_spec], base_path=tmp_path)


def test_file_search_returns_no_groups_when_there_are_no_rules(
    tmp_path: Path,
) -> None:
    results = StringSearcher().search([], base_path=tmp_path / "missing")

    assert results == ()


def test_path_spec_requires_at_least_one_glob() -> None:
    rule = SearchRule(search_value="needle")

    with pytest.raises(ValueError, match="at least one path glob"):
        PathSpec(path_globs=(), rules=(rule,))


def test_searcher_rejects_nonpositive_worker_count() -> None:
    with pytest.raises(ValueError, match="max_workers must be positive"):
        StringSearcher(max_workers=0)


def test_file_search_does_not_prefix_base_path_to_absolute_globs(
    tmp_path: Path,
) -> None:
    target_path = tmp_path / "target.txt"
    different_base = tmp_path / "different-base"
    target_path.write_text("needle", encoding="utf-8")
    different_base.mkdir()
    rule = SearchRule(search_value="needle")
    path_spec = _path_spec((str(target_path),), rule)

    results = StringSearcher().search([path_spec], base_path=different_base)

    assert [match.source_path for match in results[0][0].matches] == [
        str(target_path.resolve())
    ]


def test_file_search_uses_current_directory_when_base_path_is_omitted(
    tmp_path: Path,
    monkeypatch,
) -> None:
    target_path = tmp_path / "src" / "target.txt"
    target_path.parent.mkdir()
    target_path.write_text("needle", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    rule = SearchRule(search_value="needle")
    path_spec = _path_spec(("src/target.txt",), rule)

    results = StringSearcher().search([path_spec])

    assert [match.source_path for match in results[0][0].matches] == [
        str(target_path.resolve())
    ]


def test_file_search_reads_shared_file_once_for_multiple_rules(
    tmp_path: Path,
    monkeypatch,
) -> None:
    source_path = tmp_path / "source.txt"
    source_path.write_text("alpha beta alpha", encoding="utf-8")
    read_paths: list[Path] = []
    original_open = builtins.open

    def track_open(path: str, *args, **kwargs):
        if Path(path).resolve() == source_path.resolve():
            read_paths.append(Path(path))
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", track_open)
    path_spec = _path_spec(
        ("source.txt",),
        SearchRule(search_value="alpha"),
        SearchRule(search_value="beta"),
    )

    results = StringSearcher(max_workers=2).search([path_spec], base_path=tmp_path)

    assert len(read_paths) == 1
    assert [
        [match.matched_text for match in result.matches]
        for result in results[0]
    ] == [
        ["alpha", "alpha"],
        ["beta"],
    ]


def test_search_text_resolves_line_breaks_for_all_rules() -> None:
    text = "alpha\nbeta\ngamma"
    rules = [
        SearchRule(search_value="alpha"),
        SearchRule(search_value="beta"),
        SearchRule(search_value="gamma"),
    ]

    results = StringSearcher().search_text(text, "memory.txt", rules)

    assert [
        (match.matched_text, match.line_number, match.column_number)
        for result in results
        for match in result.matches
    ] == [
        ("alpha", 1, 1),
        ("beta", 2, 1),
        ("gamma", 3, 1),
    ]


def test_file_search_runs_independent_jobs_on_worker_threads(
    tmp_path: Path,
    monkeypatch,
) -> None:
    source_paths = {tmp_path / "first.txt", tmp_path / "second.txt"}
    for source_path in source_paths:
        source_path.write_text("needle", encoding="utf-8")

    barrier = Barrier(2)
    worker_ids: set[int] = set()
    original_read_bytes = Path.read_bytes

    original_open = builtins.open

    def synchronized_open(path: str, *args, **kwargs):
        if Path(path).resolve() in source_paths:
            worker_ids.add(get_ident())
            barrier.wait(timeout=2)
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", synchronized_open)
    rule = SearchRule(search_value="needle")
    path_spec = _path_spec(("*.txt",), rule)

    results = StringSearcher(max_workers=2).search(
        [path_spec], base_path=tmp_path
    )

    assert len(results[0][0].matches) == 2
    assert len(worker_ids) == 2
    assert get_ident() not in worker_ids


def test_file_search_runs_inline_with_one_worker(
    tmp_path: Path,
    monkeypatch,
) -> None:
    source_path = tmp_path / "source.txt"
    source_path.write_text("needle", encoding="utf-8")
    caller_thread_id = get_ident()
    read_thread_ids: list[int] = []
    original_open = builtins.open

    def track_open(path: str, *args, **kwargs):
        if Path(path).resolve() == source_path.resolve():
            read_thread_ids.append(get_ident())
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", track_open)
    rule = SearchRule(search_value="needle")
    path_spec = _path_spec(("source.txt",), rule)

    results = StringSearcher(max_workers=1).search([path_spec], base_path=tmp_path)

    assert len(results[0][0].matches) == 1
    assert len(read_thread_ids) == 1
    assert read_thread_ids[0] == caller_thread_id


@pytest.mark.parametrize(
    ("text", "expected_bytes", "expected_position"),
    [
        pytest.param("αx\r\nneedle\n", (5, 11), (2, 1), id="utf8-crlf"),
        pytest.param("aé€😀needle", (10, 16), (1, 5), id="multibyte-characters"),
        pytest.param("first\rneedle", (6, 12), (2, 1), id="lone-carriage-return"),
    ],
)
def test_search_text_reports_byte_and_line_positions(
    text: str, expected_bytes: tuple[int, int], expected_position: tuple[int, int],
) -> None:
    results = StringSearcher().search_text(text, "memory.txt", [SearchRule(search_value="needle")])

    assert len(results) == 1
    match = results[0].matches[0]
    assert match.matched_text == "needle"
    assert match.source_path == "memory.txt"
    assert (match.start_byte, match.end_byte) == expected_bytes
    assert (match.line_number, match.column_number) == expected_position


def test_search_text_supports_literal_regex_and_regex_flags() -> None:
    text = "a.b axb\nALPHA\nbeta\nx\ny"
    rules = [
        SearchRule(search_value="a.b"),
        SearchRule(search_value="a.b", is_regex=True),
        SearchRule(
            search_value="alpha",
            is_regex=True,
            regex_flags="i",
        ),
        SearchRule(
            search_value="^beta$",
            is_regex=True,
            regex_flags="m",
        ),
        SearchRule(
            search_value="x.y",
            is_regex=True,
            regex_flags="s",
        ),
    ]

    results = StringSearcher().search_text(text, "memory.txt", rules)

    assert [[match.matched_text for match in result.matches] for result in results] == [
        ["a.b"],
        ["a.b", "axb"],
        ["ALPHA"],
        ["beta"],
        ["x\ny"],
    ]


def test_search_text_is_case_sensitive_by_default() -> None:
    results = StringSearcher().search_text(
        "Needle needle",
        "memory.txt",
        [SearchRule(search_value="needle")],
    )

    assert [match.matched_text for match in results[0].matches] == ["needle"]
    assert [match.start_byte for match in results[0].matches] == [7]


def test_search_results_can_be_filtered_by_rule_id() -> None:
    rules = [
        SearchRule(search_value="alpha", rule_id="rule-a"),
        SearchRule(search_value="beta", rule_id="rule-b"),
        SearchRule(search_value="gamma", rule_id="rule-a"),
    ]

    results = StringSearcher().search_text(
        "alpha beta gamma",
        "memory.txt",
        rules,
    )
    matches = [
        match
        for result in results
        if result.rule.rule_id == "rule-a"
        for match in result.matches
    ]

    assert [match.matched_text for match in matches] == ["alpha", "gamma"]
    assert [match.start_byte for match in matches] == [0, 11]


def test_search_text_uses_non_overlapping_and_zero_width_regex_matches() -> None:
    rules = [
        SearchRule(search_value="aa", is_regex=True),
        SearchRule(search_value="(?=a)", is_regex=True),
    ]

    results = StringSearcher().search_text("aaa", "memory.txt", rules)

    assert [(match.start_byte, match.end_byte) for match in results[0].matches] == [
        (0, 2),
    ]
    assert [(match.start_byte, match.end_byte) for match in results[1].matches] == [
        (0, 0),
        (1, 1),
        (2, 2),
    ]


def test_search_text_propagates_invalid_regular_expression() -> None:
    rule = SearchRule(search_value="(", is_regex=True)

    with pytest.raises(regex.error):
        StringSearcher().search_text("text", "memory.txt", [rule])


def test_search_rule_rejects_unsupported_regex_flags() -> None:
    with pytest.raises(ValueError, match="unsupported regex flags: x"):
        SearchRule(search_value="text", regex_flags="x")


def test_search_rule_rejects_empty_search_value() -> None:
    with pytest.raises(ValueError, match="search_value must not be empty"):
        SearchRule(search_value="")


def test_search_text_normalizes_duplicate_case_insensitive_flags() -> None:
    rule = SearchRule(
        search_value="needle",
        is_regex=True,
        ignore_case=True,
        regex_flags="iim",
    )

    results = StringSearcher().search_text("NEEDLE", "memory.txt", [rule])

    assert rule.regex_flags == "im"
    assert [match.matched_text for match in results[0].matches] == ["NEEDLE"]


def test_file_search_keeps_condition_groups_and_deduplicates_overlapping_globs(
    tmp_path: Path,
) -> None:
    source_directory = tmp_path / "src"
    source_directory.mkdir()
    first_path = source_directory / "a.txt"
    second_path = source_directory / "b.txt"
    outside_path = tmp_path / "outside.txt"
    first_path.write_text("needle needle", encoding="utf-8")
    second_path.write_text("needle", encoding="utf-8")
    outside_path.write_text("needle", encoding="utf-8")
    matching_rule = SearchRule(search_value="needle")
    empty_rule = SearchRule(search_value="needle")
    path_specs = [
        _path_spec(("src/*.txt", "src/a.txt"), matching_rule, matching_rule),
        _path_spec(("missing/*.txt",), empty_rule),
    ]

    results = StringSearcher(max_workers=2).search(
        path_specs,
        base_path=tmp_path,
    )

    assert len(results) == 2
    assert len(results[0]) == 2
    assert results[0][0].rule is matching_rule
    assert results[0][1].rule is matching_rule
    assert results[1][0].rule is empty_rule
    assert [match.source_path for match in results[0][0].matches] == [
        str(first_path.resolve()),
        str(first_path.resolve()),
        str(second_path.resolve()),
    ]
    assert len(results[0][1].matches) == 3
    assert results[1][0].matches == ()

def test_file_search_shares_equal_patterns_without_merging_flag_specific_results(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from sagrep.string_search.matching import RuleCompiler

    source = tmp_path / "source.txt"
    source.write_text("token TOKEN", encoding="utf-8")
    rules = (
        SearchRule("token", rule_id="first"),
        SearchRule("token", rule_id="second"),
        SearchRule("token", ignore_case=True),
        SearchRule("t.ken", is_regex=True),
    )
    compiled: list[tuple[str, bool, bool]] = []
    original = RuleCompiler.compile_rule

    def compile_rule(self: RuleCompiler, rule: SearchRule) -> regex.Pattern[str]:
        compiled.append((rule.search_value, rule.is_regex, rule.ignore_case))
        return original(self, rule)

    monkeypatch.setattr(RuleCompiler, "compile_rule", compile_rule)
    searcher = StringSearcher(max_workers=1)
    specs = [PathSpec(("*.txt",), rules)]
    first = searcher.search(specs, tmp_path)
    source.write_text("missing", encoding="utf-8")
    second = searcher.search(specs, tmp_path)

    expected_compiles = [("token", False, False), ("token", False, True), ("t.ken", True, False)]
    assert compiled == expected_compiles * 2
    assert [len(result.matches) for result in first[0]] == [1, 1, 2, 1]
    assert [result.rule.rule_id for result in first[0]][:2] == ["first", "second"]
    assert all(result.matches == () for result in second[0])


def test_search_text_preserves_covering_lines_for_shared_and_multiline_matches() -> None:
    results = StringSearcher().search_text(
        "α needle\r\nbeta needle\nlast\n", "memory.txt", [
            SearchRule("needle"),
            SearchRule(r"needle\r?\nbeta", is_regex=True),
            SearchRule(r"(?=needle)", is_regex=True),
            SearchRule("last\n"),
        ],
    )

    assert [[match.lines for match in result.matches] for result in results] == [
        ["α needle", "beta needle"],
        ["α needle\r\nbeta needle"],
        ["α needle", "beta needle"],
        ["last"],
    ]
    assert [(match.start_byte, match.end_byte) for match in results[0].matches] == [(3, 9), (16, 22)]
