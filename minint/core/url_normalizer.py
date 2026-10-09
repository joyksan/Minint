"""URL 정규화 및 파라미터 정제 순수 함수."""
from __future__ import annotations

import re
import urllib.parse


def strip_playlist_context(url: str) -> str:
    """단독 영상 URL에 부가된 플레이리스트 파라미터(&list=, &index= 등) 제거.

    유튜브에서 재생목록 감상 중 '동영상 URL 복사'를 하면
    `https://youtu.be/<id>?list=PL...` 또는 `watch?v=<id>&list=PL...` 형태로
    재생목록 컨텍스트 파라미터가 첨부된다.
    사용자의 의도는 단독 영상(이 노래)이므로, 비디오 ID가 명확히 존재하는 URL에서는
    플레이리스트 파라미터를 제거하여 단일 영상으로 분석/다운로드되게 한다.
    순수 플레이리스트 URL(`/playlist?list=...`)은 보존된다.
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

        is_single_video = False

        # 1. youtu.be/<video_id>
        if "youtu.be" in host:
            vid = path.strip("/")
            if vid and vid != "playlist":
                is_single_video = True
        # 2. /watch?v=<video_id>
        elif path.endswith("/watch") and "v" in query or "/shorts/" in path and path.strip("/").split("/")[-1] or "/live/" in path and path.rstrip("/") != "/live":
            is_single_video = True

        if is_single_video:
            # list, index, start_radio, pp 파라미터 제거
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


def youtube_video_id(url: str) -> str:
    """유튜브 영상 ID 추출 — 결론·진행줄 `[id]` 접두용. 아니면 "".

    단독 표시용이다 — 판정에 쓰지 않고 ID 토큰 표시에만 쓴다.
    플레이리스트·채널 URL에는 영상 ID가 없어 ""가 나온다.
    """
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

