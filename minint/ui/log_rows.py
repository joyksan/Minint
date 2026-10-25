"""log_rows — 버퍼 엔트리 → 불변 Row (Y-1, 행위 변경 없음).

Row는 렌더 1줄 단위다. 색·줄나눔·행매핑을 발행(빌드) 시점에 전부 확정 —
delegate(QListView, Y-2)는 칠하기만 하고 파싱·판정하지 않는다 (§12-48).
QTextDocument·userData 표식과 무관한 순수 데이터라 Qt 없이 테스트된다.
"""
from __future__ import annotations

from dataclasses import dataclass

from minint.foundation.diagnostics.log_emitter_service import _flow_lines
from minint.ui.log_render import _line_segments, _spans_to_segments
from minint.ui.theme import LOG_COLOR_ACCENT, LOG_COLOR_VALUE


@dataclass(frozen=True)
class Row:
    """렌더 1줄 — 전 필드 발행 확정.

    엔트리(발행 1건)의 메타를 행이 그대로 들고 있다 — `_buffer`·`_row_counts`
    병렬 구조를 없애기 위해서다. 같은 엔트리에서 나온 행은 `group`이 같고
    연속이다. 재빌드에 필요한 보존 필드(`error`·`fg_color`·`no_wrap`)도
    여기 있으므로, 엔트리 dict 없이 행만으로 제자리 갱신이 성립한다.
    """

    text: str
    spans: tuple[tuple[str, str], ...] = ()
    verbatim: bool = False
    row_id: int | None = None
    component_id: str | None = None
    live: bool = False
    media_ref: str | None = None
    card_id: str | None = None
    sep: bool = False
    status: bool = False
    zones: tuple[tuple[str, int, int], ...] = ()
    key: int = -1
    error: bool = False
    fg_color: str | None = None
    no_wrap: bool = False
    group: int = -1
    roles: tuple[tuple[str, str], ...] = ()


def card_id_of(component_id: str | None) -> str | None:
    """슬롯 ID → 카드 귀속 (`task:<id>` / `batch:<id>`). 클릭 zone·호버용."""
    from minint.ui.task_card_console import batch_id_from_slot, task_id_from_slot

    tid = task_id_from_slot(component_id)
    if tid is not None:
        return f"task:{tid}"
    bid = batch_id_from_slot(component_id)
    if bid is not None:
        return f"batch:{bid}"
    return None


def _row_segments(line: str, entry: dict, seg) -> tuple[tuple[str, str], ...]:
    """한 줄 색 확정 — `_insert_lines` 분기와 동일 순서 (동작 동치)."""
    if seg is not None:
        return tuple((t, c) for t, c in _spans_to_segments(seg))
    if entry.get("verbatim"):
        color = (LOG_COLOR_ACCENT if line.startswith("> ")
                 else LOG_COLOR_VALUE)
        return ((line, color),)
    if entry.get("fg_color") is not None and entry.get("spans") is None:
        return ((line, entry["fg_color"]),)
    return tuple(
        (t, c) for t, c in _line_segments(
            line, entry.get("is_error", False),
            entry.get("is_status", False),
            entry.get("verdict"), entry.get("spans"))
    )


def entry_to_rows(entry: dict, first_key: int = 0) -> list[Row]:
    """버퍼 엔트리 1건 → Row 목록 (줄·색·매핑 확정)."""
    if entry.get("is_separator"):
        return [Row(text="", sep=True, key=first_key, group=first_key)]
    msg = str(entry.get("msg", ""))
    no_wrap = bool(entry.get("no_wrap", False))
    row_ids = entry.get("row_ids")
    ids = list(row_ids) if row_ids is not None else []
    line_spans = entry.get("line_spans")
    spans_ls = list(line_spans) if line_spans is not None else []
    component_id = entry.get("component_id")
    total = _flow_count(msg, no_wrap)
    zones = entry.get("zones")
    rows: list[Row] = []
    li = 0
    for idx, raw in enumerate(msg.split("\n")):
        for f_idx, line in enumerate(_flow_lines(raw, no_wrap)):
            seg = spans_ls[li] if li < len(spans_ls) else None
            # row_ids 길이 어긋나면 무시 (_insert_lines 동일 규칙).
            rid = ids[li] if ids and len(ids) == total and li < len(ids) else None
            if seg is not None:
                roles = tuple((t, c) for t, c in seg)
            elif entry.get("spans") is not None and not entry.get("verbatim"):
                roles = tuple((t, c) for t, c in entry["spans"])
            else:
                roles = ()
            rows.append(Row(
                text=line,
                spans=_row_segments(line, entry, seg),
                verbatim=bool(entry.get("verbatim", False)),
                row_id=rid,
                component_id=component_id,
                live=bool(entry.get("is_progress", False)),
                media_ref=entry.get("media_ref"),
                card_id=card_id_of(component_id),
                status=bool(entry.get("is_status", False)),
                zones=tuple(zones) if zones else (),
                key=first_key + len(rows),
                error=bool(entry.get("is_error", False)),
                fg_color=entry.get("fg_color"),
                no_wrap=no_wrap,
                group=first_key,
                roles=roles,
            ))
            li += 1
    return rows


def _flow_count(msg: str, no_wrap: bool) -> int:
    """flow 후 총 줄 수 — row_ids 정합 판정용."""
    n = 0
    for raw in msg.split("\n"):
        n += len(_flow_lines(raw, no_wrap))
    return n
