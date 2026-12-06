"""Dispatch CLI and Python execution to the two independent workflows."""

from collections.abc import Callable
from pathlib import Path

from ..annotation.matcher import AnnotationMatcher
from ..command import AstGrepCommand
from ..config_rule.config_models import Config, DirectRunSettings, Env
from ..config_rule.rule_loader import RuleFileDiscover, RuleFileLoader
from ..diagnostics import Diagnostics
from ..extended_directive.occurs import OccursFilter
from ..output_build.models import Report
from ..output_build.report_builder import ReportBuilder
from ..output_build.transformer import FindingConverter, PreTransformer
from ..string_search.models import SearchRule
from .direct_run import DirectRun
from .rule_scan import RuleScan


class SagrepRunner:
    """Select the workflow at the shared CLI and Python execution boundary."""

    def __init__(
        self,
        config: Config,
        env: Env,
        extra_args: list[str] | None = None,
        pre_transformer: PreTransformer | None = None,
        finding_converter: FindingConverter | None = None,
        occurs_filter: OccursFilter | None = None,
        diagnostics: Diagnostics | None = None,
        *, command: AstGrepCommand | None = None, rule_loader: RuleFileLoader | None = None,
        rule_discover: RuleFileDiscover | None = None, report_builder: ReportBuilder | None = None,
        annotation_matcher: AnnotationMatcher | None = None,
    ) -> None:
        self._scan = RuleScan(
            config, env, extra_args, pre_transformer, finding_converter, occurs_filter, diagnostics,
            command=command, rule_loader=rule_loader, rule_discover=rule_discover,
            report_builder=report_builder, annotation_matcher=annotation_matcher,
        )

    @property
    def config(self) -> Config:
        return self._scan.config

    @config.setter
    def config(self, config: Config) -> None:
        self._scan.config = config

    @property
    def env(self) -> Env:
        return self._scan.env

    @env.setter
    def env(self, env: Env) -> None:
        self._scan.env = env

    @property
    def diagnostics(self) -> Diagnostics:
        return self._scan.diagnostics

    @property
    def pre_transformer(self) -> PreTransformer:
        return self._scan.pre_transformer

    @property
    def finding_converter(self) -> FindingConverter:
        return self._scan.finding_converter

    @property
    def report_builder(self) -> ReportBuilder:
        return self._scan.report_builder

    @property
    def occurs_filter(self) -> OccursFilter:
        return self._scan.occurs_filter

    @property
    def rule_loader(self) -> RuleFileLoader:
        return self._scan.rule_loader

    @property
    def rule_discover(self) -> RuleFileDiscover:
        return self._scan.rule_discover

    def run(self) -> Report:
        """Run the configured Scan workflow."""
        return self._scan.run()

    def get_command(self) -> str:
        """Return the configured Scan command without executing it."""
        return self._scan.get_command()

    @staticmethod
    def run_direct_ast(
        settings: DirectRunSettings, working_path: Path, diagnostics: Diagnostics,
        language: str, pattern: str | None, *, selector: str | None = None,
        kind: str | None = None, verbose: int | None = None,
        preview: Callable[[str], None] | None = None,
    ) -> Report | None:
        """Dispatch a CLI AST condition using only the Direct Run settings."""
        return DirectRun(working_path, diagnostics).run_ast(
            settings, language, pattern, selector=selector, kind=kind, verbose=verbose, preview=preview,
        )

    @staticmethod
    def run_direct_text(
        settings: DirectRunSettings, working_path: Path, diagnostics: Diagnostics,
        rule: SearchRule, *, preview: Callable[[str], None] | None = None,
    ) -> Report | None:
        """Dispatch the validated CLI Text condition."""
        return DirectRun(working_path, diagnostics).run_text(settings, rule, preview=preview)
