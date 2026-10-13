### content_type.py - 콘텐츠 종류 판정 (VOD/Live/Clip/Shorts/Playlist 등)
import re

from minint.foundation.site_detector import resolve_site

# [v3.13.0 BUG-18] YouTube 라이브 상태 값 (실측 기록).
#   is_live / is_upcoming → 진행 중, was_live → 끝난 라이브의 다시보기.
# [T-7] 판정은 아래에서 직접 열거한다 (진행/종료 분리).

# [v3.13.0] YouTube 채널 탭 경로 — yt-dlp는 채널 URL을 탭 단위로 확장해
# webpage_url에 '/videos' '/streams' '/playlists' 를 붙인다(실측 확인).
# 플레이리스트 URL은 이 탭 경로가 없다.
_YT_CHANNEL_TABS = ("/videos", "/streams", "/playlists", "/shorts", "/featured")


def detect_content_type(url, info=None):
    """콘텐츠 종류 판정.

    chzzk      → clip / vod / live / chzzk
    youtube url → playlist / live / video
    youtube live/기타 스트림 → live
    info(dict)에 is_live 가 있으면 live 우선.
    """
    if not url:
        return "video"
    u = str(url).lower()

    if resolve_site(u) == "chzzk":
        if re.search(r"clips?/", u):
            return "clip"
        if re.search(r"video/\d+", u):
            return "vod"
        if "/live/" in u:
            return "live"
        return "chzzk"

    if (
        info
        and isinstance(info, dict)
        and not info.get("is_playlist")
    ):
        # [T-23] 생사 판정은 정규화에 위임 — 원시 is_live 직접 독해 금지.
        try:
            from minint.foundation.site_detector import resolve_live_state

            if resolve_live_state(info) == "live":
                return "live"
        except Exception:  # noqa: BLE001 — 판정 실패 시 하위 폴백
            if info.get("is_live"):
                return "live"

    if "youtube.com/playlist" in u or "playlist?list=" in u:
        return "playlist"
    # [B8/C-F11] 채널 판정을 1차에 통합 — 호출부의 2차 URL 재검사 폐지.
    if "/@" in u or "/channel/" in u or "/c/" in u or "/user/" in u:
        return "channel"
    if (
        "youtu.be" in u
        or "youtube.com/watch" in u
        or "youtube.com/shorts" in u
        or "youtube.com/live" in u
    ):
        if info and isinstance(info, dict) and info.get("is_live"):
            return "live"
        return "video"

    if "twitch.tv" in u or "sooplive.co.kr" in u or "afreecatv.com" in u:
        return "stream"

    return "video"


def _yt_is_channel(info: dict) -> bool:
    """채널 페이지인지 판별한다 (정규식 금지 — yt-dlp 플래그만 사용)."""
    ident = str(info.get("id") or "").strip()
    channel_id = str(info.get("channel_id") or "").strip()
    if ident and channel_id and ident == channel_id:
        return True
    # 채널 핸들이 있으면 채널이다(재생목록은 uploader_id가 None이다)
    return bool(str(info.get("uploader_id") or "").strip())


def _yt_kind_from_info(info: dict) -> str | None:
    """YouTube 메타데이터에서 콘텐츠 종류를 판정한다 (URL 경로는 무시).

    [T-23] 생사 판정은 정규화 단일 출처에 위임한다 — 원시 플래그를
    여기서 다시 읽지 않는다. 종료 표기는 증거 비트로만 (`was_live`),
    `over` 뭉뚱그림(not_live 포함)으로는 STREAMED를 매기지 않는다.
    """
    from minint.foundation.site_detector import resolve_live_state

    try:
        _live = resolve_live_state(info)
    except Exception:  # noqa: BLE001 — 판정 실패 시 하위 폴백
        _live = "unknown"
    # 1. 라이브 소거 (가장 강한 플래그)
    if _live == "live":
        return "live"
    # 예정은 VOD로 뭉뚱그리지 않는다 — 받을 수 없는 걸 받을 것처럼 말하면 안 된다.
    if _live == "upcoming":
        return "upcoming"
    # [T-7] 종료 live는 아카이브 — LIVE 표기 금지, 폴백도 없음.
    # 라우팅(ContentKind 별개)은 VOD로 가고, 표기는 STREAMED로 남는다.
    try:
        from minint.foundation.site_detector import was_ever_live

        _was = was_ever_live(info)
    except Exception:  # noqa: BLE001 — 판정 실패 시 미표식
        _was = False
    if _was:
        return "streamed"

    # 2. 재생목록/채널 소거 — _type이 playlist로 뭉쳐 있어 탭 경로로 분리
    itype = str(info.get("_type") or "").strip().lower()
    if itype == "playlist" or info.get("is_playlist"):
        if _yt_is_channel(info):
            return "channel"
        return "playlist"

    # 3. media_type — yt-dlp가 준 명시적 콘텐츠 종류 (SSOT)
    media_type = str(info.get("media_type") or "").strip().lower()
    if media_type:
        if media_type == "short":
            return "shorts"
        if media_type in ("video", "vod", "movie", "music_video"):
            return "vod"
        # 알 수 없는 값은 판단 근거로 삼지 않고 폴백에 맡긴다

    # 4. 판정 근거 없음
    return None


def detect_log_content_kind(url: str, info: dict | None = None) -> str:
    """분석/다운로드 로깅용 콘텐츠 종류 판별 (shorts, clip, vod, live, playlist, channel 등)."""
    if not url:
        return "video"
    u = str(url).lower().strip()

    # 치지직 — 커스텀 경로(chzzk_api)로 직접 처리하므로 메타데이터 불필요
    if resolve_site(u) == "chzzk":
        if re.search(r"clips?/", u):
            return "clip"
        if re.search(r"video/\d+", u):
            return "vod"
        if "/live/" in u:
            return "live"
        return "chzzk"

    if info and isinstance(info, dict):
        # [BUG-18] YouTube: 메타데이터 우선 (URL 경로는 무시)
        if "youtube.com" in u or "youtu.be" in u:
            kind = _yt_kind_from_info(info)
            if kind:
                return kind
        if info.get("is_live"):
            return "live"

    if "twitch.tv" in u or "sooplive.co.kr" in u or "afreecatv.com" in u:
        return "live"

    return "video"


def _media_kind_for_display(url: str, info: dict, data: dict) -> str:
    """ANAL 마감 줄(scope=AVAIL)에 찍을 미디어 종류 표기 (SSOT 위임).

    [v3.13.0] yt-dlp가 준 media_type/is_live 플래그를 **처음으로 화면에** 노출한다.
    예전엔 이 정보가 classification(다운로드 라우팅)에만 쓰이고 로그는
    'analyzing...' + '[public]'뿐이었다. 판정 로직을 또 만들지 않고
    detect_log_content_kind()에 info를 넘겨 **기존 SSOT를 그대로 재사용**한다.

    [왜 종료 줄에서만 가능한가]
    run_analysis()은 추출 **직전**에 'analyzing...'을 찍으므로 이 시점에 info는
    없다. 판별은 extract_info()가 끝난 뒤에야 확정된다.

    [표기 규칙] 화면 폭을 아끼고 또렷하게:
      playlist/channel → 개수를 첫 줄에 이미 보여주므로 여기선 생략
      vod/shorts/live/clip → 그대로 (사용자가 아는 단어)
    """
    kind = detect_log_content_kind(url, info)
    if kind in ("playlist", "channel"):
        return ""          # 첫 줄에 " (43 playlists)" 로 이미 표현된다
    if kind == "video":
        # [폴백 없음] 판별 근거가 없으면 'video'는 없는 정보를 지어내는 값이다
        # (dl_platform "폴백 없음" 계약). 영역을 넓혀 아는 단어만 남긴다.
        return "vod" if not data.get("is_playlist") else ""
    return kind
