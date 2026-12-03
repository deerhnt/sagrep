"""Find raw scoped Annotation matches for a source or prepared batch."""

from __future__ import annotations

import re
from itertools import chain
from typing import TYPE_CHECKING
from pathlib import Path

from tree_sitter import Node, Parser

from .languages import LanguageConfig, language_config_for
from .models import (
    AnnotationFindRule, AnnotationFoundResult, AnnotationResult, CommentDynamicInputs, FoundMatch,
)
from ..string_search.preparation import FileSelector
from ..diagnostics import Diagnostics
from ..shared.module import PathResolver

if TYPE_CHECKING:
    from ..config_rule.yaml_dynamics import YamlDynamicInputs
from .scope import AnnotationScopeResolver
from .search import ScopeTextSearcher
from .source import SourceText

_REGEX_FLAGS: dict[str, re.RegexFlag] = {
    "i": re.IGNORECASE,
    "m": re.MULTILINE,
    "s": re.DOTALL,
}


class AnnotationMatcher:
    """Execute search-only rules and retain raw matches independently of evaluation."""

    def __init__(
        self, *, scope_resolver: AnnotationScopeResolver | None = None,
        text_searcher: ScopeTextSearcher | None = None, file_selector: FileSelector | None = None,
        diagnostics: Diagnostics | None = None,
    ) -> None:
        self._scope_resolver = scope_resolver if scope_resolver is not None else AnnotationScopeResolver()
        self._text_searcher = text_searcher if text_searcher is not None else ScopeTextSearcher()
        self._diagnostics = diagnostics
        self._file_selector = file_selector if file_selector is not None else FileSelector(
            diagnostics=diagnostics, preserve_rule_aliases=True,
        )

    def find_matches(
        self,
        source_path: Path,
        find_rules: list[AnnotationFindRule],
        *, language: str | None = None,
    ) -> list[AnnotationFoundResult]:
        """Parse once using the explicit language when supplied; return raw scoped matches."""
        if not isinstance(find_rules, list):
            raise TypeError("annotation find rules must be a list")
        if not find_rules:
            return []

        self._validate_find_rules(find_rules)
        self._validate_marker_source_paths(source_path, find_rules)
        config = language_config_for(source_path, language)
        source = source_path.read_bytes()
        source_text = SourceText(source)
        root = Parser(config.language).parse(source).root_node
        return self._find_rule_matches(source_path, find_rules, root, source_text, config)

    def search_batch(
        self, yaml_inputs: tuple[YamlDynamicInputs, ...],
        comment_inputs: tuple[CommentDynamicInputs, ...],
        source_roots: tuple[Path, ...], excluded_paths: tuple[Path, ...] = (),
        *, selected_paths: tuple[Path, ...] | None = None,
    ) -> tuple[AnnotationResult, ...]:
        """Match ordered inputs once per source/grammar and preserve directive identity."""
        targets = chain(
            (path for yaml_input in yaml_inputs for path in yaml_input.target_files),
            (inputs.source_path for inputs in comment_inputs),
        )
        canonical_paths = {
            path: PathResolver.preserve_rule_directory(path.absolute(), path.resolve())
            for path in dict.fromkeys(targets)
        }
        selected = set(self._file_selector.filter_targets(tuple(canonical_paths.values()), source_roots, excluded_paths))
        if selected_paths is not None:
            selected.intersection_update(selected_paths)
        yaml_paths = {
            paths: self._selected_paths(paths, selected, canonical_paths)
            for paths in dict.fromkeys(inputs.target_files for inputs in yaml_inputs)
        }
        comments = tuple(inputs for inputs in comment_inputs if canonical_paths[inputs.source_path] in selected)
        work = self._batch_work(yaml_inputs, comments, yaml_paths)
        matched = {
            key: {id(result.find_rule): result for result in self.find_matches(
                key[0], rules, language=language,
            )}
            for key, (language, rules) in work.items()
        }
        yaml_results = self._yaml_results(yaml_inputs, yaml_paths, matched)
        comment_results = self._comment_results(comments, matched)
        self._log_results("yaml_dynamic", yaml_results)
        self._log_results("comment_dynamic", comment_results)
        return yaml_results + comment_results

    def _log_results(self, route: str, results: tuple[AnnotationResult, ...]) -> None:
        """Report measured matches without parsing or searching sources again."""
        if self._diagnostics is None:
            return
        self._diagnostics.log_stage(route, groups=len(results), matches=sum(len(result.matches) for result in results))
        for result in results:
            self._diagnostics.log_detail(
                route, f"source={self._diagnostics.format_source_location(result.origin_path, result.source_location)} language={result.language} "
                f"byte_offset={result.origin_byte_offset} directive={result.directive.directive_name} matches={len(result.matches)}",
            )

    def _yaml_results(
        self, yaml_inputs: tuple[YamlDynamicInputs, ...],
        selected_paths: dict[tuple[Path, ...], tuple[Path, ...]],
        matched: dict[tuple[Path, LanguageConfig], dict[int, AnnotationFoundResult]],
    ) -> tuple[AnnotationResult, ...]:
        """Associate each YAML directive with its selected files and declaration origin."""
        results: list[AnnotationResult] = []
        for yaml_input in yaml_inputs:
            paths = selected_paths[yaml_input.target_files]
            matches = self._yaml_matches(
                paths, yaml_input.language, yaml_input.find_rule, matched,
            )
            origin = yaml_input.origin
            results.append(AnnotationResult(
                yaml_input.directive, yaml_input.language, origin.source_path,
                origin.source_line or 0, origin.source_column or 0,
                origin.source_byte_offset or 0, matches, origin.source_location,
                find_rule=yaml_input.find_rule, route="yaml",
                scope_kind="dir", scope_names=self._yaml_scope_names(yaml_input.path_globs),
            ))
        return tuple(results)

    def _yaml_scope_names(self, path_globs: tuple[str, ...]) -> tuple[str, ...]:
        """Retain each configured directory scope for accepted zero-match results."""
        return tuple(dict.fromkeys(self._glob_directory(path) for path in path_globs))

    def _glob_directory(self, path_glob: str) -> str:
        """Keep the literal directory prefix represented by a prepared path glob."""
        parts = Path(path_glob).parts
        prefix: list[str] = []
        for part in parts:
            if any(character in part for character in "*?["):
                break
            prefix.append(part)
        if len(prefix) < len(parts):
            return Path(*prefix).as_posix() if prefix else "."
        path = Path(path_glob)
        return (path.parent if path.is_file() or (not path.exists() and path.suffix) else path).as_posix()

    def _selected_paths(
        self, targets: tuple[Path, ...], selected: set[Path], canonical_paths: dict[Path, Path],
    ) -> tuple[Path, ...]:
        """Filter canonical targets, retaining their first declaration order."""
        paths = dict.fromkeys(canonical_paths[path] for path in targets)
        return tuple(path for path in paths if path in selected)

    def _yaml_matches(
        self, paths: tuple[Path, ...], language: str, find_rule: AnnotationFindRule,
        matched: dict[tuple[Path, LanguageConfig], dict[int, AnnotationFoundResult]],
    ) -> tuple[tuple[Path, FoundMatch], ...]:
        """Associate one YAML rule with its already matched source/grammar results."""
        matches: list[tuple[Path, FoundMatch]] = []
        for path in paths:
            config = language_config_for(path, language)
            found = matched[(path, config)][id(find_rule)]
            matches.extend((path, match) for match in found.found_matches)
        return tuple(matches)

    def _comment_results(
        self, inputs: tuple[CommentDynamicInputs, ...],
        matched: dict[tuple[Path, LanguageConfig], dict[int, AnnotationFoundResult]],
    ) -> tuple[AnnotationResult, ...]:
        """Associate each scoped Comment result with its own directive metadata."""
        results: list[AnnotationResult] = []
        for source in inputs:
            path = source.source_path.resolve()
            config = language_config_for(path)
            for directive, rule in zip(source.directives, source.find_rules, strict=True):
                marker = rule.detected_marker
                if marker is None:
                    raise ValueError("Comment dynamic results require a marker origin")
                found = matched[(path, config)][id(rule)]
                results.append(AnnotationResult(
                    directive, found.language, path, found.origin_line, found.origin_column,
                    marker.start_byte, tuple((path, match) for match in found.found_matches),
                    marker.source_location,
                    find_rule=rule, route="comment",
                    scope_kind=found.scope_kind, scope_names=found.scope_names,
                ))
        return tuple(results)

    def _batch_work(
        self, yaml_inputs: tuple[YamlDynamicInputs, ...], comments: tuple[CommentDynamicInputs, ...],
        selected_paths: dict[tuple[Path, ...], tuple[Path, ...]],
    ) -> dict[tuple[Path, LanguageConfig], tuple[str | None, list[AnnotationFindRule]]]:
        """Build source/grammar work and validate languages even for inputs with no targets."""
        work: dict[tuple[Path, LanguageConfig], tuple[str | None, list[AnnotationFindRule]]] = {}
        for yaml_input in yaml_inputs:
            try:
                language_config_for(yaml_input.origin.source_path or Path("<yaml>"), yaml_input.language)
            except ValueError as error:
                raise ValueError(f"{yaml_input.origin.source_location}: {error}") from error
            for path in selected_paths[yaml_input.target_files]:
                config = language_config_for(path, yaml_input.language)
                work.setdefault((path, config), (yaml_input.language, []))[1].append(yaml_input.find_rule)
        for inputs in comments:
            path = inputs.source_path.resolve()
            config = language_config_for(path)
            work.setdefault((path, config), (None, []))[1].extend(inputs.find_rules)
        return work

    def _validate_find_rules(self, find_rules: list[AnnotationFindRule]) -> None:
        for find_rule in find_rules:
            if not isinstance(find_rule, AnnotationFindRule):
                raise TypeError("annotation find rule must be an AnnotationFindRule")

    def _validate_marker_source_paths(
        self,
        source_path: Path,
        find_rules: list[AnnotationFindRule],
    ) -> None:
        resolved_source_path = source_path.resolve()
        for find_rule in find_rules:
            detected_marker = find_rule.detected_marker
            if (
                detected_marker is not None
                and detected_marker.source_path.resolve() != resolved_source_path
            ):
                raise ValueError("annotation detection belongs to a different source file")

    def _find_rule_matches(
        self,
        source_path: Path,
        find_rules: list[AnnotationFindRule],
        root: Node,
        source_text: SourceText,
        config: LanguageConfig,
    ) -> list[AnnotationFoundResult]:
        """Reuse scope searches while retaining each rule's identity and origin."""
        results: list[AnnotationFoundResult] = []
        searchable_text_by_scope: dict[tuple[int, int], str] = {}
        matches_by_condition: dict[tuple[tuple[int, int], re.Pattern[str]], tuple[FoundMatch, ...]] = {}
        for find_rule in find_rules:
            scope_node = self._resolve_scope_node(find_rule, root, source_text, config)
            pattern = self._compile_pattern(find_rule, source_path)
            scope_key = (scope_node.start_byte, scope_node.end_byte)
            searchable_text = searchable_text_by_scope.get(scope_key)
            if searchable_text is None:
                searchable_text = self._text_searcher.prepare_searchable_text(
                    source_text,
                    scope_node,
                    config.is_search_excluded,
                )
                searchable_text_by_scope[scope_key] = searchable_text
            condition_key = (scope_key, pattern)
            if condition_key not in matches_by_condition:
                matches_by_condition[condition_key] = self._text_searcher.search_matches(
                    source_text,
                    scope_node,
                    pattern,
                    searchable_text,
                )
            found_matches = matches_by_condition[condition_key]
            marker = find_rule.detected_marker
            origin = source_text.line_column(source_text.character_offset(marker.start_byte)) if marker else (0, 0)
            scope_kind, scope_name = self._scope_context(scope_node, root, source_path, config)
            results.append(AnnotationFoundResult(
                find_rule, found_matches, config.name, origin[0], origin[1], scope_kind, (scope_name,),
            ))
        return results

    def _scope_context(
        self, scope_node: Node, root: Node, source_path: Path, config: LanguageConfig,
    ) -> tuple[str, str]:
        """Describe the exact syntax node used for this Comment search."""
        if scope_node == root:
            return "global", str(source_path)
        if scope_node.type in config.method_node_types:
            kind = "method"
        elif scope_node.type in config.class_node_types:
            kind = "class"
        else:
            return "global", str(source_path)
        name_node = scope_node.child_by_field_name("name")
        name = name_node.text.decode("utf-8", errors="replace") if name_node is not None else ""
        return kind, name or scope_node.type

    def _resolve_scope_node(
        self,
        find_rule: AnnotationFindRule,
        root: Node,
        source_text: SourceText,
        config: LanguageConfig,
    ) -> Node:
        detected_marker = find_rule.detected_marker
        if detected_marker is None:
            return root
        return self._scope_resolver.resolve_comment_scope(
            detected_marker,
            root,
            source_text,
            config,
        )

    def _compile_pattern(
        self,
        find_rule: AnnotationFindRule,
        source_path: Path,
    ) -> re.Pattern[str]:
        pattern = (
            find_rule.search_pattern
            if find_rule.is_regex
            else re.escape(find_rule.search_pattern)
        )
        flags = 0
        for flag in find_rule.regex_flags:
            flag_value = _REGEX_FLAGS.get(flag)
            if flag_value is None:
                raise ValueError(f"unsupported regex flag {flag!r} in {source_path}")
            flags |= flag_value
        try:
            return re.compile(pattern, flags)
        except re.error as error:
            raise ValueError(
                f"invalid regex for search pattern {find_rule.search_pattern!r} "
                f"in {source_path}: {error}"
            ) from error
