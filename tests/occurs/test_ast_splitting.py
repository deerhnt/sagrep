"""Check native node counts, automatic/explicit splitting, and metadata reuse.

Run: python -m pytest tests/occurs/test_ast_splitting.py -q
Select cases: python -m pytest tests/occurs/test_ast_splitting.py -q -k explicit
"""

from dataclasses import replace
from pathlib import Path
import re

import pytest

from tests.occurs.ast_support import install_ast_rules, install_ast_sources
from tests.occurs.support import make_runner


@pytest.mark.parametrize("separate", [False, True], ids=["native-nodes", "split-pieces"])
@pytest.mark.parametrize(("rule_id", "native_count", "split_count"), [
    ("ast-auto-split", 0, 3), ("ast-node-count", 2, 0),
    ("ast-explicit-split", 0, 3), ("ast-unsplit-pattern", 3, 3),
])
def test_ast_native_split_occurrences(occurs_project: Path, separate: bool, rule_id: str, native_count: int, split_count: int) -> None:
    install_ast_sources(occurs_project)
    install_ast_rules(occurs_project, "splitting.yml")
    runner = make_runner(occurs_project)
    runner.config = replace(runner.config, separate=separate, rule_filter_ids=[re.compile(f"^{rule_id}$")])
    report = runner.run()
    expected = split_count if separate else native_count
    assert report["summary"]["findings"] == expected
    if separate and rule_id == "ast-auto-split":
        assert report["findings"][0]["matched_text"] == "TOKEN"
        assert report["findings"][1]["matched_text"] == "TOKEN"
    if separate and rule_id == "ast-explicit-split":
        assert report["findings"][0]["matched_text"] == "TO"
        assert report["findings"][1]["matched_text"] == "TO"
    generated = {path: path.read_bytes() for path in (occurs_project / ".gen").rglob("*.yml")}
    runner.config = replace(runner.config, no_rules_gen=True)
    assert runner.run() == report
    assert {path: path.read_bytes() for path in generated} == generated
