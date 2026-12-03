"""Preserve rule naming while language definitions move to shared data.

Run: python -m pytest tests/test_language_conversion.py -q
Select cases: python -m pytest tests/test_language_conversion.py -q -k suffix
"""

import pytest

from sagrep.config_rule.rule_converter import LangsConverter
from sagrep.extended_directive.directives import FileExtensionsDirective


@pytest.mark.parametrize(("language", "suffix"), [
    ("JavaScript", "js"), ("TypeScript", "ts"), ("Python", "py"),
    ("Rust", "rs"), ("Golang", "go"), ("CSharp", "cs"), ("C#", "cs"),
    ("C++", "cpp"), ("Ruby", "rb"), ("Kotlin", "kt"), ("Bash", "sh"),
    ("shell", "sh"), ("Elixir", "ex"), ("Solidity", "sol"),
    ("Unknown", "unknown"), ("js", "js"), ("Json", "json"),
])
def test_language_id_suffixes_remain_compatible(language: str, suffix: str) -> None:
    result = LangsConverter().convert([
        {"id": "sample", "languages": [language], "rule": {"pattern": "token"}},
    ])

    assert result[0]["id"] == f"sample-{suffix}"
    assert result[0]["language"] == language


def test_scalar_language_preserves_the_original_document() -> None:
    document = {"id": "sample", "language": "JavaScript", "rule": {"pattern": "token"}}

    assert LangsConverter().convert([document])[0] is document


def test_language_expansion_preserves_exact_declaration_order() -> None:
    result = LangsConverter().convert([{
        "id": "sample", "languages": ["JavaScript", "Python", "JavaScript", "javascript"],
        "rule": {"pattern": "token"},
    }])

    assert [rule["language"] for rule in result] == ["JavaScript", "Python", "javascript"]


def test_yaml_extension_values_are_independent_of_language_definitions() -> None:
    assert FileExtensionsDirective.parse(["tar.gz", ".custom"]).extensions == ("tar.gz", "custom")
