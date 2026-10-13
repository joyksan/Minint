### task_card_text.py - 콘솔 네이티브 태스크 카드 4줄 조판 (순수 함수)
"""개별 다운로드 태스크의 4줄 카드 텍스트를 조판한다.

- 규격 원본: `tasks/preview/task_button_proposal.html` (ASCII 7버튼 확정안).
- Qt·QSS에 의존하지 않는다 — 반환은 문자열·역할·문자 구간뿐이며,
  실제 색 투영(`_role_color`)과 제자리 갱신(`component_id`)은 렌더 계층이 담당한다.
- 게이지 바는 정본(`log_emitter_service._log_bar`·`bar_spans`)을 재사용한다. 복제 금지.
- 버튼은 전 상태 상시 병기한다. 해당 없는 조작은 무반응(no-op)이며,
  판정은 `noop_actions()`가, 클릭 구간은 `button_zones()`가 제공한다.

Spans 역할 어휘는 `log_console._ROLE_COLORS`를 따른다. 단 `info` 역할
(버튼·상태 텍스트, `#b0b6bc`)은 배선 Slice에서 매핑에 추가한다.
"""
from __future__ import annotations

from minint.core.diagnostics.log_emitter_service import (
    _log_bar,
    _log_pct,
    _log_speed,
    bar_spans,
    make_bouncing_bar,
)
from minint.core.diagnostics.log_event import TUI_COLUMN_GAP, TUI_HEADER_CHARS
from minint.core.task_model import DownloadTask, TaskState

BAR_WIDTH = 22
BUTTON_GAP = " "

# 메시지 열 접두 — TUI 헤더(태그 8 + 슬롯 3) 공백幅. 카드 4줄 전부 이 열에
# 맞춘다. 격자 오버레이가 슬롯 한가운데 선을 긋는데, 0열 시작이면 선을
# 침범한다. 클릭 구간도 이 접두를 포함한 오프셋이다.
TUI_PREFIX = " " * (TUI_HEADER_CHARS + TUI_COLUMN_GAP)

# 4행 고정 슬롯: [토글] [R] [/] [=] [url] [fmt] [x] (단일 공백 구분)
_FIXED_BUTTONS = ("[R]", "[/]", "[=]", "[url]", "[fmt]", "[x]")
_BUTTON_ACTION = {
    "[R]": "retry",
    "[/]": "folder",
    "[=]": "log",
    "[url]": "copy",
    "[fmt]": "options",
    "[sav]": "save",
    "[x]": "abort",
}

# 목록 kind — L1 거터 KIND + [lst] 버튼 + id 없는 L3 (다중다운로드 헤드).
_LIST_KINDS = frozenset({"playlist", "page", "txt"})


def _list_kind_word(task: DownloadTask) -> str:
    """L2 거터 KIND — PLAYLIST / 탭명 / TXT (대문자, 핑크 단일)."""
    try:
        kind = str(task.kind or "").strip().lower()
    except Exception:  # noqa: BLE001 — 파손 시 빈값
        return ""
    if kind == "playlist":
        return "PLAYLIST"
    if kind == "txt":
        return "TXT"
    if kind == "page":
        try:
            tab = str(task.page_tab or "").strip().upper()
        except Exception:  # noqa: BLE001 — 탭 실패 시 PAGE
            tab = ""
        return tab or "PAGE"
    return ""


def _kind_gutter(task: DownloadTask) -> tuple[str, str]:
    """L2 거터 — 10+4 규격 (PLAYLISTS 9자 + 1칸 여백, 세로줄과 간격)."""
    word = _list_kind_word(task)
    if not word:
        return (TUI_PREFIX, "value")
    return (f"{word[:9]:10s}    ", "kind_list")


def _list_unit(task: DownloadTask) -> str:
    """L2 단위어 — Playlists/Shorts 탭만 고유, 나머지는 videos."""
    try:
        if str(task.kind or "").strip().lower() == "page":
            tab = str(task.page_tab or "").strip().lower()
            if tab == "playlists":
                return "Playlists"
            if tab == "shorts":
                return "Shorts"
    except Exception:  # noqa: BLE001, S110 — 파손 시 videos
        pass
    return "videos"


def _list_video_urls(task: DownloadTask) -> list[str]:
    """목록의 비디오 URL 평탄 — 중첩 플리는 expanded로 펼친다 (순서 유지)."""
    out: list[str] = []
    try:
        entries = [e for e in (task.entries or []) if isinstance(e, dict)]
        expanded = task.expanded or {}
    except Exception:  # noqa: BLE001 — 목록 파손 시 빈값
        return []
    for e in entries:
        if str(e.get("kind") or "") == "Playlist":
            for v in expanded.get(e.get("url") or "") or []:
                if not isinstance(v, dict):
                    continue
                u = str(v.get("url") or "")
                if u and u not in out:
                    out.append(u)
        else:
            u = str(e.get("url") or "")
            if u and u not in out:
                out.append(u)
    return out


def _list_counts(task: DownloadTask) -> tuple[int, int, str]:
    """(전체, 선택, 재생시간) — 선택 비어 있으면 전체.

    분자는 체크된 항목 수다: 비디오행은 url 매칭, Playlist행은 전개분
    전체가 선택에 포함될 때만 센다 (부분은 UI에서 나올 수 없다).
    재생시간은 선택된 비디오 시간 합이다.
    """
    try:
        entries = [e for e in (task.entries or []) if isinstance(e, dict)]
    except Exception:  # noqa: BLE001 — 목록 파손 시 0
        entries = []
    total = len(entries)
    allvids = _list_video_urls(task)
    try:
        sel = list(task.selected or [])
    except Exception:  # noqa: BLE001 — 선택 파손 시 전체
        sel = []
    pool = set(allvids)
    selset = {u for u in sel if u in pool}
    try:
        _expanded = task.expanded if isinstance(task.expanded, dict) else {}
    except Exception:  # noqa: BLE001 — 전개 파손 시 빈값
        _expanded = {}
    has_lists = any(str(e.get("kind") or "") == "Playlist" for e in entries)
    vids: list[str] = []
    if not sel:
        nsel = total
        vids = list(allvids)
    elif not has_lists:
        matched = [u for u in sel if u in pool]
        nsel = len(matched)
        vids = matched
    else:
        nsel = 0
        for e in entries:
            u = str(e.get("url") or "")
            if str(e.get("kind") or "") == "Playlist":
                mem = [str(v.get("url") or "") for v in (_expanded.get(u) or [])
                       if isinstance(v, dict) and str(v.get("url") or "")]
                if mem and all(m in selset for m in mem):
                    nsel += 1
                    vids.extend(mem)
            elif u and u in selset:
                nsel += 1
                vids.append(u)
    dur = ""
    try:
        from minint.core.media import selected_time_summary as _sum

        by_url: dict = {}
        for e in entries:
            by_url[str(e.get("url") or "")] = e
        for _vl in (task.expanded or {}).values() if isinstance(task.expanded, dict) else []:
            for v in _vl or []:
                if isinstance(v, dict) and str(v.get("url") or ""):
                    by_url.setdefault(str(v.get("url") or ""), v)
        pseudo = [
            {"kind": "video", "url": u,
             "duration": (by_url.get(u) or {}).get("duration")}
            for u in vids
        ]
        dur = _sum(pseudo, {})
    except Exception:  # noqa: BLE001, S110 — 시간 실패 시 생략
        pass
    return total, nsel, dur

# 종류 → spans 역할 (theme LOG_COLOR_*와 1:1, media.py와 동일 매핑)
_KIND_ROLE = {
    "VOD": "accent",
    "SHORTS": "kind_shorts",
    "CLIP": "kind_shorts",
    "LIVE": "kind_live",
    "STREAMED": "kind_streamed",
    "PLAYLIST": "kind_playlist",
}

# 분석 단계 상태 — [fmt]가 실제로 동작하는 구간
_FORMAT_LIVE_STATES = frozenset(
    {TaskState.QUEUED, TaskState.ANALYZING, TaskState.READY}
)
# 받을 내용이 없어 [R]이 무반응인 구간
_RETRY_DEAD_STATES = frozenset(
    {TaskState.QUEUED, TaskState.ANALYZING, TaskState.READY, TaskState.DOWNLOADING}
)


def toggle_glyph(state: TaskState) -> str:
    """1슬롯 토글 글리프 — 다운로드 중에만 [P], 나머지는 [>]."""
    return "[P]" if state == TaskState.DOWNLOADING else "[>]"


def toggle_action(state: TaskState) -> str:
    """1슬롯 액션 — 상태별 go 의미."""
    if state == TaskState.DOWNLOADING:
        return "pause"
    if state == TaskState.FINISHED:
        return "play"
    if state in (TaskState.FAILED, TaskState.ABORTED):
        return "retry"
    return "start"


def _single_labels(state: TaskState, pick_open: bool = False) -> tuple[str, ...]:
    """5슬롯은 표가 열려 있으면 [sav](저장), 닫혀 있으면 [fmt](포맷)."""
    fifth = "[sav]" if pick_open else "[fmt]"
    return (toggle_glyph(state), "[R]", "[/]", "[=]", "[url]", fifth, "[x]")


def render_buttons(state: TaskState, pick_open: bool = False) -> str:
    """4행 버튼 문자열 — 전 상태 동일 슬롯 순서, 단일 공백 구분 (접두 없음)."""
    return BUTTON_GAP.join(_single_labels(state, pick_open))


def render_button_row(state: TaskState, pick_open: bool = False) -> str:
    """콘솔에 찍히는 4행 — 메시지 열 접두 포함."""
    return TUI_PREFIX + render_buttons(state, pick_open)


def button_zones(state: TaskState, pick_open: bool = False) -> tuple[tuple[str, int, int], ...]:
    """4행 클릭 구간 — (action, start, end) 문자 오프셋, 슬롯 순서 보장.

    콘솔 행(접두 포함) 기준 오프셋이다. positionInBlock과 직결된다.
    """
    row = render_button_row(state, pick_open)
    labels = _single_labels(state, pick_open)
    actions = (toggle_action(state), *(_BUTTON_ACTION[b] for b in labels[1:]))
    zones = []
    pos = 0
    for label, action in zip(labels, actions):
        start = row.index(label, pos)
        zones.append((action, start, start + len(label)))
        pos = start + len(label)
    return tuple(zones)


def hit_button(state: TaskState, offset: int, pick_open: bool = False) -> str | None:
    """문자 오프셋 → 액션. 버튼 밖이면 None."""
    return _hit(button_zones(state, pick_open), offset)


def _hit(
    zones: tuple[tuple[str, int, int], ...], offset: int
) -> str | None:
    for action, start, end in zones:
        if start <= offset < end:
            return action
    return None


# 호버 영문 툴팁 — (액션, 라벨). 토글 1슬롯은 액션으로 갈린다
# ([>] retry=재시도 시작 vs [R] retry=실패분 재시도).
_TOGGLE_TIPS = {
    "start": "Start download",
    "pause": "Pause download",
    "play": "Play file",
    "retry": "Retry download",
}
_BUTTON_TIPS = {
    "[R]": "Retry failed items",
    "[/]": "Open folder",
    "[=]": "Show log",
    "[url]": "Copy URL",
    "[fmt]": "Choose format",
    "[lst]": "Select entries",
    "[sav]": "Save selection",
    "[x]": "Remove",
}
_ACTION_TIPS = {
    "start": "Start download",
    "pause": "Pause download",
    "play": "Play file",
    "retry": "Retry",
    "folder": "Open folder",
    "log": "Show log",
    "copy": "Copy URL",
    "options": "Choose format",
    "select": "Select entries",
    "save": "Save selection",
    "abort": "Remove",
}


def tooltip_for(action: str, label: str = "") -> str:
    """호버 영문 툴팁 — 라벨 모르면 액션으로, 둘 다 모르면 빈 문자열."""
    if label in ("[>]", "[P]"):
        return _TOGGLE_TIPS.get(action, "")
    if label in _BUTTON_TIPS:
        return _BUTTON_TIPS[label]
    return _ACTION_TIPS.get(action, "")


# ── 배치 카드 (부모 1장) ──────────────────────────────────────
# L1: 묶음 제목만 · L2: ▪ n/m · fin s fail f | 현재 제목(고정열)
# L3: 바 + 상태어 · L4: 배치 버튼 ([fmt] 대신 [lst])

_BATCH_SIXTH = ("[lst]", "select")


def _batch_labels(bstate: TaskState, pick_open: bool = False) -> tuple[str, ...]:
    """6슬롯은 표가 열려 있으면 [sav](저장), 닫혀 있으면 [lst](선택)."""
    sixth = "[sav]" if pick_open else "[lst]"
    return (toggle_glyph(bstate), "[R]", "[/]", "[=]", "[url]", sixth, "[x]")


def render_batch_buttons(bstate: TaskState, pick_open: bool = False) -> str:
    """배치 4행 버튼 문자열 (접두 없음)."""
    return BUTTON_GAP.join(_batch_labels(bstate, pick_open))


def render_batch_button_row(bstate: TaskState, pick_open: bool = False) -> str:
    """콘솔에 찍히는 배치 4행 — 메시지 열 접두 포함."""
    return TUI_PREFIX + render_batch_buttons(bstate, pick_open)


def batch_button_zones(bstate: TaskState, pick_open: bool = False) -> tuple[tuple[str, int, int], ...]:
    """배치 4행 클릭 구간 — 접두 포함 오프셋."""
    labels = _batch_labels(bstate, pick_open)
    actions = (
        toggle_action(bstate),
        "retry",
        "folder",
        "log",
        "copy",
        "save" if pick_open else "select",
        "abort",
    )
    row = TUI_PREFIX + BUTTON_GAP.join(labels)
    zones = []
    pos = 0
    for label, action in zip(labels, actions):
        start = row.index(label, pos)
        zones.append((action, start, start + len(label)))
        pos = start + len(label)
    return tuple(zones)


def batch_hit(bstate: TaskState, offset: int, pick_open: bool = False) -> str | None:
    """배치 4행 오프셋 → 액션."""
    return _hit(batch_button_zones(bstate, pick_open), offset)


def batch_visual_state(members: list[DownloadTask]) -> TaskState:
    """멤버 상태 → 배치 대표 상태 (토글·noop 재사용용)."""
    states = {t.state for t in members}
    if TaskState.DOWNLOADING in states:
        return TaskState.DOWNLOADING
    if TaskState.PAUSED in states:
        return TaskState.PAUSED
    if TaskState.FAILED in states:
        return TaskState.FAILED
    if states and all(s == TaskState.FINISHED for s in states):
        return TaskState.FINISHED
    if states and all(s == TaskState.ABORTED for s in states):
        return TaskState.ABORTED
    return TaskState.READY


def batch_counts(members: list[DownloadTask]) -> tuple[int, int, int, int]:
    """(현재순서 n, 전체 total, 성공 s, 실패 f)."""
    total = len(members)
    succ = sum(1 for t in members if t.state == TaskState.FINISHED)
    fail = sum(1 for t in members if t.state == TaskState.FAILED)
    pos = total
    for i, t in enumerate(members):
        if t.state not in (TaskState.FINISHED, TaskState.FAILED, TaskState.ABORTED):
            pos = i + 1
            break
    return pos, total, succ, fail


def batch_current_title(members: list[DownloadTask]) -> str:
    """현재 멤버 제목 — 첫 미완료, 없으면 말미."""
    for t in members:
        if t.state not in (TaskState.FINISHED, TaskState.FAILED, TaskState.ABORTED):
            return t.title or t.url
    if members:
        return members[-1].title or members[-1].url
    return ""


def _batch_l3_parts(batch, members: list[DownloadTask]) -> tuple[float, str, str]:
    """배치 L3 (frac, suffix, role) — 렌더·spans 공용 단일 출처."""
    bstate = batch_visual_state(members)
    # [재시도 대기] 자동 재시도 카운트다운 — 주황. 수동 조작이 끼면 취소된다.
    try:
        import time as _time

        _wait_until = float(getattr(batch, "retry_wait_until", 0.0) or 0.0)
        _now = _time.monotonic()
    except Exception:  # noqa: BLE001 — 시계 실패 시 대기 없음
        _wait_until, _now = 0.0, 0.0
    if _wait_until > _now and getattr(batch, "entries", None):
        try:
            _p, _t, _c, succ, fail, skip, _cf, _cs = _batch_progress(batch, members)
            _done = succ + fail + skip
            _total = _t or 0
            _frac = (_done / _total) if _total else 0.0
            _frac = max(0.0, min(1.0, _frac))
            import math as _math

            _ns = max(0, _math.ceil(_wait_until - _now))
            _att = int(getattr(batch, "retry_pass", 0) or 0) + 1
            _tails = _batch_tails(succ, skip, fail)
            return _frac, (
                f"{_log_pct(_frac * 100.0)} · retry in {_ns}s "
                f"(attempt {_att + 1}/3){_tails}"
            ), "warn"
        except Exception:  # noqa: BLE001, S110 — 계산 실패 시 기존 분기
            pass
    if bstate == TaskState.FINISHED:
        if getattr(batch, "entries", None):
            _p, _t, _c, succ, fail, skip, _cf, _cs = _batch_progress(batch, members)
            tail = ("" if (not skip and not fail)
                    else f" (success: {succ} skip: {skip} fail: {fail})")
            return 1.0, f"{_log_pct(100)} · finished{tail}", "value"
        return 1.0, f"{_log_pct(100)} · finished", "value"
    if bstate == TaskState.FAILED:
        _cause = _batch_failure_reason(members) or "member failed"
        return 0.0, f"· BATCH FAILED: {_cause} (retry)", "error"
    if bstate in (TaskState.DOWNLOADING, TaskState.PAUSED):
        word = "downloading..." if bstate == TaskState.DOWNLOADING else "paused"
        role = "value"
        try:
            _rpass = int(getattr(batch, "retry_pass", 0) or 0)
        except Exception:  # noqa: BLE001 — 계수 실패 시 0
            _rpass = 0
        # [재시도 중] 자동 재시도 패스는 주황 — 포기(red)와 구분한다.
        if bstate == TaskState.DOWNLOADING and _rpass > 0:
            word = f"retrying... (attempt {_rpass + 1}/3)"
            role = "warn"
        if getattr(batch, "entries", None):
            _p, _t, _c, succ, fail, skip, cur_frac, cur_speed = _batch_progress(batch, members)
            # [전체 바] 멤버 pct 그대로가 아니라 배치 전체 기준 — 멤버 교체 때
            # 0으로 후퇴하는 톱니를 없앤다. 완료분 + 현재분율.
            # [U-SPEED] 속도는 _log_speed 단일 규격 (현재 멤버 값).
            _done = succ + fail + skip
            _total = _t or 0
            overall = ((_done + cur_frac) / _total) if _total else 0.0
            overall = max(0.0, min(1.0, overall))
            _spd = _log_speed(cur_speed)
            _mid = f" · {_spd}" if _spd else ""
            _tmsg = _batch_tails(succ, skip, fail)
            _cause = _batch_failure_reason(members)
            if _cause:
                _tmsg += f" · {_cause}"
            return overall, f"{_log_pct(overall * 100.0)}{_mid} · {word}{_tmsg}", role
        # 구 배치도 전체 기준 (멤버 교체 톱니 동일).
        _pos, _total, _s, _f = batch_counts(members)
        _cf = 0.0
        for _t in members or []:
            if _t.state in (TaskState.DOWNLOADING, TaskState.PAUSED):
                try:
                    _cf = max(0.0, min(1.0, float(_t.progress_pct or 0.0) / 100.0))
                except Exception:  # noqa: BLE001 — pct 파손 시 0
                    _cf = 0.0
                break
        _overall = (((_pos - 1) + _cf) / _total) if _total else 0.0
        _overall = max(0.0, min(1.0, _overall))
        _cause = _batch_failure_reason(members)
        _cmid = f" · {_cause}" if _cause else ""
        return _overall, f"{_log_pct(_overall * 100.0)} · {word}{_cmid}", role
    return 0.0, "· ready", "info"


def _button_role(action: str, hovered: bool, pick_open: bool = False) -> str:
    """버튼 텍스트 역할 — 배경 없이 전경만. 호버는 [x]만 빨강(error),
    나머지는 민트(pick_sel). 열린 표의 [sav]는 평시에도 민트다."""
    if hovered:
        return "error" if action == "abort" else "pick_sel"
    if pick_open and action == "save":
        return "pick_sel"
    return "info"


def batch_card_spans(batch, members: list[DownloadTask], hover_index: int | None = None, pick_open: bool = False, lines=None) -> tuple[list[tuple[str, str]], ...]:
    """배치 4줄 spans — join하면 `render_batch_card`와 일치한다.

    [W-6] lines를 받으면 재조판 생략 — 틱당 이중 렌더 제거용.
    """
    if lines is None:
        lines = render_batch_card(batch, members, pick_open)
    bstate = batch_visual_state(members)
    try:
        from minint.core.diagnostics.log_emitter_service import tag_display, tag_role

        _disp = tag_display(getattr(batch, "platform", "") or "")
    except Exception:  # noqa: BLE001 — 플랫폼 실패 시 공백 거터
        _disp = ""
    if _disp:
        try:
            _hrole = tag_role(getattr(batch, "platform", "") or "") or "value"
        except Exception:  # noqa: BLE001 — 역할 실패 시 value
            _hrole = "value"
        spans_l1 = [(f"{_disp:10s}  ", _hrole), (batch.title or "", "value")]
    else:
        spans_l1 = [(TUI_PREFIX, "value"), (batch.title or "", "value")]

    if not getattr(batch, "entries", None):
        pos, total, succ, fail = batch_counts(members)
        left = f"▪ {pos}/{total} · fin {succ} fail {fail}"
        width = len(f"▪ {total}/{total} · fin {total} fail {total}")
        padded = f"{left:<{width}}"
        spans_l2 = [(TUI_PREFIX, "value"), (padded, "lead"), (" | ", "subtle")]
        tail_text = lines[1].split(" | ", 1)[1] if " | " in lines[1] else ""
        spans_l2 = spans_l2 + [(tail_text, "value")] if tail_text else spans_l2
    else:
        kind_head, kind_role = _kind_gutter(batch)
        spans_l2 = [(kind_head, kind_role)]
        body = lines[1].removeprefix(kind_head)
        if body:
            spans_l2.append((body, "dim"))

    frac, suffix, role = _batch_l3_parts(batch, members)
    spans_l3: list[tuple[str, str]] = [(TUI_PREFIX, "value")]
    spans_l3.extend(bar_spans(frac, BAR_WIDTH))
    spans_l3.append((f" {suffix}", role))

    spans_l4: list[tuple[str, str]] = [(TUI_PREFIX, "value")]
    row = lines[3]
    for i, (action, start, end) in enumerate(batch_button_zones(bstate, pick_open)):
        if i:
            spans_l4.append((BUTTON_GAP, "value"))
        spans_l4.append((row[start:end], _button_role(action, i == hover_index, pick_open)))
    return (
        spans_l1,
        spans_l2,
        spans_l3,
        spans_l4,
    )


def batch_playlist_map(batch) -> dict[str, dict]:
    """멤버 URL → playlist 메타 — 폴더 2단용.

    Playlist행: {title: 서브플리명, url, page: {title: 배치명}}.
    비디오행: {title: 배치명, url: 출처} (1단).
    TXT 배치명은 확장자를 뗀다 (표시는 그대로).
    """
    out: dict[str, dict] = {}
    try:
        entries = [e for e in (batch.entries or []) if isinstance(e, dict)]
        expanded = batch.expanded if isinstance(batch.expanded, dict) else {}
        src = str(getattr(batch, "source_url", "") or "")
        top = str(getattr(batch, "title", "") or "")
        if str(getattr(batch, "kind", "") or "") == "txt" and top:
            import os as _os

            top = _os.path.splitext(top)[0]
    except Exception:  # noqa: BLE001 — 파손 시 빈값
        return {}
    for e in entries:
        try:
            u = str(e.get("url") or "")
            if not u:
                continue
            if str(e.get("kind") or "") == "Playlist":
                sub = str(e.get("title") or "") or u
                for v in expanded.get(u) or []:
                    if not isinstance(v, dict):
                        continue
                    vu = str(v.get("url") or "")
                    if vu and vu not in out:
                        out[vu] = {"title": sub, "url": u,
                                   "page": {"title": top}}
            elif u not in out:
                out[u] = {"title": top, "url": src}
        except Exception:  # noqa: BLE001 — 항목 실패 무시
            continue
    return out


def _batch_selected_videos(batch) -> list[str]:
    """다운로드 대상 비디오 URL — 확정 subset 평탄, 비어 있으면 전체."""
    try:
        entries = [e for e in (batch.entries or []) if isinstance(e, dict)]
        expanded = batch.expanded or {}
    except Exception:  # noqa: BLE001 — 목록 파손 시 빈값
        return []
    sel = []
    try:
        sel = list(batch.selected or [])
    except Exception:  # noqa: BLE001, S110 — 선택 파손 시 전체
        pass
    # [W-6] O(V²) 제거 — `in sel`·`not in out` 선형 탐색을 집합으로.
    sel_set = set(str(u or "") for u in sel)
    picked = [e for e in entries
              if not sel_set or str(e.get("url") or "") in sel_set]
    out: list[str] = []
    seen: set[str] = set()
    for e in picked:
        if str(e.get("kind") or "") == "Playlist":
            for v in expanded.get(e.get("url") or "") or []:
                if not isinstance(v, dict):
                    continue
                u = str(v.get("url") or "")
                if u and u not in seen:
                    seen.add(u)
                    out.append(u)
        else:
            u = str(e.get("url") or "")
            if u and u not in seen:
                seen.add(u)
                out.append(u)
    return out


def batch_member_info(batch) -> dict[str, dict]:
    """URL → flat 정보 — 오프라인 프리필터 운반용 (추가 요청 없음).

    분석 저장자산 그대로: 제목·길이·업로더·자막 유무. 다운로드 워커가
    디스크 대조(동명·길이·자막 치유)에 쓴다. `_batch_selected_videos`와
    같은 평탄 규칙이라 기동 집합과 어긋나지 않는다.
    """
    out: dict[str, dict] = {}
    try:
        entries = [e for e in (batch.entries or []) if isinstance(e, dict)]
        expanded = batch.expanded if isinstance(
            batch.expanded, dict) else {}
    except Exception:  # noqa: BLE001 — 목록 파손 시 빈값
        return out
    sel = []
    try:
        sel = list(batch.selected or [])
    except Exception:  # noqa: BLE001, S110 — 선택 파손 시 전체
        pass
    sel_set = set(str(u or "") for u in sel)
    picked = [e for e in entries
              if not sel_set or str(e.get("url") or "") in sel_set]

    def _put(u: str, src: dict) -> None:
        try:
            u = str(u or "")
            if not u or u in out or not isinstance(src, dict):
                return
            out[u] = {
                "title": str(src.get("title") or ""),
                "duration": src.get("duration"),
                "uploader": str(src.get("uploader") or ""),
                "has_subs": src.get("has_subs"),
                "has_live_chat": src.get("has_live_chat"),
            }
        except Exception:  # noqa: BLE001, S110 — 항목 실패 무시
            pass

    for e in picked:
        if str(e.get("kind") or "") == "Playlist":
            for v in expanded.get(e.get("url") or "") or []:
                if not isinstance(v, dict):
                    continue
                _put(str(v.get("url") or ""), v)
        else:
            _put(str(e.get("url") or ""), e)
    return out


def _batch_progress(batch, members: list[DownloadTask]) -> tuple[int, int, str, int, int, int, float, str]:
    """(현재번호, 분모, 현재제목, 성공, 실패, 스킵, 현재분율, 현재속도) — L2/L3용.

    성공은 스킵 제외 FINISHED, 스킵은 FINISHED+skipped 플래그.
    현재분율·속도는 첫 진행 중 멤버 값 (전체 바·L3 속도용).
    """
    vids = _batch_selected_videos(batch)
    total = len(vids)
    by_url = {}
    try:
        for t in members or []:
            if t.url:
                by_url[t.url] = t
    except Exception:  # noqa: BLE001, S110 — 멤버 파손 시 0
        pass
    succ = fail = skip = done = 0
    cur = ""
    cur_frac = 0.0
    cur_speed = ""
    for u in vids:
        t = by_url.get(u)
        st = t.state if t is not None else None
        if st == TaskState.FINISHED:
            if t is not None and getattr(t, "skipped", False):
                skip += 1
            else:
                succ += 1
            done += 1
        elif st == TaskState.FAILED:
            fail += 1
            done += 1
        elif st in (TaskState.DOWNLOADING, TaskState.PAUSED):
            if not cur and t is not None:
                cur = t.title or t.url
                try:
                    cur_frac = max(0.0, min(1.0, float(t.progress_pct or 0.0) / 100.0))
                except Exception:  # noqa: BLE001 — pct 파손 시 0
                    cur_frac = 0.0
                try:
                    cur_speed = str(t.speed or "")
                except Exception:  # noqa: BLE001 — 속도 파손 시 빈값
                    cur_speed = ""
    pos = min(done + 1, total) if total else 0
    if not cur and vids:
        cur = by_url.get(vids[min(done, total - 1)], None) if total else None
        cur = (cur.title or cur.url) if cur is not None else ""
    return pos, total, cur, succ, fail, skip, cur_frac, cur_speed


def _batch_tails(succ: int, skip: int, fail: int) -> str:
    """L3 꼬리 — 전부 0이면 생략 (노이즈 제거)."""
    if not succ and not skip and not fail:
        return ""
    return f" · (success: {succ} skip: {skip} fail: {fail})"


def render_batch_card(batch, members: list[DownloadTask], pick_open: bool = False) -> tuple[str, str, str, str]:
    """배치 카드 4줄 — L1 거터 KIND + 제목, L2 개수/진행, 전부 접두 포함."""
    bstate = batch_visual_state(members)
    try:
        from minint.core.diagnostics.log_emitter_service import tag_display

        _disp = tag_display(getattr(batch, "platform", "") or "")
    except Exception:  # noqa: BLE001 — 플랫폼 실패 시 공백 거터
        _disp = ""
    header = f"{_disp:10s}  " if _disp else TUI_PREFIX
    l1 = header + (batch.title or "")
    # entries 없는 구 배치(다운로드 기동 생성)는 기존 멤버 렌더 유지.
    if not getattr(batch, "entries", None):
        pos, total, succ, fail = batch_counts(members)
        left = f"▪ {pos}/{total} · fin {succ} fail {fail}"
        width = len(f"▪ {total}/{total} · fin {total} fail {total}")
        l2 = TUI_PREFIX + f"{left:<{width}} | {batch_current_title(members)}"
    elif bstate in (TaskState.DOWNLOADING, TaskState.PAUSED) and members:
        pos, total, cur, _s, _f, _k, _cf, _cs = _batch_progress(batch, members)
        l2body = f"[{pos}/{total}] {cur}" if total else ""
        kind_head, _krole = _kind_gutter(batch)
        l2 = kind_head + l2body
    else:
        total, nsel, dur = _list_counts(batch)
        l2body = f"▪ {total} {_list_unit(batch)} · {nsel} selected"
        if dur:
            l2body += f" · {dur}"
        kind_head, _krole = _kind_gutter(batch)
        l2 = kind_head + l2body
    frac, suffix, _role = _batch_l3_parts(batch, members)
    bar = _log_bar(frac, BAR_WIDTH)
    l3 = TUI_PREFIX + f"{bar} {suffix}"
    return (l1, l2, l3, render_batch_button_row(bstate, pick_open))


# L3 원인 어휘 — ErrorCode.value → 짧은 토큰 (분류가 진실, 렌더는 매핑만).
_BATCH_CAUSE = {
    "bot check": "bot check",
    "network error": "network error",
    "download failed": "download failed",
    "unavailable": "unavailable",
    "private video": "private video",
    "age restricted": "member-only",
    "auth expired": "sign in",
    "no formats": "no formats",
    "invalid url": "invalid url",
}


def _batch_failure_reason(members: list[DownloadTask]) -> str:
    """차단 원인 — 첫 실패 멤버의 코드 매핑, 없으면 원문, 없으면 빈값."""
    for t in members or []:
        try:
            if t.state != TaskState.FAILED:
                continue
            code = str(getattr(t, "error_code", "") or "").strip()
            if code and code in _BATCH_CAUSE:
                return _BATCH_CAUSE[code]
            msg = str(getattr(t, "error_msg", "") or "").strip()
            if msg:
                return msg
        except Exception:  # noqa: BLE001 — 멤버 파손 시 다음
            continue
    return ""


def batch_noop(bstate: TaskState, has_failed: bool) -> frozenset[str]:
    """배치 무반응 집합 — [R]은 완주 후에만 산다 (다운 중 잠금).

    실패 유무와 무관 — 완주 후 재시작은 전체 재기동(수신済み 스킵)이라
    실패분이 없어도 [R]이 산다. has_failed 인자는 호출부 호환용으로 유지.
    """
    noop = set()
    if bstate in (TaskState.DOWNLOADING, TaskState.PAUSED):
        noop.add("retry")
    return frozenset(noop)


def noop_actions(state: TaskState) -> frozenset[str]:
    """무반응 액션 집합 — 자리는 유지하고 클릭만 무시한다."""
    noop = set()
    if state in _RETRY_DEAD_STATES:
        noop.add("retry")
    if state not in _FORMAT_LIVE_STATES:
        noop.add("options")
    return frozenset(noop)


def display_id(task: DownloadTask) -> str:
    """표시 ID — 영상 ID 우선, 없으면 내부 task_id (내부 노출 방지)."""
    url = task.url or ""
    try:
        from minint.core.url_normalizer import youtube_video_id

        vid = youtube_video_id(url)
    except Exception:  # noqa: BLE001 — 파싱 실패 시 폴백
        vid = ""
    if vid:
        return vid
    try:
        from urllib.parse import urlsplit

        seg = (urlsplit(url).path.rsplit("/", 1)[-1] or "").strip()
    except Exception:  # noqa: BLE001 — 파싱 실패 시 폴백
        seg = ""
    if seg and all(c.isalnum() or c in "-_" for c in seg):
        return seg
    return task.task_id


import re as _re

_BR_RE = _re.compile(r"^\s*([\d.]+)\s*([kKmMgGtT])?\s*(?:bps|b/s)?\s*$")


def _norm_br(raw) -> str:
    """비트레이트 정규화 — '5552k'→'5.6M', '119k'→'119k', '2.8M'→'2.8M'.

    숫자(int/float)는 kbps로 읽는다. 단위 불명 문자열은 있는 그대로 둔다.
    """
    if isinstance(raw, bool):
        return ""
    if isinstance(raw, (int, float)):
        k = float(raw)
    else:
        m = _BR_RE.match(str(raw or ""))
        if not m:
            return str(raw or "").strip()
        num, unit = float(m.group(1)), (m.group(2) or "").upper()
        k = num * {"K": 1, "M": 1000, "G": 1000000, "T": 1000000000, "": 1}[unit]
    if k == 0:
        # 0bps 표기는 미지수와 같다 — 'AAC-LC 0k' 잔해를 남기지 않는다
        return ""
    if k >= 1000:
        return f"{k / 1000:.1f}".rstrip("0").rstrip(".") + "M"
    if k == int(k):
        return f"{int(k)}k"
    return f"{k:g}k"


def _audio_only(task: DownloadTask) -> bool:
    """오디오 전용 모드 — 설정이 켜진 채로 분석된 태스크 (A-1)."""
    try:
        return bool((task.info or {}).get("audio_only"))
    except Exception:  # noqa: BLE001 — info 파손 시 일반 카드
        return False


def _res_label(task: DownloadTask) -> str:
    """해상도 표기 — '1920x1080'→'1080p', 포맷 있으면 '1080p60' (세로픽셀+fps).

    이미 '1080p60'·'720p' 꼴이면 그대로 둔다.
    """
    v = _pick_format(task.v_list, task.selected_v_id)
    if isinstance(v, dict):
        try:
            height = int(float(v.get("height") or 0))
        except (TypeError, ValueError):
            height = 0
        if height > 0:
            try:
                fps = int(float(v.get("fps") or 0))
            except (TypeError, ValueError):
                fps = 0
            return f"{height}p{fps}" if fps > 0 else f"{height}p"
    raw = str(task.resolution or "").strip()
    m = _re.match(r"^(\d+)\s*x\s*(\d+)$", raw)
    if m:
        return f"{int(m.group(2))}p"
    return raw or "-"


def _pick_format(
    items: list | None, selected: str | None
) -> dict | None:
    """선택 포맷 우선, 없으면 선두 (자동 선택 = 최상)."""
    items = list(items or [])
    if selected:
        for it in items:
            if isinstance(it, dict) and str(it.get("format_id") or it.get("id") or "") == str(selected):
                return it
    for it in items:
        if isinstance(it, dict):
            return it
    return None


def _codec_part(item: dict | None, codec_key: str, *br_keys: str) -> str:
    """'AV1 2.8M' — none/공백은 버린다."""
    if not item:
        return ""
    from minint.core.media import short_codec

    codec = str(item.get(codec_key) or "")
    if codec.strip().lower() in ("", "none"):
        return ""
    br = ""
    for key in br_keys or ("tbr",):
        val = item.get(key)
        if val or val == 0:
            br = _norm_br(val)
            break
    return " ".join(p for p in (short_codec(codec), br) if p)


def _dedup_fmt(fmt: str) -> str:
    """'hls-1080p+hls-1080p'→'hls-1080p' — 결합형 중복 ID를 하나로."""
    parts = [p for p in str(fmt or "").split("+") if p]
    return "+".join(dict.fromkeys(parts))


def _resolve_pick_ids(
    v_list: list | None, a_list: list | None, v_id: str, a_id: str
) -> tuple[str, str]:
    """픽 확정 ID 정규화 — 결합형('303+249-drc')을 V/A로 분해한다.

    피커에 따라 결합 ID가 v_id 한쪽으로 올 수 있다. 후보를 순서대로
    각 목록에서 찾아 resolved를 돌려준다. 못 찾으면 원값 유지.
    """
    cands: list[str] = []
    for raw in (v_id, a_id):
        for part in str(raw or "").split("+"):
            if part and part not in cands:
                cands.append(part)

    def _find(items: list | None) -> str:
        for cand in cands:
            for it in items or []:
                if not isinstance(it, dict):
                    continue
                if str(it.get("format_id") or it.get("id") or "") == cand:
                    return cand
        return ""

    v_hit = _find(v_list)
    a_hit = _find(a_list)
    return (v_hit or str(v_id or ""), a_hit or str(a_id or ""))


def _vc_of(item: dict | None) -> str:
    """비디오 코덱 토큰 — 렌더와 폭측정이 같은 함수로 같은 문자열을 잰다."""
    if not isinstance(item, dict):
        return ""
    try:
        from minint.core.media import short_codec
    except Exception:  # noqa: BLE001 — 임포트 실패 시 원문 대문자
        return str(item.get("vcodec") or "").upper()
    raw = str(item.get("vcodec") or "")
    if raw.strip().lower() in ("", "none"):
        return ""
    return short_codec(raw)


def _ac_of(item: dict | None) -> str:
    """오디오 코덱 토큰 — 렌더와 폭측정이 같은 함수로 같은 문자열을 잰다."""
    if not isinstance(item, dict):
        return ""
    try:
        from minint.core.media import short_codec
    except Exception:  # noqa: BLE001 — 임포트 실패 시 원문 대문자
        return str(item.get("acodec") or "").upper()
    raw = str(item.get("acodec") or "")
    if raw.strip().lower() in ("", "none"):
        return ""
    return short_codec(raw)


def _br_of(item: dict | None, keys: tuple[str, ...]) -> str:
    """BR 토큰 — 첫 비어있지 않은 키를 _norm_br로 (표시와 동일)."""
    if not isinstance(item, dict):
        return ""
    for key in keys:
        try:
            val = item.get(key)
        except Exception:  # noqa: BLE001 — 파손 항목은 다음 키로
            continue
        if val or val == 0:
            s = _norm_br(val)
            if s:
                return s
    return ""


def _res_of(item: dict | None) -> str:
    """해상도 토큰 — _res_label과 같은 규칙 (폭측정용)."""
    if not isinstance(item, dict):
        return ""
    try:
        h = int(float(item.get("height") or 0))
    except (TypeError, ValueError):
        return ""
    if h <= 0:
        return ""
    try:
        f = int(float(item.get("fps") or 0))
    except (TypeError, ValueError):
        f = 0
    return f"{h}p{f}" if f > 0 else f"{h}p"


def _asr_raw_of(item: dict | None) -> str:
    """asr 토큰 — 구분자 없는 순수값 ('48kHz')."""
    try:
        from minint.core.media import _item_asr

        asr = _item_asr(item)
    except Exception:  # noqa: BLE001 — asr 없음
        return ""
    if asr >= 1000:
        return f"{asr / 1000:g}kHz"
    if asr > 0:
        return f"{asr}Hz"
    return ""


def _task_col_widths(task: DownloadTask) -> dict:
    """L2 토큰 열폭 — 자기 목록 실측 최대폭 (표시폭 기준).

    렌더와 같은 토큰 함수로 재서 포맷 불일치가 없다. 값 없는 열은 0
    (구멍을 만들지 않는다). 같은 태스크 안 선택 이동은 이 폭 안에
    갇히므로 비디오를 바꿔도 오디오·ID가, 오디오를 바꿔도 ID가
    움직이지 않는다.
    """
    widths = {"res": 0, "vcodec": 0, "vbr": 0, "acodec": 0, "abr": 0, "asr": 0}
    try:
        from minint.core.media import _display_width
    except Exception:  # noqa: BLE001 — 폭 실패 시 무폭 조판
        return widths
    try:
        v_items = list(task.v_list or [])
        a_items = list(task.a_list or [])
    except Exception:  # noqa: BLE001 — 목록 파손 시 무폭 조판
        return widths
    for it in v_items:
        if not isinstance(it, dict):
            continue
        widths["res"] = max(widths["res"], _display_width(_res_of(it)))
        widths["vcodec"] = max(widths["vcodec"], _display_width(_vc_of(it)))
        widths["vbr"] = max(widths["vbr"], _display_width(_br_of(it, ("vbr", "tbr", "bitrate"))))
        widths["asr"] = max(widths["asr"], _display_width(_asr_raw_of(it)))
    for it in a_items:
        if not isinstance(it, dict):
            continue
        widths["acodec"] = max(widths["acodec"], _display_width(_ac_of(it)))
        widths["abr"] = max(widths["abr"], _display_width(_br_of(it, ("abr", "tbr", "bitrate"))))
        widths["asr"] = max(widths["asr"], _display_width(_asr_raw_of(it)))
    return widths


def _asr_label(task: DownloadTask, v: dict | None, a: dict | None) -> str:
    """선택 포맷 샘플레이트 — 오디오 우선, 없으면 비디오 (2번과 같은 우선순위)."""
    _ = task
    for src in (a, v):
        s = _asr_raw_of(src)
        if s:
            return s
    return ""


def _selected_fmt(task: DownloadTask, v: dict | None, a: dict | None) -> str:
    """ID 표기 — 선택(selected_*) 우선, 없으면 기존 format_id, 최후는 선두.

    종전엔 task.format_id가 있으면 선택이 묶여 피커 이동이 ID에
    반영되지 않았다. 선택이 있으면(자동 'auto' 제외) 그것을 쓴다.
    """
    sel_v = str(task.selected_v_id or "").strip()
    sel_a = str(task.selected_a_id or "").strip()
    if (sel_v and sel_v != "auto") or (sel_a and sel_a != "auto"):
        ids: list[str] = []
        for sel, it in ((sel_v, v), (sel_a, a)):
            if sel and sel != "auto":
                for part in str(sel).split("+"):
                    if part and part not in ids:
                        ids.append(part)
            elif isinstance(it, dict):
                fid = str(it.get("format_id") or it.get("id") or "")
                if fid and fid not in ids:
                    ids.append(fid)
        if ids:
            return f"({'+'.join(ids)})"
    fmt = _dedup_fmt(task.format_id)
    if fmt:
        return f"({fmt})"
    ids = []
    for it in (v, a):
        if isinstance(it, dict):
            fid = str(it.get("format_id") or it.get("id") or "")
            if fid and fid not in ids:
                ids.append(fid)
    return f"({'+'.join(ids)})" if ids else ""


def _spec_parts(task: DownloadTask) -> tuple[str, str]:
    """L2 코덱 구간 분리 — (코덱, '(fmt)').

    비디오 덩어리(코덱+BR) · 오디오 덩어리(코덱+BR) · asr — 각 덩어리는
    자기 목록 실측폭(_task_col_widths)에 좌측정렬로 고정된다. 비디오를
    바꿔도 오디오·ID가, 오디오를 바꿔도 ID가 움직이지 않는다.
    오디오 전용은 비디오를 내린다 (A-1). 포맷 ID는 spans에서
    라벤더(format_id)로 칠한다.
    """
    audio_only = _audio_only(task)
    v = None if audio_only else _pick_format(task.v_list, task.selected_v_id)
    a = _pick_format(task.a_list, task.selected_a_id)
    # 목록 없는 레거시 태스크는 기존 문자열 경로 그대로 (폭·asr 없음).
    if not isinstance(v, dict) and not isinstance(a, dict):
        v_part = _codec_part(v, "vcodec", "vbr", "tbr") if v else (task.vcodec or "")
        a_part = _codec_part(a, "acodec", "abr", "tbr") if a else (task.acodec or "")
        codecs = " · ".join(p for p in (v_part, a_part) if p)
        return codecs, _selected_fmt(task, v, a)
    try:
        from minint.core.media import _pad_to
    except Exception:  # noqa: BLE001 — 임포트 실패 시 무폭 조판
        _pad_to = None
    widths = _task_col_widths(task)

    def _pad(text: str, key: str) -> str:
        w = widths.get(key, 0) or 0
        if _pad_to is not None and w:
            try:
                return _pad_to(text, w)
            except Exception:  # noqa: BLE001, S110 — 패딩 실패 시 원문
                pass
        return text

    vc, vb = _vc_of(v), _br_of(v, ("vbr", "tbr", "bitrate"))
    ac, ab = _ac_of(a), _br_of(a, ("abr", "tbr", "bitrate"))
    if vc or vb:
        vfield = f"{_pad(vc, 'vcodec')} {_pad(vb, 'vbr')}"
    elif not audio_only:
        vfield = task.vcodec or ""
    else:
        vfield = ""
    if ac or ab:
        afield = f"{_pad(ac, 'acodec')} {_pad(ab, 'abr')}"
    else:
        afield = task.acodec or "" if not isinstance(a, dict) else ""
    asr = _asr_label(task, v, a)
    if asr:
        asrfield = _pad(asr, "asr")
    elif widths.get("asr") and (vfield or afield):
        # 선택에 asr 없어도 ID 자리 고정 — 공백으로 자리를 지킨다.
        asrfield = " " * widths["asr"]
    else:
        asrfield = ""
    chunks = [c for c in (vfield, afield, asrfield) if c != ""]
    codecs = " · ".join(chunks)
    fmt = _selected_fmt(task, v, a)
    if not fmt:
        codecs = codecs.rstrip()
    return codecs, fmt


def _spec_codecs(task: DownloadTask) -> str:
    """L2 코덱 문자열 (표시용 합본)."""
    codecs, fmt = _spec_parts(task)
    if fmt:
        return f"{codecs} {fmt}" if codecs else fmt
    return codecs


def _failure_reason(task: DownloadTask) -> str:
    """실패 사유 — error_msg 우선, 없으면 상태별 짧은 사유 (빈 상태어 금지).

    error_msg 없이 FAILED가 되면 폴백이 상태어 자기자신('failed')을 찍어
    'DL FAILED: failed' 중복이 됐다. 사유는 분류 코드나 액션 힌트여야 한다.
    [U+200B] error_msg가 공백·개행은 아니지만 화면에 안 보이는 문자
    (zero-width·ANSI 잔해)만 들고 있으면 truthy라 그대로 찍혀
    'DL FAILED:  ·' 빈 줄이 된다 (실측). 가시 문자 기준으로 판정한다.
    """
    err = _visible_text(getattr(task, "error_msg", "") or "")
    if err:
        return err
    if task.state == TaskState.ABORTED:
        return "user canceled"
    return "unknown error → check logs (F12)"


def _retry_countdown(task: DownloadTask) -> tuple[int, int] | None:
    """단독 재시도 대기 카운트다운 — (남은초, 시도번호) 또는 None.

    배치 `_batch_l3_parts` 재시도 줄과 동일 규격. 만료됐으면 None
    (발화는 티커가 맡는다 — 렌더는 표시만).
    """
    try:
        import math as _math
        import time as _time

        _wait = float(getattr(task, "retry_wait_until", 0.0) or 0.0)
        if _wait <= 0:
            return None
        _ns = _math.ceil(_wait - _time.monotonic())
        if _ns <= 0:
            return None
        _att = int(getattr(task, "retry_pass", 0) or 0) + 1
        return _ns, _att
    except Exception:  # noqa: BLE001 — 판정 실패 시 빨강(안전측)
        return None


def _visible_text(raw: str) -> str:
    """가시 텍스트만 — ANSI 탈출·zero-width 제거 후 strip."""
    import re as _re

    text = _re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", str(raw or ""))
    for _zw in ("\u200b", "\u200c", "\u200d", "\ufeff"):
        text = text.replace(_zw, "")
    return text.strip()


def _fmt_size(file_size: int) -> str:
    """바이트 → '14.2 MB' (FINISHED 3행용, 0 이하면 빈 문자열)."""
    if file_size <= 0:
        return ""
    return f"{file_size / (1024 * 1024):.1f} MB"


def _header(task: DownloadTask) -> tuple[str, str]:
    """L1 거터 — 플랫폼 브랜드 태그 (없으면 공백 11칸).

    분석 3줄 facet과 같은 규격: 1행만 태그, 2~4행은 공백 continuation.
    색 역할은 발행 데이터(platform)에서 직접 — 렌더 추론 금지.
    """
    from minint.core.diagnostics.log_emitter_service import tag_display, tag_role

    disp = tag_display(task.platform or "")
    if not disp:
        return (TUI_PREFIX, "value")
    return (f"{disp:9s}   ", tag_role(task.platform) or "value")


def _line1(task: DownloadTask) -> str:
    author = f"[{task.author}]" if task.author else ""
    # 제목 모르면 영상 ID — URL 원문·내부 ID는 display_id가 순서대로 폴백한다
    title = task.title or display_id(task)
    return f"{author} · {title}" if author else title


def _line2(task: DownloadTask) -> str:
    if _audio_only(task):
        res = "Audio only"
    else:
        res = _res_label(task)
        # 해상도 열 고정 — 같은 태스크 안 선택 이동에 KIND가 밀리지 않는다.
        if res:
            widths = _task_col_widths(task)
            if widths.get("res"):
                try:
                    from minint.core.media import _pad_to

                    res = _pad_to(res, widths["res"])
                except Exception:  # noqa: BLE001, S110 — 패딩 실패 시 원문
                    pass
    kind = (task.kind or "").upper()
    parts = [f"▪ {res}", kind, _spec_codecs(task)]
    return " ".join(p for p in parts if p)


def _line3(task: DownloadTask) -> str:
    tid = f"[{display_id(task)}]"
    st = task.state
    if st in (TaskState.QUEUED, TaskState.ANALYZING, TaskState.READY):
        # READY+pot_wait는 게이트 대기 — 카드 L3에 probing을 올린다.
        # 다운로드는 DOWNLOADING 분기 (아래)가 맡는다.
        if st == TaskState.READY and getattr(task, "pot_wait", False):
            word = "probing server..."
        else:
            word = {TaskState.QUEUED: "queued", TaskState.ANALYZING: "analyzing..."}.get(
                st, "ready"
            )
        return f"{_log_bar(0.0, BAR_WIDTH)} · {word} · {tid}"
    if st == TaskState.DOWNLOADING:
        # LIVE는 분모가 없어 %가 거짓말이다 — 바운스 펄스 + recording.
        if (task.kind or "").upper() == "LIVE":
            return f"{make_bouncing_bar(task.live_step, BAR_WIDTH)} · recording · {tid}"
        bar = _log_bar(task.progress_pct / 100.0, BAR_WIDTH)
        # [U-SPEED] 속도는 _log_speed 단일 규격 (8폭·M/s 무공백).
        tail = [p for p in (_log_speed(task.speed), task.eta) if p]
        if getattr(task, "pot_wait", False):
            # 직접 대입 경유 등 transition_to를 우회한 잔재망 — DOWNLOADING인데
            # 대기 플래그가 살아 있으면 probing을 올린다 (정상 경로는
            # transition_to 진입 시 이미 내린다).
            tail = ["probing server..."]
        elif not tail and getattr(task, "gated", False):
            # 게이트 통과 후 첫 틱 전 — 서버는 뛰고 네트워크는 아직.
            tail = ["server running - downloading..."]
        elif not tail:
            tail = ["downloading..."]
        return f"{bar} {_log_pct(task.progress_pct)} · {' · '.join(tail)} · {tid}"
    if st == TaskState.FINISHED:
        size = _fmt_size(task.file_size)
        word = f"finished ({size})" if size else "finished"
        if getattr(task, "skipped", False):
            word = "finished (skipped)"
        return f"{_log_bar(1.0, BAR_WIDTH)} {_log_pct(100)} · {word} · {tid}"
    if st == TaskState.PAUSED:
        bar = _log_bar(task.progress_pct / 100.0, BAR_WIDTH)
        return f"{bar} {_log_pct(task.progress_pct)} · paused · {tid}"
    # [단독 재시도 대기] 빨강 즉시 금지 — 403 원인 불명이라 카운트다운 먼저.
    # 배치 재시도 줄과 동일 규격 (attempt 분모 3 = MAX_AUTO_RETRY_PASSES 2 + 초회).
    _cd = _retry_countdown(task) if st == TaskState.FAILED else None
    if _cd is not None:
        _ns, _att = _cd
        return f"{_log_bar(0.0, BAR_WIDTH)} · retry in {_ns}s (attempt {_att}/3) · {tid}"
    err = _failure_reason(task)
    return f"{_log_bar(0.0, BAR_WIDTH)} · DL {st.value}: {err} · {tid}"


def render_task_card(task: DownloadTask, pick_open: bool = False) -> tuple[str, str, str, str]:
    """태스크 카드 4줄 (1행 제목 · 2행 스펙 · 3행 진행 · 4행 버튼).

    1행은 거터 태그 + 제목, 2~4행은 공백 continuation — 분석 facet과
    같은 규격이라 격자·x좌표가 어긋나지 않는다.
    pick_open이면 4행 5슬롯이 [fmt] 대신 [sav]다.
    """
    header, _role = _header(task)
    return (
        header + _line1(task),
        TUI_PREFIX + _line2(task),
        TUI_PREFIX + _line3(task),
        render_button_row(task.state, pick_open),
    )


def render_task_l3(task: DownloadTask) -> tuple[str, list[tuple[str, str]]]:
    """3행(진행 바) 전용 조판 — 고빈도 틱용 (W-10, P-4).

    L1·L2·L4 및 `_task_col_widths` 재계산을 건너뛴다. 출력은
    `render_task_card`+`card_spans`의 3행과 동일하다.
    """
    line = TUI_PREFIX + _line3(task)
    return line, _line3_spans(task, line)


def _bar_spans_for(task: DownloadTask, frac: float) -> list[tuple[str, str]]:
    """게이지 spans — LIVE 녹화는 바운스 펄스, PAUSED만 warn 착색, 나머지는 정본."""
    st = task.state
    if st == TaskState.DOWNLOADING and (task.kind or "").upper() == "LIVE":
        gauge = make_bouncing_bar(task.live_step, BAR_WIDTH)
        mid = gauge.strip("─")
        lead = len(gauge) - len(gauge.lstrip("─"))
        out = []
        if lead:
            out.append(("─" * lead, "bar_empty"))
        if mid:
            out.append((mid, "bar_filled"))
        trail = len(gauge) - lead - len(mid)
        if trail:
            out.append(("─" * trail, "bar_empty"))
        return out
    if st == TaskState.PAUSED:
        gauge = _log_bar(frac, BAR_WIDTH)
        filled = gauge.count("━")
        head = gauge.count("╸")
        empty = gauge.count("┈")
        out = []
        if filled:
            out.append(("━" * filled, "warn"))
        if head:
            out.append(("╸" * head, "warn"))
        if empty:
            out.append(("┈" * empty, "bar_empty"))
        return out
    return list(bar_spans(frac, BAR_WIDTH))


def card_spans(task: DownloadTask, hover_index: int | None = None, pick_open: bool = False, lines=None) -> tuple[list[tuple[str, str]], ...]:
    """4줄 spans — (텍스트, 역할). join하면 `render_task_card`와 일치한다.

    [W-6] lines를 받으면 재조판 생략 — 틱당 이중 렌더 제거용.

    hover_index: 호버 중인 4행 버튼 슬롯 번호 — 해당 구간만 전경
    하이라이트 (텍스트 불변, join 일치 유지). [x]는 빨강(error).
    pick_open: 표가 열려 있으면 [sav] 슬롯을 평시 민트로 둔다.
    """
    st = task.state
    if lines is None:
        lines = render_task_card(task, pick_open)

    kind = (task.kind or "").upper()
    if _audio_only(task):
        l2_lead = "▪ Audio only "
    else:
        _res = _res_label(task)
        try:
            _w = _task_col_widths(task).get("res", 0) or 0
            if _w:
                from minint.core.media import _pad_to as _lead_pad

                _res = _lead_pad(_res, _w)
        except Exception:  # noqa: BLE001, S110 — 패딩 실패 시 원문
            pass
        l2_lead = f"▪ {_res} "
    l2_kind = f"{kind} " if kind else ""
    codecs, fmt = _spec_parts(task)
    spans_l2 = [
        (l2_lead, "kind_audioonly" if _audio_only(task) else "res"),
        (l2_kind, _KIND_ROLE.get(kind, "dim")),
        (codecs + " " if fmt and codecs else codecs, "dim"),
    ]
    if fmt:
        spans_l2.append((fmt, "format_id"))

    l3, l4 = lines[2], lines[3]
    zones = button_zones(st, pick_open)
    spans_l4 = [(TUI_PREFIX, "value")]
    for i, (action, start, end) in enumerate(zones):
        if i:
            spans_l4.append((BUTTON_GAP, "value"))
        spans_l4.append((l4[start:end], _button_role(action, i == hover_index, pick_open)))

    l2_spans = [(TUI_PREFIX, "value")] + [s for s in spans_l2 if s[0]]
    return (
        ([_header(task), (_line1(task), "value")] if lines[0] else []),
        l2_spans,
        _line3_spans(task, l3),
        spans_l4,
    )


def _line3_spans(task: DownloadTask, line: str) -> list[tuple[str, str]]:
    """3행 spans — 바 구간 + 상태 텍스트 분리 (접두 포함 행 기준)."""
    st = task.state
    tid = f"[{display_id(task)}]"
    body = line.removeprefix(TUI_PREFIX)
    head, sep, _ = body.partition(tid)
    spans: list[tuple[str, str]] = [(TUI_PREFIX, "value")]
    if st in (TaskState.DOWNLOADING, TaskState.PAUSED, TaskState.FINISHED):
        frac = 1.0 if st == TaskState.FINISHED else task.progress_pct / 100.0
        spans.extend(_bar_spans_for(task, frac))
        rest = head[BAR_WIDTH:]
        role = "value"
    else:
        spans.extend(_bar_spans_for(task, 0.0))
        rest = head[BAR_WIDTH:]
        if st == TaskState.FAILED and _retry_countdown(task) is not None:
            role = "warn"
        else:
            role = "error" if st in (TaskState.FAILED, TaskState.ABORTED) else "info"
    rest = rest.removesuffix(" · ")
    if rest:
        spans.append((rest, role))
    if sep:
        spans.append((" · ", "subtle"))
        spans.append((tid, "dim"))
    return [s for s in spans if s[0]]
