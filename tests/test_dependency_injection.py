"""Verify caller control over selected service dependencies.

Run: python -m pytest tests/test_dependency_injection.py -q
Select cases: python -m pytest tests/test_dependency_injection.py -q -k compiler
"""

import logging
import importlib
import importlib.util
from inspect import Parameter, signature
from pathlib import Path

import pytest
import regex

from sagrep.annotation.comment_annotation import CommentAnnotationRuleExtractor, CommentDirectiveParser
from sagrep.annotation.comment_markers import CommentMarkerDiscovery, CommentMarkerRouter
from sagrep.annotation.directive_syntax import DirectiveSyntaxParser
from sagrep.annotation.matcher import AnnotationMatcher
from sagrep.annotation.scope import AnnotationScopeResolver
from sagrep.annotation.search import ScopeTextSearcher
from sagrep.command.ast_grep_command import AstGrepCommand
from sagrep.config_rule.config_loader import ConfigLoader
from sagrep.config_rule.config_models import Config, Env
from sagrep.config_rule.rule_converter import FilePathConverter, RuleConverter
from sagrep.config_rule.rule_generator import RuleGenerator, YamlRuleWriter
from sagrep.config_rule.rule_loader import RuleFileDiscover, RuleFileLoader, RuleGroupLoader
from sagrep.config_rule.rule_preparation import RulePreparation
from sagrep.config_rule.rule_scope_filter import RuleScopeFilter
from sagrep.config_rule.rule_selection import RuleSelector
from sagrep.config_rule.string_rule_converter import StringRuleConverter
from sagrep.config_rule.yaml_dynamics import YamlDynamicRuleParser, YamlDynamicRulePreparer
from sagrep.diagnostics import Diagnostics
from sagrep.extended_directive.comment_apply import CommentApplyResolver
from sagrep.extended_directive.component import ComponentAssociator, ComponentRegistry
from sagrep.extended_directive.occurs import OccursFilter
from sagrep.extended_directive.occurs_evaluator import OccursEvaluator
from sagrep.output_build.report_builder import ReportBuilder
from sagrep.output_build.transformer import FindingConverter
from sagrep.process.runner import SagrepRunner
from sagrep.process.source_scanner import SourceScanner
from sagrep.shared.parallel import ParallelRunner
from sagrep.string_search import PathSpec, SearchRule, StringSearcher
from sagrep.string_search.matching import PositionResolver, RuleCompiler, TextMatcher
from sagrep.string_search.preparation import FileSelector, SearchInputBuilder
from sagrep.string_search.result_assembly import SearchResultAssembler


@pytest.mark.parametrize("module_name", ["module", "parallel", "exceptions"])
def test_shared_modules_replace_old_import_paths(module_name: str) -> None:
    """Request: move common modules without compatibility -> only shared paths exist."""
    module = importlib.import_module(f"sagrep.shared.{module_name}")
    assert module.__name__ == f"sagrep.shared.{module_name}"
    assert importlib.util.find_spec(f"sagrep.{module_name}") is None


def test_shared_exception_preserves_top_level_export() -> None:
    """Request: retain top-level exception exports -> both imports expose the same class."""
    from sagrep import SaGrepError
    from sagrep.shared.exceptions import SaGrepError as SharedSaGrepError

    assert SaGrepError is SharedSaGrepError


def test_shared_types_replace_base_module() -> None:
    """Request: move base.py to shared/types.py -> both aliases use the new path."""
    module = importlib.import_module("sagrep.shared.types")
    assert module.JsonObject == dict[str, object]
    assert module.FindingRange == dict[str, dict[str, int]]
    assert importlib.util.find_spec("sagrep.base") is None


@pytest.fixture(params=[False, True])
def dependency_truthiness(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """Exercise dependency retention with ordinary and false-valued collaborators."""
    if request.param:
        for dependency_type in (
            DirectiveSyntaxParser, CommentDirectiveParser, AnnotationScopeResolver, ScopeTextSearcher,
            ParallelRunner, CommentMarkerDiscovery, TextMatcher, PositionResolver, RuleCompiler,
            FileSelector, SearchInputBuilder, SearchResultAssembler, YamlDynamicRuleParser,
            StringRuleConverter, YamlDynamicRulePreparer, OccursEvaluator, RuleSelector,
            YamlRuleWriter, RuleScopeFilter, RuleFileLoader, RuleFileDiscover, AstGrepCommand,
            ReportBuilder, AnnotationMatcher,
        ):
            monkeypatch.setattr(dependency_type, "__bool__", lambda self: False, raising=False)


@pytest.fixture
def configuration(tmp_path: Path) -> tuple[Config, Env]:
    """Create a valid environment for pipeline construction without external execution."""
    (tmp_path / ".rules").mkdir()
    (tmp_path / "sgconfig.yml").write_text("ruleDirs: []\n", encoding="utf-8")
    config_path = tmp_path / "sag-config.json"
    config_path.write_text('{"env_path": "."}', encoding="utf-8")
    loader = ConfigLoader()
    config = loader.load(str(config_path))
    return config, loader.initialize(config, working_path=tmp_path)


@pytest.mark.usefixtures("dependency_truthiness")
class TestCollaboratorRetention:
    """Verify services retain caller-supplied collaborators regardless of truthiness."""

    def test_directive_parsers_accept_shared_syntax_parser(self) -> None:
        parser = DirectiveSyntaxParser()
        assert CommentDirectiveParser(syntax_parser=parser)._syntax_parser is parser
        assert CommentMarkerRouter(syntax_parser=parser)._syntax_parser is parser
        assert YamlDynamicRuleParser(syntax_parser=parser)._syntax_parser is parser
        assert CommentApplyResolver(ComponentRegistry(), syntax_parser=parser)._syntax_parser is parser

    def test_comment_extractor_accepts_directive_parser(self) -> None:
        parser = CommentDirectiveParser()
        assert CommentAnnotationRuleExtractor(directive_parser=parser)._directive_parser is parser

    def test_comment_discovery_accepts_runner(self) -> None:
        runner = ParallelRunner(1)
        assert CommentMarkerDiscovery(runner=runner)._runner is runner

    def test_annotation_matcher_accepts_search_collaborators(self) -> None:
        resolver, searcher, selector = AnnotationScopeResolver(), ScopeTextSearcher(), FileSelector()
        matcher = AnnotationMatcher(scope_resolver=resolver, text_searcher=searcher, file_selector=selector)
        assert matcher._scope_resolver is resolver
        assert matcher._text_searcher is searcher
        assert matcher._file_selector is selector

    def test_text_matcher_accepts_position_resolver(self) -> None:
        resolver = PositionResolver()
        assert TextMatcher(positions=resolver)._positions is resolver

    def test_search_builder_accepts_file_selector(self) -> None:
        selector = FileSelector()
        assert SearchInputBuilder(file_selector=selector)._file_selector is selector

    def test_string_searcher_accepts_search_collaborators(self) -> None:
        compiler, builder, matcher = RuleCompiler(), SearchInputBuilder(), TextMatcher()
        runner, assembler = ParallelRunner(1), SearchResultAssembler()
        searcher = StringSearcher(
            compiler=compiler, input_builder=builder, matcher=matcher, runner=runner, result_assembler=assembler,
        )
        assert searcher._compiler is compiler
        assert searcher._input_builder is builder
        assert searcher._matcher is matcher
        assert searcher._runner is runner
        assert searcher._result_assembler is assembler

    def test_yaml_preparer_accepts_rule_parser(self, tmp_path: Path) -> None:
        parser = YamlDynamicRuleParser()
        preparer = YamlDynamicRulePreparer(FilePathConverter(tmp_path), rule_parser=parser)
        assert preparer._rule_parser is parser

    def test_rule_preparation_accepts_route_preparers(self, tmp_path: Path) -> None:
        converter = FilePathConverter(tmp_path)
        string_converter, dynamic_preparer = StringRuleConverter(converter), YamlDynamicRulePreparer(converter)
        preparation = RulePreparation(
            RuleGroupLoader(RuleFileLoader()), RuleSelector(), converter,
            string_converter=string_converter, dynamic_preparer=dynamic_preparer,
        )
        assert preparation._string_converter is string_converter
        assert preparation._dynamic_preparer is dynamic_preparer

    def test_rule_generator_accepts_generation_policies(self, configuration: tuple[Config, Env]) -> None:
        config, env = configuration
        selector, writer, scope_filter = RuleSelector(), YamlRuleWriter(), RuleScopeFilter()
        generator = RuleGenerator(
            RuleFileLoader(), RuleConverter(FilePathConverter(env.sgconfig_base_path)), ComponentRegistry(),
            config, env, selector=selector, yaml_writer=writer, scope_filter=scope_filter,
        )
        assert generator.selector is selector
        assert generator.yaml_writer is writer
        assert generator.scope_filter is scope_filter
        assert generator.group_loader.component_registry is generator.component_registry

    def test_occurs_filter_accepts_shared_evaluator(self) -> None:
        evaluator = OccursEvaluator()
        assert OccursFilter(evaluator=evaluator).evaluator is evaluator

    def test_source_scanner_accepts_stage_collaborators(self, tmp_path: Path) -> None:
        discovery, matcher, runner = CommentMarkerDiscovery(), TextMatcher(), ParallelRunner(1)
        builder, selector, assembler = SearchInputBuilder(), FileSelector(), SearchResultAssembler()
        scanner = SourceScanner(
            tmp_path, (), (), discovery=discovery, matcher=matcher, runner=runner,
            input_builder=builder, file_selector=selector, result_assembler=assembler,
        )
        assert scanner._discovery is discovery
        assert scanner._matcher is matcher
        assert scanner._parallel is runner
        assert scanner._input_builder is builder
        assert scanner._file_selector is selector
        assert scanner._result_assembler is assembler

    def test_source_scanner_uses_falsey_discovery(self, tmp_path: Path) -> None:
        source = tmp_path / "source.py"
        source.write_text("# @fire token\nvalue = 'token'\n", encoding="utf-8")
        scanner = SourceScanner(tmp_path, (source,), (), discovery=CommentMarkerDiscovery())
        assert len(scanner.scan([]).marker_groups[0]) == 1

    def test_runner_accepts_pipeline_boundaries(self, configuration: tuple[Config, Env]) -> None:
        config, env = configuration
        command = AstGrepCommand(config.sgconfig_path, [], working_path=env.working_path)
        loader, discover = RuleFileLoader(), RuleFileDiscover(config.rules_dir)
        builder, matcher = ReportBuilder(), AnnotationMatcher()
        runner = SagrepRunner(
            config, env, command=command, rule_loader=loader, rule_discover=discover,
            report_builder=builder, annotation_matcher=matcher,
        )
        assert runner._scan is not None
        assert runner._scan._command is command
        assert runner.rule_loader is loader
        assert runner.rule_discover is discover
        assert runner.report_builder is builder
        assert runner._scan._annotation_matcher is matcher


def test_source_scanner_keeps_comment_discovery_disabled(tmp_path: Path) -> None:
    scanner = SourceScanner(tmp_path, (), (), discover_comments=False, discovery=CommentMarkerDiscovery())
    assert scanner._discovery is None


def test_diagnostics_accepts_logger() -> None:
    logger = logging.Logger("supplied-diagnostics")
    assert Diagnostics(logger=logger)._logger is logger


def test_injected_compiler_controls_file_and_memory_search(tmp_path: Path) -> None:
    class ReplacementCompiler(RuleCompiler):
        """Replace literal compilation to verify both public search routes use the dependency."""

        def compile_rule(self, rule: SearchRule) -> regex.Pattern[str]:
            return super().compile_rule(SearchRule("replacement"))

    source = tmp_path / "source.txt"
    source.write_text("replacement", encoding="utf-8")
    searcher = StringSearcher(compiler=ReplacementCompiler())
    rule = SearchRule("needle")
    assert len(searcher.search_text("replacement", "memory.txt", [rule])[0].matches) == 1
    assert len(searcher.search([PathSpec(("*.txt",), (rule,))], tmp_path)[0][0].matches) == 1


def test_context_dependencies_remain_required() -> None:
    for service, names in (
        (ComponentAssociator, ("registry",)),
        (CommentApplyResolver, ("registry",)),
        (FindingConverter, ("path_converter",)),
        (RuleConverter, ("path_converter",)),
        (RuleGroupLoader, ("file_loader",)),
        (RulePreparation, ("group_loader", "selector", "path_converter")),
        (RuleGenerator, ("loader", "converter", "component_registry", "config", "env")),
    ):
        for name in names:
            assert signature(service).parameters[name].default is Parameter.empty
