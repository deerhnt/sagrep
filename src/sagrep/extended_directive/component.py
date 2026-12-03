"""Associate apply directives with component rules represented by models."""

from __future__ import annotations

from dataclasses import dataclass

from ..config_rule.rule_models import RuleEntry, RuleGroup
from .directives import ApplyDirective, YamlAnnotationRule


class UnknownAssociationTargetError(ValueError):
    """Raised when an apply selector matches no registered component."""


class ComponentRegistry:
    """Store canonical component groups and entries for association lookups."""

    def __init__(self) -> None:
        self.component_groups: dict[str, RuleGroup] = {}
        self.components: dict[str, RuleEntry] = {}
        self._component_owners: dict[str, RuleGroup] = {}

    def clear(self) -> None:
        """Discard all registered groups and their association state."""
        for rule_group in self.component_groups.values():
            rule_group.associated_apply_directives.clear()
            for rule_entry in rule_group.rule_entries:
                rule_entry.associated_apply_directives.clear()
        
        self.component_groups.clear()
        self.components.clear()
        self._component_owners.clear()

    def register_group(self, rule_group: RuleGroup) -> RuleGroup:
        """Register a loaded rule group and return its canonical instance."""
        component_entries = rule_group.component_rule_entries()
        if not component_entries:
            return rule_group

        rule_group_id = rule_group.rule_group_id
        registered_group = self.component_groups.get(rule_group_id)
        if registered_group is None:
            self.component_groups[rule_group_id] = rule_group
            registered_group = rule_group
            for component_entry in component_entries:
                self._index_component_entry(registered_group, component_entry)
        else:
            self._merge_component_entries(registered_group, component_entries)
        return registered_group

    def associated_component_groups(self) -> list[RuleGroup]:
        """Return registered groups selected by an apply directive."""
        return [
            group
            for group in self.component_groups.values()
            if group.associated_apply_directives
        ]

    def get_group_by_id(self, rule_group_id: str) -> RuleGroup | None:
        """Find a registered group by its rule-file filename identifier."""
        return self.component_groups.get(rule_group_id)

    def get_component_by_id(self, rule_id: str) -> tuple[RuleGroup, RuleEntry] | None:
        """Find the first registered component with ``rule_id``."""
        component_entry = self.components.get(rule_id)
        rule_group = self._component_owners.get(rule_id)
        
        if component_entry is None or rule_group is None:
            return None
        return rule_group, component_entry

    def _merge_component_entries(self, registered_group: RuleGroup, incoming_entries: list[RuleEntry]) -> None:
        for component_entry in incoming_entries:
            if component_entry.rule_id in self.components:
                continue
            registered_group.rule_entries.append(component_entry)
            self._index_component_entry(registered_group, component_entry)

    def _index_component_entry(self, rule_group: RuleGroup, component_entry: RuleEntry) -> None:
        """Index one first-registered component without replacing a canonical entry."""
        if component_entry.rule_id in self.components:
            return
        self.components[component_entry.rule_id] = component_entry
        self._component_owners[component_entry.rule_id] = rule_group


@dataclass(frozen=True, slots=True)
class PreparedComponentAssociation:
    """Retain validated component identities and one apply scope before mutation."""

    group_id: str
    component_ids: tuple[str, ...]
    apply_directive: ApplyDirective


class ComponentAssociator:
    """Resolve component selectors and commit validated association selections."""

    def __init__(self, registry: ComponentRegistry) -> None:
        self.registry = registry

    def prepare_associations(self, rule_group: RuleGroup) -> list[PreparedComponentAssociation]:
        """Resolve selectors without changing the registry or component entries."""
        if not rule_group.rule_file.is_scan_rule:
            return []
        base_path = rule_group.rule_file.base_path
        if base_path is None:
            raise ValueError("scan dispatch requires a rule-file base path")
        associations: list[PreparedComponentAssociation] = []
        for statement in rule_group.dispatch_statements:
            annotations = statement.apply_yaml_annotations
            if not annotations:
                continue
            apply_directive = ApplyDirective.parse(
                base_path=base_path, files=list(statement.files),
                file_extensions=list(statement.file_extensions) if statement.file_extensions is not None else None,
            )
            for annotation in annotations:
                associations.extend(self._prepare_selectors(apply_directive, annotation))
        return associations

    def apply_associations(self, associations: list[PreparedComponentAssociation]) -> None:
        """Commit previously resolved selections to the canonical registry objects."""
        for association in associations:
            group = self.registry.component_groups[association.group_id]
            group.add_association(association.apply_directive)
            for component_id in association.component_ids:
                self.registry.components[component_id].add_association(association.apply_directive)

    def _prepare_selectors(
        self, apply_directive: ApplyDirective, source: YamlAnnotationRule,
    ) -> list[PreparedComponentAssociation]:
        """Resolve canonical selectors without committing association state."""
        try:
            selectors = source.apply_selectors()
        except ValueError as error:
            raise ValueError(f"{error}{self._source_context(source)}") from error
        return [self._prepare_selector(apply_directive, selector, source) for selector in selectors]

    def _prepare_selector(
        self, apply_directive: ApplyDirective, selector: str,
        source: YamlAnnotationRule,
    ) -> PreparedComponentAssociation:
        if selector.startswith("{") and selector.endswith("}"):
            group = self.registry.get_group_by_id(selector[1:-1])
            if group is None:
                raise UnknownAssociationTargetError(
                    f"apply references an unknown rule group: {selector}{self._source_context(source)}"
                )
            return PreparedComponentAssociation(
                group.rule_group_id, tuple(entry.rule_id for entry in group.component_rule_entries()), apply_directive,
            )
        target = self.registry.get_component_by_id(selector)
        if target is None:
            raise UnknownAssociationTargetError(
                f"apply references an unknown component rule: {selector}{self._source_context(source)}"
            )
        group, entry = target
        return PreparedComponentAssociation(group.rule_group_id, (entry.rule_id,), apply_directive)

    def _source_context(self, source: YamlAnnotationRule) -> str:
        if source.source_path is None:
            return ""
        return f" ({source.source_location})"
