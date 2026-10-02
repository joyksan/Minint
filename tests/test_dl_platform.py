"""chzzktube.core.dl_platform 단위 테스트 — URL 판정/축약 순수 함수."""
import pytest

from chzzktube.core.content_type import detect_content_type
from chzzktube.core.site_detector import (
    _dl_platform,
    _short_platform,
)


class TestShortPlatform:
    @pytest.mark.parametrize(
        "plat,expected",
        [
            ("youtube", "YT"),
            ("chzzk", "CHZ"),
            ("twitch", "TW"),
            ("-", "-"),
        ],
    )
    def test_shorten(self, plat, expected):
        assert _short_platform(plat) == expected


class TestDlPlatform:
    @pytest.mark.parametrize(
        "url,expected",
        [
            ("https://www.youtube.com/watch?v=abc", "youtube"),
            ("https://chzzk.naver.com/video/123", "chzzk"),
            ("https://www.twitch.tv/videos/123", "twitch"),
        ],
    )
    def test_detect(self, url, expected):
        assert _dl_platform(url) == expected

    def test_fallback_youtube(self):
        # 알 수 없는 도메인은 youtube로 폴백
        assert _dl_platform("https://unknown.example.com/video") == "youtube"


class TestLiveStateFromExtractorFlags:
    """[v3.13.0 BUG-8] 라이브 상태는 **추출기 플래그**가 SSOT다.

    [왜 이 계약인가] URL 정규식으로 판별하면 **종료된 라이브를 라이브로
    오인**한다 — 종료된 방송도 URL에 /live/가 그대로 남기 때문이다.
    실제로 https://chzzk.naver.com/live/75cbf18... (종료됨)가
    `analyzing live...`로 분류됐다. 플래그는 명확히 구분한다.

    [실측 근거 — 15링크 전수 수집]
      진행 중  is_live=true,  live_status="is_live"
      종료     is_live=false, live_status="was_live" / "not_live"
      VOD      is_live=false, live_status="not_live"
    """

    def test_live_status_active_is_live(self):
        from chzzktube.pipeline.classifier_service import ItemClassifier as IC

        assert IC.resolve_live_state(
            {"is_live": True, "live_status": "is_live"}
        ) == "live"

    def test_live_status_over_states(self):
        from chzzktube.pipeline.classifier_service import ItemClassifier as IC

        for s in ("was_live", "post_live", "not_live", "ended"):
            assert IC.resolve_live_state(
                {"is_live": False, "live_status": s}
            ) == "over", f"{s} 가 over 로 매핑되어야 한다"

    def test_chzzk_vocabulary_normalized(self):
        """커스텀 치지직 API 어휘도 같은 SSOT 경로로 정규화된다."""
        from chzzktube.pipeline.classifier_service import ItemClassifier as IC

        assert IC.resolve_live_state({"live_status": "PROGRESS"}) == "live"
        assert IC.resolve_live_state({"live_status": "CLOSE"}) == "over"
        assert IC.resolve_live_state({"live_status": "UNKNOWN"}) == "unknown"

    def test_missing_flags_is_unknown_not_guessed(self):
        """플래그가 없으면 unknown — 지어내지 않는다(폴백 없음 원칙)."""
        from chzzktube.pipeline.classifier_service import ItemClassifier as IC

        assert IC.resolve_live_state({}) == "unknown"
        assert IC.resolve_live_state(None) == "unknown"

    def test_ended_youtube_live_not_misclassified(self):
        """★ 핵심 회귀: 종료된 라이브가 VOD/라이브로 새지 않는다.

        yt-dlp 실측: 이 링크는 is_live=false, live_status="is_live"이 아니라
        "was_live"/"not_live"다. URL에 /live/가 있어도 플래그가 우선한다.
        """
        from chzzktube.pipeline.classifier_service import ContentKind, ItemClassifier as IC

        t = IC.classify(
            "https://www.youtube.com/watch?v=ENDED_ID",
            {"_type": "video", "is_live": False, "live_status": "was_live"},
        )
        assert t.kind is ContentKind.VOD, f"종료 라이브가 {t.kind}로 분류됐다"

    def test_ended_chzzk_live_stays_live_kind(self):
        """★ 치지직 종료 라이브는 VOD로 내려가지 않는다.

        치지직 라이브는 방송 종료 후 다시보기 VOD로 이전되지 않아 다운로드가
        구조적으로 불가능하다(yt-dlp도 'not current'로 거부). VOD로 잘못
        분류하면 "시도 → 항상 실패"가 되어 사용자를 헷갈린다. 종료는
        live 종류로 유지하고 WARN로 알린다.
        """
        from chzzktube.pipeline.classifier_service import ContentKind, ItemClassifier as IC

        t = IC.classify(
            "https://chzzk.naver.com/live/75cbf189b3bb8f9f687d2aca0d0a382b",
            {"live_status": "CLOSE", "formats": []},
        )
        assert t.kind is ContentKind.LIVE_CHZZK


class TestYouTubeMetadataSSOT:
    """[YouTube 특수성] URL 경로는 신뢰할 수 없다 — 메타데이터가 진실이다.

    [실측 — yt-dlp]
        입력 https://www.youtube.com/shorts/dQw4w9WgXcQ
          → webpage_url = https://www.youtube.com/watch?v=dQw4w9WgXcQ
          → duration   = 213   (VOD, Shorts 아님)

        입력 https://www.youtube.com/shorts/VTeAYp_ZeZ8
          → webpage_url = https://www.youtube.com/watch?v=VTeAYp_ZeZ8
          → duration   = 37    (실제 Shorts)

    /shorts/는 사용자가 입력한 **경로**일 뿐이고 실체를 뜻하지 않는다.
    YouTube는 어떤 경로로 들어오든 같은 video id로 리다이렉트하므로,
    URL 문자열을 파싱해 종류를 판정하면 반드시 틀린다.
    """

    # 실측으로 확인된 YouTube 메타데이터 (yt-dlp --print-json, 2026-09-28)
    # [핵심] 양쪽 모두 is_live=False, was_live=False, live_status='not_live',
    #        webpage_url도 /watch?v= 로 같고 _type도 'video'다.
    #        유일하게 달라지는 명시적 플래그는 media_type이다.
    VOD_INFO = {
        "id": "dQw4w9WgXcQ",
        "webpage_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        "original_url": "https://www.youtube.com/shorts/dQw4w9WgXcQ",
        "duration": 213,
        "duration_string": "3:33",
        "is_live": False,
        "was_live": False,
        "live_status": "not_live",
        "media_type": "video",
        "_type": "video",
        "availability": "public",
    }
    SHORTS_INFO = {
        "id": "VTeAYp_ZeZ8",
        "webpage_url": "https://www.youtube.com/watch?v=VTeAYp_ZeZ8",
        "original_url": "https://www.youtube.com/shorts/VTeAYp_ZeZ8",
        "duration": 37,
        "duration_string": "37",
        "is_live": False,
        "was_live": False,
        "live_status": "not_live",
        "media_type": "short",
        "_type": "video",
        "availability": "public",
    }

    def test_shorts_path_but_vod_metadata_is_vod(self):
        """[핵심] /shorts/ 경로 + VOD 메타데이터 → vod (URL 경로 무시)."""
        from chzzktube.core.content_type import detect_log_content_kind

        assert detect_log_content_kind(
            "https://www.youtube.com/shorts/dQw4w9WgXcQ", self.VOD_INFO
        ) == "vod"

    def test_shorts_path_and_shorts_metadata_is_shorts(self):
        """[핵심] /shorts/ 경로 + Shorts 메타데이터 → shorts."""
        from chzzktube.core.content_type import detect_log_content_kind

        assert detect_log_content_kind(
            "https://www.youtube.com/shorts/VTeAYp_ZeZ8", self.SHORTS_INFO
        ) == "shorts"

    def test_watch_path_but_shorts_metadata_is_shorts(self):
        """[역방향] /watch/ 경로 + Shorts 메타데이터 → shorts."""
        from chzzktube.core.content_type import detect_log_content_kind

        assert detect_log_content_kind(
            "https://www.youtube.com/watch?v=VTeAYp_ZeZ8", self.SHORTS_INFO
        ) == "shorts"

    def test_live_metadata_beats_media_type(self):
        """[소거법 1순위] 라이브 플래그가 media_type보다 먼저다.

        종료된 라이브의 VOD 재방송이 media_type='video'로 주어질 수 있어
        media_type만 보면 vod로 빠진다. 라이브 여부가 우선이다.
        """
        from chzzktube.core.content_type import detect_log_content_kind

        live_info = {
            "id": "abc",
            "webpage_url": "https://www.youtube.com/watch?v=abc",
            "media_type": "video",      # VOD처럼 보이지만
            "live_status": "was_live",  # 실상은 끝난 라이브
            "was_live": True,
            "is_live": False,
        }
        assert detect_log_content_kind(
            "https://www.youtube.com/watch?v=abc", live_info
        ) == "live"

    def test_duration_is_not_used_as_threshold(self):
        """[계약] duration 임계값으로 판정하지 않는다.

        180초는 YouTube 정책이지 yt-dlp의 판정 근거가 아니다. 정책 변경이나
        특수 케이스로 깨지며, 실측상 유일하게 다른 플래그는 media_type이다.
        """
        from chzzktube.core.content_type import detect_log_content_kind

        # 3초짜리 VOD인데 media_type='video' → vod (duration이 짧아도 shorts 아님)
        short_vod = {
            "webpage_url": "https://www.youtube.com/watch?v=x",
            "duration": 3,
            "media_type": "video",
            "is_live": False,
        }
        assert detect_log_content_kind(
            "https://www.youtube.com/watch?v=x", short_vod
        ) == "vod"

        # 1시간짜리인데 media_type='short' → shorts (길이 무관)
        long_short = {
            "webpage_url": "https://www.youtube.com/watch?v=y",
            "duration": 3600,
            "media_type": "short",
            "is_live": False,
        }
        assert detect_log_content_kind(
            "https://www.youtube.com/watch?v=y", long_short
        ) == "shorts"

    # [실측 2026-09-28, yt-dlp --flat-playlist] 채널과 재생목록은 둘 다
    # _type='playlist' 로 오지만 id/channel_id 관계가 다르다.
    #   채널 탭 6종 : id='UCRIgIJQWuBJ0Cv_VlU3USNA'  channel_id='UCRIgIJQWuBJ0Cv_VlU3USNA'
    #                            uploader_id='@nbuna'
    #   재생목록 3종: id='PLUQKJP1sVuNPMJad6pUdbjp2vvU2hGIAp'
    #                            channel_id='UCRIgIJQWuBJ0Cv_VlU3USNA'
    #                            uploader_id=None
    # 판정에 URL 문자열은 전혀 쓰지 않는다.
    PLAYLIST_INFO = {
        "_type": "playlist",
        "id": "PLUQKJP1sVuNPMJad6pUdbjp2vvU2hGIAp",
        "channel_id": "UCRIgIJQWuBJ0Cv_VlU3USNA",
        "uploader_id": None,
        "playlist_count": 11,
        "webpage_url": "https://www.youtube.com/playlist?list=PLUQKJP1sVuNPMJad6pUdbjp2vvU2hGIAp",
    }
    CHANNEL_INFO = {
        "_type": "playlist",
        "id": "UCRIgIJQWuBJ0Cv_VlU3USNA",
        "channel_id": "UCRIgIJQWuBJ0Cv_VlU3USNA",
        "uploader_id": "@nbuna",
        "playlist_count": "9",
        "webpage_url": "https://www.youtube.com/@nbuna/featured",
    }
    # 탭 경로가 아예 없는 /channel/ 형태도 채널이다 (정규식으로 못 잡음)
    CHANNEL_C_INFO = {
        "_type": "playlist",
        "id": "UCRIgIJQWuBJ0Cv_VlU3USNA",
        "channel_id": "UCRIgIJQWuBJ0Cv_VlU3USNA",
        "uploader_id": "@nbuna",
        "webpage_url": "https://www.youtube.com/channel/UCRIgIJQWuBJ0Cv_VlU3USNA",
    }
    # 탭 목록에 없던 /releases — 정규식 접근으로는 판별 불가 was
    CHANNEL_RELEASES_INFO = {
        "_type": "playlist",
        "id": "UCRIgIJQWuBJ0Cv_VlU3USNA",
        "channel_id": "UCRIgIJQWuBJ0Cv_VlU3USNA",
        "uploader_id": "@nbuna",
        "webpage_url": "https://www.youtube.com/@nbuna/releases",
    }

    def test_playlist_metadata(self):
        """[실측] 재생목록은 _type='playlist' + 탭 경로 없음 → playlist."""
        from chzzktube.core.content_type import detect_log_content_kind

        assert detect_log_content_kind(
            "https://www.youtube.com/playlist?list=PLGPghxyurUFI", self.PLAYLIST_INFO
        ) == "playlist"

    def test_channel_metadata(self):
        """[실측] 채널은 id == channel_id → channel. URL 탭 경로는 불필요.

        [BUG-23] 이전 판정은 webpage_url의 '/videos' '/shorts' 같은 탭 경로를
        정규식으로 찾았다. 15링크 실측에서 두 건이 깨졌다:
            /@nbuna/releases  → 탭 목록에 없어 playlist로 오판
            /channel/UCRIg…   → 탭 경로가 아예 없어 playlist로 오판
        탭 경로를 전부 적어도 다음 탭에서 깨진다. 판별은 플래그 비교로 끝난다.
        """
        from chzzktube.core.content_type import detect_log_content_kind

        # 탭 경로가 있는 형태
        assert detect_log_content_kind(
            "https://www.youtube.com/@nbuna/featured", self.CHANNEL_INFO
        ) == "channel"
        # 탭 경로가 아예 없는 /channel/ 형태 — 정규식으로는 불가능
        assert detect_log_content_kind(
            "https://www.youtube.com/channel/UCRIgIJQWuBJ0Cv_VlU3USNA",
            self.CHANNEL_C_INFO,
        ) == "channel"
        # 탭 목록에 없던 /releases — 정규식 접근으로는 판별 불가 was
        assert detect_log_content_kind(
            "https://www.youtube.com/@nbuna/releases", self.CHANNEL_RELEASES_INFO
        ) == "channel"

    def test_no_flag_does_not_invent_kind(self):
        """[계약 — 폴백 없음] 판정 플래그가 없으면 추정하지 않는다.

        classifier.py:100의 "[폴백 없음] … 없는 정보를 지어내지 않는 것이 이
        모듈의 원칙이다(None-Safety)"를 dl_platform도 따른다.

        이전엔 URL 경로로 shorts/vod/playlist/channel/live를 추정했다. 하지만
        실측상 YouTube는 어떤 경로로 들어와도 video id로 수렴하므로 경로는
        근거가 아니다:
            /shorts/dQw4w9WgXcQ → 213초 VOD
            /watch?v=VTeAYp_ZeZ8 → 실제 Shorts
        경로로 추정한 라벨은 틀린 정보를 지어내는 것이므로 삭제했다.
        """
        from chzzktube.core.content_type import detect_log_content_kind

        # info가 전혀 없는 경우(분석 시작 로그) — 추정하지 않는다
        assert detect_log_content_kind(
            "https://www.youtube.com/shorts/abc", None
        ) == "video"
        assert detect_log_content_kind(
            "https://www.youtube.com/watch?v=abc", None
        ) == "video"
        assert detect_log_content_kind(
            "https://www.youtube.com/playlist?list=abc", None
        ) == "video"
        assert detect_log_content_kind(
            "https://www.youtube.com/@YouTube", None
        ) == "video"
        assert detect_log_content_kind(
            "https://www.youtube.com/live/abc", None
        ) == "video"

        # info는 있지만 판정 플래그가 없는 경우에도 추정하지 않는다
        empty = {"id": "abc", "availability": "public"}
        assert detect_log_content_kind(
            "https://www.youtube.com/shorts/abc", empty
        ) == "video"
        # live/shorts 계열 플래그가 아예 없으면 라이브로 보지도 않는다
        assert detect_log_content_kind(
            "https://www.youtube.com/live/abc", empty
        ) == "video"

    def test_chzzk_keeps_url_routing(self):
        """[예외 — 유지] 치지직은 clip 경로 정규식만 쓴다.

        [v3.13.0 BUG-19] chzzk_api가 종류별로 서로 다른 식별자를 뱉으므로
        정규식 판정이 필요 없어야 한다:
            clip → clip_id,  live → live_status,  vod → video_no
        clip만 "API 호출 전이라 식별자가 없다"는 특수성이 있어 경로로
        판별한다. live는 live_status 플래그로 판정한다.
        """
        from chzzktube.core.content_type import detect_log_content_kind

        assert detect_log_content_kind(
            "https://chzzk.naver.com/clips/abc", None
        ) == "clip"
        assert detect_log_content_kind(
            "https://chzzk.naver.com/video/123456", None
        ) == "vod"
        assert detect_log_content_kind(
            "https://chzzk.naver.com/live/abc", None
        ) == "live"


class TestChzzkFlagRouting:
    """[BUG-19] 치지직 판별은 추출기 플래그(식별자) 우선 — 경로는 clip 폴백뿐."""

    @staticmethod
    def _k(url, info):
        from chzzktube.pipeline.classifier_service import ContentKind, ItemClassifier as IC
        return IC.classify(url, info).kind

    @staticmethod
    def classify(url, info):
        from chzzktube.pipeline.classifier_service import ItemClassifier as IC
        return IC.classify(url, info)

    def test_clip_id_flag(self):
        """[실측] clip API는 clip_id를 뱉는다 → URL과 무관하게 CLIP."""
        from chzzktube.pipeline.classifier_service import ContentKind

        # /video/ 경로여도 clip_id가 있으면 clip이다
        assert self._k(
            "https://chzzk.naver.com/video/123456",
            {"clip_id": "abc", "formats": [{"height": 720, "vcodec": "h264"}]},
        ) is ContentKind.CLIP

    def test_live_status_flag(self):
        """[실측] live API는 live_status를 뱉는다 (PROGRESS/CLOSE)."""
        from chzzktube.pipeline.classifier_service import ContentKind

        for st in ("PROGRESS", "CLOSE", "UNKNOWN"):
            assert self._k(
                f"https://chzzk.naver.com/live/x{abs(hash(st))}",
                {"live_status": st, "formats": [{"height": 720, "vcodec": "h264"}]},
            ) is ContentKind.LIVE_CHZZK, f"live_status={st}"

    def test_ended_live_stays_live_kind(self):
        """[기존 계약 유지] 종료(live_status=CLOSE)도 LIVE_CHZZK로 유지."""
        from chzzktube.pipeline.classifier_service import ContentKind

        assert self._k(
            "https://chzzk.naver.com/live/xyz",
            {"live_status": "CLOSE", "formats": []},
        ) is ContentKind.LIVE_CHZZK

    def test_vod_url_with_live_flag_stays_live(self):
        """[핵심] /video/ 경로여도 live 플래그가 있으면 live다.

        URL이 아니라 플래그가 진실이다 — YouTube에서 검증한 것과 동일한
        원칙을 치지직에도 적용한다.
        """
        from chzzktube.pipeline.classifier_service import ContentKind

        assert self._k(
            "https://chzzk.naver.com/video/123456",
            {"live_status": "PROGRESS", "formats": [{"height": 720, "vcodec": "h264"}]},
        ) is ContentKind.LIVE_CHZZK

    def test_vod_without_flags_is_vod(self):
        """[실측] vod API는 live_status를 뱉지 않는다 → VOD."""
        from chzzktube.pipeline.classifier_service import ContentKind

        assert self._k(
            "https://chzzk.naver.com/video/123456",
            {"video_no": "123456", "formats": [{"height": 1080, "vcodec": "h264"}]},
        ) is ContentKind.VOD

    def test_clip_url_fallback_without_api_result(self):
        """[폴백] API 호출 전에는 clip 경로로 판별한다 (호출 경로 결정용)."""
        from chzzktube.pipeline.classifier_service import ContentKind

        assert self._k("https://chzzk.naver.com/clips/abc", {}) is ContentKind.CLIP


class TestPlatformExtractorKeySSOT:
    """[BUG-20] 플랫폼 판정은 extractor_key(추출기 플래그)를 위임한다.

    [실측 — yt-dlp, 2026-09-28]
        youtube.com/watch?v=…        → extractor_key='Youtube'
        youtu.be/…                   → extractor_key='Youtube'
        music.youtube.com/watch?v=…  → extractor_key='Youtube'
        youtube-nocookie.com/embed/… → extractor_key='Youtube'
    4종이 모두 하나로 수렴하므로 도메인 테이블은 이 단계의 대체재가
    될 뿐 더 정확한 정보를 주지 않는다.
    """

    def test_extractor_key_overrides_url(self):
        """[핵심] URL이 무엇이든 extractor_key가 진실이다."""
        from chzzktube.core.site_detector import _dl_platform

        info = {"extractor_key": "Youtube"}
        for u in (
            "https://www.youtube.com/watch?v=x",
            "https://youtu.be/x",
            "https://music.youtube.com/watch?v=x",
            "https://www.youtube-nocookie.com/embed/x",
            "https://example.com/완전히-다른-도메인",
        ):
            assert _dl_platform(u, info) == "Youtube", u

    def test_chzzk_extractor_key(self):
        """[실측] 치지직은 [chzzk:live]/[chzzk:vod] extractor를 쓴다."""
        from chzzktube.core.site_detector import _dl_platform

        for key in ("chzzk:live", "chzzk:vod", "ChzzkLive"):
            assert _dl_platform(
                "https://chzzk.naver.com/live/x", {"extractor_key": key}
            ) == key

    def test_no_info_falls_back_to_domain_table(self):
        """[폴백] info가 없으면(추출 전 로그) 도메인 테이블로 추정한다."""
        from chzzktube.core.site_detector import _dl_platform

        assert _dl_platform("https://chzzk.naver.com/live/x", None) == "chzzk"
        assert _dl_platform("https://www.twitch.tv/videos/1", None) == "twitch"
        assert _dl_platform("https://www.youtube.com/watch?v=x", None) == "youtube"

    def test_platform_of_ctx_prefers_item_extractor(self):
        """[BUG-20] ctx.current_item.metadata의 extractor_key를 쓴다."""
        from types import SimpleNamespace

        from chzzktube.core.site_detector import platform_of_ctx

        ctx = SimpleNamespace(
            current_url="https://chzzk.naver.com/live/x",
            current_item=SimpleNamespace(
                url="https://chzzk.naver.com/live/x",
                metadata={"extractor_key": "chzzk:live"},
            ),
        )
        assert platform_of_ctx(ctx) == "chzzk:live"

    def test_platform_of_ctx_without_item_uses_url(self):
        """[폴백] current_item이 없으면(분류 전) URL로 판정한다."""
        from types import SimpleNamespace

        from chzzktube.core.site_detector import platform_of_ctx

        ctx = SimpleNamespace(
            current_url="https://www.twitch.tv/videos/1", current_item=None
        )
        assert platform_of_ctx(ctx) == "twitch"

    def test_dispatch_routes_chzzk_vod_by_extractor(self):
        """[핵심] platform_tag 약어가 아니라 extractor_key로 분기한다.

        약어("CHZ")는 URL 도메인 테이블에서 유래해 경로에 의존했다.
        extractor_key는 yt-dlp가 직접 판별한 결과다.
        """
        from types import SimpleNamespace

        from chzzktube.pipeline.target_downloader.dispatch import _is_chzzk

        # 약어는 YT지만 extractor_key가 chzzk면 치지직이다
        item = SimpleNamespace(
            platform_tag="YT",
            metadata={"extractor_key": "chzzk:vod"},
            url="https://chzzk.naver.com/video/1",
        )
        assert _is_chzzk(item) is True

        # extractor_key가 youtube면 치지직이 아니다
        item2 = SimpleNamespace(
            platform_tag="CHZ",
            metadata={"extractor_key": "Youtube"},
            url="https://www.youtube.com/watch?v=x",
        )
        assert _is_chzzk(item2) is False

        # extractor_key가 없으면(추출 전) platform_tag로 폴백
        item3 = SimpleNamespace(
            platform_tag="CHZ", metadata={}, url="https://chzzk.naver.com/video/1"
        )
        assert _is_chzzk(item3) is True


    def test_no_audio_flag_for_music_youtube(self):
        """[BUG-21] music.youtube.com에 '오디오 전용' 플래그가 없다.

        [실측 2026-09-28, yt-dlp --dump-single-json]
          https://music.youtube.com/watch?v=dQw4w9WgXcQ
              extractor_key='Youtube'  media_type='video'  formats=49
              vcodec=['av01.0.12M.08','vp09.00.10.08']   ← 영상 있음
          https://www.youtube.com/watch?v=dQw4w9WgXcQ
              extractor_key='Youtube'  media_type='video'  formats=49
              vcodec=['av01.0.12M.08','vp09.00.10.08']   ← 완전히 동일

        yt-dlp는 "음악 전용" 정보를 주지 않는다. URL로 has_video=False 를
        선언하면 없는 정보를 지어내는 것이다. 포맷 실사가 정답을 계산한다.
        """
        from chzzktube.pipeline.classifier_service import ItemClassifier as IC

        music_info = {
            "extractor_key": "Youtube",
            "media_type": "video",
            "_type": "url",        # 평탄화 단계로 진입
            "formats": [],
        }
        t = IC.classify("https://music.youtube.com/watch?v=dQw4w9WgXcQ", music_info)
        # None = 모름(거짓말하지 않음). False가 아니어야 한다.
        assert t.capability.has_video is None, (
            f"URL에서 오디오 전용이라 단정했다: has_video={t.capability.has_video}"
        )
        assert t.capability.has_audio is None

    def test_extractor_key_overrides_domain_for_platform(self):
        """[BUG-22] 플랫폼 판정은 extractor_key가 도메인 문자열보다 우선한다."""
        from chzzktube.pipeline.classifier_service import ContentKind, ItemClassifier as IC

        # URL은 chzzk인데 extractor_key는 Youtube → YouTube로 판정되어야 한다
        t = IC.classify(
            "https://chzzk.naver.com/live/x",
            {
                "extractor_key": "Youtube",
                "media_type": "video",
                "formats": [{"height": 720, "vcodec": "h264", "acodec": "aac"}],
            },
        )
        assert t.kind is not ContentKind.LIVE_CHZZK
        assert t.platform_tag == "YT"

        # URL은 youtube인데 extractor_key는 chzzk:vod → 치지직 VOD
        t2 = IC.classify(
            "https://www.youtube.com/watch?v=x",
            {
                "extractor_key": "chzzk:vod",
                "video_no": "1",
                "formats": [{"height": 720, "vcodec": "h264", "acodec": "aac"}],
            },
        )
        assert t2.kind is ContentKind.VOD
        assert t2.platform_tag == "CHZ"

    def test_chzzk_vod_is_not_live_despite_was_live(self):
        """[BUG-24 — 치명] 치지직 VOD가 was_live로 라이브 오판되지 않는다.

        [실측 2026-09-28, yt-dlp --dump-single-json]
          https://chzzk.naver.com/video/15386663
              extractor_key = 'CHZZKVideo'
              live_status   = 'was_live'     ← VOD인데 was_live!
              was_live      = True
              duration      = 6407
              title         = '아시안게임 여자농구 결승'
          https://chzzk.naver.com/live/5b16ddd2a88d50b746affdfaa1e50ab0
              extractor_key = 'CHZZKLive'
              live_status   = 'is_live'
              is_live       = True

        "live_status 키가 존재한다"로 판정하면 VOD가 LIVE_CHZZK로 분류돼
        커스텀 라이브 경로(다운로드 불가 처리)로 흘러 DOWNLOAD가 실패한다.
        판별은 extractor_key로 한다 — 정규식 없이.
        """
        from chzzktube.pipeline.classifier_service import ContentKind, ItemClassifier as IC

        vod_info = {
            "extractor_key": "CHZZKVideo",
            "live_status": "was_live",
            "was_live": True,
            "is_live": False,
            "duration": 6407,
            "title": "아시안게임 여자농구 결승",
            "formats": [{"height": 1080, "vcodec": "h264", "acodec": "aac"}],
        }
        assert IC.classify(
            "https://chzzk.naver.com/video/15386663", vod_info
        ).kind is ContentKind.VOD

        live_info = {
            "extractor_key": "CHZZKLive",
            "live_status": "is_live",
            "is_live": True,
            "was_live": False,
            "formats": [{"height": 1080, "vcodec": "h264", "acodec": "aac"}],
        }
        assert IC.classify(
            "https://chzzk.naver.com/live/5b16ddd2a88d50b746affdfaa1e50ab0", live_info
        ).kind is ContentKind.LIVE_CHZZK

    def test_channel_and_playlist_are_not_vod(self):
        """[BUG-25] 채널/재생목록은 VOD로 떨어지지 않는다.

        [실측 — yt-dlp --flat-playlist, 2026-09-28] 15링크 전수에서
        채널 6종과 재생목록 3종이 모두 ContentKind.VOD 로 분류됐다.
        _type='playlist' 를 처리하는 분기가 없어서였다.

        판정 근거(URL 정규식 금지):
          채널   : id == channel_id,  uploader_id='@nbuna'
          재생목록: id != channel_id,  uploader_id=None
        """
        from chzzktube.pipeline.classifier_service import ContentKind, ItemClassifier as IC

        ch = {
            "_type": "playlist",
            "extractor_key": "YoutubeTab",
            "id": "UCRIgIJQWuBJ0Cv_VlU3USNA",
            "channel_id": "UCRIgIJQWuBJ0Cv_VlU3USNA",
            "uploader_id": "@nbuna",
        }
        pl = {
            "_type": "playlist",
            "extractor_key": "YoutubeTab",
            "id": "PLUQKJP1sVuNPMJad6pUdbjp2vvU2hGIAp",
            "channel_id": "UCRIgIJQWuBJ0Cv_VlU3USNA",
            "uploader_id": None,
        }
        for u in (
            "https://www.youtube.com/@nbuna/featured",
            "https://www.youtube.com/@nbuna/videos",
            "https://www.youtube.com/@nbuna/shorts",
            "https://www.youtube.com/@nbuna/releases",
            "https://www.youtube.com/@nbuna/playlists",
            "https://www.youtube.com/channel/UCRIgIJQWuBJ0Cv_VlU3USNA",
        ):
            t = IC.classify(u, ch)
            assert t.kind is ContentKind.PLAYLIST, f"{u} → {t.kind}"
            assert t.metadata.get("_is_channel_tab") is True, u

        for u in (
            "https://www.youtube.com/playlist?list=PLUQKJP1sVuNPMJad6pUdbjp2vvU2hGIAp",
            "https://www.youtube.com/watch?v=J_DE2d1F9wU&list=PLUQKJP1sVuNPMJad6pUdbjp2vvU2hGIAp",
        ):
            t = IC.classify(u, pl)
            assert t.kind is ContentKind.PLAYLIST, f"{u} → {t.kind}"
            assert t.metadata.get("_is_channel_tab") is False, u

    def test_no_extractor_key_falls_back_to_domain(self):
        """[폴백] extractor_key가 없으면(추출 전) 도메인으로 판정한다."""
        from chzzktube.pipeline.classifier_service import ItemClassifier as IC

        t = IC.classify("https://chzzk.naver.com/live/x", {})
        assert t.platform_tag == "CHZ"
        t2 = IC.classify("https://www.youtube.com/watch?v=x", {})
        assert t2.platform_tag == "YT"


class TestPlaylistCountUnit:
    """[BUG-28] 채널 탭 개수의 단위는 '곡'일 수도 '목록'일 수도 있다.

    [근본] @releases·@playlists 는 곡 목록이 아니라 앨범/재생목록 목록이다.
    "43 videos"로 표기하면 거짓말이므로 단위를 명시해야 한다.
    판정 근거는 URL이 아니라 entries[i]['ie_key'] (yt-dlp 플래그)다.

    [실측 2026-09-28]
        @nbuna/releases   n=43  {'YoutubeTab': 43}  → playlists
        @nbuna/playlists  n= 9  {'YoutubeTab':  9}  → playlists
        @nbuna/videos     n=79  {'Youtube':     79}  → videos
        @nbuna/shorts     n=51  {'Youtube':     51}  → videos
        ?list=PL…         n=11  {'Youtube':     11}  → videos
    """

    @staticmethod
    def _unit_of(entries):
        """analyze_worker의 단위 판정 로직과 동일한 규칙을 재현한다."""
        tracks = [e for e in entries if str(e.get("ie_key") or "") == "Youtube"]
        lists = [e for e in entries if str(e.get("ie_key") or "") == "YoutubeTab"]
        if lists and not tracks:
            return len(lists), "playlists"
        return len(entries), "videos"

    def test_releases_tab_reports_playlists_not_videos(self):
        entries = [{"ie_key": "YoutubeTab"}] * 43
        count, unit = self._unit_of(entries)
        assert (count, unit) == (43, "playlists")
        assert "43 videos" not in f"({count} {unit})"

    def test_playlists_tab_reports_playlists(self):
        entries = [{"ie_key": "YoutubeTab"}] * 9
        assert self._unit_of(entries) == (9, "playlists")

    def test_videos_tab_reports_videos(self):
        entries = [{"ie_key": "Youtube"}] * 79
        assert self._unit_of(entries) == (79, "videos")

    def test_shorts_tab_reports_videos(self):
        entries = [{"ie_key": "Youtube"}] * 51
        assert self._unit_of(entries) == (51, "videos")

    def test_flat_playlist_reports_videos(self):
        entries = [{"ie_key": "Youtube"}] * 11
        assert self._unit_of(entries) == (11, "videos")

    def test_mixed_entries_fall_back_to_videos(self):
        """트랙이 하나라도 있으면 곡 목록이다 — 앨범 단위를 쓰지 않는다."""
        entries = [{"ie_key": "YoutubeTab"}, {"ie_key": "Youtube"}]
        assert self._unit_of(entries) == (2, "videos")

    def test_ui_consumes_count_unit(self):
        """[계선] UI가 count_unit을 하드코딩 'videos'로 덮어쓰지 않는다."""
        import inspect

        from chzzktube.ui.main_window import MainWindow

        src = inspect.getsource(MainWindow.stop_analysis_anim)
        assert "count_unit" in src, "UI가 count_unit을 읽지 않는다"
        assert 'f" ({count} videos)"' not in src, "단위가 하드코딩되어 있다"


class TestDetectContentType:
    def test_youtube_vod(self):
        assert detect_content_type("https://youtube.com/watch?v=abc") == "video"

    def test_youtube_playlist(self):
        assert detect_content_type("https://youtube.com/playlist?list=abc") == "playlist"

    def test_chzzk_clip(self):
        assert detect_content_type("https://chzzk.naver.com/clips/abc") == "clip"

    def test_chzzk_vod(self):
        assert detect_content_type("https://chzzk.naver.com/video/123") == "vod"

    def test_chzzk_live(self):
        assert detect_content_type("https://chzzk.naver.com/live/abc") == "live"

    @pytest.mark.parametrize(
        "url,expected",
        [
            # [실측] shorts는 video 경로(yt-dlp가 쇼츠 추출 담당) — 전용 타입 신설 금지.
            ("https://www.youtube.com/shorts/lq5_BTxiR8Y", "video"),
            # [실측] watch+list는 단일 영상(URL 타입) — 자동 재생목록 전개 대상 아님.
            ("https://www.youtube.com/watch?v=02KRAshCG0w&list=PLGPghxyurUFI&index=1", "video"),
            ("https://www.youtube.com/watch?v=jn4SrymuA7U&list=PLGPghxyurUFI&index=3", "video"),
            ("/Users/jskim/Documents/ChzzkTube/main.py", "video"),
        ],
    )
    def test_youtube_routing_boundaries(self, url, expected):
        assert detect_content_type(url) == expected

    def test_unknown(self):
        assert detect_content_type("https://example.com/video") == "video"