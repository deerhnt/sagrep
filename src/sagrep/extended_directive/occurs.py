"""Evaluate occurrence conditions and build occurrence findings."""

from __future__ import annotations

from collections.abc import Iterable
from collections import Counter
from dataclasses import dataclass
from typing import TYPE_CHECKING

from ..string_search.models import SearchMatch, SearchResult

if TYPE_CHECKING:
    from ..config_rule.string_rule_converter import StringRuleInputs

from ..annotation.models import AnnotationDirective, AnnotationResult
from ..shared.types import JsonObject
from ..diagnostics import Diagnostics
from ..config_rule.rule_models import RuleEntry
from .directives import OccursDirective, OccursOperator
from .occurs_evaluator import OccursEvaluator


@dataclass(frozen=True)
class ZeroMatchFinding:
    """Represent an internal finding for a rule matching zero results."""

    rule_id: str
    severity: str
    message: str
    occurrence_message: str = ""


@dataclass(frozen=True, slots=True)
class StringRuleResults:
    """Keep one accepted Text rule's matches and occurrence diagnostic."""

    entry: RuleEntry
    matches: tuple[SearchMatch, ...]
    occurrence_message: str
    zero_match: ZeroMatchFinding | None = None


class OccursFilter:
    """Filter ordinary AST/Text rule counts and produce occurrence diagnostics."""

    def __init__(self, *, evaluator: OccursEvaluator | None = None, diagnostics: Diagnostics | None = None) -> None:
        self._evaluator = evaluator if evaluator is not None else OccursEvaluator()
        self._diagnostics = diagnostics

    def evaluate(self, count: int, rule_entry: RuleEntry) -> bool:
        return self._evaluator.evaluate_condition(count, self._occurs_for(rule_entry))

    @property
    def evaluator(self) -> OccursEvaluator:
        """Return the evaluator shared with annotation result analysis."""
        return self._evaluator

    def message(self, count: int, rule_entry: RuleEntry) -> str:
        self._evaluator.validate_count(count)
        occurs = self._occurs_for(rule_entry)
        if occurs is None:
            return ""
        return f" ({self._found_text(count)}; Condition: {self._evaluator.condition_text(occurs)})"

    def process(
        self,
        rule_entries: list[RuleEntry],
        findings: list[JsonObject],
    ) -> tuple[list[JsonObject], list[ZeroMatchFinding]]:
        """Retain native response order after shared count and zero decisions."""
        entries_by_id = self._entries_by_id(rule_entries)
        self._validate_findings(findings)
        accepted, zeros = self._process_counts(
            entries_by_id, ((self._rule_id(finding), 1) for finding in findings),
        )
        return self._filter_findings(findings, entries_by_id, accepted), list(zeros.values())

    def process_string(
        self, rule_inputs: tuple[StringRuleInputs, ...], groups: tuple[tuple[SearchResult, ...], ...],
    ) -> tuple[StringRuleResults, ...]:
        """Assemble accepted Text groups using shared count and zero decisions."""
        if len(groups) != sum(len(rule_input.path_specs) for rule_input in rule_inputs):
            raise ValueError("Text result groups do not match their prepared rules")
        entries_by_id = self._entries_by_id([rule_input.entry for rule_input in rule_inputs])
        group_iter = iter(groups)
        results_by_id = {
            rule_input.entry.rule_id: tuple(
                result for _ in rule_input.path_specs for result in next(group_iter)
            )
            for rule_input in rule_inputs
        }
        accepted, zeros = self._process_counts(
            entries_by_id,
            ((rule_id, len(result.matches)) for rule_id, results in results_by_id.items() for result in results),
        )
        results: list[StringRuleResults] = []
        for rule_id, entry in entries_by_id.items():
            zero = zeros.get(rule_id)
            if zero is not None:
                results.append(StringRuleResults(entry, (), zero.occurrence_message, zero))
            elif rule_id in accepted:
                matches = tuple(match for result in results_by_id[rule_id] for match in result.matches)
                results.append(StringRuleResults(entry, matches, accepted[rule_id]))
        return tuple(results)

    def _process_counts(
        self, entries_by_id: dict[str, RuleEntry], match_batches: Iterable[tuple[str, int]],
    ) -> tuple[dict[str, str], dict[str, ZeroMatchFinding]]:
        """Aggregate batch sizes and decide each effective rule exactly once."""
        counts: Counter[str] = Counter()
        for rule_id, size in match_batches:
            counts[rule_id] += size
        accepted: dict[str, str] = {}
        zeros: dict[str, ZeroMatchFinding] = {}
        for rule_id, entry in entries_by_id.items():
            count = counts[rule_id]
            accepted_count = not (count == 0 and entry.occurs is None) and self.evaluate(count, entry)
            if self._diagnostics is not None:
                self._diagnostics.log_detail("conditions", f"rule={rule_id} source={self._diagnostics.format_source_location(entry.source_path, entry.source_location)} count={count} occurs={entry.occurs} accepted={accepted_count} reason=occurs_condition")
            if not accepted_count:
                continue
            suffix = self.message(count, entry)
            if count:
                accepted[rule_id] = suffix
            else:
                zeros[rule_id] = self._zero_match_finding(entry, suffix)
        if self._diagnostics is not None:
            self._diagnostics.log_stage("conditions", candidates=len(entries_by_id), accepted=len(accepted) + len(zeros), rejected=len(entries_by_id) - len(accepted) - len(zeros), accepted_zero=len(zeros))
        return accepted, zeros

    def _zero_match_finding(self, entry: RuleEntry, suffix: str) -> ZeroMatchFinding:
        message = entry.data.get("message")
        severity = entry.data.get("severity")
        return ZeroMatchFinding(
            entry.rule_id, severity if isinstance(severity, str) else "error",
            message if isinstance(message, str) else "", suffix,
        )

    def _filter_findings(
        self, findings: list[JsonObject], entries_by_id: dict[str, RuleEntry], accepted: dict[str, str],
    ) -> list[JsonObject]:
        """Attach precomputed suffixes in place without regrouping native findings."""
        filtered: list[JsonObject] = []
        for finding in findings:
            rule_id = self._rule_id(finding)
            if rule_id in entries_by_id and rule_id not in accepted:
                continue
            suffix = accepted.get(rule_id)
            if suffix:
                finding["occurrence_message"] = suffix
            filtered.append(finding)
        return filtered

    def _occurs_for(self, rule_entry: RuleEntry) -> OccursDirective | None:
        if not isinstance(rule_entry, RuleEntry):
            raise TypeError("rule entry must be a RuleEntry")
        if not rule_entry.is_component and not rule_entry.rule_id:
            raise ValueError("rule entry must have a non-empty string rule ID")
        return rule_entry.occurs

    def _entries_by_id(
        self, rule_entries: list[RuleEntry]
    ) -> dict[str, RuleEntry]:
        if not isinstance(rule_entries, list):
            raise TypeError("rule entries must be a list")

        entries_by_id: dict[str, RuleEntry] = {}
        for rule_entry in rule_entries:
            if not isinstance(rule_entry, RuleEntry):
                raise TypeError("rule entry must be a RuleEntry")
            if rule_entry.is_component:
                continue
            rule_id = self._entry_rule_id(rule_entry)
            if rule_id in entries_by_id:
                raise ValueError(f"duplicate effective rule id: {rule_id!r}")
            entries_by_id[rule_id] = rule_entry
        return entries_by_id

    def _entry_rule_id(self, rule_entry: RuleEntry) -> str:
        rule_id = rule_entry.rule_id
        if not rule_id:
            raise ValueError("rule entry must have a non-empty string rule ID")
        return rule_id

    def _rule_id(self, finding: JsonObject) -> str:
        if not isinstance(finding, dict):
            raise TypeError("finding must be a mapping")
        value = finding.get("ruleId")
        if not isinstance(value, str) or not value:
            raise ValueError("finding ruleId must be a non-empty string")
        return value

    def _validate_findings(self, findings: list[JsonObject]) -> None:
        if not isinstance(findings, list):
            raise TypeError("findings must be a list")
        for finding in findings:
            self._rule_id(finding)

    def _found_text(self, count: int) -> str:
        match_word = "match" if count == 1 else "matches"
        
        return f"Found {count} {match_word}"


class AnnotationEvaluator:
    """Decide conditions per YAML directive/language or Comment scope."""

    _DEFAULTS = {"fire": (("gte", 1),), "require": (("eq", 0),), "deny": (("gte", 1),)}

    def __init__(self, evaluator: OccursEvaluator | None = None, *, diagnostics: Diagnostics | None = None) -> None:
        self._evaluator = evaluator if evaluator is not None else OccursEvaluator()
        self._diagnostics = diagnostics

    def evaluate(self, count: int, directive: AnnotationDirective) -> bool:
        """Explicit occurrence options replace the directive's default condition."""
        if directive.directive_name not in self._DEFAULTS:
            raise ValueError(f"unsupported dynamic directive: {directive.directive_name}")
        condition = (
            OccursDirective.from_options(directive.occurrence_options)
            if directive.occurrence_options
            else OccursDirective(self._DEFAULTS[directive.directive_name], OccursOperator.AND)
        )
        return self._evaluator.evaluate_condition(count, condition)

    def process(self, results: tuple[AnnotationResult, ...]) -> tuple[AnnotationResult, ...]:
        """Filter raw groups without reconstructing inputs or interpreting their route."""
        accepted = tuple(result for result in results if self._accepts(result))
        if self._diagnostics is not None:
            self._diagnostics.log_stage("conditions.annotation", candidates=len(results), accepted=len(accepted), rejected=len(results) - len(accepted), accepted_zero=sum(not result.matches for result in accepted))
        return accepted

    def _accepts(self, result: AnnotationResult) -> bool:
        """Retain source context when an invalid count condition is rejected."""
        try:
            accepted = self.evaluate(len(result.matches), result.directive)
            if self._diagnostics is not None:
                self._diagnostics.log_detail("conditions.annotation", f"source={self._diagnostics.format_source_location(result.origin_path, result.source_location)} directive={result.directive} count={len(result.matches)} accepted={accepted} reason=occurs_condition")
            return accepted
        except ValueError as error:
            raise ValueError(f"{result.source_location}: {error}") from error
