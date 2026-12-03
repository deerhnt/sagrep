"""Resolve annotation search scope from source positions."""

from tree_sitter import Node

from .languages import LanguageConfig
from .models import DetectedMarker
from .source import SourceText


class AnnotationScopeResolver:
    """Resolve search scope from source syntax and a detected marker."""

    def resolve_comment_scope(
        self,
    detected_marker: DetectedMarker,
        root: Node,
        source_text: SourceText,
        config: LanguageConfig,
    ) -> Node:
        """Validate a detected marker and infer its scope from source syntax."""
        marker_node = self._validated_marker_node(
            detected_marker,
            root,
            source_text,
            config,
        )
        method_node = self._enclosing_class_method(marker_node, config)
        if method_node is not None:
            return method_node

        following_node = self._following_scope_node(marker_node, config)
        if following_node is not None:
            if following_node.type in config.method_node_types:
                if self._is_class_method(following_node, config):
                    return following_node
            elif following_node.type in config.class_node_types:
                return following_node

        class_node = self._enclosing_class_scope(marker_node, config)
        return class_node if class_node is not None else root

    def _validated_marker_node(
        self,
        detected_marker: DetectedMarker,
        root: Node,
        source_text: SourceText,
        config: LanguageConfig,
    ) -> Node:
        start_byte = detected_marker.start_byte
        end_byte = detected_marker.end_byte
        if (
            start_byte < 0
            or end_byte <= start_byte
            or end_byte > source_text.byte_length
        ):
            raise ValueError("annotation detection position is out of source bounds")

        node = root.descendant_for_byte_range(
            start_byte,
            end_byte,
        )
        if (
            node is None
            or node.start_byte != start_byte
            or node.end_byte != end_byte
        ):
            raise ValueError("annotation detection position is stale or inexact")

        marker_node = node
        if node.type not in config.comment_node_types:
            if config.is_directive_expression(node):
                marker_node = node
            elif node.parent is not None and config.is_directive_expression(node.parent):
                marker_node = node.parent
            else:
                raise ValueError(
                    "annotation detection position does not identify a supported marker"
                )

        start_offset = source_text.character_offset(start_byte)
        end_offset = source_text.character_offset(end_byte)
        if source_text.text[start_offset:end_offset] != detected_marker.detected_text:
            raise ValueError("annotation detection text does not match its source position")
        return marker_node

    def _enclosing_class_method(self, node: Node, config: LanguageConfig) -> Node | None:
        ancestor = node.parent
        while ancestor is not None:
            if (
                ancestor.type in config.method_node_types
                and self._is_class_method(ancestor, config)
            ):
                return ancestor
            ancestor = ancestor.parent
        return None

    def _following_scope_node(
        self,
        node: Node,
        config: LanguageConfig,
    ) -> Node | None:
        """Find the following scope without materializing unrelated siblings."""
        if node.parent is None:
            return None
        sibling = node.next_named_sibling
        while sibling is not None:
            if sibling.type in config.comment_node_types or config.is_directive_expression(
                sibling
            ):
                sibling = sibling.next_named_sibling
                continue
            return self._find_scope_node(sibling, config)
        return None

    def _find_scope_node(self, node: Node, config: LanguageConfig) -> Node | None:
        pending = [node]
        while pending:
            candidate = pending.pop()
            if (
                candidate.type in config.method_node_types
                or candidate.type in config.class_node_types
            ):
                return candidate
            pending.extend(reversed(candidate.named_children))
        return None

    def _enclosing_class_scope(self, node: Node, config: LanguageConfig) -> Node | None:
        ancestor = node.parent
        while ancestor is not None:
            if ancestor.type in config.class_node_types:
                return ancestor
            if ancestor.type in config.function_node_types:
                return None
            ancestor = ancestor.parent
        return None

    def _is_class_method(self, node: Node, config: LanguageConfig) -> bool:
        if config.class_method_parent_node_types and (
            node.parent is None
            or node.parent.type not in config.class_method_parent_node_types
        ):
            return False
        return self._enclosing_class_scope(node, config) is not None
