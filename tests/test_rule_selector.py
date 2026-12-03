"""Verify selection identity, order, and diagnostics.

Run: python -m pytest tests/test_rule_selector.py -q
Select unfiltered behavior: python -m pytest tests/test_rule_selector.py -q -k unfiltered
"""

import re

import pytest

from sagrep.config_rule.rule_selection import RuleSelector
from sagrep.config_rule.rule_models import RuleEntry
from sagrep.diagnostics import Diagnostics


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
