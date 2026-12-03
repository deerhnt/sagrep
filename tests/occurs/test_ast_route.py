"""Verify explicit AST sample routing through validation and native conversion.

Run: python -m pytest tests/occurs/test_ast_route.py -q
Select cases: python -m pytest tests/occurs/test_ast_route.py -q -k converter
"""

from pathlib import Path

from sagrep.config_rule.rule_converter import FilePathConverter, RuleConverter
from sagrep.config_rule.rule_models import RuleEntry, RuleFile


def test_explicit_ast_has_the_same_route_as_omitted_engine() -> None:
    data = {"id": "native", "language": "JavaScript", "rule": {"pattern": "emit($A)"}, "occurs": {"eq": 1}}
    implicit = RuleEntry(data)
    explicit = RuleEntry({**data, "engine": "ast"})
    assert explicit.is_string_rule is implicit.is_string_rule is False
    assert explicit.occurs == implicit.occurs
    assert explicit.data["engine"] == "ast"


def test_converter_strips_explicit_ast_from_native_yaml(tmp_path: Path) -> None:
    data = {"id": "native", "engine": "ast", "language": "JavaScript", "rule": {"pattern": "emit($A)"}}
    rule_file = RuleFile(False, True, tmp_path / "rules.yml", tmp_path, None)
    converted = RuleConverter(FilePathConverter(tmp_path, tmp_path)).convert([data], rule_file)
    assert "engine" not in converted[0]
    assert converted[0]["rule"] == {"pattern": "emit($A)"}
    assert data["engine"] == "ast"
