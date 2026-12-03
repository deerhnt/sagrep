"""Source provenance, text indexing, and syntax traversal owners."""

from bisect import bisect_left, bisect_right
from collections.abc import Iterator
from pathlib import Path

from tree_sitter import Node

from .models import DetectedMarker


class SourceMarkers:
    """Iterate marker origins validated against one resolved source file.

    Each iteration owns its alias cache, keeping repeated or interleaved
    iterations independent.
    """

    def __init__(self, source_path: Path, markers: tuple[DetectedMarker, ...]) -> None:
        """Resolve the source once without validating or reordering its markers."""
        self._source_path = source_path
        self._resolved_source = source_path.resolve()
        self._markers = markers

    @property
    def resolved_source(self) -> Path:
        return self._resolved_source

    def __iter__(self) -> Iterator[DetectedMarker]:
        """Validate paths as consumed, resolving each distinct alias once per iteration."""
        validated_paths = {self._source_path, self._resolved_source}
        for marker in self._markers:
            if marker.source_path not in validated_paths:
                if marker.source_path.resolve() != self._resolved_source:
                    raise ValueError(f"{marker.source_location}: annotation detection belongs to a different source file")
                validated_paths.add(marker.source_path)
            yield marker


class SourceText:
    """Decode one source buffer and retain indexes for stable match positions."""

    def __init__(self, source: bytes) -> None:
        self.text = source.decode("utf-8", errors="surrogateescape")
        self.byte_length = len(source)
        self._char_positions: list[int] = []
        self._byte_positions: list[int] = []
        self._extra_bytes: list[int] = []
        self._line_starts = [0]
        self._line_texts: dict[tuple[int, int], str] = {}
        extra_bytes = 0
        for char_position, character in enumerate(self.text):
            codepoint = ord(character)
            if codepoint >= 0x80:
                self._char_positions.append(char_position)
                self._byte_positions.append(char_position + extra_bytes)
                if 0xDC80 <= codepoint <= 0xDCFF:
                    byte_length = 1
                elif codepoint < 0x800:
                    byte_length = 2
                elif codepoint < 0x10000:
                    byte_length = 3
                else:
                    byte_length = 4
                extra_bytes += byte_length - 1
                self._extra_bytes.append(extra_bytes)
            if character == "\n":
                self._line_starts.append(char_position + 1)

    def character_offset(self, byte_offset: int) -> int:
        """Convert an absolute UTF-8 byte offset to a character offset."""
        index = bisect_left(self._byte_positions, byte_offset)
        return byte_offset - (self._extra_bytes[index - 1] if index else 0)

    def byte_offset(self, character_offset: int) -> int:
        """Convert an absolute character offset to a UTF-8 byte offset."""
        index = bisect_left(self._char_positions, character_offset)
        return character_offset + (self._extra_bytes[index - 1] if index else 0)

    def line_column(self, character_offset: int) -> tuple[int, int]:
        """Return the 1-based line and character column at an absolute offset."""
        line_index = bisect_right(self._line_starts, character_offset) - 1
        return line_index + 1, character_offset - self._line_starts[line_index] + 1

    def line_text(self, start_character: int, end_character: int) -> str:
        """Reuse original lines covering a character range without trailing newlines."""
        first = bisect_right(self._line_starts, start_character) - 1
        last = bisect_right(self._line_starts, max(start_character, end_character - 1))
        key = (first, last)
        if key not in self._line_texts:
            start = self._line_starts[first]
            end = self._line_starts[last] if last < len(self._line_starts) else len(self.text)
            self._line_texts[key] = self.text[start:end].rstrip("\r\n")
        return self._line_texts[key]


class SyntaxNodes:
    """Traverse one syntax subtree with an independent cursor per iteration."""

    def __init__(self, root: Node) -> None:
        self._root = root

    def __iter__(self) -> Iterator[Node]:
        """Yield the root and every descendant, including unnamed nodes, in document order."""
        cursor = self._root.walk()
        while True:
            yield cursor.node
            if cursor.goto_first_child():
                continue
            while not cursor.goto_next_sibling():
                if not cursor.goto_parent():
                    return
