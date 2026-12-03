"""Verify shared worker execution independently of search engines.

Run: python -m pytest tests/test_parallel_runner.py -q
Select failure behavior: python -m pytest tests/test_parallel_runner.py -q -k failure
"""

from threading import Event

import pytest

from sagrep.shared.parallel import ParallelRunner


@pytest.mark.parametrize("workers", [1, 3, None])
@pytest.mark.parametrize("count", [0, 1, 5])
def test_execution_preserves_input_order_and_result_identity(workers: int | None, count: int) -> None:
    """Request: remove execution round trips -> retain ordered caller-owned result objects."""
    work = [(f"file-{index}", [str(index)]) for index in range(count)]

    def task(path: str, payload: list[str]) -> list[str]:
        assert path == f"file-{payload[0]}"
        return payload

    results = ParallelRunner(workers).map_files(work, task)
    assert len(results) == count
    assert all(result is payload for result, (_path, payload) in zip(results, work, strict=True))


def test_inline_failure_stops_following_tasks() -> None:
    """Request: simplify single-worker execution -> propagate the same error without later side effects."""
    failure = ValueError("task failed")
    visited: list[str] = []

    def task(path: str, payload: int) -> int:
        visited.append(path)
        if payload == 1:
            raise failure
        return payload

    with pytest.raises(ValueError) as error:
        ParallelRunner(1).map_files([("first", 0), ("second", 1), ("third", 2)], task)
    assert error.value is failure
    assert visited == ["first", "second"]


def test_concurrent_failure_preserves_exception_and_allows_later_calls() -> None:
    """Worker failure propagates unchanged without poisoning the next invocation."""
    runner = ParallelRunner(2)
    second_started = Event()
    failure = ValueError("worker failed")

    def task(path: str, payload: int) -> int:
        if payload == 0:
            assert second_started.wait(5), "second worker did not start"
            raise failure
        second_started.set()
        return payload

    with pytest.raises(ValueError) as error:
        runner.map_files([("first", 0), ("second", 1)], task)
    assert error.value is failure
    assert runner.map_files([("next", 2)], task) == [2]


@pytest.mark.parametrize("workers", [0, -1])
def test_nonpositive_worker_limits_are_rejected(workers: int) -> None:
    with pytest.raises(ValueError, match="max_workers must be positive"):
        ParallelRunner(workers)
