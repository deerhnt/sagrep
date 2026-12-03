import json
import importlib.util
from pathlib import Path
from subprocess import CompletedProcess

import pytest

benchmark_path = Path(__file__).resolve().parents[1] / "experiments/benchmark_stringsearch.py"
spec = importlib.util.spec_from_file_location("benchmark_stringsearch", benchmark_path)
assert spec is not None and spec.loader is not None
benchmark_stringsearch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(benchmark_stringsearch)


def test_build_search_rules_adds_requested_unique_terms() -> None:
    extra_term_count = 3

    search_rules = benchmark_stringsearch._build_search_rules(extra_term_count)
    extra_rules = search_rules[-extra_term_count:]
    search_values = [rule.search_value for rule in search_rules]

    assert len(search_rules) == len(benchmark_stringsearch.SEARCH_RULES) + extra_term_count
    assert len(set(search_values)) == len(search_values)
    assert all(not rule.is_regex for rule in extra_rules)


def test_count_with_rg_rescans_match_line_for_each_rule(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    match_event = {
        "type": "match",
        "data": {
            "path": {"text": "sample.txt"},
            "lines": {"text": "needle haystack\n"},
            "line_number": 1,
            "absolute_offset": 0,
            "submatches": [
                {"match": {"text": "needle"}, "start": 0, "end": 6}
            ],
        },
    }

    def fake_run(
        command: list[str],
        capture_output: bool,
        text: bool,
        check: bool,
    ) -> CompletedProcess[str]:
        return CompletedProcess(
            command,
            0,
            stdout=json.dumps(match_event),
            stderr="",
        )

    monkeypatch.setattr(benchmark_stringsearch.subprocess, "run", fake_run)

    match_count, _ = benchmark_stringsearch.count_with_rg("rg")

    assert match_count == 2
