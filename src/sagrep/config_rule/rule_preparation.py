"""Coordinate selected YAML preparation without search execution or output publication."""

from dataclasses import dataclass
from ..diagnostics import Diagnostics

from .rule_selection import RuleSelector
from .rule_loader import RuleGroupLoader
from .rule_models import RuleFile, RuleGroup
from .rule_converter import FilePathConverter
from ..string_search.models import PathSpec
from .string_rule_converter import StringRuleConverter, StringRuleInputs
from .yaml_dynamics import YamlDynamicInputs, YamlDynamicRulePreparer


@dataclass(frozen=True, slots=True)
class PreparedRules:
    """Retain distinct typed outputs from one successfully validated input batch."""

    rule_groups: tuple[RuleGroup, ...]
    string_inputs: tuple[StringRuleInputs, ...]
    dynamic_inputs: tuple[YamlDynamicInputs, ...]

    @property
    def string_path_specs(self) -> list[PathSpec]:
        """Return the ordered Text execution inputs without rebuilding rule metadata."""
        return [spec for rule_input in self.string_inputs for spec in rule_input.path_specs]


class RulePreparation:
    """Orchestrate selection, loading, search input preparation, and association at the preparation boundary."""

    def __init__(
        self, group_loader: RuleGroupLoader, selector: RuleSelector,
        path_converter: FilePathConverter,
        *, string_converter: StringRuleConverter | None = None,
        dynamic_preparer: YamlDynamicRulePreparer | None = None,
        diagnostics: Diagnostics | None = None,
    ) -> None:
        self._group_loader = group_loader
        self._selector = selector
        self._diagnostics = diagnostics
        self._string_converter = (
            string_converter if string_converter is not None else StringRuleConverter(path_converter)
        )
        self._dynamic_preparer = (
            dynamic_preparer if dynamic_preparer is not None else YamlDynamicRulePreparer(path_converter)
        )

    def prepare(self, rule_files: list[RuleFile], configured_path_globs: tuple[str, ...]) -> PreparedRules:
        """Validate every selected route before publishing inputs or association state."""
        selected_files = self._selector.select_rule_files(rule_files)
        groups = [
            self._group_loader.file_loader.load_group(rule_file)
            for rule_file in sorted(selected_files, key=lambda file: file.is_scan_rule)
        ]
        self._group_loader.validate_groups(groups)
        self._log_loaded_groups(groups)
        string_inputs = tuple(
            self._string_converter.convert(entry, group.rule_file, configured_path_globs)
            for group in groups
            for entry in self._selector.select_rule_entries(group.string_rule_entries())
        )
        dynamic_inputs = self._dynamic_preparer.prepare_batch(
            (statement, group.rule_file) for group in groups for statement in group.dispatch_statements
        )
        self._group_loader.associate_groups(groups)
        prepared = PreparedRules(tuple(groups), string_inputs, dynamic_inputs)
        self._log_associations(prepared)
        return prepared

    def _log_loaded_groups(self, groups: list[RuleGroup]) -> None:
        """Report declarations after batch validation without reloading YAML."""
        if self._diagnostics is None:
            return
        entries = [entry for group in groups for entry in group.rule_entries]
        self._diagnostics.log_stage(
            "yaml_loading", files=len(groups),
            ast=sum(not entry.is_string_rule and not entry.is_component for entry in entries),
            text=sum(entry.is_string_rule for entry in entries),
            components=sum(entry.is_component for entry in entries),
            dispatches=sum(len(group.dispatch_statements) for group in groups),
        )
        for entry in entries:
            route = "component" if entry.is_component else "text" if entry.is_string_rule else "ast"
            self._diagnostics.log_detail("yaml_loading", f"id={entry.rule_id} route={route} source={self._diagnostics.format_source_location(entry.source_path, entry.source_location)}")

    def _log_associations(self, prepared: PreparedRules) -> None:
        """Describe prepared scopes using the association owner's published results."""
        if self._diagnostics is None:
            return
        groups = self._group_loader.associated_component_groups()
        self._diagnostics.log_stage(
            "association", groups=len(groups),
            yaml_apply_directives=sum(
                len(statement.apply_yaml_annotations)
                for group in prepared.rule_groups for statement in group.dispatch_statements
            ),
            dynamic_inputs=len(prepared.dynamic_inputs),
            text_inputs=len(prepared.string_inputs),
        )
        for inputs in prepared.dynamic_inputs:
            self._diagnostics.log_detail(
                "yaml_dynamic", f"source={self._diagnostics.format_source_location(inputs.origin.source_path, inputs.origin.source_location)} language={inputs.language} "
                f"candidates={len(inputs.target_files)}",
            )
            if self._diagnostics.is_enabled(3):
                self._diagnostics.log_detail("yaml_dynamic", f"source={self._diagnostics.format_source_location(inputs.origin.source_path, inputs.origin.source_location)} path_globs={inputs.path_globs}", min_level=3)
        for group in groups:
            for entry in group.component_rule_entries():
                self._diagnostics.log_detail("association", f"component={entry.rule_id} scopes={len(entry.associated_apply_directives)}")
                if self._diagnostics.is_enabled(3):
                    self._diagnostics.log_detail("association", f"component={entry.rule_id} scopes={entry.associated_apply_directives}", min_level=3)
