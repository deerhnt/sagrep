"""Orchestrate preparation, search execution, condition decisions, and output."""

from dataclasses import dataclass, replace
from itertools import chain
from pathlib import Path

from ..output_build.models import Finding, Report
from ..command import AstGrepCommand
from ..config_rule.config_models import Config, Env
from ..config_rule.rule_converter import FilePathConverter, RuleConverter
from ..config_rule.rule_generator import RuleGenerator
from ..config_rule.rule_loader import RuleFileDiscover, RuleFileLoader, RuleGroupLoader
from ..config_rule.rule_preparation import PreparedRules, RulePreparation
from ..config_rule.rule_models import RuleEntry
from ..diagnostics import Diagnostics
from ..shared.module import PathResolver
from ..annotation.comment_annotation import CommentAnnotationRuleExtractor
from ..annotation.comment_ignore import CommentIgnoreResolver, FileIgnoreSet
from ..annotation.comment_markers import CommentMarkerRouter, SourceCommentRoutes
from ..annotation.matcher import AnnotationMatcher
from ..annotation.models import AnnotationResult, CommentDynamicInputs
from ..annotation.messages import AnnotationMessagePreparer
from ..extended_directive.comment_apply import CommentApplyResolver
from ..extended_directive.component import ComponentRegistry
from ..extended_directive.occurs import AnnotationEvaluator, OccursFilter
from ..output_build.report_builder import ReportBuilder
from ..output_build.transformer import FindingConverter, PreTransformer
from .ast_search import AstSearch
from .source_scanner import SourceScanResults, SourceScanner
from ..raw_search.result_assembly import SearchResultAssembler


@dataclass(frozen=True, slots=True)
class ScanInputs:
    """Carry the preparation outputs needed by one configured Scan."""

    rule_entries: list[RuleEntry]
    rules: PreparedRules
    sources: SourceScanResults
    comment_inputs: tuple[CommentDynamicInputs, ...]
    messages: tuple[AnnotationResult, ...]
    ignores: FileIgnoreSet


class RuleScan:
    """Sequence pipeline components without implementing their internal policies."""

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
        """Configure pipeline collaborators and emit the environment diagnostic."""
        self.config = config
        self.env = env
        self.diagnostics = diagnostics if diagnostics is not None else Diagnostics()
        self.diagnostics.log_scan_configuration(config, env)
        self.pre_transformer = (
            pre_transformer if pre_transformer is not None else PreTransformer()
        )
        path_converter = FilePathConverter(
            self.env.sgconfig_base_path,
            self.env.working_path,
        )
        self.finding_converter = (
            finding_converter
            if finding_converter is not None
            else FindingConverter(path_converter, diagnostics=self.diagnostics)
        )

        for path in self.env.rules_paths:
            if not path.exists():
                raise FileNotFoundError(f"rules path does not exist: {path}")
        self._ast_search = AstSearch(self.diagnostics)
        self._command = self._ast_search.command_for_config(
            config, env.sgconfig_base_path, extra_args or [], command=command,
        )
        self.rule_converter = RuleConverter(path_converter)

        self.occurs_filter = occurs_filter if occurs_filter is not None else OccursFilter(diagnostics=self.diagnostics)
        self.component_registry = ComponentRegistry()
        self.rule_loader = rule_loader if rule_loader is not None else RuleFileLoader()
        self.rule_discover = (
            rule_discover if rule_discover is not None else RuleFileDiscover(self.config.rules_dir, skip_dir=self.env.gen_path)
        )

        self.report_builder = (
            report_builder if report_builder is not None else ReportBuilder(env.working_path)
        )
        self._annotation_matcher = annotation_matcher if annotation_matcher is not None else AnnotationMatcher(diagnostics=self.diagnostics)

    def run(self) -> Report:
        """Execute configured Scan and return its accepted findings."""
        selected_paths = self._ast_search.select_paths(self._command, self.config.find_opts is not None)
        findings, rule_count = self._run_scan(selected_paths)
        selected_file_count = self.report_builder.count_selected_files(
            selected_paths if self.config.find_opts else None, base_path=self._command.working_path,
        )
        report = self.report_builder.build(
            findings, selected_file_count=selected_file_count,
            selected_rule_count=rule_count if self.config.has_rule_filter else None,
        )
        self.diagnostics.log_report(report, details=True)
        return report

    def _run_scan(self, selected_paths: tuple[Path, ...] | None) -> tuple[list[Finding], int]:
        """Sequence Scan preparation, matching, evaluation, and conversion in pipeline order."""
        inputs = self._prepare_scan(selected_paths)
        rule_entries = inputs.rule_entries
        authored_ids = {entry.rule_id: entry.authored_id for entry in rule_entries if entry.authored_id}
        ast_matches = self._ast_search.search(
            self._command, self.pre_transformer, selected_paths, multiple_arrays=self.config.find_opts is not None,
            separate=self.config.separate, rule_entries=rule_entries,
        )
        ast_matches = inputs.ignores.filter_ast(ast_matches, self._command.working_path, authored_ids)
        annotation_matches = self._annotation_matcher.search_batch(
            inputs.rules.dynamic_inputs, inputs.comment_inputs,
            tuple(self.config.scan_paths), (self.env.gen_path,),
            **({"selected_paths": selected_paths} if selected_paths is not None else {}),
        )
        annotation_matches = self._exclude_annotation_sources(annotation_matches)
        annotation_matches = inputs.ignores.filter_annotations(annotation_matches)
        self.diagnostics.log_stage(
            "matching.annotation", groups=len(annotation_matches),
            matches=sum(len(result.matches) for result in annotation_matches),
        )
        ast_findings, zero_match_findings = self.occurs_filter.process(rule_entries, ast_matches)
        raw_groups = SearchResultAssembler().exclude_rules_sources(
            inputs.sources.raw_results, self.env.sgconfig_base_path,
        )
        raw_groups = inputs.ignores.filter_raw(raw_groups, self.env.sgconfig_base_path)
        raw_results = self.occurs_filter.process_raw(inputs.rules.raw_inputs, raw_groups)
        annotation_results = AnnotationEvaluator(
            self.occurs_filter.evaluator, diagnostics=self.diagnostics,
        ).process(annotation_matches)
        annotation_results = self._merge_annotation_messages(annotation_results, inputs)
        annotation_results = tuple(
            result for result in annotation_results
            if self.config.matches_annotation(result.directive.directive_name, is_yaml=result.route == "yaml")
        )
        findings = self.finding_converter.transform_branches(
            ast_findings, zero_match_findings, raw_results, annotation_results,
            input_base_path=self._command.working_path,
            rule_entries=rule_entries,
        )
        return findings, len(rule_entries) + len(inputs.rules.raw_inputs)

    def _merge_annotation_messages(self, results: tuple[AnnotationResult, ...], inputs: ScanInputs) -> tuple[AnnotationResult, ...]:
        """Merge terminal messages into their route's declaration order after dynamic evaluation."""
        if not inputs.messages:
            return results
        paths = chain(
            (group.rule_file.file_path for group in inputs.rules.rule_groups),
            inputs.sources.source_paths,
        )
        ranks: dict[Path, int] = {}
        for path in paths:
            ranks.setdefault(path.resolve(), len(ranks))
        return tuple(sorted((*results, *inputs.messages), key=lambda result: (
            result.route != "yaml",
            ranks.get(result.origin_path.resolve() if result.origin_path else None, len(ranks)),
            result.origin_byte_offset, result.directive.source_ordinal,
        )))

    def get_command(self) -> str:
        """Return the ast-grep command without shell directory changes."""
        return self._command.create()

    def _prepare_scan(self, selected_paths: tuple[Path, ...] | None = None) -> ScanInputs:
        """Prepare rule routes and shared file results before final AST YAML writing."""
        common_rule_files = self.rule_discover.discover(self.env.rules_paths, is_scan=False)
        self.diagnostics.log_common_rule_files(
            common_rule_files,
            self.env.working_path,
        )
        common_paths = {rule.file_path.resolve() for rule in common_rule_files}
        scan_rule_files = [
            rule for rule in self.rule_discover.discover(self.config.scan_paths, is_scan=True)
            if rule.file_path.resolve() not in common_paths
        ]
        self.diagnostics.log_stage("discovery", common=len(common_rule_files), scan=len(scan_rule_files))

        group_loader = RuleGroupLoader(self.rule_loader, component_registry=self.component_registry)
        generator = RuleGenerator(
            self.rule_loader, self.rule_converter, self.component_registry,
            config=self.config, env=self.env, group_loader=group_loader,
            diagnostics=self.diagnostics,
            legacy_globs=True,
        )
        group_loader.clear()
        preparation = RulePreparation(
            group_loader, generator.selector, self.rule_converter.path_converter,
            diagnostics=self.diagnostics,
        )
        rules = preparation.prepare(
            [*common_rule_files, *scan_rule_files],
            self.rule_converter.path_converter.source_globs(self.config.scan_paths),
        )
        sources = SourceScanner(
            self.env.sgconfig_base_path, tuple(self.config.scan_paths),
            (self.env.gen_path,), discover_comments=not self.config.no_annotations,
            use_gitignore=self.config.use_gitignore,
            diagnostics=self.diagnostics,
            selected_paths=selected_paths,
        ).scan(rules.raw_path_specs)
        routes = self._route_comment_sources(sources)
        ignores = CommentIgnoreResolver().resolve_sources(routes)
        if ignores:
            self.diagnostics.log_stage(
                "association.ignore",
                files=len(ignores),
                all=sum(policy.ignore_all for _, policy in ignores.items()),
            )
            for ignored_path, policy in ignores.items():
                scope = "all" if policy.ignore_all else ",".join(sorted(policy.rule_ids))
                self.diagnostics.log_detail(
                    "association.ignore",
                    f"path={self.diagnostics.format_path(ignored_path)} scope={scope}",
                )
        routes = ignores.filter_comment_routes(routes)
        selections = CommentApplyResolver(self.component_registry).resolve_sources(
            routes, self.env.sgconfig_base_path,
        )
        selections = ignores.filter_apply_selections(selections)
        comment_inputs = CommentAnnotationRuleExtractor().extract_sources(routes)
        preparer = AnnotationMessagePreparer()
        messages = preparer.prepare_yaml(rules.rule_groups) + preparer.prepare_comments(routes)
        if messages:
            self.diagnostics.log_stage("annotation.messages", prepared=len(messages))
        self.diagnostics.log_stage("association.comment", sources=len(routes), apply=len(selections), directives=len(comment_inputs))
        if self.diagnostics.is_enabled(3):
            for inputs in comment_inputs:
                self.diagnostics.log_detail("association.comment", str(inputs), min_level=3)
        generated_rule_paths = generator.prepare_rules(
            list(rules.rule_groups),
            comment_apply_selections=selections, reuse=self.config.no_rules_gen,
            string_metadata_only=True,
        )
        if self.config.no_rules_gen:
            self.diagnostics.log_rule_generation_skipped()
        else:
            self.diagnostics.log_generated_rule_files(generated_rule_paths, self.env.gen_path)
        return ScanInputs(list(generator.executable_entries), rules, sources, comment_inputs, messages, ignores)

    def _route_comment_sources(self, sources: SourceScanResults) -> tuple[SourceCommentRoutes, ...]:
        """Discard excluded marker groups before interpreting any directives."""
        router = CommentMarkerRouter()
        return tuple(
            SourceCommentRoutes(path, router.route(markers))
            for path, markers in zip(sources.source_paths, sources.marker_groups, strict=True)
            if not PathResolver.is_rule_source(path, self.env.sgconfig_base_path)
        )

    def _exclude_annotation_sources(self, results: tuple[AnnotationResult, ...]) -> tuple[AnnotationResult, ...]:
        """Filter matched sources while retaining all YAML declaration origins."""
        paths = {path for result in results for path, _ in result.matches}
        excluded_paths = {path for path in paths if PathResolver.is_rule_source(path, self.env.sgconfig_base_path)}
        if not excluded_paths:
            return results
        return tuple(
            replace(result, matches=tuple(match for match in result.matches if match[0] not in excluded_paths))
            if any(path in excluded_paths for path, _ in result.matches) else result
            for result in results
        )
