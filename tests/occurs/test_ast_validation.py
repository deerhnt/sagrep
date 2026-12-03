"""Reject actual malformed native AST occurrence YAML before execution.

Run: python -m pytest tests/occurs/test_ast_validation.py -q
Select cases: python -m pytest tests/occurs/test_ast_validation.py -q -k negative
"""

from pathlib import Path
import shutil

import pytest

from sagrep.config_rule.rule_loader import RuleLoadError
from tests.occurs.ast_support import AST_FIXTURES, install_ast_sources
from tests.occurs.support import make_runner


@pytest.mark.parametrize("fixture", sorted((AST_FIXTURES / "rules" / "invalid").glob("*.yml")), ids=lambda path: path.stem)
@pytest.mark.parametrize("scan", [False, True], ids=["common", "scan"])
def test_ast_invalid_occurrence_yaml(occurs_project: Path, fixture: Path, scan: bool) -> None:
    install_ast_sources(occurs_project)
    directory = occurs_project / "source" / ".rules" if scan else occurs_project / ".rules"
    directory.mkdir(exist_ok=True)
    target = directory / fixture.name
    shutil.copyfile(fixture, target)
    with pytest.raises(RuleLoadError) as error:
        make_runner(occurs_project).run()
    assert fixture.name in str(error.value)
    assert "document 1" in str(error.value)
    assert "occurs" in str(error.value)
    assert list((occurs_project / ".gen").rglob("*.yml")) == []
    assert target.read_bytes() == fixture.read_bytes()
