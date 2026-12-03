"""Install permanent native AST fixtures without rewriting their declarations."""

from pathlib import Path
import shutil

from sagrep.config_rule.rule_loader import RuleFileLoader
from sagrep.config_rule.rule_models import RuleEntry
from tests.occurs.support import FIXTURES


AST_FIXTURES = FIXTURES / "ast"


def ast_entries(name: str) -> list[RuleEntry]:
    """Load the actual checked-in AST declarations for parametrization."""
    return RuleFileLoader().load([AST_FIXTURES / "rules" / name])


def install_ast_rules(root: Path, name: str, *, scan: bool = False) -> Path:
    """Copy native YAML byte for byte into Common or Scan rule discovery."""
    directory = root / "source" / ".rules" if scan else root / ".rules"
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / name
    shutil.copyfile(AST_FIXTURES / "rules" / name, target)
    return target


def install_ast_sources(root: Path) -> None:
    """Copy language fixtures into the isolated project's existing source root."""
    shutil.copytree(AST_FIXTURES / "source", root / "source", dirs_exist_ok=True)
