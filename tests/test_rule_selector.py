"""Verify selection identity, order, and diagnostics.

Run: python -m pytest tests/test_rule_selector.py -q
Select unfiltered behavior: python -m pytest tests/test_rule_selector.py -q -k unfiltered
"""

from pathlib import Path
import re

import pytest

from sagrep.config_rule.rule_selection import RuleSelector
from sagrep.config_rule.rule_models import RuleEntry, RuleFile
from sagrep.diagnostics import Diagnostics


@pytest.mark.parametrize(("patterns", "expected"), [
    ([], ["common/.rules/_examples/checks.yml"]),
    (["_samp", "sample"], ["common/.rules/_sample.yml", "source/.rules/_sample.yml"]),
])
def test_filename_selection_checks_only_the_basename(patterns: list[str], expected: list[str]) -> None:
    paths = [
        Path("source/.rules/_sample.yml"),
        Path("common/.rules/_sample.yml"),
        Path("common/.rules/_examples/checks.yml"),
    ]
    files = [RuleFile(path.parts[0] == "source", False, path, path.parents[1], None) for path in paths]
    selector = RuleSelector(rule_filter_files=[re.compile(pattern) for pattern in patterns])
    assert [file.file_path.as_posix() for file in selector.select_rule_files(files)] == expected


def test_unfiltered_selection_retains_input_list_and_diagnostics(capsys: pytest.CaptureFixture[str]) -> None:
    """Request: remove the discarded list -> retain Python identity and observed selection counts."""
    entries = [RuleEntry({"id": name, "language": "JavaScript", "rule": {"pattern": "foo()"}})
               for name in ("alpha", "beta", "gamma")]
    diagnostics = Diagnostics()
    with diagnostics.configure(2, "DEBUG"):
        selected = RuleSelector(diagnostics=diagnostics).select_rule_entries(entries)
    assert selected is entries
    output = capsys.readouterr().err
    assert "candidates=3, selected=3, excluded=0" in output
    assert all(f"selected reason=rule_id_filter target={entry.rule_id}" in output for entry in entries)


def test_filtered_selection_keeps_original_entries_in_order(capsys: pytest.CaptureFixture[str]) -> None:
    """Request: preserve filtering -> retain OR semantics, object identity, and diagnostics."""
    entries = [RuleEntry({"id": name, "language": "JavaScript", "rule": {"pattern": "foo()"}})
               for name in ("alpha", "beta", "gamma")]
    diagnostics = Diagnostics()
    with diagnostics.configure(2, "DEBUG"):
        selected = RuleSelector(rule_filter_ids=[re.compile("^gamma$"), re.compile("^alpha$")], diagnostics=diagnostics).select_rule_entries(entries)
    assert selected == [entries[0], entries[2]]
    assert selected[0] is entries[0] and selected[1] is entries[2]
    output = capsys.readouterr().err
    assert "candidates=3, selected=2, excluded=1" in output
    assert "excluded reason=rule_id_filter target=beta" in output
