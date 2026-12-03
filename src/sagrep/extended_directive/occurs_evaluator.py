"""Evaluate normalized occurrence conditions independently of rule routes."""

from collections.abc import Callable

from .directives import OccursDirective, OccursOperator


class OccursEvaluator:
    """Evaluate concrete numeric count conditions without rule or search dependencies."""

    _SYMBOLS = {
        "gt": ">",
        "gte": ">=",
        "lt": "<",
        "lte": "<=",
        "eq": "==",
        "ne": "!=",
    }

    _COMPARATORS: dict[str, Callable[[int, int], bool]] = {
        "gt": lambda count, bound: count > bound,
        "gte": lambda count, bound: count >= bound,
        "lt": lambda count, bound: count < bound,
        "lte": lambda count, bound: count <= bound,
        "eq": lambda count, bound: count == bound,
        "ne": lambda count, bound: count != bound,
    }

    def evaluate_condition(self, count: int, occurs: OccursDirective | None) -> bool:
        """Evaluate a concrete count condition independently of rule identity."""
        self.validate_count(count)
        if occurs is None:
            return True

        results = (
            self._COMPARATORS[name](count, bound)
            for name, bound in occurs.comparisons
        )
        return (
            all(results)
            if occurs.operator is OccursOperator.AND
            else any(results)
        )

    def validate_count(self, count: int) -> None:
        if not isinstance(count, int) or isinstance(count, bool) or count < 0:
            raise ValueError("occurs count must be a non-negative integer")

    def condition_text(self, occurs: OccursDirective) -> str:
        parts = [
            f"{self._SYMBOLS[name]} {bound}"
            for name, bound in occurs.comparisons
        ]
        joiner = (
            " and "
            if occurs.operator is OccursOperator.AND
            else " or "
        )
        return joiner.join(parts)
