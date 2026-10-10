### task_card_console.py - 콘솔 카드 시드/갱신/마감 (얇은 배선층)
"""`task_card_text` 조판 결과를 `ConciseLogConsole`에 올린다.

- 카드 1장 = 4개 버퍼 엔트리 (`card_{id}#l1..l4`, 전부 진행형).
  틱·상태 변경은 같은 ID로 덮어써 제자리 갱신되고, 새 줄을 낳지 않는다.
- 마감은 같은 내용으로 `is_progress=False` 확정 — 히스토리로 굳는다.
- `task_id_from_slot()`은 틱 이벤트의 component_id를 태스크로 되돌린다.
  epoch 슬롯(`dl_progress[#N]`)이면 None — 단일 구 경로는 귀속하지 않는다.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from minint.core.task_model import DownloadTask
from minint.ui.task_card_text import card_spans, render_task_card

if TYPE_CHECKING:
    from minint.ui.log_console import ConciseLogConsole


def card_line_id(task_id: str, line_no: int) -> str:
    """카드 줄 component_id — `card_{id}#l{1..4}`."""
    return f"card_{task_id}#l{line_no}"


def task_id_from_slot(component_id: str | None) -> str | None:
    """슬롯 ID → 소유 태스크 ID. 귀속 불가면 None."""
    cid = str(component_id or "")
    for prefix in ("dl_task_", "batch_task_"):
        if cid.startswith(prefix) and len(cid) > len(prefix):
            return cid[len(prefix):]
    if cid.startswith("card_") and "#l" in cid:
        body = cid[len("card_"):].split("#l", 1)[0]
        return body or None
    return None


def seed_task_card(console: ConciseLogConsole, task: DownloadTask) -> None:
    """카드 4줄 시드 — 같은 태스크 재시드는 제자리 갱신이 된다."""
    refresh_task_card(console, task)


def refresh_task_card(console: ConciseLogConsole, task: DownloadTask) -> None:
    """카드 4줄 재조판 — 틱·상태 변경 모두 이걸로 덮어쓴다."""
    lines = render_task_card(task)
    spans = card_spans(task)
    for n, (line, line_spans) in enumerate(zip(lines, spans), start=1):
        console.append(
            line,
            component_id=card_line_id(task.task_id, n),
            is_progress=True,
            no_wrap=True,
            spans=list(line_spans),
        )


def update_task_bar(console: ConciseLogConsole, task: DownloadTask) -> None:
    """3행(진행 바)만 제자리 갱신 — 고빈도 틱 경로용."""
    lines = render_task_card(task)
    spans = card_spans(task)
    console.append(
        lines[2],
        component_id=card_line_id(task.task_id, 3),
        is_progress=True,
        no_wrap=True,
        spans=list(spans[2]),
    )


def finalize_task_card(console: ConciseLogConsole, task: DownloadTask) -> None:
    """카드 마감 — 진행 추적을 풀고 히스토리로 굳힌다."""
    lines = render_task_card(task)
    spans = card_spans(task)
    for n, (line, line_spans) in enumerate(zip(lines, spans), start=1):
        console.append(
            line,
            component_id=card_line_id(task.task_id, n),
            is_progress=False,
            no_wrap=True,
            spans=list(line_spans),
        )
