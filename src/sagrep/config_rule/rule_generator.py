"""Rule generation: convert rule files and write them under an output root.

The module is split by reason to change; ``RuleGenerator`` only
orchestrates its collaborators:

- ``RuleSelector`` (see ``rule_selection.py``) -- filename and rule-id filtering.
- ``RuleOutputPathResolver`` -- output-name derivation, path resolution, and
    collision detection.
- ``YamlRuleWriter`` -- YAML serialization.
- ``RuleConverter`` (see ``rule_converter.py``) -- language expansion,
  path scoping, and ``metadata.find`` stamping.

Component/apply extension output reuses the same write flow: associated
groups are converted, stamped, and written like any other rule file;
only their entries, flat ``RuleFile`` context, and ``comps/`` destination are
prepared first.
"""

from __future__ import annotations

import re
import shutil
from dataclasses import replace
from pathlib import Path, PurePosixPath

import yaml

from ..shared.types import JsonObject
from ..diagnostics import Diagnostics
from ..constant import DIR_COMPONENTS, FILENAME_SEPARATOR, DIR_SCAN, YML_EXT
from .config_models import Config, Env
from ..extended_directive.component import ComponentRegistry
from ..extended_directive.comment_apply import CommentApplySelection
from ..extended_directive.directives import ApplyDirective
from .rule_converter import RuleConverter
from .rule_loader import RuleFileLoader, RuleGroupLoader
from .rule_models import RuleEntry, RuleFile, RuleGroup
from .rule_scope_filter import RuleScopeFilter
from .rule_selection import RuleSelector


class RuleGenerationError(Exception):
    """Raised when a discovered rule-file can't be converted or written."""


class RuleOutputPathResolver:
    """Resolve output names and reject collisions.

    Output names are derived from the supplied ``RuleFile`` context. Normal
    Scan names include rule scope directories; component contexts are
    prepared with a flat root and therefore use the original rule-file basename.
    """

    def __init__(self, rules_dir: str) -> None:
        self.rules_dir = rules_dir
        self._seen_paths: dict[Path, Path] = {}

    def reset(self) -> None:
        """Clear collision state for a new generation lifecycle."""
        self._seen_paths.clear()

    def resolve_batch(self, contexts: list[tuple[RuleFile, Path]]) -> list[Path]:
        """Reserve output paths only after the entire supplied batch is collision-free."""
        pending = dict(self._seen_paths)
        paths: list[Path] = []
        for rule_file, destination in contexts:
            output_file = destination / self._derive_file_name(rule_file)
            if output_file in pending:
                raise RuleGenerationError(
                    f"generated filename collision: {output_file.name!r} "
                    f"from both {pending[output_file]} and {rule_file.file_path}"
                )
            pending[output_file] = rule_file.file_path
            paths.append(output_file)
        self._seen_paths = pending
        return paths

    def _derive_file_name(self, rule_file: RuleFile) -> str:
        """Fold the rule file's scope directories into its output name."""
        prefix = self._scope_prefix(rule_file)
        parts = [*prefix.split("/"), rule_file.file_path.stem] if prefix else [rule_file.file_path.stem]

        return f"{FILENAME_SEPARATOR.join(parts)}.{YML_EXT}"

    def _scope_prefix(self, rule_file: RuleFile) -> str:
        parts = list(rule_file.file_path.parent.relative_to(rule_file.root_path).parts)
        if rule_file.is_root and parts:
            parts.pop()
        elif self.rules_dir in parts:
            parts.remove(self.rules_dir)

        return PurePosixPath(*parts).as_posix() if parts else ""


class YamlRuleWriter:
    """Serialize generated rule documents as YAML files."""

    def _order_document(self, document: JsonObject) -> JsonObject:
        """Return a document with its rule ID serialized before other keys."""
        if "id" not in document:
            return document

        return {"id": document["id"], **document}

    def write(self, documents: list[JsonObject], output_file: Path) -> Path:
        """Serialize ``documents`` as a multi-document YAML file."""
        output_file.parent.mkdir(parents=True, exist_ok=True)

        with open(output_file, "w", encoding="utf-8", newline="\n") as f:
            yaml.dump_all(
                [self._order_document(document) for document in documents],
                f,
                sort_keys=False,
                allow_unicode=True,
                explicit_start=True,
            )

        return output_file


class RuleGenerator:
    """Orchestrates rule generation: select, load, convert, and write.

    Loading and association are delegated to ``RuleGroupLoader``. This class
    prepares component output groups and sends every group through one write
    flow; normal entries are selected at that boundary.

    Parameters
    ----------
    loader:
        Reads one discovered rule file as a ``RuleGroup``. Multi-file loading
        and component association are coordinated by ``RuleGroupLoader``.
    converter:
        Shared rule converter used for every generated rule document.
    component_registry:
        Shared registry used by component loading and association. The caller
        owns this state so generator and other processing paths use the same
        component instances.
    config:
        Supplies rule-directory naming, filename/ID filters, and native path
        compatibility settings.
    env:
        Supplies the generated output root. Scan rules use its ``scan``
        subdirectory; selected components use ``comps``.
    """

    def __init__(
        self,
        loader: RuleFileLoader,
        converter: RuleConverter,
        component_registry: ComponentRegistry,
        config: Config,
        env: Env,
        *, selector: RuleSelector | None = None, yaml_writer: YamlRuleWriter | None = None,
        scope_filter: RuleScopeFilter | None = None, group_loader: RuleGroupLoader | None = None,
        diagnostics: Diagnostics | None = None, legacy_globs: bool = False,
    ) -> None:
        output_path = env.gen_path
        rules_dir = config.rules_dir

        self.config = config
        self._legacy_globs = legacy_globs
        self._diagnostics = diagnostics
        self.converter = converter
        self.output_path = output_path.resolve()

        self.selector = selector if selector is not None else RuleSelector(
            config.rule_filter_files, config.rule_filter_ids,
            include_rules=config.has_rule_filter or not config.rule_filter_annotations,
            diagnostics=diagnostics,
        )
        self.output_path_resolver = RuleOutputPathResolver(rules_dir)
        self.yaml_writer = yaml_writer if yaml_writer is not None else YamlRuleWriter()
        self.scope_filter = scope_filter if scope_filter is not None else RuleScopeFilter()
        self.component_registry = component_registry
        self.group_loader = (
            group_loader if group_loader is not None
            else RuleGroupLoader(loader, component_registry=self.component_registry)
        )
        self._executable_entries: tuple[RuleEntry, ...] = ()

    @property
    def executable_entries(self) -> tuple[RuleEntry, ...]:
        """Return final entries from successfully written or validated batches."""
        return self._executable_entries

    def _remove_output_dir(self) -> None:
        """Delete the generated output root on disk."""
        if self.output_path.exists():
            shutil.rmtree(self.output_path)

    def clean(self) -> None:
        """Remove the output root so no stale generated files linger."""
        self._remove_output_dir()
        self.output_path_resolver.reset()
        self.group_loader.clear()
        self._executable_entries = ()

    def prepare_rules(
        self, rule_groups: list[RuleGroup],
        *, comment_apply_selections: tuple[CommentApplySelection, ...] = (), reuse: bool = False,
        string_metadata_only: bool = False,
    ) -> list[Path]:
        """Prepare one complete Scan invocation; write native YAML or validate its cache.

        Reuse never creates, removes, or writes files. Current original conditions
        remain in memory even when the unchanged native files are reused.
        """
        self._executable_entries = ()
        self.output_path_resolver.reset()
        prepared = self.prepare_output(rule_groups, comment_apply_selections=comment_apply_selections)
        if reuse:
            paths = self._validate_reused(prepared, string_metadata_only=string_metadata_only)
        else:
            self._remove_output_dir()
            paths = self._write_batch(prepared, string_metadata_only=string_metadata_only)
        self._executable_entries = tuple(entry for entries, _path in prepared for entry in entries)
        return paths

    def prepare_output(
        self, rule_groups: list[RuleGroup],
        *, comment_apply_selections: tuple[CommentApplySelection, ...] = (),
    ) -> list[tuple[list[RuleEntry], Path]]:
        """Validate converted groups and reserve paths without reading or writing output files."""
        groups = self._output_groups(
            [group for group in rule_groups if not group.rule_file.is_scan_rule], False, (),
        )
        groups.extend(self._output_groups(
            [group for group in rule_groups if group.rule_file.is_scan_rule], True,
            comment_apply_selections,
        ))
        return self._prepare_output_batch(groups)

    def generate(
        self, rule_files: list[RuleFile], is_scan: bool,
        *, comment_apply_selections: tuple[CommentApplySelection, ...] = (),
    ) -> list[Path]:
        """Convert, rewrite, and write out each discovered rule file.

        ``is_scan`` selects the generation mode and output directory. For
        Scan rules, ``RuleFile.base_path`` supplies their owning source scope.
        Applies recorded during a scan run are
        emitted as component files at the end of that run.

        Returns the list of generated file paths.
        """
        return self.write_prepared_groups(
            self._load_rule_groups(rule_files), is_scan,
            comment_apply_selections=comment_apply_selections,
        )

    def write_prepared_groups(
        self, rule_groups: list[RuleGroup], is_scan: bool,
        *, comment_apply_selections: tuple[CommentApplySelection, ...] = (),
    ) -> list[Path]:
        """Write a validated AST batch, including source-local Comment selections.

        Original YAML and source files are not read at this boundary. Resolved
        selections must use this generator's canonical registered components.
        """
        prepared = self._prepare_output_batch(self._output_groups(
            rule_groups, is_scan, comment_apply_selections,
        ))
        paths = self._write_batch(prepared)
        self._executable_entries += tuple(entry for entries, _path in prepared for entry in entries)
        return paths

    def _output_groups(
        self, rule_groups: list[RuleGroup], is_scan: bool,
        comment_apply_selections: tuple[CommentApplySelection, ...],
    ) -> list[tuple[RuleGroup, Path]]:
        """Collect ordinary and selected component groups with their destinations."""
        if comment_apply_selections and not is_scan:
            raise RuleGenerationError("Comment apply selections require final Scan generation")
        destination = self.output_path / DIR_SCAN if is_scan else self.output_path
        groups = [(group, destination) for group in rule_groups]
        if is_scan:
            comment_files = self._comment_component_files(comment_apply_selections)
            groups.extend(
                (self._component_output_group(group, comment_files), self.output_path / DIR_COMPONENTS)
                for group in self.component_registry.component_groups.values()
                if group.associated_apply_directives or any(
                    entry.rule_id in comment_files for entry in group.component_rule_entries()
                )
            )
        return groups

    def _write_batch(
        self, prepared: list[tuple[list[RuleEntry], Path]], *, string_metadata_only: bool = False,
    ) -> list[Path]:
        """Serialize a fully validated batch, preserving the empty-AST directory path."""
        if not prepared:
            # An empty rule directory lets the single native scan return an empty array.
            self.output_path.mkdir(parents=True, exist_ok=True)
        return [self.yaml_writer.write([
            self._native_document(entry, string_metadata_only=string_metadata_only) for entry in entries
        ], path) for entries, path in prepared]

    def _native_document(self, entry: RuleEntry, *, string_metadata_only: bool = False) -> JsonObject:
        """Build the same native document for serialization and read-only cache validation."""
        document = entry.to_dict()
        metadata = document.get("metadata")
        if string_metadata_only and isinstance(metadata, dict):
            compatible_metadata = {key: value for key, value in metadata.items() if isinstance(value, str)}
            if compatible_metadata:
                document["metadata"] = compatible_metadata
            else:
                document.pop("metadata")
        return self.converter.path_converter.format_native_document(
            document, legacy_path=self.config.legacy_path, legacy_globs=self._legacy_globs,
        )

    def _validate_reused(
        self, prepared: list[tuple[list[RuleEntry], Path]], *, string_metadata_only: bool = False,
    ) -> list[Path]:
        """Compare cached native documents by final ID without restoring conditions."""
        paths = sorted(
            path for path in self.output_path.rglob("*")
            if path.is_file() and path.suffix.lower() in {".yml", ".yaml"}
        )
        expected = {
            entry.rule_id: self._native_document(entry, string_metadata_only=string_metadata_only)
            for entries, _path in prepared for entry in entries
        }
        cached: dict[str, JsonObject] = {}
        try:
            for path in paths:
                with path.open(encoding="utf-8") as source:
                    for document in yaml.safe_load_all(source):
                        if document is None:
                            continue
                        if not isinstance(document, dict):
                            raise ValueError(f"expected a native rule mapping in {path}")
                        rule_id = document.get("id")
                        if not isinstance(rule_id, str) or not rule_id:
                            raise ValueError(f"missing native rule ID in {path}")
                        if rule_id in cached:
                            raise ValueError(f"duplicate cached native rule ID {rule_id!r}")
                        cached[rule_id] = document
            if cached != expected:
                raise ValueError("cached native rules differ from the current original rules")
        except (ValueError, OSError, yaml.YAMLError) as exc:
            raise RuleGenerationError(f"Regenerate rules without --no-rules-generation: {exc}") from exc
        return paths

    def _comment_component_files(
        self, selections: tuple[CommentApplySelection, ...],
    ) -> dict[str, list[str]]:
        """Collect exact targets without changing component association state."""
        files_by_component: dict[str, list[str]] = {}
        for selection in selections:
            source_file = self.converter.path_converter.resolve_pattern(
                selection.source_path.resolve().as_posix(), selection.apply_directive.base_path,
            )
            for component in selection.components:
                target = self.component_registry.get_component_by_id(component.rule_id)
                if target is None or target[1] is not component:
                    raise RuleGenerationError(
                        f"Comment apply component is not registered: {component.rule_id!r} for {selection.source_path}"
                    )
                files = files_by_component.setdefault(component.rule_id, [])
                if source_file not in files:
                    files.append(source_file)
        return files_by_component

    def _component_output_group(self, rule_group: RuleGroup, comment_files: dict[str, list[str]]) -> RuleGroup:
        """Build the group written to ``comps/`` from one component group.

        Combines YAML association scopes and per-component Comment sources.
        Canonical entries and their association lists remain untouched.
        """
        rule_file = rule_group.rule_file
        rule_entries = []
        for rule_entry in rule_group.component_rule_entries():
            if not self.selector.can_select_ast_entry(rule_entry):
                continue
            source_files = comment_files.get(rule_entry.rule_id, [])
            if not rule_entry.is_associated() and not source_files:
                continue
            try:
                document = self._component_association_document(rule_entry, source_files, rule_file)
            except ValueError as exc:
                raise RuleGenerationError(f"failed to convert rule file: {rule_file.file_path}: {exc}") from exc
            if document["files"]:
                rule_entries.append(replace(rule_entry, data=document, associated_apply_directives=[]))
        return RuleGroup(rule_file=self._component_common_rule_file(rule_file), rule_entries=rule_entries)

    def _component_association_document(
        self, rule_entry: RuleEntry, source_files: list[str], rule_file: RuleFile,
    ) -> JsonObject:
        """Combine YAML scopes with Comment sources allowed by component restrictions."""
        scope = self.converter.convert_file_scope(rule_entry.to_dict(), rule_file)
        files = self._association_files(rule_entry)
        if source_files:
            files.extend(self.scope_filter.literal_pattern(path) for path in self.scope_filter.select_sources(scope, source_files))
        document = self.converter.file_extensions_converter.remove_file_extensions(scope)
        document["files"] = list(dict.fromkeys(files))
        return document

    def _component_common_rule_file(self, rule_file: RuleFile) -> RuleFile:
        """Return the Common-kind RuleFile used to write a component group."""
        return RuleFile(
            is_scan_rule=False,
            is_root=True,
            file_path=rule_file.file_path,
            root_path=rule_file.file_path.parent,
            base_path=None,
        )

    def _prepare_output_batch(
        self, groups: list[tuple[RuleGroup, Path]],
    ) -> list[tuple[list[RuleEntry], Path]]:
        """Validate final IDs and conversion before publishing entries or writing files."""
        entries_by_group: list[list[RuleEntry]] = []
        contexts: list[tuple[RuleFile, Path]] = []
        seen_ids = {entry.rule_id for entry in self._executable_entries}
        for group, destination in groups:
            entries = self._convert_group(group)
            for entry in entries:
                if entry.rule_id in seen_ids:
                    raise RuleGenerationError(f"duplicate executable rule ID {entry.rule_id!r}: {entry.source_location}")
                seen_ids.add(entry.rule_id)
            if entries:
                entries_by_group.append(entries)
                contexts.append((group.rule_file, destination))
        paths = self.output_path_resolver.resolve_batch(contexts)
        if self._diagnostics is not None:
            self._diagnostics.log_stage("conversion", executable_rules=sum(len(entries) for entries in entries_by_group), planned_files=len(paths))
            for entries, path in zip(entries_by_group, paths, strict=True):
                for entry in entries:
                    self._diagnostics.log_detail("conversion", f"id={entry.rule_id} source={self._diagnostics.format_source_location(entry.source_path, entry.source_location)} language={entry.data.get('language')} output={self._diagnostics.format_path(path)}")
                    if self._diagnostics.is_enabled(3):
                        self._diagnostics.log_detail("conversion", f"id={entry.rule_id} files={entry.data.get('files')} ignores={entry.data.get('ignores')}", min_level=3)
        return list(zip(entries_by_group, paths, strict=True))

    def _convert_group(self, rule_group: RuleGroup) -> list[RuleEntry]:
        """Select AST entries and delegate document conversion to the existing converter."""
        candidates = [
            entry for entry in rule_group.normal_rule_entries()
            if self.selector.can_select_ast_entry(entry)
        ]

        try:
            entries = self.converter.convert_entries(
                candidates,
                rule_file=rule_group.rule_file,
                matches_id=self.selector.matches_rule_id,
            )
        except (ValueError, OSError, yaml.YAMLError) as exc:
            raise RuleGenerationError(f"failed to convert rule file: {rule_group.rule_file.file_path}: {exc}") from exc

        return entries

    def _load_rule_groups(self, rule_files: list[RuleFile]) -> list[RuleGroup]:
        try:
            return self.group_loader.load_groups(self.selector.select_rule_files(rule_files))
        except (ValueError, OSError, yaml.YAMLError) as exc:
            raise RuleGenerationError(f"failed to load rule groups: {exc}") from exc

    def _association_files(self, rule_entry: RuleEntry) -> list[str]:
        """Resolve the apply scopes that select this component."""
        association_files = [
            association_file
            for apply_directive in rule_entry.associated_apply_directives
            for association_file in self._resolve_association_files(apply_directive)
        ]
        return list(dict.fromkeys(association_files))

    def _resolve_association_files(self, apply_directive: ApplyDirective) -> list[str]:
        """Resolve one apply directive relative to the configured base root."""
        path_converter = self.converter.path_converter

        if not apply_directive.files and not apply_directive.file_extensions:
            return [
                path_converter.scope_pattern(apply_directive.base_path)
            ]

        file_patterns = self.converter.file_extensions_converter.convert_file_scopes(
            apply_directive.files, apply_directive.file_extensions
        )

        return [
            path_converter.resolve_pattern(
                file_pattern,
                apply_directive.base_path,
            )
            for file_pattern in file_patterns
        ]
