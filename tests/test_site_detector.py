"""minint.foundation.site_detector 단위 테스트 — URL 판정/축약 및 extractor_key 위임."""
from types import SimpleNamespace

import pytest

from minint.foundation.site_detector import (
    _dl_platform,
    _short_platform,
    platform_of_ctx,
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

    def test_fallback_ext(self):
        # 알 수 없는 도메인은 EXT로 폴백 (youtube 단정 금지, U-1)
        assert _dl_platform("https://unknown.example.com/video") == "EXT"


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
        for key in ("chzzk:live", "chzzk:vod", "ChzzkLive"):
            assert _dl_platform(
                "https://chzzk.naver.com/live/x", {"extractor_key": key}
            ) == key

    def test_no_info_falls_back_to_domain_table(self):
        """[폴백] info가 없으면(추출 전 로그) 도메인 테이블로 추정한다."""
        assert _dl_platform("https://chzzk.naver.com/live/x", None) == "chzzk"
        assert _dl_platform("https://www.twitch.tv/videos/1", None) == "twitch"
        assert _dl_platform("https://www.youtube.com/watch?v=x", None) == "youtube"

    def test_platform_of_ctx_prefers_item_extractor(self):
        """[BUG-20] ctx.current_item.metadata의 extractor_key를 쓴다."""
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
        ctx = SimpleNamespace(
            current_url="https://www.twitch.tv/videos/1", current_item=None
        )
        assert platform_of_ctx(ctx) == "twitch"

    def test_dispatch_routes_chzzk_vod_by_extractor(self):
        """[핵심] platform_tag 약어가 아니라 extractor_key로 분기한다.

        약어("CHZ")는 URL 도메인 테이블에서 유래해 경로에 의존했다.
        extractor_key는 yt-dlp가 직접 판별한 결과다.
        """
        from minint.pipeline.target_downloader.dispatch import _is_chzzk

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
        from minint.pipeline.classifier_service import ItemClassifier as IC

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
        from minint.pipeline.classifier_service import ContentKind
        from minint.pipeline.classifier_service import ItemClassifier as IC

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
        from minint.pipeline.classifier_service import ContentKind
        from minint.pipeline.classifier_service import ItemClassifier as IC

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
        from minint.pipeline.classifier_service import ContentKind
        from minint.pipeline.classifier_service import ItemClassifier as IC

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
        from minint.pipeline.classifier_service import ItemClassifier as IC

        t = IC.classify("https://chzzk.naver.com/live/x", {})
        assert t.platform_tag == "CHZ"
        t2 = IC.classify("https://www.youtube.com/watch?v=x", {})
        assert t2.platform_tag == "YT"
