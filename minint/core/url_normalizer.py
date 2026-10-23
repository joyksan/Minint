"""URL 정규화 및 플레이리스트 의도 해소 순수 함수.

[2층 구조 — 표준 우선]
- 정규화층(RFC 3986 §6): 의미를 바꾸지 않는다. scheme/host 소문자,
  호스트 한정 추적값 제거. 기능 파라미터(v/list/index/t/start)는
  보존한다 — 지우는 순간 의미 변경이다.
- 의도층(앱 규칙): 원문의 pp/index/list 조합으로 단독/목록을 해소한다.
  표준이 쿼리 순서를 정의하지 않으므로 앱이 명시 규칙으로 정한다.

[추적 vs 기능]
- 추적(제거): pp/si/start_radio/feature — 재생·공유 맥락 누수.
- 기능(보존): v/list/index/t/start.

[의도 해소 — normalize_target_url]
- list=LL/WL(사적 시스템 목록) → 보존 후 차단 (worker가 막는다,
  단독 폴백 없음 — 조용한 의미 변경이 예측을 깬다).
- v+list=RD(믹스) → v= 단독 폴백 (자동付随 믹스 전곡은 사고).
- v+index(특정 회차 지정) → 단독 (콕 집은 하나).
- v+list+pp(카드 출처) → playlist 통째 (상위 페이지에서 플리를 집음).
- v+list 맨몸(주소창 복사) → 단독 (보는 건 하나).
- list 단독(playlist?list=) → 목록 (UL/UU/RD 벌크 포함, LL/WL 제외).
"""
from __future__ import annotations

import ipaddress
import re
import urllib.parse

# 추적·맥락 파라미터 — 정규화에서 제거한다 (기능값은 유지).
_STRIP_PARAMS = ("pp", "si", "start_radio", "feature")

# 단독 폴백 시 함께 벗기는 목록 범위 — t(시작 위치)는 유지한다.
_SCOPE_PARAMS = ("list", "index", "start_radio")

# 차단 대상 사적 시스템 목록 — 단독 폴백 없이 거부한다.
_BLOCKED_LISTS = ("LL", "WL")


def _is_blocked_ip(host: str) -> bool:
    """리터럴 IP가 비공개 범위인가 — DNS 없이 판정한다 (SEC)."""
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return (
        ip.is_private or ip.is_loopback or ip.is_link_local
        or ip.is_multicast or ip.is_reserved or ip.is_unspecified
    )


def _is_youtube_host(host: str) -> bool:
    h = (host or "").lower()
    return "youtube.com" in h or h == "youtu.be" or h.endswith(".youtu.be")


def _drop_params(url: str, params) -> str:
    """지정 쿼리 키 제거 — 정규화·의도 해소 공용 하위 연산."""
    s = str(url or "").strip()
    try:
        parsed = urllib.parse.urlparse(s)
        query = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
        kept = {k: v for k, v in query.items() if k not in params}
        # 빈 list=/index= 는 의미 없는 잔재라 함께 정리한다.
        for k in ("list", "index"):
            if k in kept and not any(str(v or "").strip() for v in kept[k]):
                del kept[k]
        if len(kept) == len(query):
            return s
        new_query = urllib.parse.urlencode(kept, doseq=True)
        return urllib.parse.urlunparse(parsed._replace(query=new_query))
    except Exception:  # noqa: BLE001, S110 — 파싱 실패 시 원본 유지
        logger.debug("noqa: BLE001, S110 — 파싱 실패 시 원본 유지", exc_info=True)
        pass
    return s


def strip_playlist_context(url: str) -> str:
    """추적 파라미터 정리 — 의미 보존 정규화 (멱등).

    pp/si/start_radio/feature만 벗긴다. v/list/index/t는 기능값이라
    손대지 않는다. 의도 해소(단독/목록)는 normalize_target_url이 맡는다.
    """
    return _drop_params(url, _STRIP_PARAMS)


def has_url_param(url: str, key: str) -> bool:
    """원시 쿼리 키 존재 — 값 무관 (pp/index 등 출처·위치 신호용)."""
    try:
        query = urllib.parse.parse_qs(
            urllib.parse.urlparse(str(url or "")).query, keep_blank_values=True)
        return key in query
    except Exception:  # noqa: BLE001 — 파싱 실패 시 없음
        return False


def system_blocked_list(url: str) -> str:
    """차단 대상 사적 목록 — "LL" | "WL" | "" (대소문자 유지, 정확 일치)."""
    lst = youtube_playlist_id(url)
    return lst if lst in _BLOCKED_LISTS else ""


def is_radio_mix(url: str) -> bool:
    """자동 믹스 맥락 — list=RD… (v 동반 시 단독 폴백 대상)."""
    return youtube_playlist_id(url).startswith("RD")


def normalize_target_url(url: str) -> str:
    """원시 URL → 해소된 정규 URL (멱등 — 2회 적용해도 동일).

    - LL/WL → 추적만 정리해 반환 (차단은 worker가 맡는다).
    - v+RD → v= 단독 폴백. v+index(회차 지정) → 단독.
    - v+PL+pp(카드 출처) → playlist?list= 통째.
    - v+PL 맨몸(주소창 복사) → v= 단독.
    - list 단독 → 목록 그대로. 그 외 추적 정리만.
    """
    s = str(url or "").strip()
    if not s:
        return url
    # [G-1] 스킴 allowlist — file://·data:·javascript: 등은 여기서 거부한다.
    # 스킴 없는 문자열은 기존 동작 유지 (비교·게이트 전 입력은 UI 게이트가 담당).
    _scheme = urllib.parse.urlparse(s).scheme.lower()
    if _scheme and _scheme not in ("http", "https"):
        raise ValueError(f"unsupported URL scheme: {_scheme}")
    # [SEC] 사설호스트 거부 — SSRF(169.254.169.254 메타데이터 등) 차단.
    # DNS 조회 없이 리터럴 IP·localhost만 본다 (순수 함수 유지).
    _host = (urllib.parse.urlparse(s).hostname or "").lower()
    if _host == "localhost" or _is_blocked_ip(_host):
        raise ValueError(f"blocked host: {_host}")
    try:
        parsed = urllib.parse.urlparse(s)
        if not _is_youtube_host(parsed.netloc):
            return s
        v = youtube_video_id(s)
        lst = youtube_playlist_id(s)
        if lst in _BLOCKED_LISTS:
            return strip_playlist_context(s)
        if v:
            if lst:
                if lst.startswith("RD") or has_url_param(s, "index"):
                    return _drop_params(s, _STRIP_PARAMS + _SCOPE_PARAMS)
                if has_url_param(s, "pp"):
                    host = parsed.netloc or "www.youtube.com"
                    if host == "youtu.be":
                        host = "www.youtube.com"
                    return f"https://{host}/playlist?list={lst}"
                return _drop_params(s, _STRIP_PARAMS + _SCOPE_PARAMS)
            return strip_playlist_context(s)
        return strip_playlist_context(s)
    except Exception:  # noqa: BLE001, S110 — 파싱 실패 시 원본 유지
        logger.debug("noqa: BLE001, S110 — 파싱 실패 시 원본 유지", exc_info=True)
        pass
    return s


_ID_RES = (
    re.compile(r"[?&]v=([A-Za-z0-9_-]{11})"),
    re.compile(r"youtu\.be/([A-Za-z0-9_-]{11})"),
    re.compile(r"/(?:shorts|live|embed)/([A-Za-z0-9_-]{11})"),
)


def youtube_video_id(url: str) -> str:
    """영상 식별자 — 중복 판정·정규화 기준. 없으면 ""."""
    s = str(url or "").strip()
    if not s:
        return ""
    low = s.lower()
    if "youtube.com" not in low and "youtu.be" not in low:
        return ""
    for rx in _ID_RES:
        m = rx.search(s)
        if m:
            return m.group(1)
    return ""


def same_target(a: str, b: str) -> bool:
    """두 URL이 같은 대상인가 — 태스크 매칭 단일 출처 (C-8).

    부분 문자열 `in` 비교는 채널 홈/@foo vs 탭/@foo/videos을 오판하고,
    youtu.be/X vs watch?v=X 같은 정당한 변형은 놓쳤다 (양방향 오판 실측).
    정규화 동등 → 영상 ID 동등 순으로 판정한다. 빈값은 항상 False.
    """
    sa, sb = str(a or "").strip(), str(b or "").strip()
    if not sa or not sb:
        return False
    if sa == sb:
        return True
    try:
        if normalize_target_url(sa) == normalize_target_url(sb):
            return True
    except Exception:  # noqa: BLE001, S110 — 정규화 실패 시 ID로
        logger.debug("noqa: BLE001, S110 — 정규화 실패 시 ID로", exc_info=True)
        pass
    try:
        va, vb = youtube_video_id(sa), youtube_video_id(sb)
    except Exception:  # noqa: BLE001 — ID 실패 시 다름
        return False
    return bool(va) and va == vb


def youtube_playlist_id(url: str) -> str:
    """list= 값 — 플리 중복 판정 키 (영상 유무 무관, 대소문자 유지)."""
    s = str(url or "").strip()
    if not s:
        return ""
    try:
        query = urllib.parse.parse_qs(
            urllib.parse.urlparse(s).query, keep_blank_values=True)
        for v in query.get("list", []):
            if str(v or "").strip():
                return str(v).strip()
    except Exception:  # noqa: BLE001, S110 — 파싱 실패 시 빈값
        logger.debug("noqa: BLE001, S110 — 파싱 실패 시 빈값", exc_info=True)
        pass
    return ""


def is_playlist_url(url: str) -> bool:
    """목록 형태 판별 — list= 있고 사적(LL/WL) 아님 (형태 판정, 의도 아님).

    원시 watch+list의 의도 해소는 normalize_target_url이 먼저 맡는다.
    해소된 URL에서는 list 존재 자체가 목록 의도다.
    """
    s = str(url or "").strip()
    if not s:
        return False
    low = s.lower()
    if "youtube.com" not in low and "youtu.be" not in low:
        return False
    lst = youtube_playlist_id(s)
    if not lst or lst in _BLOCKED_LISTS:
        return False
    return True


# 채널 탭 꼬리 → 탭명. bare home(/@h·/channel/ID·/user/x)은 FEATURED.
_PAGE_TAB_TAILS = {
    "videos": "videos",
    "shorts": "shorts",
    "streams": "streams",
    "releases": "releases",
    "playlists": "playlists",
    "podcasts": "podcasts",
    "featured": "featured",
}


def page_tab_kind(url: str) -> str:
    """채널 탭 종류 — 목록 카드 KIND 표시용. 해당 없으면 ""."""
    s = str(url or "").strip()
    if not s:
        return ""
    low = s.lower()
    if "youtube.com" not in low and "youtu.be" not in low:
        return ""
    path = low.split("?", 1)[0].rstrip("/")
    tail = path.rsplit("/", 1)[-1]
    if tail in _PAGE_TAB_TAILS:
        return _PAGE_TAB_TAILS[tail]
    if "/channel/" in path or "/@" in path or "/user/" in path:
        return "featured"
    return ""


def page_identity_key(url: str) -> str:
    """페이지 중복 판정 키 — `채널|탭`. 페이지 아니면 "".

    채널 식별은 /@핸들·/channel/ID·/user/·/c/ 경로. 핸들 계열은 소문자로
    접고 (/channel/ID는 대소문자 유지), 탭 없으면 featured.
    """
    s = str(url or "").strip()
    if not s:
        return ""
    try:
        parsed = urllib.parse.urlparse(s)
        if not _is_youtube_host(parsed.netloc):
            return ""
        parts = [p for p in parsed.path.split("/") if p]
        chan = ""
        for i, p in enumerate(parts):
            low_p = p.lower()
            if low_p.startswith("@") and len(p) > 1:
                chan = "@" + p[1:].lower()
                break
            if low_p == "channel" and i + 1 < len(parts):
                chan = "channel/" + parts[i + 1]
                break
            if low_p in ("user", "c") and i + 1 < len(parts):
                chan = low_p + "/" + parts[i + 1].lower()
                break
        if not chan:
            return ""
        tab = page_tab_kind(s) or "featured"
        return f"{chan}|{tab}"
    except Exception:  # noqa: BLE001 — 파싱 실패 시 빈값
        return ""
