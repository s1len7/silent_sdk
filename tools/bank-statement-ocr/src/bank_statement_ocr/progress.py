"""터미널과 비터미널에서 진행률을 표시한다."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
import logging
import sys
import time
from typing import TextIO, TypeVar

from tqdm import tqdm

logger = logging.getLogger(__name__)

Item = TypeVar("Item")


def progress(
    iterable: Iterable[Item],
    *,
    total: int,
    description: str,
    unit: str,
    stream: TextIO | None = None,
    leave: bool = True,
    position: int = 0,
) -> Iterable[Item]:
    """터미널에서는 tqdm을, 비터미널에서는 진행률과 ETA 로그를 반환한다."""
    output = stream if stream is not None else sys.stderr
    is_terminal = output is not None and callable(getattr(output, "isatty", None)) and output.isatty()
    if is_terminal:
        return tqdm(
            iterable,
            total=total,
            desc=description,
            unit=unit,
            file=output,
            leave=leave,
            position=position,
            mininterval=0.5,
        )
    return _log_progress(iterable, total, description, unit)


def _log_progress(
    iterable: Iterable[Item],
    total: int,
    description: str,
    unit: str,
) -> Iterator[Item]:
    started = time.monotonic()
    last_logged = started
    completed = 0
    logger.info("Progress started: task=%s total=%s unit=%s", description, total, unit)

    for item in iterable:
        yield item
        completed += 1
        now = time.monotonic()
        if completed == total or now - last_logged >= 1:
            elapsed = now - started
            eta = elapsed / completed * (total - completed) if completed else 0.0
            percent = completed / total * 100 if total else 100.0
            logger.info(
                "Progress updated: task=%s completed=%s total=%s unit=%s percent=%.1f eta_seconds=%.1f",
                description,
                completed,
                total,
                unit,
                percent,
                eta,
            )
            last_logged = now

    if total == 0:
        logger.info(
            "Progress updated: task=%s completed=0 total=0 unit=%s percent=100.0 eta_seconds=0.0",
            description,
            unit,
        )