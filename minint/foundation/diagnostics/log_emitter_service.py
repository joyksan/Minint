"""Pure log event builders and text formatting helpers (Qt-free).

pipeline/workers가 백그라운드·테스트 환경에서도 GUI 컨텍스트 없이
가져갈 수 있는 순수 함수만 둔다. Qt 위젯 렌더링은 ui/log_console 담당.
"""
import unicodedata
from typing import TYPE_CHECKING

from minint.foundation.site_detector import _short_platform

from .log_event import STAGES, STATUSES

if TYPE_CHECKING:  # 타입 힌트 전용 — 런타임 순환 참조 방지
    from .log_event import LogEvent


def display_width(text):
    """콘솔 표시 폭 계산 (한글 등 전각 문자는 2칸)."""
    return sum(
        2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
        for ch in str(text)
    )

def _wrap_by_width(text, max_width):
    """표시 폭 기준 단어 단위 줄바꿈. 단어 자체가 예산보다 길면 강제 분할."""
    lines, cur, cur_w = [], "", 0
    for word in str(text).split(" "):
        while display_width(word) > max_width:
            if cur:
                lines.append(cur)
            cur, cur_w = "", 0
            part, take = "", 0
            for ch in word:
                cw = display_width(ch)
                if take + cw > max_width:
                    break
                part += ch
                take += cw
            lines.append(part)
            word = word[len(part):]
        w = display_width(word)
        cand_w = cur_w + (1 if cur else 0) + w
        if cur and cand_w > max_width:
            lines.append(cur)
            cur, cur_w = word, w
        else:
            cur = word if not cur else cur + " " + word
            cur_w = cand_w
    if cur:
        lines.append(cur)
    return lines

### 트리 라벨 공통 폭 — 콜론(:) 위치를 모든 가지에서 세로로 일치시킨다.
TREE_LABEL_WIDTH = 9  # kv 라벨('저장 완료'·'실패 사유' 등 전각 4자+공백) 기준
TREE_TOTAL_WIDTH = 56  # 간결 로그 창의 실질 가로 예산 (폴백 — ui가 동적 갱신)


### 줄기 없는(' └─') 연속 줄의 선행 공백 폭 — cont_prefix는 prefix 폭(TREE_LABEL_WIDTH+6)만큼의 공백 나열
STEMLESS_CONT_WIDTH = TREE_LABEL_WIDTH + 6


### [v3.8.0 Hyper-Minimalist TUI] 분석 마감 정갈 명세
###   [ANAL RUN  analyzing complete!]
###   [ANAL OK   [제목] · [채널명]]
###   [ANAL OK   [public]]
###   [ANAL OK   [1080p60] [av01...] · [opus] ...]
_ANALYSIS_DONE_MSG = "analyzing complete!"


def analysis_start_msg(kind: str | None = None) -> str:
    """ANAL RUN 시작 문구 — 분석 중에는 종류를 **미리 말하지 않는다**.

    [v3.13.0] 예전엔 kind로 'analyzing shorts...'처럼 찍었으나, kind를 알 수
    있는 시점이 아니었다. run_analysis()은 분석 **직전**에 이 문구를 찍는데
    이때 yt-dlp 메타데이터(media_type/is_live)는 아직 없다 — extract_info()가
    끝나야 생긴다. URL 경로로 추정하면 없는 정보를 지어내게 된다
    (실측: /shorts/ 경로가 213초 VOD, /watch/ 경로가 실제 Shorts).

    따라서 분석 중에는 'analyzing...' 한 문구로 통일하고, 판별이 끝난
    **결과 마감 줄**(scope=AVAIL)에서 정확한 종류를 함께 보여준다.
    kind 인자는 호출부 호환용으로 남겨 두되 더 이상 문구에 반영하지 않는다.
    """
    return "analyzing..."


def analysis_done_msg(kind: str | None = None) -> str:
    """ANAL RUN 마감 고정 문구 (main_window.stop_analysis_anim 유일 소비)."""
    if kind and kind in ("shorts", "clip", "vod", "live", "playlist", "channel"):
        return f"analyzing {kind} complete!"
    return _ANALYSIS_DONE_MSG


def analysis_tick_msg(n: int | None = None, m: int | None = None,
                      secs: int | None = None, verb: str = "analyzing...",
                      failed: int = 0) -> str:
    """분석 틱 한 줄 — n/m 먼저, 경과초 나중. 빠진 토큰은 생략한다.

    "analyzing... · (1/3) · 1s" / "analyzing... · 1s" (낱분석) /
    "analyzing... · (2/3) · 1 failed · 23s" /
    "retrying... · (0/2) · 31s" (실패분 재시도 패스).
    조립은 이 함수 1곳 — 발행자(워커 enrich·뷰 폴링)가 문자열을 손으로
    잇지 않는다 (§12-48).
    """
    parts = [verb or "analyzing..."]
    if isinstance(n, int) and isinstance(m, int):
        parts.append(f"({n}/{m})")
    if isinstance(failed, int) and failed > 0:
        parts.append(f"{failed} failed")
    if isinstance(secs, int) and secs >= 0:
        parts.append(f"{secs}s")
    return " · ".join(parts)


def _flow_lines(line, no_wrap=False):
    """라인 분할 규칙 — Single-Line TUI는 wrap하지 않는다.

    *  no_wrap=True(LogEvent 경유 컬럼/프리포맷 라인): 그대로 한 줄 —
       예산 초과분은 ConciseLogConsole._render_clamp가 '…'로 절단한다.
       (트리 조판 줄은 자식 줄 예산 산정용으로 내부 wrap 유지)
    *  no_wrap=False(큐 호환 bare 문자열·yt-dlp/pip 출력 등 비트리 일반
       라인): 예산 폭으로 wrap한다.
    발행자(raw → 구독자) 플래그가 유일한 분기 기준이며, 문자열 콘텐츠를
    다시 뜯어 판단하지 않는다(정규식 라우팅 제로).
    """
    if no_wrap:
        return [line]
    return _wrap_by_width(line, max(20, TREE_TOTAL_WIDTH))

def _pad_label(label, width):
    """라벨을 width칸까지 뒤에 공백을 붙여 확장한다."""
    return str(label) + " " * max(0, width - display_width(label))

def format_tree_item(label, value, branch="├─", indent=" "):
    """트리 가지 한 항목을 '라벨 정렬 + 콜론 정렬 + 값 줄바꿈 시 세로줄 연결'로 조판."""
    padded = _pad_label(label, TREE_LABEL_WIDTH)
    prefix = f"{indent}{branch} {padded}: "
    stem = "│" if branch.startswith("├") else " "
    cont_prefix = indent + stem + " " * (
        display_width(prefix) - display_width(indent) - 1
    )
    chunks = _wrap_by_width(value, TREE_TOTAL_WIDTH - display_width(prefix))
    out = prefix + (chunks[0] if chunks else "")
    for chunk in chunks[1:]:
        out += "\n" + cont_prefix + chunk
    return out


def format_target_url(url, max_len=50):
    """URL을 트리 가지 형태로 출력. 길면 '│' 세로줄로 이어지는 정렬된 줄바꿈."""
    return format_tree_item("대상", url, branch="└─")


def format_pick_menu(v_list, a_list, max_rows=40):
    """[포맷 직접 고르기] 비디오/오디오 목록을 번호 매긴 선택 메뉴로 변환.

    각 항목 라벨은 v/a 분석 워커가 만든 파이프 컬럼 식이므로
    앞에 1-based 인덱스만 붙여 출력한다. UX 규칙 — 빈 입력 = 최고 품질,
    'N' = 비디오 N, 'N.M' = 비디오 N + 오디오 M.
    """
    lines = []
    if v_list:
        lines.append("video formats")
        for idx, f in enumerate(v_list[:max_rows], 1):
            label = f.get("label") or f.get("id") or "?"
            lines.append(f"  {idx:>2}  {label}")
        if len(v_list) > max_rows:
            lines.append(f"  ... {len(v_list) - max_rows} more")
    if a_list:
        lines.append("audio formats")
        for idx, f in enumerate(a_list[:max_rows], 1):
            label = f.get("label") or f.get("id") or "?"
            lines.append(f"  {idx:>2}  {label}")
        if len(a_list) > max_rows:
            lines.append(f"  ... {len(a_list) - max_rows} more")
    return lines

### ──────────────────────────────────────────────────────────────
### TAG 어휘 — TUI 단일 컬럼 표시명 + 브랜드 역할 (2026-10-09)
### ──────────────────────────────────────────────────────────────
# 키: 발행부가 쓰는 scope 원값(짧은 코드·원문 혼재). 값: 8자 고정 표시명.
# 규칙: 공식 풀네임, 9자 상한. 초과분(SOUNDCLOUD 10 등)은 기존 축약 유지(예외 명시).
# CHZ/CHZZK 중복은 표시층에서 CHZZK로 통일 — 발행부 수정 0건.
TAG_DISPLAY: dict[str, str] = {
    # SITE — 플랫폼 (브랜드색 9종, theme LOG_COLOR_TAG_*)
    "YT": "YOUTUBE", "YOUTUBE": "YOUTUBE",
    "CHZ": "CHZZK", "CHZZK": "CHZZK",
    "TW": "TWITCH", "TWITCH": "TWITCH",
    "TIKT": "TIKTOK", "TIKTOK": "TIKTOK",
    "IG": "IG",  # INSTAGRAM은 9자라 상한 초과 — 예외
    "FB": "FACEBOOK", "FACEBOOK": "FACEBOOK",
    "X": "X",
    "NAV": "NAVER", "NAVER": "NAVER",
    "AFTV": "AFREECA", "AFREECA": "AFREECA",
    "BILI": "BILIBILI", "BILIBILI": "BILIBILI",
    "DM": "DM", "VM": "VIMEO", "RM": "RUMBLE", "ODY": "ODYSEE",
    "PT": "PEERTUBE",
    "SC": "SC",  # SOUNDCLOUD는 10자라 상한 초과 — 예외
    "SP": "SPOTIFY", "BC": "BANDCAMP", "MC": "MIXCLOUD",
    "FM": "FM", "TQ": "TQ", "CL": "CL", "DC": "DC", "MP": "MP",
    "RD": "REDDIT", "TB": "TUMBLR", "PH": "PH", "XV": "XV",
    "YK": "YOUKU", "IQ": "IQIYI",
    # ENGINE — 수급 대상 (흰색 유지, 브랜드 없음)
    "YTDL": "YT-DLP", "FFMP": "FFMPEG", "NODE": "NODE",
    "POT": "POT", "BGUT": "BGUTIL", "PY": "PY",
    # JOB — 작업 맥락 (흰색 유지)
    "SETUP": "SETUP", "HEAL": "HEAL", "LIVE": "LIVE",
    # SYS/감사 — F12 전용이 대다수, TUI 노출 시 흰색
    # ("MAIN" 없음 — tag_display()가 블랭크로 처리한다)
    "RAW": "RAW", "QUEUE": "QUEUE", "DISK": "DISK",
    "NET": "NET", "DEPS": "DEPS", "TXT": "TXT", "PATH": "PATH",
    "CFG": "CFG", "COOK": "COOK", "CLEAN": "CLEAN", "LOCK": "LOCK",
    "LOG": "LOG", "AVAIL": "AVAIL",
}

# 표시명 → spans 역할. 브랜드색 9종만 역할 부여, 나머지는 None(흰색).
_TAG_ROLES: dict[str, str] = {
    "YOUTUBE": "tag_youtube", "CHZZK": "tag_chzzk",
    "TWITCH": "tag_twitch", "TIKTOK": "tag_tiktok",
    "NAVER": "tag_naver", "AFREECA": "tag_soop", "SOOP": "tag_soop",
    "BILIBILI": "tag_bili", }


def tag_display(scope: str | None) -> str:
    """scope 원값 → TUI/F12/파일 공용 표시명 (8자 상한).

    F12 토큰·파일 로그도 같은 함수를 써서 세 채널이 같은 단어로 grep된다.
    """
    raw = str(scope or "").strip()
    if raw in ("", "-", "NONE"):
        return ""
    up = raw.upper()
    # [2026-10-09] MAIN 블랭크화 — 시스템 고지는 태그 없이 blank + msg만.
    # 사이트도 엔진도 작업도 아니니 빈칸이 정직하다. F12 토큰·파일도 동일.
    if up == "MAIN":
        return ""
    if up in TAG_DISPLAY:
        return TAG_DISPLAY[up]
    return up[:8]


def tag_role(scope: str | None) -> str | None:
    """scope 원값 → spans 브랜드 역할 (없으면 None = 흰색).

    [아키텍처] 색 판정은 렌더러가 문자열을 뜯지 않는다(§12-48).
    역할 부여는 발행 포맷 단계(`format_log_line_for_event`·`render_concise`)가
    이벤트 데이터(scope 필드)에서 직접 수행하고, 렌더러는 역할→색 매핑만 한다.
    """
    return _TAG_ROLES.get(tag_display(scope))


def f12_token(event) -> str:
    """F12/파일용 어휘 토큰 — stage(5) status(5) scope 표시명(9)."""
    stage = str(getattr(event, "stage", "SYS") or "SYS").upper()[:5].ljust(5)
    status = str(getattr(event, "status", "OK") or "OK").upper()[:5].ljust(5)
    scope = tag_display(getattr(event, "scope", ""))[:9].ljust(9)
    return f"{stage} {status} {scope}"


def _log_pct(pct):
    """진행률 — None이면 빈 문자열, 아니면 숫자 3폭 우측 정렬 + '%' (총 4폭).

    예: '  0%' / ' 65%' / '100%'
    지터링 방지: 게이지 시작 인덱스 고정을 위해 항상 동일한 폭을 차지한다.
    """
    if pct is None:
        return ""
    try:
        return f"{min(max(float(pct), 0.0), 100.0):3.0f}%"
    except (TypeError, ValueError):
        return ""


def _log_speed(speed):
    """속도 — '-'·빈 값이면 빈 문자열, 아니면 우측 정렬 (기본 ' 12.4M/s').

    지터링 방지: 짧은 값은 8폭으로 맞춘다. 긴 값은 **자르지 않고 그대로**
    둔다 — 앞자리 절단(`s[-8:]`)은 "0.10 MB/s"를 ".10 MB/s"로 mangling했다.
    값이 정확해야지 폭이 먼저가 아니다.
    """
    s = str(speed or "").strip()
    if not s or s == "-":
        return ""
    return s.rjust(8) if len(s) <= 8 else s


def bar_spans(bar_frac, width=16) -> tuple:
    """바 구간 토큰 분해 — 조립자가 아는 구성 그대로 (A-F5).

    `_log_bar`와 같은 입력·같은 폭으로 나누므로 문자열을 다시 뜯지 않는다.
    역할: `bar_filled` · `bar_head` · `bar_empty`.
    """
    gauge = _log_bar(bar_frac, width)
    if not gauge:
        return ()
    filled = gauge.count("━")
    head = gauge.count("╸")
    empty = gauge.count("┈")
    out = []
    if filled:
        out.append(("━" * filled, "bar_filled"))
    if head:
        out.append(("╸" * head, "bar_head"))
    if empty:
        out.append(("┈" * empty, "bar_empty"))
    return tuple(out)


def make_bouncing_bar(step: int, width: int = 16, block_size: int = 4) -> str:
    """16칸 트랙 위를 왕복하는 바운스 펄스 바 유니코드 문자열.

    [위치 — core가 소유] 진행률 표시이므로 infra(pot_server)와
    pipeline(live 녹화)이 함께 쓴다. 계층 역전 없이 양쪽이 본다.
    `pct`/`bar_frac` 없이 msg에 직접 박아 렌더러 조립을 우회한다 —
    분모 없는 진행(라이브·빌드)은 백분율이 거짓말이 되기 때문이다.
    """
    span = width - block_size
    pos = step % (span * 2)
    if pos >= span:
        pos = span * 2 - pos
    return "─" * pos + "━" * block_size + "─" * (span - pos)


def _log_bar(bar_frac, width=16):
    """텍스트 진행 바 (Sleek Dash & Head 프레임리스 v3.12.5).

    글리프 사양:
    - Filled Track: '━' (U+2501)
    - Indicator Head: '╸' (U+2578)
    - Empty Track: '┈' (U+2508)
    - 고정폭: 16칸
    """
    if bar_frac is None:
        return ""
    try:
        frac = min(max(float(bar_frac), 0.0), 1.0)
    except (TypeError, ValueError):
        return ""
    fill_count = round(frac * width)
    empty_count = width - fill_count

    if fill_count <= 0:
        return "┈" * width
    elif fill_count >= width:
        return "━" * width
    else:
        body = "━" * (fill_count - 1)
        return f"{body}╸{'┈' * empty_count}"

def format_log_line(stage, status, scope="", msg="", spec="", speed="", pct=None,
                    bar_frac=None, nm=""):
    """TUI 스타일 컬럼 로그 라인 — v4.0.0 단일 태그 미니멀 고정 정렬.

    표준 포맷:
        TAG      │ MSG

    특징:
    - 고정 2칸: TAG(8) · MSG(가변). STAGE/STATUS는 F12/파일 전용 어휘로 격하.
      TAG는 표시명 풀네임(YOUTUBE·CHZZK·YT-DLP·FFMPEG·BGUTIL…) — `TAG_DISPLAY`.
    - spec(deprecated): 비어 있지 않으면 MSG 전두부 태그로 흡수 — "[1080p30] msg".
      '-'·빈 값은 버린다. 새 발행점에서 spec= 전달 금지.
    - 진행률 고정형: "[tag]  65% ·  12.4M/s ━━━╸┈┈┈ · msg" —
      PCT 3폭 우측 · SPEED 8폭 우측 · GAUGE ━/╸/┈ 16칸 고정으로 지터링 방지.
      extra가 비어 있으면 구분자 '·'도 찍지 않는다.
    - Zero Redundancy: msg 비어 있으면 꼬리 구분자(│) 미출력.

    인자:
        stage    : F12/파일 전용 어휘 — TUI에서는 렌더하지 않는다 (호출부 호환용).
        status   : F12/파일 전용 어휘 — TUI에서는 렌더하지 않는다 (호출부 호환용).
        scope    : 발생지·대상 (엔진/플랫폼/MAIN — 5폭, media.platform_short 실측값)
        msg      : 영문 소문자 CLI 태그 (제목 등 데이터 제외하고 영문화)
        spec     : deprecated — [tag] 흡수용으로만 사용, 신규 전달 금지
        speed    : 네트워크 속도 (예: 12.4M/s) — MSG 고정형으로 통합
        pct      : 진행률 (0~100, None 가능) — MSG 고정형으로 통합
        bar_frac : 진행 바 (0.0~1.0, None 가능) — MSG 고정형으로 통합
        nm       : 다운로드량 (예: 47.6/47.6 MB) — MSG 고정형으로 통합.
                   [Task 20] 발행자의 msg 부착을 렌더러 조립으로 이관.
                   구 조립식과 바이트 동일 (nm 단독=폭 14 우측, msg 있으면 " · " 연결).
    """
    scope_raw = str(scope or "").strip()
    if scope_raw in ("", "-", "NONE"):
        scope_s = " " * 9
    else:
        scope_upper = scope_raw.upper()
        # 등록 표시명 우선 — CHZ/CHZZK 중복 등은 표시층에서 통일한다.
        # v3.4.0 표준 약자(YTDL/FFMP/NODE/POT/YT/CHZ/TW/TIKT 등)는 재축약 금지.
        # 플랫폼 이름(youtube/chzzk 등)만 media.platform_short로 축약한다.
        if scope_upper in TAG_DISPLAY or scope_upper in STAGES or scope_upper in STATUSES or scope_upper in {
            # SETUP은 첫 실행 수급 컨텍스트 헤더의 scope (v3.12.7).
            # AVAIL은 ANAL 마감 줄의 scope — 미디어 종류 + 가용성(v3.13.0).
            # 미등록이면 _short_platform()가 앞 4자로 축약한다(실측).
            "YTDL", "FFMP", "NODE", "POT", "MAIN", "RAW", "QUEUE", "DISK",
            "SETUP", "AVAIL"
        }:
            short = scope_upper
        else:
            short = _short_platform(scope_raw).upper()
        # 표시명은 공용 tag_display() 단일 진실 — MAIN 블랭크 등 정책 반영.
        scope_s = tag_display(short)[:9].ljust(9)

    # [SPEC 흡수] deprecated spec → MSG 전두부 [tag]. '-'·빈 값은 버린다.
    tag = ""
    spec_clean = str(spec or "").strip()
    if spec_clean and spec_clean != "-":
        tag = f"[{spec_clean[:24]}]"

    # 진행률 고정형: [tag] + GAUGE(bar·pct·speed) + msg — None은 구분자와 함께 제거, 폭 고정.
    # 게이지를 msg 문자열에 박아넣지 않는다 — 렌더러가 중복 조립한다.
    gauge_parts = []
    bar_s = _log_bar(bar_frac)
    if bar_s:
        gauge_parts.append(bar_s)
    pct_s = _log_pct(pct)
    if pct_s:
        gauge_parts.append(pct_s)
    speed_s = _log_speed(speed)
    if speed_s:
        gauge_parts.append(speed_s)
    gauge = " · ".join(gauge_parts)

    msg_clean = str(msg or "").rstrip("\r\n ")
    nm_clean = str(nm or "").strip()
    if nm_clean:
        text = f"{nm_clean:>14}" + (f" · {msg_clean}" if msg_clean else "")
    else:
        text = msg_clean
    head_parts = [p for p in (tag, gauge, text) if p]
    # [2026-10-09] TUI는 단일 태그 컬럼으로 축소 — stage/status는 F12/파일 전용.
    head = scope_s

    # 구분자 '│'는 폭 1칸 공백으로 치환한다(삭제 아님) — 폰트 폴백 균열 방지, 절단 예산 유지.
    fixed = head
    if not head_parts:
        return fixed
    return fixed + "   " + " · ".join(head_parts)


def format_log_line_for_event(event):
    """구조화된 LogEvent → TUI 컬럼 문자열 (뷰 전용 컬럼화 — 정규식 판정 제로).

    렌더링 책임은 View(메인로그 모듈)에 있고, LogEvent는 모델이다.
    rendered=True면 msg가 이미 표시 완성형이므로 재포맷하지 않는다.
    scope는 event.scope를 그대로 사용한다 (v3.4.0).

    [v3.13.0 BUG-26] event.is_continuation이면 STAGE/STATUS/SCOPE를 **공백으로
    치환**해 헤더를 비운다(폭 32 유지). 판정은 뷰가 하지 않는다 — 발행자가
    "이 줄은 직전 줄의 연속 facet"이라는 사실을 **선언**한다.
    """
    from minint.foundation.diagnostics.log_event import (
        LogEvent,  # lazy import (순환 참조 방지)
    )
    if not isinstance(event, LogEvent):
        return str(event)
    if event.rendered:
        return event.msg
    scope = event.scope
    # [A10] TUI 텍스트는 spans 합으로 — action이 TUI에만 보인다.
    # F12/파일 경로는 msg를 직접 쓰므로 action이 없다(자기지시문 분리).
    # [E-1b] TUI는 캡본, F12/파일은 msg 원문 — 동일 이벤트 이중 투영.
    msg = event.tui_msg or event.msg
    spans = getattr(event, "spans", None)
    if spans:
        spans_text = "".join(t for t, _r in spans)
        if spans_text:
            msg = spans_text
    line = format_log_line(
        stage=event.stage,
        status=event.status,
        scope=scope,
        msg=msg,
        spec="",
        speed=event.speed,
        pct=event.pct,
        bar_frac=event.bar_frac,
        nm=getattr(event, "nm", ""),
    )
    # [continuation 우선] TAG 블랭크를 spans 합성보다 먼저 적용한다.
    # spans가 합성 전 원문(브랜드 헤더 포함)으로 고정되면 렌더러가
    # 블랭크된 줄과 어긋나 헤더가 부활·중복된다 (YouTube 라이브 실측).
    # 블랭크는 폭을 유지하므로 게이지 위치·열폭은 그대로다.
    if getattr(event, "is_continuation", False):
        line = _blank_header(line)
    # [A-F5] 바 spans 합성 — 조립자가 아는 게이지 구간을 토큰으로.
    # ui 렌더는 문자열을 스캔하지 않고 매핑만 한다. 기존 spans 있으면 유지.
    if not getattr(event, "spans", None) and event.bar_frac is not None:
        gauge = _log_bar(event.bar_frac)
        if gauge:
            idx = line.find(gauge)
            if idx >= 0:
                # [2026-10-09] 선두 구간을 헤더(TAG+gap)와 msg 전반으로 분리 —
                # 헤더는 브랜드 역할, msg는 중립. 게이지 위치(idx)는 msg 내 상대값.
                from minint.foundation.diagnostics.log_event import (
                    TUI_COLUMN_GAP,
                    TUI_HEADER_CHARS,
                )
                head_end = TUI_HEADER_CHARS + TUI_COLUMN_GAP
                trole = tag_role(event.scope) or "value"
                event.spans = (
                    ((line[:head_end], trole),)
                    + ((line[head_end:idx], "value"),)
                    + bar_spans(event.bar_frac)
                    + ((line[idx + len(gauge):], "value"),)
                )
    return line


def _blank_header(line: str) -> str:
    """컬럼 라인 헤더를 공백으로 치환한다(폭 유지).

    is_continuation 플래그의 표현만 담당 — 판정은 발행자가 한다.
    """
    from minint.foundation.diagnostics.log_event import TUI_HEADER_CHARS

    return " " * TUI_HEADER_CHARS + line[TUI_HEADER_CHARS:]


def visibility_of(event):
    """이벤트가 TUI에 보여야 하는가 — 판정 로직의 단일 진실.

    status 문자열이 아니라 발행 플래그로 판정한다.
    """
    if getattr(event, "is_status", False):
        return True
    if getattr(event, "is_progress", False):
        return True
    if getattr(event, "is_error", False):
        return True
    # 판정 플래그가 하나라도 있으면 그 사실은 사용자가 알아야 한다.
    return any(
        getattr(event, f, False) for f in ("ready", "degraded", "rebuild")
    )


def emit_event(stage, status, scope="-", msg="", is_status=False, is_error=False,
               spans: tuple[tuple[str, str], ...] | None = None):
    """단순 이벤트 1건."""
    from minint.foundation.diagnostics.log_event import LogEvent  # lazy import
    return LogEvent(
        stage=stage, status=status, scope=scope, msg=msg,
        is_status=is_status, is_error=is_error, spans=spans,
    )


def emit_dl(status, scope="", msg="", speed="", pct=None, bar_frac=None,
            stage="DL", is_status=False, is_error=False, tui_msg=""):
    """DL 진행률/완료 이벤트."""
    from minint.foundation.diagnostics.log_event import LogEvent  # lazy import
    return LogEvent(
        stage=stage, status=status, scope=scope, msg=msg,
        speed=speed, pct=pct, bar_frac=bar_frac,
        is_status=is_status, is_error=is_error, tui_msg=tui_msg,
    )


def emit_err(msg):
    """에러 1건 — FAIL 상태, 스코프 빈칸."""
    from minint.foundation.diagnostics.log_event import (
        LogEvent,  # lazy import (순환 참조 방지)
    )
    return LogEvent(stage="DL", status="FAIL", msg=msg, is_error=True)


def emit_progress(stage, status, scope="-", msg="", speed="", pct=None,
                  bar_frac=None, is_status=False, is_error=False,
                  component_id: str | None = None, is_progress: bool = False):
    """진행률 표시 이벤트 — ANAL/DL/LIVE 단계."""
    from minint.foundation.diagnostics.log_event import (
        LogEvent,  # lazy import (순환 참조 방지)
    )
    return LogEvent(
        stage=stage, status=status, scope=scope, msg=msg,
        speed=speed, pct=pct, bar_frac=bar_frac,
        is_status=is_status, is_error=is_error,
        component_id=component_id, is_progress=is_progress,
    )


def emit_component(stage, status, scope, msg="", is_status=False, is_error=False,
                   component_id=None, is_progress=False,
                   blocking=False, ready=False, degraded=False, rebuild=False,
                   spans: tuple[tuple[str, str], ...] | None = None):
    """컴포넌트/워커 결과 — DEPS / POT / READY 등.

    component_id/is_progress는 갱신형 진행 로그(§3.7-5)의 필수 페이로드다.
    브리지(TUI/F12)가 이 두 필드로 동일 라인 제자리 덮어쓰기를 수행한다.

    [v3.13.0] blocking/ready/degraded/rebuild는 **판정 플래그**다. 발행자가
    안다는 사실을 그대로 실어 소비자에게 보낸다 — 소비자가 `status` 문자열을
    파싱해 게이트를 열거나 "준비됐다"고 말하지 않게 하는 것이 목적이다.
    """
    from minint.foundation.diagnostics.log_event import (
        LogEvent,  # lazy import (순환 참조 방지)
    )
    return LogEvent(
        stage=stage, status=status, scope=scope, msg=msg,
        is_status=is_status, is_error=is_error,
        component_id=component_id, is_progress=is_progress,
        blocking=blocking, ready=ready, degraded=degraded, rebuild=rebuild,
        spans=spans,
    )


### [v3.8.0] 오류 로그 표준 헬퍼 — 규격 포맷 준수
# 포맷: [HH:MM:SS] STAGE │ STATUS │ SCOPE │ <간결 원인> (<진행/액션>)
# MSG 최대 55자 (TUI 폭 예산), 초과 시 '…' 절단

# 허용된 원인 키워드 (TUI용 표준화)
_ERROR_CAUSES = {
    "binary incompatible": "binary incompatible",
    "all mirrors exhausted": "all mirrors exhausted",
    "checksum mismatch": "checksum mismatch",
    "permission denied": "permission denied",
    "network error": "network error",
    "not found": "not found",
    "setup failed": "setup failed",
    "build failed": "build failed",
    "port conflict": "port conflict",
    "unknown": "unknown error",
}

# 허용된 액션 키워드 (TUI용 표준화)
# [P1] taxonomy(_TUI_ACTION) 값과 일치시킨다 — 분류 요약을 표준 헬퍼에
# 태우면 액션이 살아남는다. 빠지면 spans가 아니라 detail로 빠져 액션
# 힌트가 TUI에서 사라진다.
_ERROR_ACTIONS = {
    "retry mirror (1/3)": "retry mirror (1/3)",
    "retry mirror (2/3)": "retry mirror (2/3)",
    "retry mirror (3/3)": "retry mirror (3/3)",
    "check network (F12)": "check network (F12)",
    "check folder permissions": "check folder permissions",
    "check logs (F12)": "check logs (F12)",
    "try again": "try again",
    "check URL (F12)": "check URL (F12)",
    "retry with PO token (F12)": "retry with PO token (F12)",
    "sign in (F12)": "sign in (F12)",
    "reconfigure cookies (F12)": "reconfigure cookies (F12)",
    "set up account cookies": "set up account cookies",
    "wait for next broadcast": "wait for next broadcast",
    "check availability (F12)": "check availability (F12)",
    "fix URL format": "fix URL format",
    "retry (F12)": "retry (F12)",
    "close port or retry": "close port or retry",
    "none": "",
}

# 메시지 최대 길이 (TUI 컬럼 폭 보호)
_MAX_ERR_MSG_LEN = 55

def _normalize_cause(cause: str) -> str:
    """원인 문자열을 표준 키워드로 정규화 (알려지지 않은 원인도 보존)."""
    cause_lower = cause.lower()
    for std_cause, mapped in _ERROR_CAUSES.items():
        if std_cause in cause_lower:
            return mapped
    return cause.strip() if cause else "unknown error"

def _normalize_action(action: str) -> str:
    """액션 문자열을 표준 키워드로 정규화 (표준 목록에 없으면 빈 문자열)."""
    action_lower = action.lower()
    for std_action, std_value in _ERROR_ACTIONS.items():
        if std_action.lower() in action_lower:
            return std_value
    return ""


def _sanitize(text: str) -> str:
    """로그 컬럼을 깨뜨리는 제어 문자를 공백 치환한다(삭제 아님, 절단 예산 유지)."""
    return str(text or "").replace("│", " ").replace("\n", " ").replace("\r", " ")

def _truncate_msg(msg: str, max_len: int = _MAX_ERR_MSG_LEN) -> str:
    """메시지 길이 제한 (초과 시 '…' 절단)."""
    if len(msg) <= max_len:
        return msg
    return msg[:max_len - 1] + "…"

def emit_error_standard(stage: str, scope: str, cause: str, action: str = "",
                        status: str = "FAIL", is_error: bool = True,
                        component_id: str | None = None) -> "LogEvent":
    """오류 로그 표준 헬퍼 — msg=TUI 요약, detail=F12 원문, action=spans(TUI 전용)."""
    from minint.foundation.diagnostics.log_event import LogEvent  # lazy import

    # 정규화는 은폐가 아니다 — 미매칭 action 원문은 detail로 보존한다.
    raw_action = _sanitize(action)
    action_std = _normalize_action(raw_action)
    # [핵심] 표준 키워드가 아니다 = **상세 원문**이다. 버리지 않는다.
    if not action_std and raw_action:
        detail = raw_action
        action_std = _truncate_msg(raw_action)
    else:
        detail = ""

    # 원인/액션 정규화
    cause_std = _normalize_cause(_sanitize(cause))

    # [A10] 액션 분리 — msg=cause만(F12/파일), action은 spans로 TUI에만.
    # 종전 `msg = f"{cause} → {action}"`은 F12에 "F12를 확인하라"는 자기지시문을
    # 남겼다 (LOGGING_POLICY §5.2-7). TUI 표시 문자열(spans 합)은 종전과 동일하고,
    # F12/파일(msg+detail)에서 action만 사라진다.
    cause_full = _sanitize(cause_std)
    msg = _sanitize(cause_std)
    # 길이 제한
    msg = _truncate_msg(msg)
    # [C3] 긴 원인 보존 — msg 55자 절단 시 원문은 detail로 (F12/파일).
    # action 원문이 있으면 detail은 이미 그것이고, 없으면 원인이 잘린 것이다.
    # detail이 비어 있는데 msg가 잘렸으면 F12에서 꼬리를 복원할 수 없다.
    if not detail and len(cause_full) > len(msg):
        detail = cause_full
    if action_std:
        spans: tuple[tuple[str, str], ...] | None = (
            (msg, "value"), (f" ({action_std})", "action"),
        )
    else:
        spans = None
    
    # 누락 고지는 진행 신호이므로 component_id를 이어받아 TUI 게이트를 통과시킨다.
    return LogEvent(
        stage=stage,
        status=status,
        scope=scope,
        msg=msg,
        is_error=is_error,
        component_id=component_id,
        # [P3-17] 원문 전문 — F12가 이걸로 채운다. TUI는 msg만 본다.
        detail=detail,
        # [A10] TUI 전용 액션 — F12/파일(msg+detail)에는 action이 없다.
        spans=spans,
    )


def emit_error_warn(stage: str, scope: str, cause: str, action: str = "",
                    status: str = "WARN",
                    component_id: str | None = None) -> "LogEvent":
    """WARN 레벨 표준 에러 (is_error=False, degraded=True → 주황).

    색은 verdict 플래그로 결정되므로 여기서 degraded를 세운다.
    진행 속성이 있어야 TUI 제자리 갱신된다.
    """
    ev = emit_error_standard(stage, scope, cause, action, status=status,
                             is_error=False, component_id=component_id)
    ev.degraded = True
    return ev
