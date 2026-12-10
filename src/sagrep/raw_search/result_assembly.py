"""Assemble per-file matches into ordered condition result slots."""

from pathlib import Path

from ..shared.module import PathResolver
from .models import PathSpec, RuleSet, SearchMatch, SearchResult


class SearchResultAssembler:
    """Convert shared per-file matches into caller-owned condition result groups."""

    def assemble(
        self,
        path_specs: list[PathSpec],
        slot_count: int,
        per_file: list[tuple[RuleSet, list[list[SearchMatch]]]],
    ) -> tuple[tuple[SearchResult, ...], ...]:
        """Collect ordered file matches into the original PathSpec and condition slots."""
        slot_matches = self._fan_out_matches(slot_count, per_file)
        return self._group_by_spec(path_specs, slot_matches)

    def exclude_rules_sources(
        self, groups: tuple[tuple[SearchResult, ...], ...], base_path: Path,
    ) -> tuple[tuple[SearchResult, ...], ...]:
        """Remove reserved source matches while retaining every condition slot."""
        paths = dict.fromkeys(
            match.source_path for group in groups for result in group for match in result.matches
        )
        excluded = {path for path in paths if PathResolver.is_rule_source(Path(path), base_path)}
        if not excluded:
            return groups
        return tuple(
            tuple(SearchResult(result.rule, tuple(
                match for match in result.matches if match.source_path not in excluded
            )) for result in group)
            for group in groups
        )

    def _fan_out_matches(
        self, slot_count: int, per_file: list[tuple[RuleSet, list[list[SearchMatch]]]]
    ) -> list[list[SearchMatch]]:
        """Copy each file's per-pattern matches to every slot that asked for them."""
        slot_matches: list[list[SearchMatch]] = [[] for _ in range(slot_count)]
        for rule_set, matches_by_pattern in per_file:
            for slot, position in zip(rule_set.slots, rule_set.slot_positions):
                matches = matches_by_pattern[position]
                if matches:
                    slot_matches[slot].extend(matches)
        return slot_matches

    def _group_by_spec(
        self, path_specs: list[PathSpec], slot_matches: list[list[SearchMatch]]
    ) -> tuple[tuple[SearchResult, ...], ...]:
        results: list[tuple[SearchResult, ...]] = []
        slot = 0
        for spec in path_specs:
            results.append(
                tuple(
                    SearchResult(rule, tuple(slot_matches[index]))
                    for index, rule in enumerate(spec.rules, start=slot)
                )
            )
            slot += len(spec.rules)
        return tuple(results)
