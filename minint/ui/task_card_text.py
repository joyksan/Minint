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

from minint.core.task_model import DownloadTask, TaskState
from minint.foundation.diagnostics.log_emitter_service import (
    _log_bar,
    _log_pct,
    _log_speed,
    bar_spans,
    display_width,
    make_bouncing_bar,
)
from minint.foundation.diagnostics.log_event import TUI_COLUMN_GAP, TUI_HEADER_CHARS
from minint.foundation.text_parser import cap_title
from minint.ui.theme import KIND_ROLE

BAR_WIDTH = 22
BUTTON_SEP = " | "
# 버튼열 우측끝 — 800px 최소 viewport(약 105컬럼) 안쪽, L1 예산(96)보다 4큼.
# 우측 고정이므로 클릭 zone도 고정(BTN_START~100) — 행 문자열 역탐색 불필요.
CARD_RIGHT_EDGE = 100
BUTTONS_WIDTH = 25  # 1문자 7슬롯 + " | " 6개 (전 상태·pick 동일 — 계약 테스트가 보증)

# 버튼 범례 SSOT (U-4d F키 행 하단 고정 라벨이 그대로 쓴다).
# »는 primary(상태별 Start/Resume/Open/Retry)라 Go로, O/E는 단일/배치 picker로 갈린다.
BUTTON_LEGEND = "»:Go P:Pause R:Retry /:Folder L:Log C:Copy O:Format E:Pick S:Save X:Remove"

# 메시지 열 접두 — TUI 헤더(태그 8 + 슬롯 3) 공백幅. 카드 4줄 전부 이 열에
# 맞춘다. 격자 오버레이가 슬롯 한가운데 선을 긋는데, 0열 시작이면 선을
# 침범한다. 클릭 구간도 이 접두를 포함한 오프셋이다.
TUI_PREFIX = " " * (TUI_HEADER_CHARS + TUI_COLUMN_GAP)

# L3 고정 슬롯: primary(»/P) | R | / | L | C | O·E·S | X — " | " 구분.
# O=포맷(단일) · E=선택(배치) · S=저장 확정(pick_open) — »/P 선례로 글자 교체.
_BUTTON_ACTION = {
    "R": "retry",
    "/": "folder",
    "L": "log",
    "C": "copy",
    "O": "options",
    "E": "select",
    "S": "save",
    "X": "abort",
}

# 목록 kind — L1 거터 KIND + E 버튼 + id 없는 L3 (다중다운로드 헤드).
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
        pass
    return total, nsel, dur

# 종류 → spans 역할 정본은 theme.KIND_ROLE (위 import) — D2 매핑 동일.
# [M4] 기지 종류 집합 — 외부는 variants 경로 (M5). "" (레거시 무종류) 포함.
_KNOWN_KINDS = frozenset(KIND_ROLE) | {""}

# 분석 단계 상태 — O가 실제로 동작하는 구간
_FORMAT_LIVE_STATES = frozenset(
    {TaskState.QUEUED, TaskState.ANALYZING, TaskState.READY}
)
# 받을 내용이 없어 [R]이 무반응인 구간
_RETRY_DEAD_STATES = frozenset(
    {TaskState.QUEUED, TaskState.ANALYZING, TaskState.READY, TaskState.DOWNLOADING}
)


def toggle_glyph(state: TaskState) -> str:
    """1슬롯 primary 글리프 — 다운로드 중에만 P, 나머지는 » (입력 프롬프트 > 회피)."""
    return "P" if state == TaskState.DOWNLOADING else "»"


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
    """5슬롯은 표가 열려 있으면 S(저장), 닫혀 있으면 O(포맷)."""
    fifth = "S" if pick_open else "O"
    return (toggle_glyph(state), "R", "/", "L", "C", fifth, "X")


def render_buttons(state: TaskState, pick_open: bool = False) -> str:
    """4행 버튼 문자열 — 전 상태 동일 슬롯 순서, " | " 구분 (접두 없음)."""
    return BUTTON_SEP.join(_single_labels(state, pick_open))


def button_zones(state: TaskState, pick_open: bool = False) -> tuple[tuple[str, int, int], ...]:
    """L3 버튼 클릭 구간 — (action, start, end) 문자 오프셋, 슬롯 순서 보장.

    콘솔 행(접두 포함) 기준 오프셋이다. positionInBlock과 직결된다.
    [U-4b] 문자열 역탐색(row.index) 대신 조판 산술 — 단일문자 슬롯은
    앞 슬롯 글자와 겹쳐 index가 엉뚱한 곳을 찌른다.
    [U-4c1] 버튼이 L3 우측 고정(CARD_RIGHT_EDGE 끝)이므로 zone도 고정 —
    행 내용과 무관하게 75~100. L3 조판이 같은 상수를 쓴다.
    """
    labels = _single_labels(state, pick_open)
    actions = (toggle_action(state), *(_BUTTON_ACTION[b] for b in labels[1:]))
    zones = []
    pos = CARD_RIGHT_EDGE - BUTTONS_WIDTH
    for label, action in zip(labels, actions):
        zones.append((action, pos, pos + len(label)))
        pos += len(label) + len(BUTTON_SEP)
    return tuple(zones)


def _button_role(action: str, hovered: bool, pick_open: bool = False) -> str:
    """버튼 텍스트 역할 — 배경 없이 전경만. 호버는 X만 빨강(error),
    나머지는 민트(pick_sel). 열린 표의 S는 평시에도 민트다."""
    if hovered:
        return "error" if action == "abort" else "pick_sel"
    if pick_open and action == "save":
        return "pick_sel"
    return "info"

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
    from minint.media.kinds import MediaKind

    v = _pick_format(_variant_dicts(task, MediaKind.VIDEO), task.selected_v_id)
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


def _variant_dicts(task: DownloadTask, kind) -> list:
    """variants 정본 → 원본 행 (M4). variants가 비어 있으면 빈 목록 (M3b-b).

    meta는 variants 적재 시 원본 dict 참조라 내용 동일 — 렌더 무변동.
    """
    return [v.meta for v in (getattr(task, "variants", None) or [])
            if v.kind == kind and isinstance(v.meta, dict)]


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
    video_rows: list | None, audio_rows: list | None, v_id: str, a_id: str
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

    v_hit = _find(video_rows)
    a_hit = _find(audio_rows)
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
        from minint.media.kinds import MediaKind

        v_items = _variant_dicts(task, MediaKind.VIDEO)
        a_items = _variant_dicts(task, MediaKind.AUDIO)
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
    from minint.media.kinds import MediaKind

    v = None if audio_only else _pick_format(
        _variant_dicts(task, MediaKind.VIDEO), task.selected_v_id)
    a = _pick_format(_variant_dicts(task, MediaKind.AUDIO), task.selected_a_id)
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


# [D8] 실패 폴백 — error_msg 없으면 상태어 (빈 상태어 금지).
# _failure_reason 삭제 — 분기 대신 데이터 테이블. 사유는 분류 코드나
# 액션 힌트여야 한다 (상태어 자기자신 중복 금지).
# [U+200B] error_msg 가시 문자 판정은 _visible_text가 맡는다.
_TASK_FAIL_FALLBACK = {
    TaskState.ABORTED: "user canceled",
}


def _retry_countdown(task: DownloadTask) -> tuple[int, int] | None:
    """단독 재시도 대기 카운트다운 — (남은초, 시도번호) 또는 None.

    배치 재시도 펄스와 동일 규격 (attempt 분모 3). 만료됐으면 None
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
    from minint.foundation.diagnostics.log_emitter_service import tag_display, tag_role

    disp = tag_display(task.platform or "")
    if not disp:
        return (TUI_PREFIX, "value")
    return (f"{disp:9s}   ", tag_role(task.platform) or "value")


def _line1(task: DownloadTask) -> str:
    author = f"[{task.author}]" if task.author else ""
    # 제목 모르면 영상 ID — URL 원문·내부 ID는 display_id가 순서대로 폴백한다
    # [E-1] L1 내용 예산 84 (96 - 태그헤드 12) — 초과분 … (task.title 원본 유지).
    prefix = f"{author} · " if author else ""
    title = cap_title(task.title or display_id(task), 84 - display_width(prefix))
    return f"{prefix}{title}"


def l2_segments(task: DownloadTask) -> list[tuple[str, str]]:
    """L2 세그먼트 단일 출처 (M4) — 텍스트(_line2)와 spans(card_spans) 공유.

    기지 종류는 기존 조판 그대로. 미지 종류(image/gallery…)는 variants
    라벨 나열로 깨짐 없이 렌더한다 (M5) — variants 없으면 기존 경로.
    """
    kind = (task.kind or "").upper()
    if kind not in _KNOWN_KINDS:
        fields = [v.label for v in (getattr(task, "variants", None) or []) if v.label]
        if fields:
            return [
                (f"▪ {' · '.join(fields)} ", "res"),
                (f"{kind} " if kind else "", "dim"),
            ]
    if _audio_only(task):
        l2_lead = "▪ AUDIO ONLY "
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
    segs = [
        (l2_lead, "kind_audioonly" if _audio_only(task) else "res"),
        (l2_kind, KIND_ROLE.get(kind, "dim")),
        (codecs + " " if fmt and codecs else codecs, "dim"),
    ]
    if fmt:
        segs.append((fmt, "format_id"))
    return segs


def _line2(task: DownloadTask) -> str:
    # [M4] 텍스트는 spec→render 단일 규칙 — spans(l2_segments)와 byte 동일.
    from minint.cards.render import render_l2

    return render_l2(spec_for_task(task))


def _l2_alert(task: DownloadTask) -> tuple[str, str] | None:
    """L2 우측 메시지존 — failed 에러·retry 카운트다운만, else None (U-4c2).

    평시 빔: 우측에 뭐가 있으면 "봐야 한다"는 신호다. tid는 L3에 산다.
    """
    st = task.state
    _cd = _retry_countdown(task) if st == TaskState.FAILED else None
    if _cd is not None:
        _ns, _att = _cd
        return f"· retry in {_ns}s (attempt {_att}/3)", "warn"
    if st in (TaskState.FAILED, TaskState.ABORTED):
        err = _visible_text(getattr(task, "error_msg", "") or "")
        if not err:
            # [D8] 상태별 폴백 — error_msg 없으면 상태어 (데이터 테이블, 분기 금지).
            err = _TASK_FAIL_FALLBACK.get(
                st, "unknown error → check logs (F12)")
        return f"· DL {st.value}: {err}", "error"
    return None


def _line2_full(task: DownloadTask) -> str:
    """L2 본문 — 스펙 + 우측 메시지존 (U-4c2, 접두 없음)."""
    base = _line2(task)
    alert = _l2_alert(task)
    if alert is None:
        return base
    msg, _role = alert
    pad_len = CARD_RIGHT_EDGE - len(TUI_PREFIX) - display_width(base) - display_width(msg)
    return f"{base}{' ' * max(pad_len, 1)}{msg}"


def spec_for_task(task: DownloadTask):
    """CardSpec 조립 (M4) — M5 확장의 계약 객체.

    fields는 l2_segments 단일 출처 (label+role). actions는 M5 (L4는
    클릭 geometry 때문에 render_buttons 유지).
    """
    from minint.cards.render import l3_mode
    from minint.cards.spec import CardField, CardSpec

    return CardSpec(
        title=_line1(task),
        fields=tuple(
            CardField(key=f"f{i}", label=t, role=r)
            for i, (t, r) in enumerate(l2_segments(task)) if t
        ),
        l3=l3_mode(task.state == TaskState.DOWNLOADING,
                   (task.kind or "").upper() == "LIVE"),
    )


def _line3(task: DownloadTask, pick_open: bool = False) -> str:
    """3행 본문 — 바·suffix + 우측 고정 버튼 (U-4c1, 접두 없음)."""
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
        left = f"{_log_bar(0.0, BAR_WIDTH)} · {word} · {tid}"
    elif st == TaskState.DOWNLOADING:
        # LIVE는 분모가 없어 %가 거짓말이다 — 바운스 펄스 + recording.
        if (task.kind or "").upper() == "LIVE":
            left = f"{make_bouncing_bar(task.live_step, BAR_WIDTH)} · recording · {tid}"
        else:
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
                tail = ["server running · downloading..."]
            elif not tail:
                tail = ["downloading..."]
            left = f"{bar} {_log_pct(task.progress_pct)} · {' · '.join(tail)} · {tid}"
    elif st == TaskState.FINISHED:
        size = _fmt_size(task.file_size)
        word = f"done ({size})" if size else "done"
        if getattr(task, "skipped", False):
            word = "done (skipped)"
        left = f"{_log_bar(1.0, BAR_WIDTH)} · {word} · {tid}"
    elif st == TaskState.PAUSED:
        bar = _log_bar(task.progress_pct / 100.0, BAR_WIDTH, head=False)
        left = f"{bar} {_log_pct(task.progress_pct)} · paused · {tid}"
    # [단독 재시도 대기] 빨강 즉시 금지 — 403 원인 불명이라 카운트다운 먼저.
    # 배치 재시도 줄과 동일 규격 (attempt 분모 3 = MAX_AUTO_RETRY_PASSES 2 + 초회).
    # 여기 오면 위 elif가 다 비낀 상태(FAILED/ABORTED 등)다.
    else:
        # [U-4c2] 에러·카운트다운은 L2 경고존이 맡는다 — L3는 바 + tid만.
        left = f"{_log_bar(0.0, BAR_WIDTH)} · {tid}"
    btns = render_buttons(task.state, pick_open)
    pad_len = CARD_RIGHT_EDGE - len(TUI_PREFIX) - display_width(left) - BUTTONS_WIDTH
    return f"{left}{" " * max(pad_len, 1)}{btns}"


def render_task_card(task: DownloadTask, pick_open: bool = False) -> tuple[str, str, str]:
    """태스크 카드 3줄 (1행 제목 · 2행 스펙 · 3행 진행+버튼).

    1행은 거터 태그 + 제목, 2~3행은 공백 continuation — 분석 facet과
    같은 규격이라 격자·x좌표가 어긋나지 않는다.
    [U-4c1] L4 소멸 — 버튼은 L3 우측 고정. pick_open이면 L3 버튼 6슬롯이 O 대신 S다.
    """
    header, _role = _header(task)
    return (
        header + _line1(task),
        TUI_PREFIX + _line2_full(task),
        TUI_PREFIX + _line3(task, pick_open),
    )


def render_task_l3(task: DownloadTask, pick_open: bool = False) -> tuple[str, list[tuple[str, str]]]:
    """3행(진행 바+버튼) 전용 조판 — 고빈도 틱용 (W-10, P-4).

    L1·L2 및 `_task_col_widths` 재계산을 건너뛴다. 출력은
    `render_task_card`+`card_spans`의 3행과 동일하다.
    """
    line = TUI_PREFIX + _line3(task, pick_open)
    return line, _line3_spans(task, line, pick_open)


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
        # [U-4 모노] 헤드 없이 filled만 warn — empty는 ━ 동형 유지.
        out = []
        for _text, _r in bar_spans(frac, BAR_WIDTH, head=False):
            out.append((_text, "warn" if _r == "bar_filled" else _r))
        return out
    return list(bar_spans(frac, BAR_WIDTH))


def card_spans(task: DownloadTask, hover_index: int | None = None, pick_open: bool = False, lines=None) -> tuple[list[tuple[str, str]], ...]:
    """3줄 spans — (텍스트, 역할). join하면 `render_task_card`와 일치한다.

    [W-6] lines를 받으면 재조판 생략 — 틱당 이중 렌더 제거용.

    hover_index: 호버 중인 L3 버튼 슬롯 번호 — 해당 구간만 전경
    하이라이트 (텍스트 불변, join 일치 유지). X는 빨강(error).
    pick_open: 표가 열려 있으면 S 슬롯을 평시 민트로 둔다.
    """
    if lines is None:
        lines = render_task_card(task, pick_open)

    # [M4] L2 세그먼트 단일 출처 — 텍스트(_line2)와 spans 공유.
    spans_l2 = l2_segments(task)

    l3 = lines[2]

    l2_spans = [(TUI_PREFIX, "value")] + [s for s in spans_l2 if s[0]]
    # [U-4c2] 경고존은 줄에서 뜯는다 (단일 출처) — 카운트다운 틱 경계
    # 재계산 레이스에도 join 계약이 깨지지 않는다.
    _alert = _l2_alert(task)
    if _alert is not None:
        _msg, _mrole = _alert
        _l2body = lines[1].removeprefix(TUI_PREFIX)
        _base_text = "".join(t for t, _ in spans_l2 if t)
        if _l2body.startswith(_base_text):
            _rest = _l2body[len(_base_text):]
            if _rest.endswith(_msg):
                _pad = _rest[:len(_rest) - len(_msg)]
                if _pad:
                    l2_spans.append((_pad, "value"))
                l2_spans.append((_msg, _mrole))
            else:
                l2_spans.append((_rest, "value"))
    return (
        ([_header(task), (_line1(task), "value")] if lines[0] else []),
        l2_spans,
        _line3_spans(task, l3, pick_open, hover_index),
    )


def _line3_spans(task: DownloadTask, line: str, pick_open: bool = False,
                 hover_index: int | None = None) -> list[tuple[str, str]]:
    """3행 spans — 바 구간 + 상태 텍스트 + 우측 고정 버튼 (접두 포함 행 기준)."""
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
            # [A1] 대기계(queued/analyzing/ready)도 value — 진행줄과 동일 색.
            role = "error" if st in (TaskState.FAILED, TaskState.ABORTED) else "value"
    rest = rest.removesuffix(" · ")
    if rest:
        spans.append((rest, role))
    if sep:
        spans.append((" · ", "subtle"))
        spans.append((tid, "dim"))
    # 우측 고정 버튼 — pad는 value, 슬롯은 zone 오프셋 그대로 자른다.
    pos = len(TUI_PREFIX) + len(head) + len(tid)
    btn_start = CARD_RIGHT_EDGE - BUTTONS_WIDTH
    if btn_start > pos:
        spans.append((line[pos:btn_start], "value"))
        pos = btn_start
    for i, (action, start, end) in enumerate(button_zones(st, pick_open)):
        if start > pos:
            spans.append((line[pos:start], "value"))
        spans.append((line[start:end],
                      _button_role(action, i == hover_index, pick_open)))
        pos = end
    return [s for s in spans if s[0]]
