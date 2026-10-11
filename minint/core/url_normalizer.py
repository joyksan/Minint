"""URL 정규화 및 파라미터 정제 순수 함수."""
from __future__ import annotations

import re
import urllib.parse


def strip_playlist_context(url: str) -> str:
    """플레이리스트 파라미터 정리 — 영상+목록 공존이면 통째로 보존.

    [v4.0.1] `watch?v=<id>&list=<id>`·`youtu.be/<id>?list=`는 재생목록
    의도다 — yt-dlp 기본값도 watch+list=플레이리스트다. 목록을 벗기면
    1번째 영상으로 강등되므로 쿼리를 손대지 않는다. 분석기는
    extract_flat='in_playlist'+noplaylist=False로 목록을 전개하고,
    ENTRY에서 1개만 골라 받을 수 있으니 단독 수요도 막히지 않는다.

    list 값이 비어 있으면 무의미 파라미터로 보고 기존 규칙으로 벗긴다.
    순수 목록(`/playlist?list=`)·비유튜브는 그대로 둔다.
    """
    if not url or "list=" not in url:
        return url

    s = str(url).strip()
    try:
        parsed = urllib.parse.urlparse(s)
        host = parsed.netloc.lower()
        # youtube 계열 도메인 확인
        if not ("youtube.com" in host or host == "youtu.be" or host.endswith(".youtu.be")):
            return s

        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)

        # 목록 ID가 있으면 재생목록 의도 — 전체 보존 (index·pp 포함).
        if any(str(v or "").strip() for v in query.get("list", [])):
            return s

        is_single_video = False

        # 1. youtu.be/<video_id>
        if "youtu.be" in host:
            vid = path.strip("/")
            if vid and vid != "playlist":
                is_single_video = True
        # 2. /watch?v=<video_id>
        elif ((path.endswith("/watch") and "v" in query)
                or ("/shorts/" in path and path.strip("/").split("/")[-1])
                or ("/live/" in path and path.rstrip("/") != "/live")):
            is_single_video = True

        if is_single_video:
            # 빈 list=와 딸린 휘발성 파라미터 제거
            for param in ("list", "index", "start_radio", "pp"):
                query.pop(param, None)
            new_query = urllib.parse.urlencode(query, doseq=True)
            return urllib.parse.urlunparse(parsed._replace(query=new_query))
    except Exception:  # noqa: BLE001, S110 — URL 파싱 실패 시 원본 유지
        pass

    return s


_ID_RES = (
    re.compile(r"[?&]v=([A-Za-z0-9_-]{11})"),
    re.compile(r"youtu\.be/([A-Za-z0-9_-]{11})"),
    re.compile(r"/(?:shorts|live|embed)/([A-Za-z0-9_-]{11})"),
)


def is_playlist_url(url: str) -> bool:
    """목록 URL 판별 — 카드 [fmt] 분기용 (순수 판정, 파싱 아님).

    youtube `/playlist?list=` 또는 값 있는 list= 동반 URL.
    """
    s = str(url or "").strip()
    if not s:
        return False
    low = s.lower()
    if "youtube.com" not in low and "youtu.be" not in low:
        return False
    if "playlist?list=" in low:
        return True
    return bool(re.search(r"[?&]list=[^&]", s))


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


def youtube_video_id(url: str) -> str:
    """Video ID for display only (no decision use)."""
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
