"""URL 정규화 및 파라미터 정제 순수 함수.

[실무 규칙 — 사용자 확정]
- 영상 ID가 있으면 단독 영상이다. `watch?v=X&list=...`·`youtu.be/X?list=...`의
  list/index/pp/si는 맥락·추적일 뿐이며 목록 의도가 아니다. 정규화하면
  목록 파라미터를 벗긴다 (t=시작 위치는 유지).
- 목록은 영상 ID가 없을 때만: `playlist?list=`·채널 탭·기타 list= 동반.
- 중복 판정 키: 영상=video id, 목록=playlist id(list 값), 페이지=채널|탭.
"""
from __future__ import annotations

import re
import urllib.parse

# 목록·추적 맥락 파라미터 — 영상 URL에서 제거한다 (t=시작 위치는 유지).
_STRIP_PARAMS = ("list", "index", "pp", "si", "start_radio", "feature")


def _is_youtube_host(host: str) -> bool:
    h = (host or "").lower()
    return "youtube.com" in h or h == "youtu.be" or h.endswith(".youtu.be")


def strip_playlist_context(url: str) -> str:
    """영상 URL의 목록·추적 파라미터 정리 — 표준 정규화.

    영상 ID가 있으면 list/index/pp/si/start_radio/feature를 벗긴다.
    목록·페이지·비유튜브·파싱 실패는 원문 유지.
    """
    s = str(url or "").strip()
    if not s:
        return url
    try:
        parsed = urllib.parse.urlparse(s)
        if not _is_youtube_host(parsed.netloc):
            return s
        if not youtube_video_id(s):
            return s
        query = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
        stripped = {k: v for k, v in query.items() if k not in _STRIP_PARAMS}
        if len(stripped) == len(query):
            return s
        new_query = urllib.parse.urlencode(stripped, doseq=True)
        return urllib.parse.urlunparse(parsed._replace(query=new_query))
    except Exception:  # noqa: BLE001, S110 — URL 파싱 실패 시 원본 유지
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
        pass
    return ""


def is_playlist_url(url: str) -> bool:
    """목록 URL 판별 — list= 있고 영상 ID 없음 (순수 판정, 파싱 아님).

    `watch?v+list`·`youtu.be+list`는 단독 영상이므로 False다.
    """
    s = str(url or "").strip()
    if not s:
        return False
    low = s.lower()
    if "youtube.com" not in low and "youtu.be" not in low:
        return False
    if not youtube_playlist_id(s):
        return False
    return not youtube_video_id(s)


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
