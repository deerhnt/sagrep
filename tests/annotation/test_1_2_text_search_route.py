"""Verify the public Text Search route while retaining the internal String API.

Run: python -m pytest tests/annotation/test_1_2_text_search_route.py -q
Select cases: python -m pytest tests/annotation/test_1_2_text_search_route.py -q -k legacy
"""

from pathlib import Path

import pytest

from sagrep.config_rule.rule_models import RuleEntry
from sagrep.config_rule.rule_converter import FilePathConverter
from sagrep.config_rule.string_rule_converter import StringRuleConverter
from tests.annotation.yaml_support import write_rule_file
from sagrep.config_rule.rule_loader import RuleFileLoader


def test_text_route_uses_existing_string_execution_inputs(tmp_path: Path) -> None:
    rule_file = write_rule_file(tmp_path, "text.yml",
        "id: text-rule\nengine: text\npattern: TOKEN\n")
    entry = RuleFileLoader().load_group(rule_file).string_rule_entries()[0]
    inputs = StringRuleConverter(FilePathConverter(tmp_path)).convert(entry, rule_file, ("*.txt",))
    assert entry.is_string_rule
    assert entry.data["engine"] == "text"
    assert inputs.entry is entry
    assert inputs.path_specs[0].path_globs == ("*.txt",)
    assert inputs.path_specs[0].rules[0].search_value == "TOKEN"


@pytest.mark.parametrize("engine", ["string", "unsupported", "", None, True, 1, ["text"], {"name": "text"}])
def test_engine_rejects_invalid_values(engine) -> None:
    with pytest.raises(ValueError, match=r"rules.yml.*engine must be 'ast' or 'text'"):
        RuleEntry({"id": "invalid", "engine": engine, "pattern": "TOKEN"}, source_path=Path("rules.yml"))
