"""Search source scopes and preserve positions for every raw match."""

import re
from collections.abc import Callable

from tree_sitter import Node

from .models import FoundMatch
from .source import SourceText, SyntaxNodes

_NON_NEWLINE = re.compile(r"[^\n]")


class ScopeTextSearcher:
    """Find source matches and preserve their absolute positions."""

    def prepare_searchable_text(
        self,
        source_text: SourceText,
        scope_node: Node,
        is_excluded: Callable[[Node], bool],
    ) -> str:
        """Blank outermost excluded spans while preserving text length and line breaks."""
        scope_start = source_text.character_offset(scope_node.start_byte)
        scope_end = source_text.character_offset(scope_node.end_byte)
        pieces: list[str] = []
        position = scope_start
        for node in SyntaxNodes(scope_node):
            if not is_excluded(node):
                continue
            excluded_start = source_text.character_offset(node.start_byte)
            excluded_end = source_text.character_offset(node.end_byte)
            if excluded_start < position:
                continue
            pieces.append(source_text.text[position:excluded_start])
            pieces.append(
                _NON_NEWLINE.sub(" ", source_text.text[excluded_start:excluded_end])
            )
            position = excluded_end

        if not pieces:
            return source_text.text[scope_start:scope_end]
        pieces.append(source_text.text[position:scope_end])
        return "".join(pieces)

    def search_matches(
        self,
        source_text: SourceText,
        scope_node: Node,
        pattern: re.Pattern[str],
        searchable_text: str,
    ) -> tuple[FoundMatch, ...]:
        """Return every match in prepared scope text with absolute source positions."""
        scope_start = source_text.character_offset(scope_node.start_byte)
        matches: list[FoundMatch] = []
        for match in pattern.finditer(searchable_text):
            absolute_start = scope_start + match.start()
            absolute_end = scope_start + match.end()
            line, column = source_text.line_column(absolute_start)
            matches.append(
                FoundMatch(
                    text=match.group(),
                    start_byte=source_text.byte_offset(absolute_start),
                    end_byte=source_text.byte_offset(absolute_end),
                    line=line,
                    column=column,
                    groups=match.groups(),
                    lines=source_text.line_text(absolute_start, absolute_end),
                )
            )
        return tuple(matches)
