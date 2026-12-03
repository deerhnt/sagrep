from abc import ABC, abstractmethod

import regex

from .models import SearchMatch, SearchRule


class RuleCompiler:
    """Turn a SearchRule into a compiled pattern and identify equivalent rules."""

    def compile_rule(self, rule: SearchRule) -> "regex.Pattern[str]":
        pattern = rule.search_value if rule.is_regex else regex.escape(rule.search_value)
        return regex.compile(pattern, self._regex_flags(rule))

    def rule_key(self, rule: SearchRule) -> tuple[bool, str, bool, bool, bool]:
        """Return a key that is equal for rules that always match the same spans."""
        ignore_case = rule.ignore_case or "i" in rule.regex_flags
        if not rule.is_regex:
            # Literal rules ignore the m/s flags, so they must not split the key.
            return (False, rule.search_value, ignore_case, False, False)
        return (True, rule.search_value, ignore_case, "m" in rule.regex_flags, "s" in rule.regex_flags)

    def _regex_flags(self, rule: SearchRule) -> int:
        flags = 0
        if rule.ignore_case or "i" in rule.regex_flags:
            flags |= regex.IGNORECASE
        if "m" in rule.regex_flags:
            flags |= regex.MULTILINE
        if "s" in rule.regex_flags:
            flags |= regex.DOTALL
        return flags


class LineTracker(ABC):
    """Follow line numbers over ascending offsets of one text."""

    __slots__ = ("_text", "_prev", "_line", "_line_start")

    def __init__(self, text: str) -> None:
        self._text = text
        self._prev = 0
        self._line = 1
        self._line_start = 0

    @abstractmethod
    def advance(self, start: int) -> tuple[int, int]:
        """Return (line_number, line_start_offset) at `start`."""


class LfLineTracker(LineTracker):
    """Follow line numbers in text that has no "\\r"."""

    __slots__ = ()

    def advance(self, start: int) -> tuple[int, int]:
        newlines = self._text.count("\n", self._prev, start)
        if newlines:
            self._line += newlines
            self._line_start = self._text.rfind("\n", self._prev, start) + 1
        self._prev = start
        return self._line, self._line_start


class CrLfLineTracker(LineTracker):
    """Follow line numbers where "\\r", "\\n" and "\\r\\n" all end a line."""

    __slots__ = ("_size", "_lf", "_cr", "_crlf")

    def __init__(self, text: str) -> None:
        super().__init__(text)
        self._size = len(text)
        # Raw break counts over text[:prev].
        self._lf = 0
        self._cr = 0
        self._crlf = 0

    def advance(self, start: int) -> tuple[int, int]:
        prev = self._prev
        if start > prev:
            self._count_breaks(prev, start)
            split = self._splits_crlf(start)  # a pair cut at `start` does not end a line yet
            self._line = 1 + self._lf + self._cr - self._crlf - (1 if split else 0)
            self._update_line_start(prev, start, split)
        self._prev = start
        return self._line, self._line_start

    def _count_breaks(self, prev: int, start: int) -> None:
        text = self._text
        self._lf += text.count("\n", prev, start)
        self._cr += text.count("\r", prev, start)
        self._crlf += text.count("\r\n", prev, start)
        if self._splits_crlf(prev):
            self._crlf += 1  # a CRLF pair split by the previous segment boundary

    def _update_line_start(self, prev: int, start: int, split: bool) -> None:
        text = self._text
        last_break = max(
            text.rfind("\n", prev, start),
            text.rfind("\r", prev, start - 1 if split else start),
        )
        if last_break >= 0:
            self._line_start = last_break + 1

    def _splits_crlf(self, index: int) -> bool:
        text = self._text
        return 0 < index < self._size and text[index - 1] == "\r" and text[index] == "\n"


class PositionResolver:
    """Resolve byte offset, line and column for ascending character offsets in one pass."""

    # surrogateescape maps undecodable bytes to U+DC80..U+DCFF, each of which is one raw byte.
    _ESCAPED_BYTE = regex.compile("[\udc80-\udcff]")

    def resolve(self, text: str, starts: list[int]) -> list[tuple[int, int, int]]:
        """Return (start_byte, line_number, column_number) for each ascending start."""
        tracker = self._create_tracker(text)
        if text.isascii():
            return self._resolve_ascii(tracker, starts)
        return self._resolve_unicode(text, tracker, starts)

    def byte_length(self, segment: str) -> int:
        """UTF-8 byte length, treating surrogateescape code points as one byte."""
        try:
            return len(segment.encode("utf-8", errors="surrogateescape"))
        except UnicodeEncodeError:
            # surrogatepass assigns 3 bytes to every surrogate; escaped bytes need 1.
            return len(segment.encode("utf-8", errors="surrogatepass")) - 2 * len(self._ESCAPED_BYTE.findall(segment))

    def _create_tracker(self, text: str) -> LineTracker:
        """Pick the cheapest tracker that handles every line break in `text`."""
        return CrLfLineTracker(text) if "\r" in text else LfLineTracker(text)

    def _resolve_ascii(
        self, tracker: LineTracker, starts: list[int]
    ) -> list[tuple[int, int, int]]:
        advance = tracker.advance
        positions: list[tuple[int, int, int]] = []
        for start in starts:
            line, line_start = advance(start)
            positions.append((start, line, start - line_start + 1))  # byte offset == character offset
        return positions

    def _resolve_unicode(
        self, text: str, tracker: LineTracker, starts: list[int]
    ) -> list[tuple[int, int, int]]:
        advance = tracker.advance
        positions: list[tuple[int, int, int]] = []
        prev = byte_offset = 0
        for start in starts:
            byte_offset += self.byte_length(text[prev:start])
            line, line_start = advance(start)
            positions.append((byte_offset, line, start - line_start + 1))
            prev = start
        return positions


class TextMatcher:
    """Run patterns over a text and report byte offsets and line/column positions."""

    def __init__(self, *, positions: PositionResolver | None = None) -> None:
        self._positions = positions if positions is not None else PositionResolver()

    def search(
        self, text: str, source_path: str, patterns: tuple["regex.Pattern[str]", ...]
    ) -> list[list[SearchMatch]]:
        """Return the matches of each pattern, aligned with `patterns`."""
        spans_by_pattern = [self._find_spans(pattern, text) for pattern in patterns]
        non_empty = [spans for spans in spans_by_pattern if spans]
        if not non_empty:
            return [[] for _ in patterns]

        starts = self._unique_starts(non_empty)
        # One position pass serves every pattern, because their start offsets are merged.
        positions = self._positions.resolve(text, starts)
        lookup = dict(zip(starts, positions)) if len(non_empty) > 1 else None
        is_ascii = text.isascii()
        line_texts: dict[tuple[int, int], str] = {}
        return [
            self._build_matches(text, source_path, spans, self._positions_of(spans, starts, positions, lookup), is_ascii, line_texts)
            if spans
            else []
            for spans in spans_by_pattern
        ]

    def _find_spans(self, pattern: "regex.Pattern[str]", text: str) -> list[tuple[int, int]]:
        # concurrent=True releases the GIL while matching, so worker threads can match in parallel.
        return [match.span() for match in pattern.finditer(text, concurrent=True)]

    def _unique_starts(self, non_empty: list[list[tuple[int, int]]]) -> list[int]:
        if len(non_empty) == 1:
            # Matches of one pattern already ascend; skip the set and the sort.
            return [start for start, _ in non_empty[0]]
        return sorted({start for spans in non_empty for start, _ in spans})

    def _positions_of(
        self,
        spans: list[tuple[int, int]],
        starts: list[int],
        positions: list[tuple[int, int, int]],
        lookup: dict[int, tuple[int, int, int]] | None,
    ) -> list[tuple[int, int, int]]:
        """Pick the resolved positions that belong to one pattern's spans."""
        if lookup is None or len(spans) == len(starts):
            return positions  # this pattern covers every start
        return [lookup[start] for start, _ in spans]

    def _build_matches(
        self,
        text: str,
        source_path: str,
        spans: list[tuple[int, int]],
        positions: list[tuple[int, int, int]],
        is_ascii: bool,
        line_texts: dict[tuple[int, int], str],
    ) -> list[SearchMatch]:
        matches: list[SearchMatch] = []
        for (start, end), (start_byte, line_number, column_number) in zip(spans, positions):
            matched_text = text[start:end]
            if is_ascii or matched_text.isascii():
                end_byte = start_byte + len(matched_text)
            else:
                end_byte = start_byte + self._positions.byte_length(matched_text)
            line_key = (line_number, line_number + matched_text.count("\n") - int(matched_text.endswith("\n")))
            lines = line_texts.get(line_key)
            if lines is None:
                lines = self._covering_lines(text, start, end)
                line_texts[line_key] = lines
            matches.append(SearchMatch(
                matched_text, source_path, start_byte, end_byte, line_number, column_number, lines,
            ))
        return matches

    def _covering_lines(self, text: str, start: int, end: int) -> str:
        """Extract complete covering lines for a half-open span, including empty matches."""
        line_start = text.rfind("\n", 0, start) + 1
        line_end = text.find("\n", max(start, end - 1))
        return text[line_start:line_end if line_end >= 0 else len(text)].rstrip("\r\n")
