"""Discover, load, and associate authored YAML rule groups.

`RuleFileDiscover` finds Common files at configured rule paths and Scan files
under source roots. `RuleFileLoader` reads ordered rule, Base, and dispatch
documents. `RuleGroupLoader` validates declarations and commits component
associations for a complete batch.

Filename selection belongs to `RuleSelector` at preparation and generation
boundaries. `RuleConverter` owns scope conversion; `RuleGenerator` coordinates
conversion and output writing.
"""

from __future__ import annotations

import os
import re
from itertools import chain
from dataclasses import replace
from collections.abc import Mapping
from pathlib import Path

import yaml
from yaml.nodes import MappingNode, Node, SequenceNode

from ..constant import ENGINE_TEXT, RULE_APPLY
from ..annotation.directive_syntax import DYNAMIC_DIRECTIVE_NAMES, MESSAGE_SEVERITIES
from ..extended_directive.component import ComponentAssociator, ComponentRegistry
from ..extended_directive.directives import BaseDirective, DispatchStatement, LanguagesDirective, YamlAnnotationRule
from .rule_models import RuleEntry, RuleFile, RuleGroup


_DISPATCH_DIRECTIVE_PATTERN = re.compile(
    r"(?:" + "|".join(sorted(DYNAMIC_DIRECTIVE_NAMES | MESSAGE_SEVERITIES.keys())) + r")\s*(?:\(.*\))?"
)


class RuleLoadError(ValueError):
    """Raised when a rule-file can't be parsed or is malformed."""


class RuleFileDiscover:
    """Discovers ast-grep rule files under configured roots.

    Owns filesystem discovery only. Does not read file contents,
    generate configuration, or filter findings -- see `RuleFileLoader`,
    `RuleGenerator`, and `OccursFilter` for those.

    Parameters
    ----------
    rules_dir:
        Configured directory name containing rule files.
    skip_dir:
        Directory never descended into during discovery (the generated
        output root), so repeated runs don't re-discover their own
        output.
    """

    _YAML_EXTENSIONS = {".yaml", ".yml"}

    def __init__(self, rules_dir: str, skip_dir: Path | None = None) -> None:
        self.rules_dir = rules_dir
        self.skip_dir = skip_dir

    def scan_yml_files(self, path: Path, recursive: bool = True) -> list[Path]:
        """Return YAML rule files directly at, or under, `path`."""
        if path.is_file():
            return [path]
        if not path.is_dir():
            return []
        candidates = path.rglob("*") if recursive else path.iterdir()

        return sorted(
            candidate
            for candidate in candidates
            if candidate.is_file() and candidate.suffix.lower() in self._YAML_EXTENSIONS
        )

    def _discover_dirs(self, root: Path, is_scan: bool) -> list[Path]:
        """Return rule directories under a single `root`."""
        if not is_scan:
            if root.is_dir() and root.name == self.rules_dir:
                return [root]
            rule_dir = root / self.rules_dir
            if rule_dir.is_dir() and rule_dir != self.skip_dir:
                return [rule_dir]
            return []
        found: list[Path] = []
        for dirpath, dirnames, _filenames in os.walk(root):
            current = Path(dirpath)
            dirnames[:] = [name for name in dirnames if self.skip_dir is None or (current / name) != self.skip_dir]
            if current.name == self.rules_dir:
                found.append(current)
                dirnames[:] = []
        return sorted(found)

    def discover(self, roots: list[Path], is_scan: bool = False, pattern: re.Pattern[str] | None = None) -> list[RuleFile]:
        """Return Common or Scan rule files according to `is_scan`."""
        rule_files: list[RuleFile] = []
        seen_paths: set[Path] = set()

        for root in roots:
            discovery_root = root
            if not is_scan and (root.is_file() or (root.is_dir() and root.name == self.rules_dir)):
                discovery_root = root.parent

            rule_dirs = [root] if not is_scan and root.is_file() else self._discover_dirs(root, is_scan)
            for rule_dir in rule_dirs:
                for file in self.scan_yml_files(rule_dir):
                    if file in seen_paths:
                        continue
                    if pattern is not None and not pattern.search(file.name):
                        continue

                    seen_paths.add(file)
                    is_root = rule_dir.is_file() or file.parent == rule_dir
                    base_path = rule_dir.parent if is_scan else None

                    rule_files.append(
                        RuleFile(
                            file_path=file,
                            root_path=discovery_root,
                            is_root=is_root,
                            is_scan_rule=is_scan,
                            base_path=base_path,
                        )
                    )

        return sorted(rule_files, key=lambda rule_file: rule_file.file_path)


class RuleFileLoader:
    """Loads rule metadata from already-discovered ast-grep rule files.

    Does not discover files, rewrite rule content, run ast-grep, or
    filter findings -- see `RuleFileDiscover`, `RuleGenerator`, and
    `OccursFilter` for those.
    """

    # ------------------------------------------------------------------
    # Extraction
    # ------------------------------------------------------------------

    def load_group(self, rule_file: RuleFile) -> RuleGroup:
        """Read one rule-file and convert its documents into a rule group."""
        rule_entries, dispatch_statements = self._load_file(rule_file)
        return RuleGroup(rule_file=rule_file, rule_entries=rule_entries, dispatch_statements=dispatch_statements)

    def _load_entries(self, path: Path) -> list[RuleEntry]:
        """Read and validate rule entries from one YAML rule file."""
        rule_file = RuleFile(file_path=path, root_path=path.parent, base_path=None, is_root=True, is_scan_rule=False)
        rule_entries, _dispatch_statements = self._load_file(rule_file)
        return rule_entries

    def _load_file(self, rule_file: RuleFile) -> tuple[list[RuleEntry], list[DispatchStatement]]:
        """Compose each document once and safely construct values from those nodes."""
        with rule_file.file_path.open(encoding="utf-8", newline="") as source:
            text = source.read()
        loader: yaml.SafeLoader | None = None
        try:
            loader = yaml.SafeLoader(text)
            return self._load_documents(rule_file, loader)
        except yaml.YAMLError as exc:
            raise RuleLoadError(f"rule-file is not valid YAML: {rule_file.file_path}: {exc}") from exc
        finally:
            if loader is not None:
                loader.dispose()

    def _load_documents(
        self, rule_file: RuleFile, loader: yaml.SafeLoader,
    ) -> tuple[list[RuleEntry], list[DispatchStatement]]:
        """Normalize documents in order while keeping the active Base local."""
        active_base: BaseDirective | None = None
        rule_entries: list[RuleEntry] = []
        dispatch_statements: list[DispatchStatement] = []
        document_ordinal = 0
        while loader.check_node():
            node = loader.get_node()
            document_ordinal += 1
            if node is None:
                continue
            if loader.construct_object(node, deep=True) is None:
                continue
            if isinstance(node, MappingNode):
                top_pairs = self._mapping_pairs(node, loader)
                top_keys = [key for key, _key_node, _value_node, _value in top_pairs]
                if "base" in top_keys or "dispatch" in top_keys:
                    if len(top_keys) != 1:
                        raise self._document_error(
                            rule_file.file_path, document_ordinal, "base or dispatch must be the only top-level key"
                        )
                    key, _key_node, value_node, _value = top_pairs[0]
                    if key == "base":
                        active_base = self._parse_base(value_node, loader, rule_file.file_path, document_ordinal)
                    elif not rule_file.is_scan_rule:
                        raise self._document_error(
                            rule_file.file_path, document_ordinal, "dispatch is not supported in a Common RuleFile"
                        )
                    else:
                        dispatch_statements.append(
                            self._parse_dispatch(value_node, loader, rule_file.file_path, document_ordinal, active_base)
                        )
                    continue
            self._validate_unique_mapping_nodes(node, loader, rule_file.file_path, document_ordinal)
            for entry_node in self._entry_nodes(node):
                entry_data = loader.construct_object(entry_node, deep=True)
                if not {"id", "engine"}.intersection(entry_data):
                    continue
                effective_data = self._inherit_base(entry_data, active_base)
                try:
                    entry = RuleEntry(
                        effective_data, source_path=rule_file.file_path,
                        document_ordinal=document_ordinal,
                        source_line=entry_node.start_mark.line + 1,
                        source_column=entry_node.start_mark.column + 1,
                    )
                except ValueError as exc:
                    raise self._document_error(rule_file.file_path, document_ordinal, str(exc)) from exc
                rule_entries.append(entry)
        return rule_entries, dispatch_statements

    def _entry_nodes(self, node: Node) -> list[MappingNode]:
        """Flatten ordinary sequence documents without losing declaration marks."""
        if isinstance(node, MappingNode):
            return [node]
        if isinstance(node, SequenceNode):
            return [entry for child in node.value for entry in self._entry_nodes(child)]
        return []

    def _parse_base(self, node: Node, loader: yaml.SafeLoader, path: Path, document_ordinal: int) -> BaseDirective:
        if not isinstance(node, MappingNode):
            raise self._document_error(path, document_ordinal, "base must be a mapping")
        pairs = self._mapping_pairs(node, loader)
        data = self._unique_mapping(pairs, path, document_ordinal, "base")
        try:
            return BaseDirective.parse(data, source_path=path, document_ordinal=document_ordinal)
        except ValueError as error:
            raise self._document_error(path, document_ordinal, str(error)) from error

    def _parse_dispatch(self, node: Node, loader: yaml.SafeLoader, path: Path, document_ordinal: int, active_base: BaseDirective | None) -> DispatchStatement:
        if not isinstance(node, MappingNode):
            raise self._document_error(path, document_ordinal, "dispatch must be a mapping")
        pairs = self._mapping_pairs(node, loader)
        context: dict[str, object] = {}
        directives: list[tuple[str, Node, object]] = []
        items_node: Node | None = None
        context_keys = {"language", "languages", "files", "file_extensions"}

        for key, key_node, value_node, value in pairs:
            self._validate_unique_mapping_nodes(value_node, loader, path, document_ordinal)
            if not isinstance(key, str):
                raise self._document_error(path, document_ordinal, "dispatch keys must be strings")
            if key in context_keys:
                if key == "file_extensions":
                    raise self._document_error(
                        path, document_ordinal, "file_extensions is inherited from base and is not allowed in dispatch"
                    )
                if key in context:
                    raise self._document_error(path, document_ordinal, f"dispatch context key is duplicated: {key}")
                context[key] = value
                continue
            if key == "items":
                if items_node is not None:
                    raise self._document_error(path, document_ordinal, "dispatch items is duplicated")
                items_node = value_node
                continue
            if not self._is_dispatch_directive(key):
                raise self._document_error(path, document_ordinal, f"unsupported dispatch directive: {key}")
            directives.append((key, key_node, value))

        if items_node is not None and directives:
            raise self._document_error(path, document_ordinal, "dispatch cannot mix direct directives and items")
        if items_node is not None:
            directives = self._parse_dispatch_items(items_node, loader, path, document_ordinal)
        if not directives:
            raise self._document_error(path, document_ordinal, "dispatch must contain at least one directive")

        requires_language = any(name.partition("(")[0].strip() not in MESSAGE_SEVERITIES for name, _, _ in directives)
        languages = self._dispatch_languages(context, active_base, path, document_ordinal, required=requires_language)
        files = self._dispatch_files(context, active_base, path, document_ordinal)
        file_extensions = active_base.file_extensions if active_base else None
        yaml_annotations = tuple(
            self._normalize_yaml_annotation(YamlAnnotationRule(
                name=name,
                value=value,
                directive_ordinal=ordinal,
                document_ordinal=document_ordinal,
                source_path=path,
                source_line=key_node.start_mark.line + 1,
                source_column=key_node.start_mark.column + 1,
                source_byte_offset=len(key_node.start_mark.buffer[:key_node.start_mark.pointer].encode("utf-8")),
            ))
            for ordinal, (name, key_node, value) in enumerate(directives, start=1)
        )
        return DispatchStatement(
            languages=languages,
            files=files,
            file_extensions=file_extensions,
            yaml_annotations=yaml_annotations,
            source_path=path,
            document_ordinal=document_ordinal,
        )

    def _parse_dispatch_items(
        self, node: Node, loader: yaml.SafeLoader, path: Path, document_ordinal: int
    ) -> list[tuple[str, Node, object]]:
        if not isinstance(node, SequenceNode) or not node.value:
            raise self._document_error(path, document_ordinal, "dispatch items must be a non-empty sequence")

        directives: list[tuple[str, Node, object]] = []
        for item_node in node.value:
            item_pairs = self._mapping_pairs(item_node, loader)
            if len(item_pairs) != 1:
                raise self._document_error(
                    path, document_ordinal, "each dispatch item must contain exactly one directive"
                )
            key, key_node, _value_node, value = item_pairs[0]
            if not isinstance(key, str) or not self._is_dispatch_directive(key):
                raise self._document_error(path, document_ordinal, f"unsupported dispatch directive: {key}")
            directives.append((key, key_node, value))
        return directives

    def _dispatch_languages(self, context: dict[str, object], active_base: BaseDirective | None, path: Path, document_ordinal: int, *, required: bool = True) -> tuple[str, ...]:
        if "language" in context or "languages" in context:
            try:
                languages = LanguagesDirective.parse(context, "dispatch").languages
            except ValueError as error:
                raise self._document_error(path, document_ordinal, str(error)) from error
            return languages
        if active_base is not None and active_base.languages is not None:
            return active_base.languages
        if not required:
            return ()
        raise self._document_error(path, document_ordinal, "dispatch requires language or languages")

    def _dispatch_files(self, context: dict[str, object], active_base: BaseDirective | None, path: Path, document_ordinal: int) -> tuple[str, ...]:
        """Return the dispatch file scope; empty when omitted or ``[]`` (scope root)."""
        if "files" in context:
            return self._context_strings(context["files"], "dispatch files", path, document_ordinal)
        if active_base is not None and active_base.files is not None:
            return active_base.files
        return ()

    def _context_strings(self, value: object, field_name: str, path: Path, document_ordinal: int) -> tuple[str, ...]:
        if not isinstance(value, list) or not all(isinstance(item, str) and item.strip() for item in value):
            raise self._document_error(path, document_ordinal, f"{field_name} must be a list of non-empty strings")
        return tuple(value)

    def _normalize_yaml_annotation(self, annotation: YamlAnnotationRule) -> YamlAnnotationRule:
        """Retain the loaded scalar/list shape using the model's selector validation."""
        if annotation.name != RULE_APPLY:
            return annotation
        try:
            selectors = annotation.apply_selectors()
        except ValueError as error:
            raise self._document_error(
                annotation.source_path, annotation.document_ordinal, str(error)
            ) from error
        value = list(selectors) if isinstance(annotation.value, list) else selectors[0]
        return replace(annotation, value=value)

    def _is_dispatch_directive(self, key: str) -> bool:
        if key == RULE_APPLY:
            return True
        return _DISPATCH_DIRECTIVE_PATTERN.fullmatch(key) is not None

    def _mapping_pairs(self, node: Node, loader: yaml.SafeLoader) -> list[tuple[object, Node, Node, object]]:
        """Construct ordered pairs through the file's existing safe constructor."""
        if not isinstance(node, MappingNode):
            return []
        return [
            (loader.construct_object(key_node, deep=True), key_node, value_node,
             loader.construct_object(value_node, deep=True))
            for key_node, value_node in node.value
        ]

    def _validate_unique_mapping_nodes(self, node: Node, loader: yaml.SafeLoader, path: Path, document_ordinal: int) -> None:
        if isinstance(node, MappingNode):
            pairs = self._mapping_pairs(node, loader)
            keys: list[object] = []
            for key, _key_node, value_node, _value in pairs:
                if any(key == existing_key for existing_key in keys):
                    raise self._document_error(path, document_ordinal, f"duplicate YAML key: {key}")
                keys.append(key)
                self._validate_unique_mapping_nodes(value_node, loader, path, document_ordinal)
            return
        if isinstance(node, SequenceNode):
            for child_node in node.value:
                self._validate_unique_mapping_nodes(child_node, loader, path, document_ordinal)

    def _unique_mapping(
        self, pairs: list[tuple[object, Node, Node, object]], path: Path, document_ordinal: int, name: str
    ) -> dict[str, object]:
        data: dict[str, object] = {}
        for key, _key_node, _value_node, value in pairs:
            if not isinstance(key, str):
                raise self._document_error(path, document_ordinal, f"{name} keys must be strings")
            if key in data:
                raise self._document_error(path, document_ordinal, f"duplicate {name} key: {key}")
            data[key] = value
        return data

    def _inherit_base(self, data: dict[str, object], active_base: BaseDirective | None) -> dict[str, object]:
        if active_base is None:
            return data
        inherited: dict[str, object] = {}
        if active_base.languages is not None and data.get("engine") != ENGINE_TEXT:
            inherited["languages"] = list(active_base.languages)
        if active_base.files is not None:
            inherited["files"] = list(active_base.files)
        if active_base.file_extensions is not None:
            inherited["file_extensions"] = list(active_base.file_extensions)
        if "language" in data or "languages" in data:
            inherited.pop("language", None)
            inherited.pop("languages", None)
        inherited.update(data)
        return inherited

    def _document_error(self, path: Path | None, document_ordinal: int, message: str) -> RuleLoadError:
        return RuleLoadError(f"{path} document {document_ordinal}: {message}")

    def load(self, rule_paths: list[Path]) -> list[RuleEntry]:
        """Return validated entries from the supplied rule files."""
        entries: list[RuleEntry] = []
        rule_ids: dict[str, str] = {}
        
        for path in rule_paths:
            for rule_entry in self._load_entries(path):
                entries.append(rule_entry)
                if not rule_entry.rule_id:
                    continue
                if rule_entry.rule_id in rule_ids:
                    raise RuleLoadError(
                        f"duplicate rule id: {rule_entry.rule_id!r}: "
                        f"{rule_ids[rule_entry.rule_id]} and {rule_entry.source_location}"
                    )
                rule_ids[rule_entry.rule_id] = rule_entry.source_location

        return entries


class RuleGroupLoader:
    """Load rule groups and associate component directives during loading."""

    def __init__(self, file_loader: RuleFileLoader, component_registry: ComponentRegistry | None = None) -> None:
        self.file_loader = file_loader
        self.component_registry = (
            component_registry if component_registry is not None else ComponentRegistry()
        )
        self.component_associator = ComponentAssociator(self.component_registry)
        self._declared_ids: dict[str, str] = {}

    def clear(self) -> None:
        """Clear component groups and their associations."""
        self.component_registry.clear()
        self._declared_ids.clear()

    def load_groups(self, rule_files: list[RuleFile]) -> list[RuleGroup]:
        """Load, register, and associate all supplied rule files."""
        rule_groups = [self.file_loader.load_group(rule_file) for rule_file in rule_files]

        self.associate_groups(rule_groups)
        return rule_groups

    def validate_groups(self, rule_groups: list[RuleGroup]) -> None:
        """Reject duplicate declarations before registration or rule-ID filtering."""
        self._validated_declarations(rule_groups)

    def _validated_declarations(self, rule_groups: list[RuleGroup]) -> dict[str, str]:
        """Build declaration state locally without exposing or committing it."""
        declarations = dict(self._declared_ids)
        for group in rule_groups:
            for entry in group.rule_entries:
                if not entry.rule_id:
                    continue
                previous = declarations.get(entry.rule_id)
                location = entry.source_location if entry.source_path else str(group.rule_file.file_path)
                if previous is not None:
                    raise RuleLoadError(
                        f"duplicate rule id: {entry.rule_id!r}: "
                        f"{previous} and {location}"
                    )
                declarations[entry.rule_id] = location
        return declarations

    def associate_groups(self, rule_groups: list[RuleGroup]) -> None:
        """Validate a loaded batch locally, then register and associate canonical objects."""
        declarations = self._validated_declarations(rule_groups)
        candidate_registry = ComponentRegistry()
        for group in chain(self.component_registry.component_groups.values(), rule_groups):
            candidate_registry.register_group(replace(group, rule_entries=list(group.rule_entries)))
        candidate_associator = ComponentAssociator(candidate_registry)
        associations = [
            association
            for group in rule_groups
            for association in candidate_associator.prepare_associations(group)
        ]
        for group in rule_groups:
            self.component_registry.register_group(group)
        self.component_associator.apply_associations(associations)
        self._declared_ids = declarations

    def associated_component_groups(self) -> list[RuleGroup]:
        """Return component groups selected during loading."""
        return self.component_registry.associated_component_groups()
