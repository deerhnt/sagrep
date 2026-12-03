"""Shared fixtures for rule preparation, marker extraction, and AST execution."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from sagrep.annotation import DetectedMarker
from sagrep.annotation.models import AnnotationResult
from sagrep.config_rule.config_loader import ConfigLoader
from sagrep.config_rule.config_models import Env
from sagrep.config_rule.rule_converter import FilePathConverter, RuleConverter
from sagrep.config_rule.rule_generator import RuleGenerator
from sagrep.extended_directive.component import ComponentRegistry
from sagrep.extended_directive.directives import DispatchStatement, YamlAnnotationRule
from sagrep.process.rule_scan import RuleScan, ScanInputs


class ObservedRunner(RuleScan):
    """Capture real stage handoffs for tests that inspect intermediate results."""

    inputs: ScanInputs | None = None
    annotation_matches: tuple[AnnotationResult, ...] = ()

    def _prepare_scan(self, selected_paths: tuple[Path, ...] | None = None) -> ScanInputs:
        inputs = super()._prepare_scan(selected_paths)
        self.inputs = inputs
        return inputs

    def _exclude_annotation_sources(self, results: tuple[AnnotationResult, ...]) -> tuple[AnnotationResult, ...]:
        matches = super()._exclude_annotation_sources(results)
        self.annotation_matches = matches
        return matches


def to_detected_markers(
    source_path: Path,
    findings: list[dict],
) -> tuple[DetectedMarker, ...]:
    """Convert native-style byte ranges and text to typed extractor inputs."""
    return tuple(
        DetectedMarker(
            source_path=source_path,
            start_byte=finding["range"]["byteOffset"]["start"],
            end_byte=finding["range"]["byteOffset"]["end"],
            detected_text=finding["text"],
        )
        for finding in findings
    )


def make_converter(base_path: Path, working_path: Path | None = None) -> RuleConverter:
    return RuleConverter(
        path_converter=FilePathConverter(
            base_path,
            working_path if working_path is not None else Path.cwd(),
        )
    )


def make_runner(config) -> RuleScan:
    """Initialize configuration paths and construct the configured Scan workflow."""
    return RuleScan(
        config,
        ConfigLoader().initialize(config, working_path=Path.cwd()),
    )


def make_generator(
    loader,
    converter: RuleConverter,
    output_path: Path,
    rules_dir: str = ".rules",
    rule_filter_files=None,
    rule_filter_ids=None,
    component_registry=None,
    *, legacy_path: bool = False,
) -> RuleGenerator:
    config = SimpleNamespace(
        rules_dir=rules_dir,
        legacy_path=legacy_path,
        rule_filter_files=rule_filter_files or [],
        rule_filter_ids=rule_filter_ids or [],
        has_rule_filter=bool(rule_filter_files or rule_filter_ids),
        rule_filter_annotations=frozenset(),
    )
    env = Env(
        sgconfig_base_path=output_path.parent,
        working_path=output_path.parent,
        rules_paths=[],
        gen_path=output_path,
    )
    return RuleGenerator(
        loader=loader,
        converter=converter,
        component_registry=component_registry or ComponentRegistry(),
        config=config,
        env=env,
    )


def make_apply_statement(selectors: list[str], files: tuple[str, ...] = ()) -> DispatchStatement:
    """Build normalized Html dispatch input for component association tests."""
    return DispatchStatement(
        languages=("Html",), files=files, file_extensions=None,
        yaml_annotations=(YamlAnnotationRule(
            name="apply", value=selectors, directive_ordinal=1, document_ordinal=1,
        ),),
    )
