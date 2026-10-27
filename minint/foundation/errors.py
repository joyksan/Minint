"""오류 경계 정책 — 조용한 실패를 계측 가능한 실패로 바꾼다.

`guard()`는 경계별로 예외를 기록하고 카운터를 올린 뒤, 기본적으로
계속 진행한다. 복구 불가능한 경계는 `rethrow=True`로 호출부에 넘긴다.
"""
from __future__ import annotations

import logging
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from enum import Enum

_logger = logging.getLogger("minint.guard")
_lock = threading.Lock()


class Boundary(str, Enum):
    """예외를 처리하는 경계의 종류."""

    UI_SLOT = "ui_slot"
    NETWORK = "network"
    PROCESS = "process"
    PERSISTENCE = "persistence"


_counts: dict[tuple[Boundary, str], int] = {}


def _record(boundary: Boundary, action: str, exc: Exception) -> None:
    with _lock:
        key = (boundary, action)
        _counts[key] = _counts.get(key, 0) + 1
    _logger.log(
        logging.DEBUG if boundary is Boundary.UI_SLOT else logging.WARNING,
        "guarded %s failure in %s: %s",
        boundary.value,
        action,
        type(exc).__name__,
        exc_info=(type(exc), exc, exc.__traceback__),
    )


@contextmanager
def guard(
    boundary: Boundary,
    action: str,
    *,
    rethrow: bool = False,
) -> Iterator[None]:
    """경계 안의 예외를 기록하고, `rethrow`일 때만 다시 던진다."""
    try:
        yield
    except Exception as exc:
        _record(boundary, action, exc)
        if rethrow:
            raise


def guard_counts() -> dict[str, int]:
    """현재까지 기록된 경계별 실패 횟수 — 테스트·진단용 스냅샷."""
    with _lock:
        return {
            f"{boundary.value}:{action}": count
            for (boundary, action), count in _counts.items()
        }


def reset_guard_counts() -> None:
    """카운터 초기화 — 테스트 격리용."""
    with _lock:
        _counts.clear()
