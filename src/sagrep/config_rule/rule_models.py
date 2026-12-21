"""Object models for loaded ast-grep rules and generation directives."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from pathlib import Path

from ..shared.types import JsonObject
from ..constant import ENGINE_AST, ENGINE_RAW, META_OCCURS, RULE_COMPONENT
from ..extended_directive.directives import (
    ApplyDirective,
    DispatchStatement,
    OccursDirective,
)


@dataclass
class RuleEntry:
    """Represent one loaded rule entry.

    Raw rule data remains available for serialization, while the model exposes
    route, component, and association state to preparation and generation collaborators.
    """

    data: JsonObject
    
    # Apply directives associated with this component.
    associated_apply_directives: list[ApplyDirective] = field(default_factory=list)
    source_path: Path | None = field(default=None, repr=False, compare=False)
    document_ordinal: int = field(default=0, repr=False, compare=False)
    source_line: int | None = field(default=None, repr=False, compare=False)
    source_column: int | None = field(default=None, repr=False, compare=False)
    authored_id: str | None = field(default=None, repr=False, compare=False)
    occurs: OccursDirective | None = field(init=False)

    def __post_init__(self) -> None:
        """Own and validate loaded data, then initialize its occurrence metadata."""
        if not isinstance(self.data, dict):
            raise TypeError("rule entry data must be a mapping")
        if not self.rule_id:
            raise ValueError(f"{self.source_location}: rule entry must have a non-empty string rule ID")
        self._validate_engine()
        self.data = deepcopy(self.data)
        metadata = self.data.get("metadata")
        occurs = self.data.get("occurs") if "occurs" in self.data else (
            metadata.get(META_OCCURS) if isinstance(metadata, dict) else None
        )
        self.occurs = OccursDirective.parse(occurs, self.source_path)

    @property
    def source_location(self) -> str:
        """Describe the physical declaration without changing serialized rule data."""
        location = str(self.source_path or '<rule>')
        if self.document_ordinal:
            location += f" document {self.document_ordinal}"
        if self.source_line is not None:
            location += f" line {self.source_line} column {self.source_column or 0}"
        return location

    def _validate_engine(self) -> None:
        """Validate the search engine and reject unsupported Raw Search fields."""
        context = f"{self.source_location}: rule {self.rule_id!r}"
        if "engine" not in self.data or self.data["engine"] == ENGINE_AST:
            return
        if self.data["engine"] != ENGINE_RAW:
            raise ValueError(f"{context}: engine must be {ENGINE_AST!r} or {ENGINE_RAW!r} when specified")
        if "language" in self.data or "languages" in self.data:
            raise ValueError(f"{context}: Raw Search does not support language or languages")
        if self.is_component:
            raise ValueError(f"{context}: Raw component rules are not supported")
        if "dispatch" in self.data:
            raise ValueError(f"{context}: Raw dispatch is not supported")

    @property
    def is_raw_rule(self) -> bool:
        """Return whether this validated entry belongs to Raw Search."""
        return self.data.get("engine") == ENGINE_RAW

    @property
    def rule_id(self) -> str:
        """Return the rule identifier stored in the raw rule data."""
        value = self.data.get("id")
        return value if isinstance(value, str) else ""

    @property
    def is_component(self) -> bool:
        """Return whether this entry is marked as a component."""
        return self.data.get(RULE_COMPONENT) is True

    def is_associated(self) -> bool:
        """Return whether an apply directive is associated with this component."""
        return bool(self.associated_apply_directives)

    def add_association(self, apply_directive: ApplyDirective) -> None:
        """Record an association with this rule once."""
        if apply_directive not in self.associated_apply_directives:
            self.associated_apply_directives.append(apply_directive)

    def to_dict(self) -> JsonObject:
        """Return a copy without the internal component marker."""
        return {
            key: deepcopy(value)
            for key, value in self.data.items()
            if key != RULE_COMPONENT
        }


@dataclass(frozen=True)
class RuleFile:
    """Describe one discovered rule file and its discovery scope. """

    # Scan rules or Common rules
    is_scan_rule: bool

    # Is root path.
    is_root: bool

    file_path: Path

    # `root_path` identifies the discovery root.
    root_path: Path

    # `base_path` identifies the local source scope used for Scan rule apply association.
    base_path: Path | None


@dataclass
class RuleGroup:
    """Group the loaded rules originating from one YAML file."""

    rule_file: RuleFile
    rule_entries: list[RuleEntry] = field(default_factory=list)
    # Apply directives associated with components in this group.
    associated_apply_directives: list[ApplyDirective] = field(default_factory=list)
    dispatch_statements: list[DispatchStatement] = field(default_factory=list)

    @property
    def rule_group_id(self) -> str:
        """Return the rule-file filename stem used for group association."""
        return self.rule_file.file_path.stem

    def normal_rule_entries(self) -> list[RuleEntry]:
        """Return ordinary AST rules that should be emitted in the rule output."""
        return [
            rule_entry
            for rule_entry in self.rule_entries
            if not rule_entry.is_component and not rule_entry.is_raw_rule
        ]

    def raw_rule_entries(self) -> list[RuleEntry]:
        """Return Raw Search entries in their original loading order."""
        return [
            rule_entry
            for rule_entry in self.rule_entries
            if rule_entry.is_raw_rule
        ]

    def component_rule_entries(self) -> list[RuleEntry]:
        """Return component rule entries in this group."""
        return [
            rule_entry
            for rule_entry in self.rule_entries
            if rule_entry.is_component
        ]

    def add_association(self, apply_directive: ApplyDirective) -> None:
        """Record one association once, preserving discovery order."""
        if apply_directive not in self.associated_apply_directives:
            self.associated_apply_directives.append(apply_directive)
