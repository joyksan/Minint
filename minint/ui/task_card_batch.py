"""task_card_batch — 배치 카드 조판 (R-12).

`ui/task_card_text.py`에서 분리 — 배치 클러스터 단일 소유.
단일카드 원시(single primitives)는 task_card_text에서 빌린다
(단방향: batch → text, 순환 없음).
"""
from __future__ import annotations

from minint.foundation.diagnostics.log_emitter_service import (
    _log_bar,
    _log_pct,
    _log_speed,
    bar_spans,
)
from minint.core.task_model import DownloadTask, TaskState
from minint.ui.task_card_text import (
    BAR_WIDTH,
    BUTTON_GAP,
    TUI_PREFIX,
    _button_role,
    _hit,
    _kind_gutter,
    _list_counts,
    _list_unit,
    toggle_action,
    toggle_glyph,
)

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
    # [A1] HUD 계기판 — 대기도 0%를 찍는다 (pct 자리 비우기 금지).
    return 0.0, f"{_log_pct(0.0)} · ready", "value"


def batch_card_spans(batch, members: list[DownloadTask], hover_index: int | None = None, pick_open: bool = False, lines=None) -> tuple[list[tuple[str, str]], ...]:
    """배치 4줄 spans — join하면 `render_batch_card`와 일치한다.

    [W-6] lines를 받으면 재조판 생략 — 틱당 이중 렌더 제거용.
    """
    if lines is None:
        lines = render_batch_card(batch, members, pick_open)
    bstate = batch_visual_state(members)
    try:
        from minint.foundation.diagnostics.log_emitter_service import tag_display, tag_role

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

    frac, suffix, role = _batch_l3_parts(batch, members)
    spans_l3: list[tuple[str, str]] = [(TUI_PREFIX, "value")]
    # [A7] 단일카드와 동일 — PAUSED 바만 warn 착색 (텍스트는 value 유지).
    _paused_bar = bstate == TaskState.PAUSED
    for _text, _r in bar_spans(frac, BAR_WIDTH):
        if _paused_bar and _r in ("bar_filled", "bar_head"):
            _r = "warn"
        spans_l3.append((_text, _r))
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
