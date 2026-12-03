"""Compare StringSearcher, ripgrep, and grep on tests/testdata/stringsearch.

Run from the sagrep project root:
    python experiments/benchmark_stringsearch.py
    python experiments/benchmark_stringsearch.py --repeat 3
    python experiments/benchmark_stringsearch.py --repeat 3 --extra-search-terms 50
"""

import argparse
import json
import os
import re
import regex
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from statistics import mean
from time import perf_counter

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIRECTORY = PROJECT_ROOT / "tests" / "testdata" / "stringsearch"
FILE_GLOB = "**/*.txt"

sys.path.insert(0, str(PROJECT_ROOT / "src"))

from sagrep.string_search import PathSpec, SearchRule, StringSearcher

SEARCH_RULES = (
    SearchRule(search_value="needle"),
    SearchRule(search_value="haystack"),
    SearchRule(search_value=r"\bthreads?\b", is_regex=True),
    SearchRule(search_value=r"\bregex(?:es)?\b", is_regex=True),
    SearchRule(search_value=r"\bsearch(?:ing)?\b", is_regex=True),
)


def _build_search_rules(extra_search_term_count: int) -> tuple[SearchRule, ...]:
    extra_rules = tuple(
        SearchRule(search_value=f"__extra_term_{index + 1:06d}__")
        for index in range(extra_search_term_count)
    )

    return SEARCH_RULES + extra_rules


def _find_rule_matches(
    line_text: str,
    search_rules: tuple[SearchRule, ...] = SEARCH_RULES,
) -> list[tuple[SearchRule, regex.Match[str]]]:
    rule_matches = []
    for rule in search_rules:
        pattern = rule.search_value if rule.is_regex else re.escape(rule.search_value)
        rule_matches.extend((rule, match) for match in regex.finditer(pattern, line_text))
    return rule_matches


def count_with_string_searcher(
    search_rules: tuple[SearchRule, ...] = SEARCH_RULES,
) -> tuple[int, float]:
    path_specs = [PathSpec(path_globs=(FILE_GLOB,), rules=search_rules)]
    start_time = perf_counter()
    results = StringSearcher(max_workers=3).search(path_specs, base_path=DATA_DIRECTORY)
    elapsed = perf_counter() - start_time

    return sum(len(result.matches) for spec_results in results for result in spec_results), elapsed


def count_with_rg(
    rg_path: str,
    search_rules: tuple[SearchRule, ...] = SEARCH_RULES,
) -> tuple[int, float]:
    command = [
        rg_path,
        "--json",
        "--color",
        "never",
        "--no-ignore",
        "--column",
        "--glob",
        FILE_GLOB,
    ]
    for rule in search_rules:
        pattern = rule.search_value if rule.is_regex else re.escape(rule.search_value)
        command.extend(["--regexp", pattern])
    command.append(str(DATA_DIRECTORY))
    start_time = perf_counter()

    display_command = subprocess.list2cmdline(command) if os.name == "nt" else shlex.join(command)
    # print(f"Running command: {display_command}")
    # python experiments/benchmark_stringsearch.py
    # rg --json --color never --no-ignore --column --glob **/*.txt --regexp needle --regexp haystack --regexp "\bthreads?\b" --regexp "\bregex(?:es)?\b" --regexp "\bsearch(?:ing)?\b" ./tests/testdata/stringsearch

    completed = subprocess.run(command, capture_output=True, text=True, check=False)

    if completed.returncode not in (0, 1):
        raise RuntimeError(f"rg failed with exit code {completed.returncode}: {completed.stderr.strip()}")

    match_count = 0
    for line in completed.stdout.splitlines():
        event = json.loads(line)
        if event["type"] == "match":
            line_text = event["data"]["lines"]["text"]
            match_count += len(_find_rule_matches(line_text, search_rules))

    elapsed = perf_counter() - start_time

    return match_count, elapsed


def count_with_grep(
    grep_path: str,
    search_rules: tuple[SearchRule, ...] = SEARCH_RULES,
) -> tuple[int, float]:
    patterns = []
    for rule in search_rules:
        pattern = rule.search_value if rule.is_regex else re.escape(rule.search_value)
        if rule.is_regex and pattern.startswith(r"\b") and pattern.endswith(r"\b"):
            pattern = f"(?<![A-Za-z0-9_]){pattern[2:-2]}(?![A-Za-z0-9_])"
        patterns.append(pattern)
    command = [
        grep_path,
        "--recursive",
        "--include=*.txt",
        "--perl-regexp",
        "--only-matching",
        "--no-filename",
        "--color=never",
        "--regexp",
        f"(?:{'|'.join(patterns)})",
        str(DATA_DIRECTORY),
    ]
    start_time = perf_counter()

    completed = subprocess.run(command, capture_output=True, text=True, check=False)
    if completed.returncode not in (0, 1):
        raise RuntimeError(f"grep failed with exit code {completed.returncode}: {completed.stderr.strip()}")

    match_count = len(completed.stdout.splitlines())
    elapsed = perf_counter() - start_time
    return match_count, elapsed


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeat", type=int, default=1, help="number of timed runs (default: 3)")
    parser.add_argument(
        "--extra-search-terms",
        type=int,
        default=0,
        help="number of additional unique literal search terms (default: 0)",
    )
    arguments = parser.parse_args()
    if arguments.repeat < 1:
        parser.error("--repeat must be positive")
    if arguments.extra_search_terms < 0:
        parser.error("--extra-search-terms must not be negative")
    if not DATA_DIRECTORY.is_dir():
        parser.error(f"data directory not found; run generate_stringsearch_data.py first: {DATA_DIRECTORY}")

    search_rules = _build_search_rules(arguments.extra_search_terms)

    rg_path = shutil.which("rg")
    if rg_path is None:
        parser.error("rg was not found on PATH")
    grep_path = shutil.which("grep")
    if grep_path is None:
        parser.error("grep was not found on PATH")

    rg_runs = [count_with_rg(rg_path, search_rules) for _ in range(arguments.repeat)]

    stringsearch_runs = [
        count_with_string_searcher(search_rules) for _ in range(arguments.repeat)
    ]

    grep_runs = [count_with_grep(grep_path, search_rules) for _ in range(arguments.repeat)]
    stringsearch_count = stringsearch_runs[-1][0]
    rg_count = rg_runs[-1][0]
    grep_count = grep_runs[-1][0]
    search_description = ", ".join(
        f"/{rule.search_value}/" if rule.is_regex else repr(rule.search_value)
        for rule in SEARCH_RULES
    )

    print(f"Data: {DATA_DIRECTORY}")
    print(f"Search: {search_description} in {FILE_GLOB}; runs: {arguments.repeat}")
    print(
        f"Additional unique literal terms: {arguments.extra_search_terms}; "
        f"total rules: {len(search_rules)}"
    )
    print(f"StringSearcher: {stringsearch_count} matches, mean {mean(elapsed for _, elapsed in stringsearch_runs) * 1000:.2f} ms")
    print(f"rg:             {rg_count} matches, mean {mean(elapsed for _, elapsed in rg_runs) * 1000:.2f} ms")
    print(f"grep:           {grep_count} matches, mean {mean(elapsed for _, elapsed in grep_runs) * 1000:.2f} ms")
    if not stringsearch_count == rg_count == grep_count:
        raise SystemExit("Match counts differ; check the generated files and search behavior.")


if __name__ == "__main__":
    main()