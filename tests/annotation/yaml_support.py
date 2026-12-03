"""Create YAML fixtures and prepare typed pipeline inputs for stage tests."""

from pathlib import Path
from sagrep.config_rule import (
    RuleFile, RuleFileLoader, RuleGroupLoader, RulePreparation, YamlDynamicInputs, YamlDynamicRulePreparer,
)
from sagrep.config_rule.rule_converter import FilePathConverter
from sagrep.config_rule.rule_selection import RuleSelector


def write_rule_file(root: Path, name: str, text: str, scan: bool = False, base: Path | None = None) -> RuleFile:
    """Write a YAML fixture and retain its Common/Scan path context."""
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return RuleFile(
        file_path=path, root_path=root, base_path=(base or root) if scan else None,
        is_root=True, is_scan_rule=scan,
    )


def make_rule_preparation(root: Path, loader: RuleGroupLoader, selector: RuleSelector | None = None) -> RulePreparation:
    converter = FilePathConverter(root)
    return RulePreparation(
        loader, selector or RuleSelector(), converter,
    )


def prepare_dynamic_inputs(root: Path, text: str, base: Path | None = None) -> list[YamlDynamicInputs]:
    """Write and load a Scan fixture, then prepare its dynamic plans."""
    rule_file = write_rule_file(root, ".rules/dynamic.yml", text, scan=True, base=base)
    group = RuleFileLoader().load_group(rule_file)
    preparer = YamlDynamicRulePreparer(FilePathConverter(root))
    return [plan for statement in group.dispatch_statements for plan in preparer.prepare(statement, rule_file)]
