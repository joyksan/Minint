### task_card_console.py - 콘솔 카드 시드/갱신/마감 (얇은 배선층)
"""`task_card_text` 조판 결과를 `ConciseLogConsole`에 올린다.

- 카드 1장 = 3개 버퍼 엔트리 (`card_{id}#l1..l3`, 전부 진행형).
  틱·상태 변경은 같은 ID로 덮어써 제자리 갱신되고, 새 줄을 낳지 않는다.
- 마감은 같은 내용으로 `is_progress=False` 확정 — 히스토리로 굳는다.
- `task_id_from_slot()`은 틱 이벤트의 component_id를 태스크로 되돌린다.
  epoch 슬롯(`dl_progress[#N]`)이면 None — 단일 구 경로는 귀속하지 않는다.
- 존재 진실은 `_CardLedger` (아래) — 콘솔 렌더 인덱스가 아니다.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from minint.core.task_model import BatchGroup, DownloadTask
from minint.ui.task_card_batch import (
    batch_button_zones,
    batch_card_spans,
    batch_visual_state,
    render_batch_card,
)
from minint.ui.task_card_text import (
    button_zones,
    card_spans,
    render_task_card,
    render_task_l3,
)

if TYPE_CHECKING:
    from minint.ui.log_console import ConciseLogConsole


def card_line_id(task_id: str, line_no: int) -> str:
    """카드 줄 component_id — `card_{id}#l{1..3}`."""
    return f"card_{task_id}#l{line_no}"


def batch_line_id(batch_id: str, line_no: int) -> str:
    """배치 카드 줄 component_id — `card_batch_{id}#l{1..3}`."""
    return f"card_batch_{batch_id}#l{line_no}"


class _CardLedger:
    """카드 존재 원장 — 시드된 카드 루트 집합 (U-4'' 악의 고리 절단).

    refresh/finalize/remove의 존재 판정은 콘솔 렌더 인덱스(`_progress_lines`)가
    아니라 여기를 본다. 렌더 인덱스는 reflow가 재작성하는 위치표라 카드
    생사를 맡기면 어긋난다 (미시드 갱신·이중 마감). 원장은 카드 함수만 쓴다.
    """

    __slots__ = ("live",)

    def __init__(self) -> None:
        self.live: set[str] = set()

    def seed(self, root: str) -> None:
        self.live.add(root)

    def drop(self, root: str) -> None:
        self.live.discard(root)

    def __contains__(self, root: object) -> bool:
        return root in self.live


def _ledger(console: ConciseLogConsole) -> _CardLedger:
    """콘솔에 매달린 원장 — 카드 함수가 공유하는 유일 존재 진실."""
    led = getattr(console, "_card_ledger", None)
    if not isinstance(led, _CardLedger):
        led = _CardLedger()
        try:
            console._card_ledger = led
        except Exception:  # noqa: BLE001, S110 — 부착 실패 시 호출 내 유효
            logger.debug("noqa: BLE001, S110 — 부착 실패 시 호출 내 유효", exc_info=True)
            pass
    return led


def _card_root(task_id: str) -> str:
    return f"card_{task_id}"


def _batch_root(batch_id: str) -> str:
    return f"card_batch_{batch_id}"


def _write_batch_lines(
    console: ConciseLogConsole,
    batch: BatchGroup,
    members: list[DownloadTask],
    is_progress: bool,
    hover_index: int | None = None,
    pick_open: bool = False,
) -> None:
    """배치 카드 4줄 기록 — 시드·갱신·마감 공용 본체."""
    lines = render_batch_card(batch, members, pick_open)
    spans = batch_card_spans(batch, members, hover_index, pick_open,
                             lines=lines)
    zones = batch_button_zones(batch_visual_state(members), pick_open)
    for n, (line, line_spans) in enumerate(zip(lines, spans), start=1):
        console.append(
            line,
            component_id=batch_line_id(batch.batch_id, n),
            is_progress=is_progress,
            no_wrap=True,
            spans=list(line_spans),
            zones=list(zones) if n == 4 else None,
        )


def seed_batch_card(
    console: ConciseLogConsole, batch: BatchGroup, members: list[DownloadTask],
    pick_open: bool = False,
) -> None:
    """배치 카드 4줄 시드 — 첫 기록은 무조건 쓴다 (꼬리 상태줄 정리 포함)."""
    try:
        clear = getattr(console, "clear_status_line", None)
        if callable(clear):
            clear()
    except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
        logger.debug("noqa: BLE001, S110 — 정리 실패 무시", exc_info=True)
        pass
    _ledger(console).seed(_batch_root(batch.batch_id))
    _write_batch_lines(console, batch, members, True, None, pick_open)


def refresh_batch_card(
    console: ConciseLogConsole, batch: BatchGroup, members: list[DownloadTask],
    hover_index: int | None = None, pick_open: bool = False,
) -> None:
    """배치 카드 4줄 재조판 — 미시드는 무시한다."""
    if _batch_root(batch.batch_id) not in _ledger(console):
        return
    _write_batch_lines(console, batch, members, True, hover_index, pick_open)


def finalize_batch_card(
    console: ConciseLogConsole, batch: BatchGroup, members: list[DownloadTask],
    pick_open: bool = False,
) -> None:
    """배치 카드 마감 — 미시드는 무시한다. [P-1] 일괄 확정, reflow 1회."""
    if _batch_root(batch.batch_id) not in _ledger(console):
        return
    _ledger(console).drop(_batch_root(batch.batch_id))
    lines = render_batch_card(batch, members, pick_open)
    spans = batch_card_spans(batch, members, None, pick_open, lines=lines)
    console.finalize_lines([
        (batch_line_id(batch.batch_id, n), line, list(line_spans), False)
        for n, (line, line_spans) in enumerate(zip(lines, spans), start=1)
    ])


def refresh_batch_for(console, task_manager, batch_id: str) -> bool:
    """배치 카드 갱신 — 배치·멤버 조회 후 재조판. 성공 시 True."""
    try:
        batch = task_manager.get_batch(batch_id)
        if batch is None:
            return False
        refresh_batch_card(console, batch, task_manager.batch_members(batch_id))
        return True
    except Exception:  # noqa: BLE001 — 갱신 실패 무시
        return False


def task_id_from_slot(component_id: str | None) -> str | None:
    """슬롯 ID → 소유 태스크 ID. 귀속 불가면 None."""
    cid = str(component_id or "")
    if cid.startswith("card_batch_"):
        return None
    for prefix in ("dl_task_", "batch_task_"):
        if cid.startswith(prefix) and len(cid) > len(prefix):
            return cid[len(prefix):]
    if cid.startswith("card_") and "#l" in cid:
        body = cid[len("card_"):].split("#l", 1)[0]
        return body or None
    return None


def batch_id_from_slot(component_id: str | None) -> str | None:
    """배치 슬롯 ID → batch_id. 아니면 None (A-8: ui 소유로 이관)."""
    cid = str(component_id or "")
    if cid.startswith("dl_batch_") and len(cid) > len("dl_batch_"):
        return cid[len("dl_batch_"):]
    if cid.startswith("card_batch_"):
        body = cid[len("card_batch_"):].split("#l", 1)[0]
        return body or None
    return None


def _write_lines(console: ConciseLogConsole, task: DownloadTask, is_progress: bool,
                 hover_index: int | None = None, pick_open: bool = False) -> None:
    """카드 4줄 기록 — 시드·갱신·마감 공용 본체."""
    lines = render_task_card(task, pick_open)
    spans = card_spans(task, hover_index, pick_open, lines=lines)
    zones = button_zones(task.state, pick_open)
    for n, (line, line_spans) in enumerate(zip(lines, spans), start=1):
        console.append(
            line,
            component_id=card_line_id(task.task_id, n),
            is_progress=is_progress,
            no_wrap=True,
            spans=list(line_spans),
            zones=list(zones) if n == 4 else None,
        )


def seed_task_card(console: ConciseLogConsole, task: DownloadTask) -> None:
    """카드 4줄 시드 — 첫 기록은 무조건 쓴다.

    꼬리 상태줄(analyzing...)이 살아 있으면 먼저 치운다 — 카드 1행이
    그 자리를 잇는다. 상태가 아니면 no-op이다.
    """
    try:
        clear = getattr(console, "clear_status_line", None)
        if callable(clear):
            clear()
    except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
        logger.debug("noqa: BLE001, S110 — 정리 실패 무시", exc_info=True)
        pass
    _ledger(console).seed(_card_root(task.task_id))
    _write_lines(console, task, True)


def refresh_task_card(console: ConciseLogConsole, task: DownloadTask,
                      hover_index: int | None = None, pick_open: bool = False) -> None:
    """카드 4줄 재조판 — 틱·상태 변경 모두 이걸로 덮어쓴다.

    시드된 적 없는 카드면 손대지 않는다 (LIVE 등 구 경로 보호).
    """
    if _card_root(task.task_id) not in _ledger(console):
        return
    _write_lines(console, task, True, hover_index, pick_open)


def update_task_bar(console: ConciseLogConsole, task: DownloadTask,
                    pick_open: bool = False) -> None:
    """3행(바 · [id] · msg)만 제자리 갱신 — 고빈도 틱 경로용 (미시드는 무시)."""
    if _card_root(task.task_id) not in _ledger(console):
        return
    line, spans = render_task_l3(task, pick_open)
    console.append(
        line,
        component_id=card_line_id(task.task_id, 3),
        is_progress=True,
        no_wrap=True,
        spans=list(spans),
    )


def finalize_task_card(console: ConciseLogConsole, task: DownloadTask) -> None:
    """카드 마감 — 진행 추적을 풀고 히스토리로 굳힌다 (미시드는 무시).
    [P-1] 일괄 확정, reflow 1회."""
    if _card_root(task.task_id) not in _ledger(console):
        return
    _ledger(console).drop(_card_root(task.task_id))
    lines = render_task_card(task, False)
    spans = card_spans(task, None, False, lines=lines)
    console.finalize_lines([
        (card_line_id(task.task_id, n), line, list(line_spans), False)
        for n, (line, line_spans) in enumerate(zip(lines, spans), start=1)
    ])


def remove_task_card(console: ConciseLogConsole, task: DownloadTask) -> bool:
    """카드 4줄 제거 — 히스토리 삭제 (X). 하나라도 지웠으면 True.
    [P-1] 일괄 제거, reflow 1회."""
    _ledger(console).drop(_card_root(task.task_id))
    return console.remove_components(
        [card_line_id(task.task_id, n) for n in (1, 2, 3, 4)]) > 0


def remove_batch_card(console: ConciseLogConsole, batch) -> bool:
    """배치 카드 4줄 제거 — 히스토리 삭제 (X). 하나라도 지웠으면 True.
    [P-1] 일괄 제거, reflow 1회."""
    _ledger(console).drop(_batch_root(batch.batch_id))
    return console.remove_components(
        [batch_line_id(batch.batch_id, n) for n in (1, 2, 3, 4)]) > 0
