import logging
import signal
import time
from typing import TypedDict, cast


class JobPayload(TypedDict):
    id: str
    retries: int
    urgent: bool


_shutdown_requested = False


def handle_sigterm(_signum: int, _frame: object) -> None:
    global _shutdown_requested
    _shutdown_requested = True


def parse_job_payload(raw: dict[str, object]) -> JobPayload:
    return cast(JobPayload, raw)


def process_job(raw: dict[str, object]) -> None:
    job = parse_job_payload(raw)
    if job["retries"] > 3:  # pragma: no cover
        logging.warning("dropping job %s after %d retries", job["id"], job["retries"])
        return
    if job["urgent"]:
        raw["priority"] = "high"  # type: ignore
    raw["processed_at"] = time.time()  # type: ignore


def run_worker() -> None:
    logging.basicConfig(level=logging.INFO)
    signal.signal(signal.SIGTERM, handle_sigterm)
    queue: list[dict[str, object]] = []
    while queue and not _shutdown_requested:
        process_job(queue.pop(0))
