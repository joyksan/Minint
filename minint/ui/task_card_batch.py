"""task_card_batch — 배치 카드 조판 (R-12).

`ui/task_card_text.py`에서 분리 — 배치 클러스터 단일 소유.
단일카드 원시(single primitives)는 task_card_text에서 빌린다
(단방향: batch → text, 순환 없음).
"""
from __future__ import annotations

from minint.core.batch_query import _batch_selected_videos
from minint.core.task_model import DownloadTask, TaskState
from minint.foundation.diagnostics.log_emitter_service import (
    _log_bar,
    bar_spans,
)
from minint.ui.task_card_text import (
    BAR_WIDTH,
    BUTTON_SEP,
    CARD_RIGHT_EDGE,
    TUI_PREFIX,
    _button_role,
    _hit,
    display_width,
    toggle_action,
    toggle_glyph,
)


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
    """L2 거터 — 9+3 규격 (TUI_PREFIX 12폭과 일치, D5)."""
    word = _list_kind_word(task)
    if not word:
        return (TUI_PREFIX, "value")
    return (f"{word[:9]:9s}   ", "kind_list")

def _list_unit(task: DownloadTask) -> str:
    """L2 단위어 — Playlists/Shorts 탭만 고유, 나머지는 Videos (D1 대문 통일)."""
    try:
        if str(task.kind or "").strip().lower() == "page":
            tab = str(task.page_tab or "").strip().lower()
            if tab == "playlists":
                return "Playlists"
            if tab == "shorts":
                return "Shorts"
    except Exception:  # noqa: BLE001, S110 — 파손 시 videos
        logger.debug("noqa: BLE001, S110 — 파손 시 videos", exc_info=True)
        pass
    return "Videos"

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
        logger.debug("noqa: BLE001, S110 — 시간 실패 시 생략", exc_info=True)
        pass
    return total, nsel, dur

# ── 배치 카드 (부모 1장) ──────────────────────────────────────
# L1: 묶음 제목만 · L2: ▪ n/m · fin s fail f | 현재 제목(고정열)
# L3: 바 + 상태어 + 우측 고정 버튼 (O 대신 E)


def _batch_labels(bstate: TaskState, pick_open: bool = False) -> tuple[str, ...]:
    """6슬롯은 표가 열려 있으면 S(저장), 닫혀 있으면 E(선택)."""
    sixth = "S" if pick_open else "E"
    return (toggle_glyph(bstate), "R", "/", "L", "C", sixth, "X")


def batch_actions(bstate: TaskState, pick_open: bool = False) -> tuple[str, ...]:
    """배치 7슬롯 액션 (6슬롯은 S/E 체계)."""
    return (
        toggle_action(bstate),
        "retry",
        "folder",
        "log",
        "copy",
        "save" if pick_open else "select",
        "abort",
    )


def _batch_speed(members: list[DownloadTask]) -> str:
    """첫 진행 중 멤버 속도 (L3용, 없으면 빈값)."""
    try:
        for m in members or []:
            if getattr(m, "state", None) == TaskState.DOWNLOADING:
                _s = str(getattr(m, "speed", "") or "")
                if _s:
                    return _s
    except Exception:  # noqa: BLE001, S110 — 조회 실패 시 빈값
        logger.debug("noqa: BLE001, S110 — 조회 실패 시 빈값", exc_info=True)
        pass
    return ""


def _bl4_labels(bstate: TaskState, pick_open: bool = False) -> tuple[str, ...]:
    """배치 L4 슬롯 — 선두만 `>` (6슬롯 E/S 체계 유지)."""
    labels = _batch_labels(bstate, pick_open)
    first = ">" if labels[0] == "»" else labels[0]
    return (first, *labels[1:])


def batch_button_zones(bstate: TaskState, pick_open: bool = False) -> tuple[tuple[str, int, int], ...]:
    """배치 L4 버튼 클릭 구간 — 선두 오프셋 (단일과 동일 규격)."""
    labels = _bl4_labels(bstate, pick_open)
    actions = batch_actions(bstate, pick_open)
    zones = []
    pos = len(TUI_PREFIX)
    for n, (label, action) in enumerate(zip(labels, actions)):
        # 히트박스: 획 + 양옆 공백까지 (파이프 `|` 1칸만 중립).
        start = pos - 1 if n > 0 else pos
        end = pos + len(label) + 1
        zones.append((action, start, end))
        pos += len(label) + len(BUTTON_SEP)
    return tuple(zones)


def batch_hit(bstate: TaskState, offset: int, pick_open: bool = False) -> str | None:
    """배치 L3 오프셋 → 액션."""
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


def _batch_bar(batch, members: list[DownloadTask]) -> tuple[float, str, bool, int | None]:
    """배치 L3 바 — (frac, role, head, pulse_step) 렌더·spans 공용 단일 출처 (U-4c3 bar-only).

    suffix 텍스트는 없다: pct·word·tails·speed·cause는 L2·버튼·결론·F12가 가진다.
    retry-wait는 warn 펄스(step=남은초, 1초 틱에 이동)로만 말한다.
    """
    bstate = batch_visual_state(members)
    # [재시도 대기] 카운트다운 텍스트 없이 warn 펄스 — 수동 조작이 끼면 취소된다.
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
            import math as _math

            _ns = max(0, _math.ceil(_wait_until - _now))
            return max(0.0, min(1.0, _frac)), "warn", False, _ns
        except Exception:  # noqa: BLE001, S110 — 계산 실패 시 기존 분기
            logger.debug("noqa: BLE001, S110 — 계산 실패 시 기존 분기", exc_info=True)
            pass
    if bstate == TaskState.FINISHED:
        return 1.0, "value", False, None
    if bstate == TaskState.FAILED:
        return 0.0, "error", False, None
    if bstate in (TaskState.DOWNLOADING, TaskState.PAUSED):
        try:
            _rpass = int(getattr(batch, "retry_pass", 0) or 0)
        except Exception:  # noqa: BLE001 — 계수 실패 시 0
            _rpass = 0
        if getattr(batch, "entries", None):
            _p, _t, _c, succ, fail, skip, cur_frac, _cs = _batch_progress(batch, members)
            # [전체 바] 멤버 pct 그대로가 아니라 배치 전체 기준 — 멤버 교체 때
            # 0으로 후퇴하는 톱니를 없앤다. 완료분 + 현재분율.
            _done = succ + fail + skip
            _total = _t or 0
            overall = ((_done + cur_frac) / _total) if _total else 0.0
        else:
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
            overall = (((_pos - 1) + _cf) / _total) if _total else 0.0
        overall = max(0.0, min(1.0, overall))
        _role = "warn" if (bstate == TaskState.PAUSED or _rpass > 0) else "value"
        return overall, _role, bstate == TaskState.DOWNLOADING, None
    # [A1] HUD 계기판 — 대기도 빈 바 (0% 텍스트 없음).
    return 0.0, "value", False, None


def _batch_failed_msg(batch, members: list[DownloadTask]) -> str:
    """배치 실패 L2 우측 메시지 — 렌더·spans 공용 (U-4c3)."""
    _cause = _batch_failure_reason(members) or "member failed"
    return f"· BATCH FAILED: {_cause}"


def batch_card_spans(batch, members: list[DownloadTask], hover_index: int | None = None, pick_open: bool = False, lines=None) -> tuple[list[tuple[str, str]], ...]:
    """배치 3줄 spans — join하면 `render_batch_card`와 일치한다.

    [W-6] lines를 받으면 재조판 생략 — 틱당 이중 렌더 제거용.
    """
    if lines is None:
        lines = render_batch_card(batch, members, pick_open)
    bstate = batch_visual_state(members)
    try:
        from minint.foundation.diagnostics.log_emitter_service import (
            tag_display,
            tag_role,
        )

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
        spans_l2 = [(TUI_PREFIX, "value"), (padded, "lead"), (" · ", "subtle")]
        tail_text = lines[1][len(TUI_PREFIX) + width + 3:]
        spans_l2 = spans_l2 + [(tail_text, "value")] if tail_text else spans_l2
    else:
        kind_head, kind_role = _kind_gutter(batch)
        spans_l2 = [(kind_head, kind_role)]
        body = lines[1].removeprefix(kind_head)
        if body:
            spans_l2.append((body, "dim"))
    if bstate == TaskState.FAILED:
        # [U-4c3] 경고존은 줄에서 뜯는다 (단일 출처) — join 계약 우선.
        _msg = _batch_failed_msg(batch, members)
        _l2body = lines[1][12:]
        _base_text = "".join(t for t, _ in spans_l2[1:] if t)
        if _l2body.startswith(_base_text):
            _rest = _l2body[len(_base_text):]
            if _rest.endswith(_msg):
                _pad = _rest[:len(_rest) - len(_msg)]
                if _pad:
                    spans_l2.append((_pad, "value"))
                spans_l2.append((_msg, "error"))
            else:
                spans_l2.append((_rest, "value"))

    frac, role, head, pulse = _batch_bar(batch, members)
    spans_l3: list[tuple[str, str]] = [(TUI_PREFIX, "value")]
    if pulse is not None:
        _bar_str = _log_bar(0.0, BAR_WIDTH)
        spans_l3.append((_bar_str, "bar_empty"))
    else:
        _bar_str = _log_bar(frac, BAR_WIDTH, head=head)
        for _text, _r in bar_spans(frac, BAR_WIDTH, head=head):
            if role == "error":
                _r = "error"
            elif role == "warn" and _r == "bar_filled":
                _r = "warn"
            spans_l3.append((_text, _r))
    # L4 버튼 — 선두 슬롯, zone 오프셋 그대로 자른다.
    _l3line = lines[2]
    _tail = _l3line[len(TUI_PREFIX) + len(_bar_str):]
    if _tail:
        spans_l3.append((_tail, "value"))
    spans_l4: list[tuple[str, str]] = [(TUI_PREFIX, "value")]
    _blabs = _bl4_labels(bstate, pick_open)
    for i, (action, _s, _e) in enumerate(batch_button_zones(bstate, pick_open)):
        if i:
            spans_l4.append((BUTTON_SEP, "value"))
        spans_l4.append((_blabs[i],
                         _button_role(action, i == hover_index, pick_open)))
    return (
        spans_l1,
        spans_l2,
        spans_l3,
        spans_l4,
    )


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
        logger.debug("noqa: BLE001, S110 — 멤버 파손 시 0", exc_info=True)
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




def render_batch_card(batch, members: list[DownloadTask], pick_open: bool = False) -> tuple[str, str, str, str]:
    """배치 카드 3줄 — L1 거터 KIND + 제목, L2 개수/진행(+실패 메시지), L3 바+버튼."""
    bstate = batch_visual_state(members)
    try:
        from minint.foundation.diagnostics.log_emitter_service import tag_display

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
        l2 = TUI_PREFIX + f"{left:<{width}} · {batch_current_title(members)}"
        _cause = _batch_failure_reason(members)
        if _cause:
            l2 += f" · {_cause}"
    elif bstate in (TaskState.DOWNLOADING, TaskState.PAUSED) and members:
        pos, total, cur, _s, _f, _k, _cf, _cs = _batch_progress(batch, members)
        l2body = f"[{pos}/{total}] {cur}" if total else ""
        if _k:
            l2body += f" · skip {_k}" if l2body else f"skip {_k}"
        # [U-4c3] 진행 중 실패 원인은 L2에 유지 — L3 bar-only라 여기 아니면
        # FAILED될 때까지 사용자가 모른다 (배치에 멤버 카드가 없다).
        _cause = _batch_failure_reason(members)
        if _cause:
            l2body += f" · {_cause}" if l2body else _cause
        kind_head, _krole = _kind_gutter(batch)
        l2 = kind_head + l2body
    else:
        total, nsel, dur = _list_counts(batch)
        l2body = f"▪ {total} {_list_unit(batch)} · {nsel} selected"
        if dur:
            l2body += f" · {dur}"
        # [U-4c3] tails 후계 — L3 bar-only라 스킵·실패 수는 L2가 맡는다 (0이면 생략).
        # FAILED는 우측 에러가 맡으므로 tails를 붙이지 않는다 (구 L3과 동일).
        if getattr(batch, "entries", None) and bstate != TaskState.FAILED:
            try:
                _pp, _tt, _cc, _succ, _fail, _skip, _cf, _cs = _batch_progress(batch, members)
            except Exception:  # noqa: BLE001 — 집계 실패 시 생략
                _fail, _skip = 0, 0
            if _skip:
                l2body += f" · skip: {_skip}"
            if _fail:
                l2body += f" · fail: {_fail}"
        kind_head, _krole = _kind_gutter(batch)
        l2 = kind_head + l2body
    if bstate == TaskState.FAILED:
        # [U-4c3] 실패 원인은 L2 우측 메시지존 — L3는 빨강 바만.
        _msg = _batch_failed_msg(batch, members)
        _body = l2[12:]
        _pad = CARD_RIGHT_EDGE - 12 - display_width(_body) - display_width(_msg)
        l2 = l2 + " " * max(_pad, 1) + _msg
    frac, _role, head, pulse = _batch_bar(batch, members)
    bar = _log_bar(0.0, BAR_WIDTH) if pulse is not None else _log_bar(frac, BAR_WIDTH, head=head)
    # [배치 L3] 바 · pct · 상태어 (단일과 동형, 버튼은 L4).
    # 실패는 U-4c2로 바만 (원인은 L2 경고존).
    if bstate == TaskState.DOWNLOADING:
        _pct = f"{frac * 100:3.0f}%"
        _spd = _batch_speed(members) or "downloading..."
        l3 = TUI_PREFIX + f"{bar} {_pct} · {_spd}"
    elif bstate == TaskState.PAUSED:
        l3 = TUI_PREFIX + f"{bar} {frac * 100:3.0f}% · paused"
    elif bstate == TaskState.FINISHED:
        l3 = TUI_PREFIX + f"{bar} · done"
    elif bstate in (TaskState.QUEUED, TaskState.ANALYZING, TaskState.READY):
        l3 = TUI_PREFIX + f"{bar} · ready"
    else:
        l3 = TUI_PREFIX + bar
    l4 = TUI_PREFIX + BUTTON_SEP.join(_bl4_labels(bstate, pick_open))
    return (l1, l2, l3, l4)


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
