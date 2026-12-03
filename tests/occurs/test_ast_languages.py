"""Verify occurrence semantics with four actual native AST language grammars.

Run all cases: python -m pytest tests/occurs/test_ast_languages.py -q -m "detailed or not detailed"
Select cases: python -m pytest tests/occurs/test_ast_languages.py -q -k python -m "detailed or not detailed"
"""

from dataclasses import replace
from pathlib import Path
import re
from typing import cast

import pytest

from sagrep.shared.types import JsonObject
from sagrep.config_rule.rule_models import RuleEntry
from tests.occurs.ast_support import ast_entries, install_ast_rules, install_ast_sources
from tests.occurs.support import make_runner


@pytest.mark.parametrize("entry", [
    pytest.param(
        entry,
        id=entry.rule_id,
        marks=pytest.mark.detailed
        if entry.data["language"] not in {"JavaScript", "Python"}
        else (),
    )
    for entry in ast_entries("languages.yml")
])
def test_ast_language_occurrences(occurs_project: Path, entry: RuleEntry) -> None:
    """Comments and string decoys must not inflate native call-node counts."""
    install_ast_sources(occurs_project)
    install_ast_rules(occurs_project, "languages.yml")
    runner = make_runner(occurs_project)
    runner.config = replace(runner.config, rule_filter_ids=[re.compile(f"^{re.escape(entry.rule_id)}$")])
    report = runner.run()
    metadata = cast(JsonObject, entry.data["metadata"])
    assert report["summary"]["findings"] == metadata["test_expected"]
    for finding in report["findings"]:
        assert finding["rule_id"] == entry.rule_id
        if metadata["locationless"]:
            assert finding["location"] is finding["language"] is None
            assert finding["matched_text"] == ""
        else:
            assert finding["language"] == entry.data["language"]
            assert finding["location"] is not None
            assert finding["location"]["kind"] == "match"
            assert finding["matched_text"] in {"emit(1)", "emit(2)", "emit(7)", "emit(8)"}
