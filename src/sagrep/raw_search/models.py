from dataclasses import dataclass, field

import regex


@dataclass(frozen=True, slots=True)
class SearchRule:
    """Represent one normalized literal or regular-expression condition."""

    search_value: str
    is_regex: bool = False
    ignore_case: bool = False
    regex_flags: str = ""
    rule_id: str | None = None

    def __post_init__(self) -> None:
        if not self.search_value:
            raise ValueError("search_value must not be empty")

        unsupported_flags = set(self.regex_flags) - {"i", "m", "s"}
        if unsupported_flags:
            unsupported = "".join(sorted(unsupported_flags))
            raise ValueError(f"unsupported regex flags: {unsupported}")

        normalized_flags = "".join(
            flag for flag in "ims" if flag in self.regex_flags
        )
        object.__setattr__(self, "regex_flags", normalized_flags)


@dataclass(frozen=True, slots=True)
class PathSpec:
    """Pair path globs with the rules to search in every file they select."""

    path_globs: tuple[str, ...]
    rules: tuple[SearchRule, ...] = ()
    native_scope: bool = False

    def __post_init__(self) -> None:
        if isinstance(self.path_globs, str):
            raise TypeError("path_globs must be a sequence of globs, not a single string")

        path_globs = tuple(self.path_globs)
        if not path_globs:
            raise ValueError("file search requires at least one path glob")

        object.__setattr__(self, "path_globs", path_globs)
        object.__setattr__(self, "rules", tuple(self.rules))


@dataclass(frozen=True, slots=True)
class SearchMatch:
    matched_text: str
    source_path: str
    start_byte: int
    end_byte: int
    line_number: int
    column_number: int
    lines: str = field(default="", compare=False)


@dataclass(frozen=True, slots=True)
class SearchResult:
    rule: SearchRule
    matches: tuple[SearchMatch, ...]


@dataclass(slots=True)
class SearchResults:
    """Collect result groups and retrieve them by rule."""

    results: list[SearchResult] = field(default_factory=list)

    def find_by_rule_id(self, rule_id: str) -> SearchResult | None:
        return next(
            (
                result
                for result in self.results
                if result.rule.rule_id == rule_id
            ),
            None,
        )

    def find_by_rule(
        self,
        rule: SearchRule,
    ) -> SearchResult | None:
        return next(
            (result for result in self.results if result.rule == rule),
            None,
        )

    def exists(self) -> bool:
        """Return whether any result group contains a match."""
        return self.count_results() > 0

    def count_results(self) -> int:
        """Count result groups containing at least one match."""
        return sum(bool(result.matches) for result in self.results)

    def count_matches(self) -> int:
        """Count matches across all result groups."""
        return sum(len(result.matches) for result in self.results)


@dataclass(frozen=True, slots=True)
class RuleSet:
    """Search conditions shared by every file selected by the same PathSpec combination."""

    slots: tuple[int, ...]  # result slots to fill, ascending
    patterns: tuple["regex.Pattern[str]", ...]  # distinct patterns to run, once each
    slot_positions: tuple[int, ...]  # for each slot, the index into `patterns`


@dataclass(frozen=True, slots=True)
class RuleCatalog:
    """Distinct compiled patterns of one call and the slot layout of its PathSpecs."""

    patterns: tuple["regex.Pattern[str]", ...]
    spec_slot_starts: tuple[int, ...]  # first slot of each PathSpec
    spec_pattern_ids: tuple[tuple[int, ...], ...]  # pattern id of each rule, per PathSpec
    slot_count: int


@dataclass(frozen=True, slots=True)
class PreparedSearchInputs:
    """Files in normalized path order, each paired with the RuleSet to run on it."""

    work: list[tuple[str, RuleSet]]
    slot_count: int
