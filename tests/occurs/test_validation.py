"""Reject malformed occurrence YAML before search or native publication.

Run: python -m pytest tests/occurs/test_validation.py -q
Select cases: python -m pytest tests/occurs/test_validation.py -q -k bound
"""

from pathlib import Path
from typing import cast

import pytest
import yaml

from sagrep.config_rule.rule_loader import RuleLoadError
from tests.occurs.support import FIXTURES, make_runner


INVALID_FRAGMENTS = cast(dict[str, str], yaml.safe_load((FIXTURES / "invalid_conditions.yml").read_text(encoding="utf-8")))


@pytest.mark.parametrize("route", ["ast", "string"])
@pytest.mark.parametrize("scan", [False, True], ids=["common", "scan"])
def test_invalid_conditions_retain_declaration_context(occurs_project: Path, route: str, scan: bool) -> None:
    """Invalid count input must fail rather than become an empty success report."""
    for case in INVALID_FRAGMENTS:
        directory = occurs_project / "source" / ".rules" if scan else occurs_project / ".rules"
        directory.mkdir(exist_ok=True)
        path = directory / "invalid.yml"
        declaration = 'engine: text\npattern: TOKEN\n' if route == "string" else 'language: JavaScript\nrule: {pattern: TOKEN}\n'
        path.write_text('id: valid\n' + declaration + '---\nid: invalid\n' + declaration + INVALID_FRAGMENTS[case] + '\n', encoding="utf-8")
        original = (occurs_project / "source" / "first.js").read_bytes()

        with pytest.raises(RuleLoadError) as error:
            make_runner(occurs_project).run()

        message = str(error.value)
        assert "invalid.yml" in message, case
        assert "document 2" in message
        assert "occurs" in message or "duplicate" in message
        assert list((occurs_project / ".gen").rglob("*.yml")) == []
        assert (occurs_project / "source" / "first.js").read_bytes() == original
