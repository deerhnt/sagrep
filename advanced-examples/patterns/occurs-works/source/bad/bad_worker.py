import logging
import time
from typing import Any, cast


def configure_logging() -> None:
    logging.basicConfig(level=logging.INFO)


def parse_job_payload(raw: dict[str, Any]) -> tuple[str, int, bool]:
    job_id = cast(str, raw["id"])
    retry_count = cast(int, raw.get("retries", 0))
    urgent = cast(bool, raw.get("urgent", False))
    return job_id, retry_count, urgent


def process_job(raw: dict[str, Any]) -> None:
    job_id, retry_count, urgent = parse_job_payload(raw)
    if retry_count > 3:  # pragma: no cover
        logging.warning("dropping job %s after %d retries", job_id, retry_count)
        return
    if urgent:
        raw["priority"] = "high"  # type: ignore
    raw["processed_at"] = time.time()  # type: ignore


def run_worker() -> None:
    logging.basicConfig(level=logging.DEBUG)
    queue: list[dict[str, Any]] = []  # type: ignore
    while queue:  # pragma: no cover
        process_job(queue.pop(0))
