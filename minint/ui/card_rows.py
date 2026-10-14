"""card_rows — 4줄 카드 Row 조립 (Y-2b, 미배선).

Y-2 합의안: L1 제목 · L2 스펙(+경고존) · L3 `바 · [id] · msg` · L4
`> | R | / | L | C | O | X` (primary 글리프만 `»`→`>`, 토글 유지).
L1/L2는 현행 조판 재사용, L3는 세그먼트 재배열, L4는 신규.
join(rows.text) == 표시 문자열을 테스트가 보증한다.
"""
from __future__ import annotations

from minint.core.task_model import TaskState
from minint.ui.log_rows import Row
from minint.ui.task_card_console import card_line_id
from minint.ui.task_card_text import (
    _BUTTON_ACTION,
    BUTTON_SEP,
    TUI_PREFIX,
    _button_role,
    _line3,
    _single_labels,
    card_spans,
    display_id,
    render_task_card,
    toggle_action,
)

_BAR_ROLES = ("bar_filled", "bar_head", "bar_empty")


def _l4_labels(state: TaskState, pick_open: bool = False) -> tuple[str, ...]:
    """L4 슬롯 — 선두만 `>` (P 토글 유지)."""
    labels = _single_labels(state, pick_open)
    first = ">" if labels[0] == "»" else labels[0]
    return (first, *labels[1:])


def l4_zones(task, pick_open: bool = False) -> tuple[tuple[str, int, int], ...]:
    """L4 클릭 구간 — 행 오프셋 (메시지열 시작 기준)."""
    labels = _l4_labels(task.state, pick_open)
    actions = (toggle_action(task.state),
               *(_BUTTON_ACTION[b] for b in labels[1:]))
    zones = []
    pos = len(TUI_PREFIX)
    for label, action in zip(labels, actions):
        zones.append((action, pos, pos + len(label)))
        pos += len(label) + len(BUTTON_SEP)
    return tuple(zones)


def _l3_reordered(task, pick_open: bool = False) -> tuple[str, list[tuple[str, str]]]:
    """L3 `바 · [id] · msg` — 현 spans 재배열 (텍스트 합치 일치 보장)."""
    from minint.ui.task_card_text import _line3_spans

    cur_line = TUI_PREFIX + _line3(task, pick_open)
    runs = _line3_spans(task, cur_line, pick_open)
    tid = f"[{display_id(task)}]"
    ti = next((i for i, (t, _r) in enumerate(runs) if t == tid), None)
    if ti is None or ti < 1 or runs[ti - 1] != (" · ", "subtle"):
        # 폴백 — 재배열 불가면 현행 유지.
        return cur_line, runs
    pre = runs[1:ti - 1]
    bar = [r for r in pre if r[1] in _BAR_ROLES]
    mid = [r for r in pre if r not in bar and r[0]]
    sep = (" · ", "subtle")
    new_runs = [(TUI_PREFIX, "value")] + bar + [sep, runs[ti]]
    if mid:
        new_runs += [sep] + mid
    new_runs = [r for r in new_runs if r[0]]
    return "".join(t for t, _r in new_runs), new_runs


def card_to_rows(task, pick_open: bool = False,
                first_key: int = 0) -> list[Row]:
    """태스크 4줄 카드 → Row (component는 카드줄 ID — Y-3 호환)."""
    lines = render_task_card(task, pick_open)
    spans3 = card_spans(task, None, pick_open, lines=lines)
    l3_text, l3_spans = _l3_reordered(task, pick_open)
    labels = _l4_labels(task.state, pick_open)
    l4_text = TUI_PREFIX + BUTTON_SEP.join(labels)
    l4_spans = [(TUI_PREFIX, "value")]
    for i, lab in enumerate(labels):
        if i:
            l4_spans.append((BUTTON_SEP, "value"))
        l4_spans.append((lab, _button_role(
            l4_zones(task, pick_open)[i][0], False, pick_open)))
    cid = f"task:{task.task_id}"
    texts = [lines[0], lines[1], l3_text, l4_text]
    all_spans = [spans3[0], spans3[1], l3_spans, l4_spans]
    rows = []
    for n, (tx, sp) in enumerate(zip(texts, all_spans), start=1):
        rows.append(Row(
            text=tx, spans=tuple(sp),
            component_id=card_line_id(task.task_id, n),
            card_id=cid, key=first_key + n - 1))
    return rows
