"""Discover and route Comment marker inventories."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from tree_sitter import Node, Parser

from ..shared.parallel import ParallelRunner
from .directive_syntax import (
    ANNOTATION_MARKER_PATTERN, ANNOTATION_NAMES, APPLY_DIRECTIVE_NAME,
    DYNAMIC_DIRECTIVE_NAMES, IGNORE_DIRECTIVE_NAME, MESSAGE_SEVERITIES,
    DirectiveSyntax, DirectiveSyntaxParser,
)
from .languages import LanguageConfig, source_language_config_for
from .models import DetectedMarker
from .source import SyntaxNodes


class CommentMarkerDiscovery:
    """Return comment and directive-expression nodes that contain a directive marker.

    Files whose extension has no language configuration yield no markers.
    """

    def __init__(self, max_workers: int | None = 3, *, runner: ParallelRunner | None = None) -> None:
        self._runner = runner if runner is not None else ParallelRunner(max_workers)

    def supports_file(self, source_path: Path) -> bool:
        return source_language_config_for(source_path) is not None

    def discover_files(self, source_paths: tuple[Path, ...]) -> tuple[tuple[DetectedMarker, ...], ...]:
        """Discover an inventory concurrently, retaining its order and empty file groups."""
        work = [(str(path), path) for path in source_paths]
        return tuple(self._runner.map_files(work, lambda _key, path: self.discover(path)))

    def discover(self, source_path: Path) -> tuple[DetectedMarker, ...]:
        """Parse the file once and return its markers in document order."""
        if not self.supports_file(source_path):
            return ()
        return self.discover_bytes(source_path, source_path.read_bytes())

    def discover_bytes(self, source_path: Path, source: bytes) -> tuple[DetectedMarker, ...]:
        """Reject marker-free bytes before parsing and validating candidate comments."""
        config = source_language_config_for(source_path)
        if config is None:
            return ()
        if ANNOTATION_MARKER_PATTERN.search(source) is None:
            return ()
        root = Parser(config.language).parse(source).root_node
        markers: list[DetectedMarker] = []
        marker_end = -1
        for node in SyntaxNodes(root):
            if node.start_byte < marker_end or not self._is_marker_node(node, config):
                continue
            markers.append(self._marker_for(source_path, node, source))
            marker_end = node.end_byte
        return tuple(markers)

    def _is_marker_node(self, node: Node, config: LanguageConfig) -> bool:
        is_candidate = (
            node.type in config.comment_node_types
            or config.is_directive_expression(node)
        )
        return is_candidate and ANNOTATION_MARKER_PATTERN.search(node.text or b"") is not None

    def _marker_for(self, source_path: Path, node: Node, source: bytes) -> DetectedMarker:
        return DetectedMarker(
            source_path=source_path,
            start_byte=node.start_byte,
            end_byte=node.end_byte,
            detected_text=(node.text or b"").decode("utf-8", errors="surrogateescape"),
            origin_line=node.start_point.row + 1,
            origin_column=len(source[node.start_byte - node.start_point.column:node.start_byte].decode("utf-8", errors="surrogateescape")) + 1,
        )


@dataclass(frozen=True, slots=True)
class CommentMarkerRoutes:
    """Markers grouped by the directive kinds they contain.

    A marker holding multiple kinds contributes to each applicable route.
    """

    apply_markers: tuple[DetectedMarker, ...]
    dynamic_markers: tuple[DetectedMarker, ...]
    message_directives: tuple[tuple[DetectedMarker, int, DirectiveSyntax], ...] = ()
    ignore_markers: tuple[DetectedMarker, ...] = ()


@dataclass(frozen=True, slots=True)
class SourceCommentRoutes:
    source_path: Path
    routes: CommentMarkerRoutes


class CommentMarkerRouter:
    """Classify markers by directive name without interpreting their values."""

    def __init__(self, *, syntax_parser: DirectiveSyntaxParser | None = None) -> None:
        self._syntax_parser = syntax_parser if syntax_parser is not None else DirectiveSyntaxParser()

    def route_sources(
        self, source_paths: tuple[Path, ...], marker_groups: tuple[tuple[DetectedMarker, ...], ...],
    ) -> tuple[SourceCommentRoutes, ...]:
        """Route one ordered marker group per source without interpreting directive values."""
        return tuple(SourceCommentRoutes(path, self.route(markers)) for path, markers in zip(
            source_paths, marker_groups, strict=True,
        ))

    def route(self, markers: tuple[DetectedMarker, ...]) -> CommentMarkerRoutes:
        """Return markers routed to apply and dynamic processing, preserving order."""
        apply_markers: list[DetectedMarker] = []
        dynamic_markers: list[DetectedMarker] = []
        messages: list[tuple[DetectedMarker, int, DirectiveSyntax]] = []
        ignore_markers: list[DetectedMarker] = []
        for marker in markers:
            try:
                syntax = self._parse_directives(marker.detected_text)
                names = {directive.name for directive in syntax}
                messages.extend((marker, ordinal, directive) for ordinal, directive in enumerate(syntax)
                                if directive.name in MESSAGE_SEVERITIES)
            except ValueError as exc:
                raise ValueError(f"{marker.source_location}: {exc}") from exc
            if APPLY_DIRECTIVE_NAME in names:
                apply_markers.append(marker)
            if names & DYNAMIC_DIRECTIVE_NAMES:
                dynamic_markers.append(marker)
            if IGNORE_DIRECTIVE_NAME in names:
                ignore_markers.append(marker)
        return CommentMarkerRoutes(tuple(apply_markers), tuple(dynamic_markers), tuple(messages), tuple(ignore_markers))

    def _parse_directives(self, detected_text: str) -> tuple[DirectiveSyntax, ...]:
        # Retain parsed message values so the terminal message route needs no extra parsing.
        directive_source = self._syntax_parser.unwrap_quoted_source(detected_text)
        syntax = tuple(
            self._syntax_parser.parse(directive_text)
            for directive_text in self._syntax_parser.directive_texts(directive_source)
        )
        unsupported = {directive.name for directive in syntax} - ANNOTATION_NAMES
        if unsupported:
            raise ValueError(f"unsupported directive: {min(unsupported)}")
        return syntax
