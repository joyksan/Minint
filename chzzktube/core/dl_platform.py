##### dl_platform.py - 다운로더 플랫폼/콘텐츠 타입 감별
"""플랫폼(youtube/chzzk/twitch 등)과 콘텐츠 타입을 판정한다.

[v3.13.0 BUG-20/22 — SSOT 원칙]
플랫폼과 콘텐츠 종류의 진실은 **추출기가 준 플래그**다:
  - 플랫폼    : info['extractor_key']  (예: 'Youtube', 'chzzk:live')
  - 콘텐츠 종류: media_type / live_status / _type / clip_id
URL 문자열 파싱은 플래그가 없을 때(추출 전)만의 폴백이다.

표준 라이브러리 `platform`과의 이름 충돌을 피하기 위해 `dl_platform`으로
명명 — downloader.target_downloader / AnalyzeWorker 공용.

플랫폼 축약기호는 media.platform_short()를 사용한다.
"""
import re

# [v3.13.0 BUG-22] 도메인 → extractor 키 매핑.
#
# 이 테이블은 **표시가 아니라 폴백**이다. info['extractor_key']가 있으면
# 그 값을 그대로 쓰고, 없을 때(추출 전 로그)만 여기서 추정한다.
#
# [왜 extractor_key 이름을 그대로 쓰지 않는가]
# yt-dlp는 extractor_key에 **서브 타입**을 붙인다(실측):
#   chzzk.naver.com/live/… → 'chzzk:live'
#   chzzk.naver.com/video/… → 'chzzk:vod'
#   youtube.com/… (4종 도메인) → 'Youtube'
# media.platform_short()는 extractor 이름→약어 변환기로, 접두어만 봐도
# 안정적으로 매칭되므로 여기서도 접두어 기준으로 값을 둔다.
_DOMAIN_EXTRACTORS = [
    # (도메인 패턴, extractor 이름)
    ("chzzk.naver.com", "chzzk"),
    ("twitch.tv", "twitch"),
    ("sooplive.co.kr", "sooplive"),
    ("soop.co.kr", "sooplive"),
    ("afreecatv.com", "afreecatv"),
    ("youtube.com", "youtube"),      # music./nocookie. 포함
    ("youtu.be", "youtube"),
    ("instagram.com", "instagram"),
    ("tiktok.com", "tiktok"),
    ("facebook.com", "facebook"),
    ("fb.watch", "facebook"),
    ("twitter.com", "twitter"),
    ("x.com", "twitter"),
    ("bilibili.com", "bilibili"),
    ("b23.tv", "bilibili"),
    ("dailymotion.com", "dailymotion"),
    ("vimeo.com", "vimeo"),
    ("soundcloud.com", "soundcloud"),
    ("rumble.com", "rumble"),
    ("odysee.com", "odysee"),
    ("naver.com", "naver"),
    ("kakao.com", "kakao"),
    # 한국 커뮤니티 (yt-dlp 미지원 — 컬렉터로만 사용)
    ("fmkorea.com", "fmkorea"),
    ("theqoo.net", "theqoo"),
    ("clien.net", "clien"),
    ("dcinside.com", "dcinside"),
]


def platform_of_ctx(ctx) -> str:
    """DownloadContext에서 플랫폼 추출기명을 얻는다 (extractor_key 우선).

    [v3.13.0 BUG-20] 파이프라인 로그(runner)의 scope를 매번
    _dl_platform(url)만으로 붙이면 URL 도메인 테이블에 의존하게 된다.
    ctx에는 이미 분류된 ClassifiedTarget(current_item)이 있고, 그 metadata
    에 yt-dlp가 준 extractor_key가 들어 있다. 그 값을 쓰면 URL 재파싱이
    사라진다.

    현재 항목이 아직 없을 때(분류 전)만 URL로 폴백한다.
    """
    from chzzktube.core.dl_platform import _dl_platform

    item = getattr(ctx, "current_item", None)
    if item is not None:
        md = getattr(item, "metadata", None) or {}
        url = getattr(item, "url", None) or getattr(ctx, "current_url", "") or ""
        return _dl_platform(url, md)
    return _dl_platform(getattr(ctx, "current_url", "") or "")


def _dl_platform(url, info=None):
    """플랫폼 추출기명을 반환한다.

    [v3.13.0 BUG-20] info(메타데이터)가 있으면 **extractor_key를 그대로 쓴다.**
    yt-dlp는 이미 URL에서 플랫폼을 판별했으므로 우리가 도메인 문자열을
    다시 파싱해 맞추는 것은 중복이자 오류 원인이 된다.

    [실측 — yt-dlp, 2026-09-28]
        youtube.com/watch?v=…          → extractor_key='Youtube'
        youtu.be/…                     → extractor_key='Youtube'
        music.youtube.com/watch?v=…    → extractor_key='Youtube'
        youtube-nocookie.com/embed/…   → extractor_key='Youtube'
        chzzk.naver.com/live/…         → [chzzk:live] extractor
        twitch.tv/videos/…             → [twitch:vod] extractor

    4종 YouTube URL이 모두 하나의 extractor로 수렴하므로, 도메인 테이블은
    이 단계를 대체할 뿐 정확한 정보를 더하지 못한다.

    info가 없을 때(추출 전 로그)만 도메인 테이블로 추정한다 — 이때는
    판정 근거가 URL밖에 없으므로 근거 없는 지어내기를 하지 않고
    "youtube"로 둔다(yt-dlp 범용 처리).
    """
    if not url:
        return "youtube"
    if info and isinstance(info, dict):
        key = str(info.get("extractor_key") or info.get("ie_key") or "").strip()
        if key:
            return key
    u = str(url).lower()
    for pattern, extractor in _DOMAIN_EXTRACTORS:
        if pattern in u:
            return extractor
    return "youtube"  # 폴백: yt-dlp가 자동 감지


def _short_platform(p):
    """플랫폼 문자열을 TUI 컬럼 폭에 맞게 축약 (media.platform_short 위임)."""
    if not p or p == "-":
        return "-"
    try:
        from chzzktube.core.media_model import platform_short
        return platform_short(p)
    except ImportError:
        return str(p)[:8]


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

    if "chzzk.naver.com" in u:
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
        and info.get("is_live")
        and not info.get("is_playlist")
    ):
        return "live"

    if "youtube.com/playlist" in u or "playlist?list=" in u:
        return "playlist"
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


# [v3.13.0 BUG-18] YouTube 라이브 상태 값.
# [실측] 종료된 라이브 VOD는 live_status='was_live' / was_live=True 로 구분된다.
#   is_live / is_upcoming → 진행 중, was_live → 끝난 라이브의 다시보기.
_YT_LIVE_STATUS = {"is_live", "is_upcoming", "was_live"}


# [v3.13.0] YouTube 채널 탭 경로 — yt-dlp는 채널 URL을 탭 단위로 확장해
# webpage_url에 '/videos' '/streams' '/playlists' 를 붙인다(실측 확인).
# 플레이리스트 URL은 이 탭 경로가 없다.
_YT_CHANNEL_TABS = ("/videos", "/streams", "/playlists", "/shorts", "/featured")


def _yt_is_channel(info: dict) -> bool:
    """채널 페이지인지 판별한다 (정규식 금지 — yt-dlp 플래그만 사용).

    [v3.13.0 BUG-23] 이전엔 webpage_url의 탭 경로('/videos' '/shorts' …)를
    정규식으로 찾았다. 15링크 전수 실측에서 이 방식이 실패했다:
        /@nbuna/releases  → 탭 목록에 없어 playlist로 오판
        /channel/UCRIg…   → 탭 경로가 아예 없어 playlist로 오판
    탭 경로를 다 적어도 다음 탭에서 깨진다. 정규식 자체가 틀린 접근이다.

    [正解 — 플래그 비교 1회] yt-dlp는 채널과 재생목록을 구분해서 준다.
      채널 탭  : id='UCRIgIJQWuBJ0Cv_VlU3USNA', channel_id='UCRIgIJQWuBJ0Cv_VlU3USNA'
      재생목록  : id='PLUQKJP1sVuNPMJad6pUdbjp2vvU2hGIAp',
                  channel_id='UCRIgIJQWuBJ0Cv_VlU3USNA'
    → id == channel_id 면 그 자체가 채널 페이지다.
    (보조 신호로 uploader_id가 '@핸들' 형태인 것도 채널임을 알려준다 —
     재생목록은 uploader_id=None이다. 실측 확인.)

    [왜 이것이 SSOT인가] 판정에 URL 문자열이 전혀 개입하지 않는다.
    """
    ident = str(info.get("id") or "").strip()
    channel_id = str(info.get("channel_id") or "").strip()
    if ident and channel_id and ident == channel_id:
        return True
    # 채널 핸들이 있으면 채널이다(재생목록은 uploader_id가 None이다)
    if str(info.get("uploader_id") or "").strip():
        return True
    return False


def _yt_kind_from_info(info: dict) -> str | None:
    """YouTube 메타데이터에서 콘텐츠 종류를 판정한다 (URL 경로는 무시).

    [v3.13.0 BUG-18] YouTube URL의 **경로는 실체를 뜻하지 않는다.**

    [실측 — yt-dlp, 2026-09-28, 6개 URL 전수 대조]
      https://www.youtube.com/watch?v=dQw4w9WgXcQ
          media_type='video'   is_live=False  → vod
      https://www.youtube.com/shorts/VTeAYp_ZeZ8
          media_type='short'   is_live=False  → shorts
      https://www.youtube.com/watch?v=VTeAYp_ZeZ8      ← 경로가 watch인데도
          media_type='short'   is_live=False  → shorts
      https://www.youtube.com/playlist?list=PLGPghxyurUFI
          _type='playlist'     playlist_count=57       → playlist
      https://www.youtube.com/@YouTube
          _type='playlist'     webpage_url=.../@YouTube/videos → channel
      https://www.youtube.com/c/YouTube
          _type='playlist'     webpage_url=.../c/YouTube/videos → channel

    어떤 경로로 들어와도 플래그가 실체를 말해준다. URL 정규화식은 필요 없다.

    [판정 — 소거법] 근거의 존재로 판정한다(threshold 금지)
      1. 라이브 플래그 → live        (is_live / was_live / live_status)
      2. _type='playlist' → 채널/재생목록 (webpage_url 탭 경로로 분리)
      3. media_type → shorts / vod
      4. 판정 근거가 하나도 없으면 None → 호출측이 URL 경로로 폴백

    duration(180초 같은 임계값)은 쓰지 않는다. 그건 YouTube 정책이지
    yt-dlp의 판정 근거가 아니며, 정책 변경·특수 케이스로 깨진다.
    """
    # 1. 라이브 소거 (가장 강한 플래그)
    if info.get("is_live"):
        return "live"
    if info.get("was_live"):
        return "live"
    ls = str(info.get("live_status") or "").strip().lower()
    if ls in _YT_LIVE_STATUS:
        return "live"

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
    """분석/다운로드 로깅용 콘텐츠 종류 판별 (shorts, clip, vod, live, playlist, channel 등).

    [v3.13.0 BUG-18] YouTube는 info(메타데이터)가 있으면 그것을 따른다.
    URL 경로는 판정 근거가 아니다 — /shorts/ 경로로 VOD를 열 수 있고
    /watch/ 경로로 Shorts를 열 수 있다(YouTube의 video id 수렴 성질).
    """
    if not url:
        return "video"
    u = str(url).lower().strip()

    # 치지직 — 커스텀 경로(chzzk_api)로 직접 처리하므로 메타데이터 불필요
    if "chzzk.naver.com" in u:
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

    # ── 폴백 없음 ──
    #
    # [v3.13.0 BUG-18/19] YouTube URL 정규식 폴백을 전부 제거했다.
    # 근거는 실측이다 — YouTube는 어떤 경로로 들어와도 video id로 수렴한다:
    #   /shorts/dQw4w9WgXcQ → 213초 VOD (media_type='video')
    #   /watch?v=VTeAYp_ZeZ8 → 실제 Shorts (media_type='short')
    # 따라서 경로 문자열은 실체를 말하지 않는다. info가 없는 상태에서
    # "shorts"나 "vod"를 추정해 찍는 것은 **없는 정보를 지어내는 것**이며,
    # classifier.py:100의 "[폴백 없음]" 계약과 정면으로 충돌한다.
    #
    # 판정 근거가 없을 때의 기본값은 "알 수 없음"이다. 호출측(로그)이
    # 이를 감당할 수 없다면 분석 완료 로그의 확정 라인을 본다 — 거긴
    # info가 실려 판정이 정확하다.

    if "twitch.tv" in u or "sooplive.co.kr" in u or "afreecatv.com" in u:
        return "live"

    return "video"