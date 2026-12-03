"""Execute file tasks with bounded workers and stable result ordering."""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
import os
from queue import Empty, SimpleQueue
from threading import Event
from typing import TypeVar

T = TypeVar("T")
W = TypeVar("W")


class ParallelRunner:
    """Apply a task to files with a fixed number of workers, keeping results in input order."""

    def __init__(self, max_workers: int | None) -> None:
        if max_workers is not None and max_workers < 1:
            raise ValueError("max_workers must be positive")
        self._max_workers = max_workers

    def map_files(self, work: list[tuple[str, W]], task: Callable[[str, W], T]) -> list[T]:
        """Run `task(path, payload)` for every entry and return results in `work` order."""
        worker_count = min(self._worker_limit(), len(work))
        if worker_count < 2:
            return [task(path, payload) for path, payload in work]
        results: dict[int, T] = {}  # Workers may finish in a different order.
        self._run_workers(work, task, results, worker_count)
        return [results[rank] for rank in range(len(work))]

    def _worker_limit(self) -> int:
        if self._max_workers is not None:
            return self._max_workers
        return min(32, (os.cpu_count() or 1) + 4)

    def _run_workers(
        self,
        work: list[tuple[str, W]],
        task: Callable[[str, W], T],
        results: dict[int, T],
        worker_count: int,
    ) -> None:
        tasks: SimpleQueue[int] = SimpleQueue()
        for rank in range(len(work)):
            tasks.put(rank)
        stop = Event()

        with ThreadPoolExecutor(max_workers=worker_count) as executor:
            futures = [
                executor.submit(self._drain_queue, tasks, stop, work, task, results)
                for _ in range(worker_count)
            ]
            for future in futures:
                future.result()

    def _drain_queue(
        self,
        tasks: "SimpleQueue[int]",
        stop: Event,
        work: list[tuple[str, W]],
        task: Callable[[str, W], T],
        results: dict[int, T],
    ) -> None:
        """Process files until the queue is empty or another worker failed."""
        while not stop.is_set():
            try:
                rank = tasks.get_nowait()
            except Empty:
                return
            path, payload = work[rank]
            try:
                results[rank] = task(path, payload)
            except BaseException:
                stop.set()
                raise
