"""Prepare isolated fixture projects and load occurrence truth-table rules."""

from dataclasses import replace
from pathlib import Path
import shutil
from typing import cast

import yaml

from sagrep.shared.types import JsonObject
from sagrep.config_rule.config_loader import ConfigLoader
from sagrep.config_rule.rule_loader import RuleFileLoader
from sagrep.config_rule.rule_models import RuleEntry
from sagrep.process.runner import SagrepRunner


FIXTURES = Path(__file__).resolve().parents[1] / "testdata" / "occurs"


def condition_entries() -> list[RuleEntry]:
    """Load executable YAML rules with independently listed expected counts."""
    return RuleFileLoader().load([FIXTURES / "conditions.yml"])


def accepted_counts(entry: RuleEntry) -> list[int]:
    metadata = cast(JsonObject, entry.data["metadata"])
    return cast(list[int], metadata["accepted_counts"])


def make_project(root: Path) -> Path:
    """Copy static sources/settings into a writable isolated project."""
    shutil.copytree(FIXTURES / "project", root, dirs_exist_ok=True)
    return root / "sag-config.json"


def write_rules(root: Path, documents: list[JsonObject], *, scan: bool = False, rules_dir: str = ".rules") -> Path:
    """Write test rules without touching checked-in fixture files."""
    directory = (root / "source" if scan else root) / rules_dir
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "cases.yml"
    path.write_text(yaml.safe_dump_all(documents, sort_keys=False), encoding="utf-8")
    return path


def make_runner(root: Path, *, annotations: bool = False, rules_dir: str | None = None) -> SagrepRunner:
    """Initialize a real scan runner for a previously copied fixture project."""
    loader = ConfigLoader()
    config = loader.load(str(root / "sag-config.json"))
    config = replace(config, no_annotations=not annotations)
    if rules_dir is not None:
        rules_path = config.env_path / rules_dir
        rules_path.mkdir(exist_ok=True)
        config = replace(config, rules_dir=rules_dir, rules_path=rules_path)
    return SagrepRunner(config, loader.initialize(config, working_path=root))
