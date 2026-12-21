"""Resolve file-level @ignore Comment Annotations and filter matches before counting."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING

from ..raw_search.models import SearchResult
from ..shared.types import JsonObject
from .comment_markers import CommentMarkerRoutes, SourceCommentRoutes
from .directive_syntax import DirectiveSyntaxError, DirectiveSyntaxParser, IGNORE_DIRECTIVE_NAME
from .models import AnnotationResult, DetectedMarker

if TYPE_CHECKING:
    from ..extended_directive.comment_apply import CommentApplySelection


@dataclass(frozen=True, slots=True)
class FileIgnorePolicy:
    """Merged file-level ignore rules for one source file."""

    ignore_all: bool = False
    rule_ids: frozenset[str] = frozenset()

    def ignores_rule(self, rule_id: str, authored_id: str | None = None) -> bool:
        """Return whether this file suppresses the effective or authored rule ID."""
        return (
            self.ignore_all
            or rule_id in self.rule_ids
            or (authored_id is not None and authored_id in self.rule_ids)
        )

    def merge(self, other: FileIgnorePolicy) -> FileIgnorePolicy:
        """Combine two policies for the same file, giving 'all' precedence."""
        if self.ignore_all or other.ignore_all:
            return FileIgnorePolicy(ignore_all=True)
        return FileIgnorePolicy(rule_ids=self.rule_ids | other.rule_ids)


class FileIgnoreSet:
    """Canonical-path index of file ignore policies and pre-count match filters."""

    def __init__(self, policies: dict[Path, FileIgnorePolicy] | None = None) -> None:
        self._policies: dict[Path, FileIgnorePolicy] = dict(policies) if policies else {}

    def __bool__(self) -> bool:
        return bool(self._policies)

    def __len__(self) -> int:
        return len(self._policies)

    def items(self) -> Iterator[tuple[Path, FileIgnorePolicy]]:
        return iter(self._policies.items())

    def policy_for(self, path: Path) -> FileIgnorePolicy | None:
        return self._policies.get(path.resolve())

    def filter_comment_routes(self, sources: tuple[SourceCommentRoutes, ...]) -> tuple[SourceCommentRoutes, ...]:
        """Drop all Comment Annotation routes for files with '@ignore all'."""
        if not self._policies:
            return sources
        return tuple(
            SourceCommentRoutes(source.source_path, CommentMarkerRoutes((), (), (), source.routes.ignore_markers))
            if (policy := self.policy_for(source.source_path)) is not None and policy.ignore_all
            else source
            for source in sources
        )

    def filter_apply_selections(
        self, selections: tuple[CommentApplySelection, ...],
    ) -> tuple[CommentApplySelection, ...]:
        """Remove @apply component selections ignored by each file's policy."""
        if not self._policies:
            return selections
        filtered: list[CommentApplySelection] = []
        for selection in selections:
            policy = self.policy_for(selection.source_path)
            if policy is None:
                filtered.append(selection)
                continue
            remaining = tuple(
                component
                for component in selection.components
                if not policy.ignores_rule(component.rule_id, component.authored_id)
            )
            if remaining:
                filtered.append(replace(selection, components=remaining))
        return tuple(filtered)

    def filter_ast(
        self, findings: list[JsonObject], base_path: Path, authored_ids: dict[str, str],
    ) -> list[JsonObject]:
        """Drop native AST matches whose file ignores the effective or authored rule ID."""
        if not self._policies or not findings:
            return findings
        return [
            finding
            for finding in findings
            if not self._ignores_path(finding.get("file"), finding.get("ruleId"), base_path, authored_ids)
        ]

    def filter_raw(
        self, groups: tuple[tuple[SearchResult, ...], ...], base_path: Path,
    ) -> tuple[tuple[SearchResult, ...], ...]:
        """Drop Raw SearchMatches whose file ignores the owning rule ID."""
        if not self._policies or not groups:
            return groups
        return tuple(
            tuple(
                replace(
                    result,
                    matches=tuple(
                        match
                        for match in result.matches
                        if not self._ignores_path(match.source_path, result.rule.rule_id, base_path)
                    ),
                )
                if result.matches and result.rule.rule_id
                else result
                for result in group
            )
            for group in groups
        )

    def filter_annotations(self, results: tuple[AnnotationResult, ...]) -> tuple[AnnotationResult, ...]:
        """Drop YAML Annotation matches in files with '@ignore all'."""
        if not self._policies or not results:
            return results
        return tuple(
            replace(
                result,
                matches=tuple(
                    (path, match)
                    for path, match in result.matches
                    if not ((policy := self.policy_for(path)) is not None and policy.ignore_all)
                ),
            )
            if result.route == "yaml" and result.matches
            else result
            for result in results
        )

    def _ignores_path(
        self,
        raw_path: object,
        rule_id: object,
        base_path: Path,
        authored_ids: dict[str, str] | None = None,
    ) -> bool:
        if not isinstance(raw_path, str) or not isinstance(rule_id, str):
            return False
        path = Path(raw_path)
        resolved = path.resolve() if path.is_absolute() else (base_path / path).resolve()
        policy = self._policies.get(resolved)
        if policy is None:
            return False
        return policy.ignores_rule(rule_id, authored_ids.get(rule_id) if authored_ids else None)


class CommentIgnoreResolver:
    """Parse @ignore markers from routed comments into a FileIgnoreSet."""

    def __init__(self, *, syntax_parser: DirectiveSyntaxParser | None = None) -> None:
        self._syntax_parser = syntax_parser if syntax_parser is not None else DirectiveSyntaxParser()

    def resolve_sources(self, sources: tuple[SourceCommentRoutes, ...]) -> FileIgnoreSet:
        """Resolve per-file ignore policies keyed by canonical source path."""
        policies: dict[Path, FileIgnorePolicy] = {}
        for source in sources:
            if not source.routes.ignore_markers:
                continue
            policy = self._resolve_markers(source.routes.ignore_markers)
            resolved = source.source_path.resolve()
            existing = policies.get(resolved)
            policies[resolved] = existing.merge(policy) if existing is not None else policy
        return FileIgnoreSet(policies)

    def _resolve_markers(self, markers: tuple[DetectedMarker, ...]) -> FileIgnorePolicy:
        policy = FileIgnorePolicy()
        for marker in markers:
            try:
                directive_source = self._syntax_parser.unwrap_quoted_source(marker.detected_text)
                for directive_text in self._syntax_parser.directive_texts(directive_source):
                    syntax = self._syntax_parser.parse(directive_text)
                    if syntax.name != IGNORE_DIRECTIVE_NAME:
                        continue
                    if syntax.options:
                        raise ValueError("@ignore does not accept options")
                    ignore_all, rule_ids = self._syntax_parser.parse_ignore_targets(syntax.value)
                    policy = policy.merge(FileIgnorePolicy(ignore_all, rule_ids))
            except (DirectiveSyntaxError, ValueError) as exc:
                raise ValueError(f"{marker.source_location}: {exc}") from exc
        return policy
