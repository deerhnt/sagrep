"""Execute caller-supplied conditions through AST or Text search."""

from collections.abc import Callable
import glob
from pathlib import Path

from ..arguments import DirectTextArguments
from ..command import FindBuilder, FindCommand
from ..config_rule.config_models import DirectRunSettings
from ..config_rule.rule_converter import FilePathConverter
from ..diagnostics import Diagnostics
from ..output_build.models import Finding, Report
from ..output_build.report_builder import ReportBuilder
from ..output_build.transformer import FindingConverter, PreTransformer
from ..string_search import StringSearcher
from ..string_search.models import PathSpec, SearchRule
from ..string_search.preparation import FileSelector, SearchInputBuilder
from ..string_search.result_assembly import SearchResultAssembler
from .ast_search import AstSearch


class DirectRun:
    """Coordinate one direct AST or Text search and its report."""

    def __init__(
        self, working_path: Path, diagnostics: Diagnostics, *, finding_converter: FindingConverter | None = None,
    ) -> None:
        self._working_path = working_path
        self._diagnostics = diagnostics
        self._ast_search = AstSearch(diagnostics)
        self.finding_converter = finding_converter if finding_converter is not None else FindingConverter(
            FilePathConverter(working_path, working_path), diagnostics=diagnostics,
        )

    def run_ast(
        self, settings: DirectRunSettings, language: str, pattern: str | None, *,
        selector: str | None = None, kind: str | None = None, verbose: int | None = None,
        preview: Callable[[str], None] | None = None,
    ) -> Report | None:
        """Execute or preview ast-grep, preserving its match units."""
        self._log_configuration(settings, "ast")
        find_builder = self._find_builder(settings)
        command = self._ast_search.command_for_pattern(
            settings, self._working_path, language, pattern, verbose, find_builder, selector=selector, kind=kind,
        )
        if self._preview(command.create(), preview):
            return None
        selected = self._ast_search.select_paths(command, find_builder is not None)
        raw = self._ast_search.search(command, PreTransformer(), selected, multiple_arrays=find_builder is not None)
        self._diagnostics.log_stage("direct.ast", matches=len(raw))
        expression = pattern if pattern is not None else kind
        assert expression is not None
        findings = self.finding_converter.transform_direct_run_ast(raw, expression, input_base_path=self._working_path)
        return self._report(findings, selected if settings.find_opts else None)

    def run_text(
        self, settings: DirectRunSettings, rule: SearchRule, *, preview: Callable[[str], None] | None = None,
    ) -> Report | None:
        """Execute or preview Text search with the validated condition."""
        self._log_configuration(settings, "text")
        find_builder = self._find_builder(settings)
        description = DirectTextArguments().preview(rule, settings.scan_paths, use_gitignore=settings.use_gitignore)
        if find_builder is not None:
            description = f"{find_builder.build_find_command()} => {description}"
        if self._preview(description, preview):
            return None
        selected = FindCommand(find_builder).execute() if find_builder is not None else None
        targets = selected if selected is not None else tuple(settings.scan_paths)
        patterns = tuple(glob.escape(str(path)) + "/**/*" if path.is_dir() else glob.escape(str(path)) for path in targets)
        inputs = SearchInputBuilder(file_selector=FileSelector(diagnostics=self._diagnostics, preserve_rule_aliases=True))
        results = StringSearcher(use_gitignore=settings.use_gitignore, input_builder=inputs).search(
            [PathSpec(patterns, (rule,))], self._working_path,
        ) if targets else ()
        eligible = SearchResultAssembler().exclude_rules_sources(results, self._working_path)
        findings = self.finding_converter.transform_direct_run_text(eligible)
        self._diagnostics.log_stage("direct.text", matches=len(findings))
        return self._report(findings, selected if settings.find_opts else None)

    def _preview(self, command: str, preview: Callable[[str], None] | None) -> bool:
        """Log the command and deliver it only for a preview request."""
        self._diagnostics.log_command(command)
        if preview is None:
            return False
        preview(command)
        return True

    def _find_builder(self, settings: DirectRunSettings) -> FindBuilder | None:
        if settings.find_opts is None:
            return None
        return FindBuilder(
            settings.scan_paths, settings.find_opts, working_path=self._working_path, bin_path=settings.find_bin_path,
        )

    def _report(self, findings: list[Finding], selected: tuple[Path, ...] | None) -> Report:
        """Count eligible selected paths and log the report totals."""
        builder = ReportBuilder(self._working_path)
        report = builder.build(findings, selected_file_count=builder.count_selected_files(selected))
        self._diagnostics.log_report(report)
        return report

    def _log_configuration(self, settings: DirectRunSettings, engine: str) -> None:
        diagnostics = self._diagnostics
        diagnostics.log_stage("direct.configuration", targets=len(settings.scan_paths), use_gitignore=int(settings.use_gitignore))
        if settings.config_file is not None:
            diagnostics.log_detail("configuration", f"settings_path={diagnostics.format_path(settings.config_file)}", min_level=1)
        diagnostics.log_detail("configuration", f"engine={engine}")
        if diagnostics.is_enabled(3):
            diagnostics.log_detail("configuration", f"effective_settings={settings}", min_level=3)
        if settings.ignored_settings:
            diagnostics.log_detail("configuration", f"ignored_settings={settings.ignored_settings}")
