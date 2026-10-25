"""log_render — 줄 색·세그먼트 헬퍼 (W-15).

행 렌더는 `log_rows.entry_to_rows`가 소유한다. 여기는 발행된 역할을
색으로 투영하고 문자열을 분절하는 순수 함수만 둔다.
"""
from __future__ import annotations

from minint.foundation.diagnostics.log_event import TUI_HEADER_CHARS
from minint.ui.theme import (
    LOG_COLOR_ACCENT,
    LOG_COLOR_BAR_EMPTY,
    LOG_COLOR_BAR_FILLED,
    LOG_COLOR_BAR_HEAD,
    LOG_COLOR_CARD_ACCENT,
    LOG_COLOR_CARD_DIM,
    LOG_COLOR_CARD_LEAD,
    LOG_COLOR_CARD_RES,
    LOG_COLOR_CARD_SUBTLE,
    LOG_COLOR_CHECK,
    LOG_COLOR_ERROR,
    LOG_COLOR_FORMAT_ID,
    LOG_COLOR_INFO,
    LOG_COLOR_KIND_AUDIOONLY,
    LOG_COLOR_KIND_LIST,
    LOG_COLOR_KIND_LIVE,
    LOG_COLOR_KIND_PLAYLIST,
    LOG_COLOR_KIND_SHORTS,
    LOG_COLOR_KIND_STREAMED,
    LOG_COLOR_STRUCT,
    LOG_COLOR_TAG_BILI,
    LOG_COLOR_TAG_CHZZK,
    LOG_COLOR_TAG_NAVER,
    LOG_COLOR_TAG_SOOP,
    LOG_COLOR_TAG_TIKTOK,
    LOG_COLOR_TAG_TWITCH,
    LOG_COLOR_TAG_YOUTUBE,
    LOG_COLOR_VALUE,
    LOG_COLOR_WARN,
)


def _dim_hex(hex_color: str, factor: float = 0.5) -> str:
    """동일 hue 톤다운 — 배경 쪽으로 factor만큼 당긴다.

    미체크행 비활성화용. 새 역할 상수를 늘리는 대신 `_dim` 접미사로
    일반화한다. factor 0.5: 흰색→#7B7C7D 가독 유지.
    """
    from minint.ui.theme import BG_CONSOLE

    def _ch(h: str) -> int:
        return int(h, 16)

    r, g, b = _ch(hex_color[1:3]), _ch(hex_color[3:5]), _ch(hex_color[5:7])
    br, bg, bb = _ch(BG_CONSOLE[1:3]), _ch(BG_CONSOLE[3:5]), _ch(BG_CONSOLE[5:7])
    m = lambda c, base: round(base + (c - base) * factor)
    return f"#{m(r, br):02x}{m(g, bg):02x}{m(b, bb):02x}"


def _role_color(role: str) -> str:
    """spans 역할 → 색 매핑 단일 진실 (B5, E4 확장 + 2026-10-09 태그).

    렌더는 의미를 추론하지 않는다 — 역할별 매핑만 투영한다.
    E4 카드 역할: `accent`(불릿·해상도) · `dim`(코덱·BR) · `subtle`(상태).
    `*_dim` 접미사는 동일 hue 톤다운 (미체크행 비활성화용).
    """
    _ROLE_COLORS = {
        "value": LOG_COLOR_VALUE,
        "info": LOG_COLOR_INFO,
        "format_id": LOG_COLOR_FORMAT_ID,
        "check": LOG_COLOR_CHECK,
        "accent": LOG_COLOR_CARD_ACCENT,
        "lead": LOG_COLOR_CARD_LEAD,
        "res": LOG_COLOR_CARD_RES,
        "kind_list": LOG_COLOR_KIND_LIST,
        "dim": LOG_COLOR_CARD_DIM,
        "subtle": LOG_COLOR_CARD_SUBTLE,
        "kind_shorts": LOG_COLOR_KIND_SHORTS,
        "kind_live": LOG_COLOR_KIND_LIVE,
        "kind_streamed": LOG_COLOR_KIND_STREAMED,
        "kind_playlist": LOG_COLOR_KIND_PLAYLIST,
        # [A-1] 오디오 전용 모드 — RES 슬롯 한정 (흰 본문 인접 금지).
        "kind_audioonly": LOG_COLOR_KIND_AUDIOONLY,
        "pick_sel": LOG_COLOR_ACCENT,
        "bar_filled": LOG_COLOR_BAR_FILLED,
        "bar_head": LOG_COLOR_BAR_HEAD,
        "bar_empty": LOG_COLOR_BAR_EMPTY,
        # [2026-10-09] TUI 태그 브랜드 역할 — 태그 토큰에만.
        "tag_youtube": LOG_COLOR_TAG_YOUTUBE,
        "tag_chzzk": LOG_COLOR_TAG_CHZZK,
        "tag_twitch": LOG_COLOR_TAG_TWITCH,
        "tag_tiktok": LOG_COLOR_TAG_TIKTOK,
        "tag_naver": LOG_COLOR_TAG_NAVER,
        "tag_soop": LOG_COLOR_TAG_SOOP,
        "tag_bili": LOG_COLOR_TAG_BILI,
        # [2026-10-09] spans 경로 에러 리매핑용 — msg부는 빨강으로.
        "error": LOG_COLOR_ERROR,
        "warn": LOG_COLOR_WARN,
    }
    if role.endswith("_dim"):
        base = _ROLE_COLORS.get(role[:-4])
        if base is not None:
            return _dim_hex(base)
    return _ROLE_COLORS.get(role, LOG_COLOR_VALUE)


def _spans_to_segments(spans):
    """발행 시점 확정 토큰 → 색 매핑 (B5, E4 확장).

    렌더는 의미를 추론하지 않는다 — 역할별 매핑만 투영한다.
    E4 카드 역할: `accent`(불릿·해상도) · `dim`(코덱·BR) · `subtle`(상태).
    `*_dim` 접미사는 동일 hue 톤다운 (미체크행 비활성화용).
    """
    return [(text, _role_color(role)) for text, role in spans if text]



def _line_segments(line, is_error, is_status=False, verdict=None, spans=None):
    """간결 로그 한 줄의 색 위계 — 구조는 딤, 값은 화이트, 상태만 액센트.

    [2026-10-09] spans가 있으면 태그 역할은 유지하고 나머지를 verdict로 덮는다 —
    에러줄도 브랜드 태그는 살리고 msg만 빨강으로 (어디서 났는지 즉시 식별).
    복구줄(degraded/rebuild)은 전행 주황이 덮어쓴다.
    """
    v = verdict or {}
    err = bool(is_error or v.get("is_error") or v.get("blocking"))
    if spans is not None:
        if err:
            out = []
            for text, role in spans:
                if not text:
                    continue
                if str(role).startswith("tag_"):
                    out.append((text, _role_color(role)))
                else:
                    out.append((text, LOG_COLOR_ERROR))
            return out
        if v.get("degraded") or v.get("rebuild"):
            return [(line, LOG_COLOR_WARN)]
        return _spans_to_segments(spans)
    # [v3.13.0] 컬럼 라인 판정을 " │ " → 헤더 고정폭으로 바꿨다(BUG-7).
    # '│'를 공백으로 치환하면서 그 문자열이 사라졌기 때문이다. 헤더는
    # TUI_HEADER_CHARS(21) 폭이라 길이만으로 판정할 수 있다.
    if len(line) > TUI_HEADER_CHARS:
        # [B5] 스펙 줄 ID 강조는 spans 매핑(위 분기)이 소유한다. spans 없이
        # 여기 오면 문자열을 뜯지 않고 중립색으로 둔다(§12-48).
        return _log_line_segments(line, verdict)
    if is_status:
        return [(line, LOG_COLOR_INFO)]
    # [R4] `[v]` 분기 삭제 — 발행자 0건 (grep 실측). 죽은 색 규칙이
    # 새 `[v...` 문자열을 잘못 칠하던 여지를 제거한다.
    if line.startswith(("[+]", "[~]")):
        return [(line, LOG_COLOR_INFO)]
    # [v3.13.0] '✔ ' 규칙 제거 — ✔ 이모지는 Apple Color Emoji로 폴백해
    # 12px TUI 폰트에서 검정으로 뭉개져 보였고(사용자 보고), 이모지가
    # 유발하는 행 높이 부풀림(BUG-7)의 원인 중 하나였다. 발행 측에서 제거.
    if line[:2] in (" ├", " └"):
        head, sep, tail = line.partition(": ")
        if sep:
            return [(head + sep, LOG_COLOR_STRUCT), (tail, LOG_COLOR_VALUE)]
        return [(line[:2], LOG_COLOR_STRUCT), (line[2:], LOG_COLOR_VALUE)]
    if line[:2] in (" │", "  "):
        # 줄기/들여쓰기 2칸만 딤 — 나머지는 전부 값(화이트)
        return [(line[:2], LOG_COLOR_STRUCT), (line[2:], LOG_COLOR_VALUE)]
    return [(line, LOG_COLOR_VALUE)]


def _log_line_segments(line, verdict=None):
    """컬럼 로그 라인의 색상 — 전면 화이트 롤백 (에러/경고만 유지).

    [v3.13.0] **판정은 verdict(발행 플래그)만 본다. 문자열 폴백 제거.**
    종전엔 `status == "FAIL"` / `in ("WARN","ABORT")`를 여기서 파싱했는데,
    그건 완성된 출력 문자열에서 판정을 되읽는 것이라 §12-48이 금지한
    패턴이다 — 표기를 조금만 바꿔도 색이 조용히 틀어진다.

    [_status_field() 삭제] STATUS 슬롯([8:13])을 잘라 태그를 읽던 함수가
    함께 제거됐다. 그 슬롯 자체는 계약이다 — TuiGridOverlay가 그 x좌표에
    세로줄을 그린다. **위치 계약은 남기고, 거기서 값을 읽어 판정하던 것만 없앴다.**
    [E-3] 렌더 클램프도 삭제 — 초과분은 발행점 캡(E-1)이 자른다.

    [verdict가 None인 경우] 판정 정보가 이 지점에 오기 전(경량 문자열 경로)
    이다. 그때는 **중립 색으로 두고 태그 문자열로 색을 추정하지 않는다.**
    추정은 "표기가 곧 사실"이라는 가정이고, 바로 그 가정 때문에 F12에
    `build needed`와 `Environment ready`가 연달아 찍혔다.
    """
    v = verdict or {}
    tag = v.get("tag")
    tag_color = _role_color(tag) if tag else LOG_COLOR_VALUE
    head, rest = line[:TUI_HEADER_CHARS], line[TUI_HEADER_CHARS:]
    if v.get("is_error") or v.get("blocking"):
        # [2026-10-09] 에러줄도 브랜드 태그는 유지, msg만 빨강.
        return [(head, tag_color), (rest, LOG_COLOR_ERROR)]
    if v.get("degraded") or v.get("rebuild"):
        return [(line, LOG_COLOR_WARN)]

    # [A-F5] 바 글리프 스캔 폐지 — 바 줄은 spans(bar_*)로 온다.
    # spans 없으면 중립색 (파일명 글리프 오착색 원천 차단).
    if tag:
        return [(head, tag_color), (rest, LOG_COLOR_VALUE)]
    return [(line, LOG_COLOR_VALUE)]
