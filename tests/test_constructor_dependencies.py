"""Verify retention of supplied dependencies regardless of their truth value.

Run: python -m pytest tests/test_constructor_dependencies.py -q
Select cases: python -m pytest tests/test_constructor_dependencies.py -q -k evaluator
"""

from pathlib import Path

import pytest

from sagrep.annotation.models import AnnotationDirective
from sagrep.config_rule.config_loader import ConfigLoader, ConfigPathResolver
from sagrep.config_rule.rule_converter import (
    FileExtensionsConverter, FilePathConverter, LangsConverter, MetadataStamper, RuleConverter,
)
from sagrep.config_rule.rule_loader import RuleFileLoader, RuleGroupLoader
from sagrep.config_rule.string_rule_converter import StringRuleConverter
from sagrep.config_rule.yaml_dynamics import YamlDynamicRulePreparer
from sagrep.extended_directive.component import ComponentRegistry
from sagrep.extended_directive.occurs import AnnotationEvaluator, OccursFilter
from sagrep.extended_directive.occurs_evaluator import OccursEvaluator
from sagrep.process.runner import SagrepRunner
from sagrep.string_search.matching import RuleCompiler
from sagrep.string_search.preparation import FileSelector, SearchInputBuilder


def test_config_loader_retains_falsey_path_resolver(monkeypatch: pytest.MonkeyPatch) -> None:
    resolver = ConfigPathResolver()
    monkeypatch.setattr(ConfigPathResolver, "__bool__", lambda self: False, raising=False)
    assert ConfigLoader(resolver).path_resolver is resolver


def test_rule_converter_retains_falsey_helpers(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    languages = LangsConverter()
    extensions = FileExtensionsConverter()
    stamper = MetadataStamper()
    monkeypatch.setattr(LangsConverter, "__bool__", lambda self: False, raising=False)
    monkeypatch.setattr(FileExtensionsConverter, "__bool__", lambda self: False, raising=False)
    monkeypatch.setattr(MetadataStamper, "__bool__", lambda self: False, raising=False)
    converter = RuleConverter(FilePathConverter(tmp_path), languages, extensions, stamper)
    assert converter.langs_converter is languages
    assert converter.file_extensions_converter is extensions
    assert converter.stamper is stamper


def test_string_converter_retains_falsey_extensions(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    extensions = FileExtensionsConverter()
    monkeypatch.setattr(FileExtensionsConverter, "__bool__", lambda self: False, raising=False)
    assert StringRuleConverter(FilePathConverter(tmp_path), extensions)._extensions_converter is extensions


def test_yaml_preparer_retains_falsey_helpers(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    extensions = FileExtensionsConverter()
    selector = FileSelector()
    monkeypatch.setattr(FileExtensionsConverter, "__bool__", lambda self: False, raising=False)
    monkeypatch.setattr(FileSelector, "__bool__", lambda self: False, raising=False)
    preparer = YamlDynamicRulePreparer(FilePathConverter(tmp_path), extensions, selector)
    assert preparer._extensions_converter is extensions
    assert preparer._file_selector is selector


def test_group_loader_retains_falsey_shared_registry(monkeypatch: pytest.MonkeyPatch) -> None:
    registry = ComponentRegistry()
    monkeypatch.setattr(ComponentRegistry, "__bool__", lambda self: False, raising=False)
    loader = RuleGroupLoader(RuleFileLoader(), registry)
    assert loader.component_registry is registry
    assert loader.component_associator.registry is registry


def test_search_builder_retains_falsey_compiler(monkeypatch: pytest.MonkeyPatch) -> None:
    compiler = RuleCompiler()
    monkeypatch.setattr(RuleCompiler, "__bool__", lambda self: False, raising=False)
    assert SearchInputBuilder(compiler)._compiler is compiler


def test_annotation_evaluator_uses_falsey_supplied_count_evaluator(monkeypatch: pytest.MonkeyPatch) -> None:
    evaluator = OccursEvaluator()
    monkeypatch.setattr(OccursEvaluator, "__bool__", lambda self: False, raising=False)
    monkeypatch.setattr(evaluator, "evaluate_condition", lambda count, condition: False)
    assert not AnnotationEvaluator(evaluator).evaluate(1, AnnotationDirective("fire"))


def test_runner_retains_falsey_occurs_filter(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / ".rules").mkdir()
    (tmp_path / "sgconfig.yml").write_text("ruleDirs: []\n", encoding="utf-8")
    configuration = tmp_path / "sag-config.json"
    configuration.write_text('{"env_path": "."}', encoding="utf-8")
    loader = ConfigLoader()
    config = loader.load(str(configuration))
    env = loader.initialize(config, working_path=tmp_path)
    occurs_filter = OccursFilter()
    monkeypatch.setattr(OccursFilter, "__bool__", lambda self: False, raising=False)
    assert SagrepRunner(config, env, occurs_filter=occurs_filter).occurs_filter is occurs_filter


def test_sagrep_runner_has_a_top_level_import() -> None:
    from sagrep import SagrepRunner as PublicRunner

    assert PublicRunner is SagrepRunner
