"""card_events — control → view 카드 조작 발행 헬퍼 (X-1 소유 역전).

control은 ui를 import하지 않는다. seed/refresh/finalize/remove 요청을
TaskCardEvent로 버스에 싣고, view(main_window 구독자)가 해소한다.
발행 실패는 조용히 무시한다 (기존 호출부 UI 예외 무시와 동일).
"""
from __future__ import annotations


def emit_card(op: str, task_id: str = "", batch_id: str = "",
              pick_open: bool = False) -> None:
    try:
        from minint.core.event_bus import TaskCardEvent, get_bus

        get_bus().emit(TaskCardEvent(
            op=op, task_id=task_id, batch_id=batch_id,
            pick_open=pick_open))
    except Exception:  # noqa: BLE001, S110 — 발행 실패 무시
        logger.debug("noqa: BLE001, S110 — 발행 실패 무시", exc_info=True)
        pass


def pick_open_of(win, kind: str, _id: str) -> bool:
    """pick 열림 판정 — 기존 호출부 관용구 단일화 (X-1)."""
    try:
        fn = getattr(
            win, "_batch_pick_open" if kind == "batch" else "_task_pick_open",
            None)
        if callable(fn):
            return bool(fn(_id))
    except Exception:  # noqa: BLE001, S110 — 판정 무시
        logger.debug("noqa: BLE001, S110 — 판정 무시", exc_info=True)
        pass
    return False
