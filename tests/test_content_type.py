"""minint.core.content_type 단위 테스트 — 콘텐츠 종류(VOD/Live/Clip/Shorts/Playlist 등) 판정."""
from typing import ClassVar

import pytest

from minint.core.content_type import (
    detect_content_type,
    detect_log_content_kind,
)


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
        from minint.pipeline.classifier_service import ItemClassifier as IC

        assert IC.resolve_live_state(
            {"is_live": True, "live_status": "is_live"}
        ) == "live"

    def test_live_status_over_states(self):
        from minint.pipeline.classifier_service import ItemClassifier as IC

        for s in ("was_live", "post_live", "not_live", "ended"):
            assert IC.resolve_live_state(
                {"is_live": False, "live_status": s}
            ) == "over", f"{s} 가 over 로 매핑되어야 한다"

    def test_chzzk_vocabulary_normalized(self):
        """커스텀 치지직 API 어휘도 같은 SSOT 경로로 정규화된다."""
        from minint.pipeline.classifier_service import ItemClassifier as IC

        assert IC.resolve_live_state({"live_status": "PROGRESS"}) == "live"
        assert IC.resolve_live_state({"live_status": "CLOSE"}) == "over"
        assert IC.resolve_live_state({"live_status": "UNKNOWN"}) == "unknown"

    def test_missing_flags_is_unknown_not_guessed(self):
        """플래그가 없으면 unknown — 지어내지 않는다(폴백 없음 원칙)."""
        from minint.pipeline.classifier_service import ItemClassifier as IC

        assert IC.resolve_live_state({}) == "unknown"
        assert IC.resolve_live_state(None) == "unknown"

    def test_ended_youtube_live_not_misclassified(self):
        """★ 핵심 회귀: 종료된 라이브가 VOD/라이브로 새지 않는다.

        yt-dlp 실측: 이 링크는 is_live=false, live_status="is_live"이 아니라
        "was_live"/"not_live"다. URL에 /live/가 있어도 플래그가 우선한다.
        """
        from minint.pipeline.classifier_service import ContentKind
        from minint.pipeline.classifier_service import ItemClassifier as IC

        t = IC.classify(
            "https://www.youtube.com/watch?v=ENDED_ID",
            {"_type": "video", "is_live": False, "live_status": "was_live"},
        )
        assert t.kind is ContentKind.VOD, f"종료 라이브가 {t.kind}로 분류됐다"

    def test_ended_chzzk_live_stays_live_kind(self):
        """[치지직 예외] 종료된 치지직 라이브(live_status=CLOSE)는 라이브 경로로
        유지되어야 한다 (재시도/대기 로직이 live 경로에 묶여 있음).
        """
        from minint.pipeline.classifier_service import ContentKind
        from minint.pipeline.classifier_service import ItemClassifier as IC

        t = IC.classify(
            "https://chzzk.naver.com/live/75cbf180290530ff049e7b2f6ef1e411",
            {"live_status": "CLOSE", "formats": []},
        )
        assert t.kind is ContentKind.LIVE
        assert t.site == "chzzk"  # M1 — 라우팅은 kind+site로 (live 경로 유지)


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
    VOD_INFO: ClassVar[dict] = {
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
    SHORTS_INFO: ClassVar[dict] = {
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
        assert detect_log_content_kind(
            "https://www.youtube.com/shorts/dQw4w9WgXcQ", self.VOD_INFO
        ) == "vod"

    def test_shorts_path_and_shorts_metadata_is_shorts(self):
        """[핵심] /shorts/ 경로 + Shorts 메타데이터 → shorts."""
        assert detect_log_content_kind(
            "https://www.youtube.com/shorts/VTeAYp_ZeZ8", self.SHORTS_INFO
        ) == "shorts"

    def test_watch_path_but_shorts_metadata_is_shorts(self):
        """[역방향] /watch/ 경로 + Shorts 메타데이터 → shorts."""
        assert detect_log_content_kind(
            "https://www.youtube.com/watch?v=VTeAYp_ZeZ8", self.SHORTS_INFO
        ) == "shorts"

    def test_live_metadata_beats_media_type(self):
        """[소거법 1순위] 라이브 플래그가 media_type보다 먼저다.

        종료된 라이브의 VOD 재방송이 media_type='video'로 주어질 수 있어
        media_type만 보면 vod로 빠진다. 끝난 방송은 STREAMED로 표기한다
        (T-7 — LIVE 아님, VOD 폴백 아님).
        """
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
        ) == "streamed"

    def test_duration_is_not_used_as_threshold(self):
        """[계약] duration 임계값으로 판정하지 않는다.

        180초는 YouTube 정책이지 yt-dlp의 판정 근거가 아니다. 정책 변경이나
        특수 케이스로 깨지며, 실측상 유일하게 다른 플래그는 media_type이다.
        """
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
    PLAYLIST_INFO: ClassVar[dict] = {
        "_type": "playlist",
        "id": "PLUQKJP1sVuNPMJad6pUdbjp2vvU2hGIAp",
        "channel_id": "UCRIgIJQWuBJ0Cv_VlU3USNA",
        "uploader_id": None,
        "playlist_count": 11,
        "webpage_url": "https://www.youtube.com/playlist?list=PLUQKJP1sVuNPMJad6pUdbjp2vvU2hGIAp",
    }
    CHANNEL_INFO: ClassVar[dict] = {
        "_type": "playlist",
        "id": "UCRIgIJQWuBJ0Cv_VlU3USNA",
        "channel_id": "UCRIgIJQWuBJ0Cv_VlU3USNA",
        "uploader_id": "@nbuna",
        "playlist_count": "9",
        "webpage_url": "https://www.youtube.com/@nbuna/featured",
    }
    # 탭 경로가 아예 없는 /channel/ 형태도 채널이다 (정규식으로 못 잡음)
    CHANNEL_C_INFO: ClassVar[dict] = {
        "_type": "playlist",
        "id": "UCRIgIJQWuBJ0Cv_VlU3USNA",
        "channel_id": "UCRIgIJQWuBJ0Cv_VlU3USNA",
        "uploader_id": "@nbuna",
        "webpage_url": "https://www.youtube.com/channel/UCRIgIJQWuBJ0Cv_VlU3USNA",
    }
    # 탭 목록에 없던 /releases — 정규식 접근으로는 판별 불가 was
    CHANNEL_RELEASES_INFO: ClassVar[dict] = {
        "_type": "playlist",
        "id": "UCRIgIJQWuBJ0Cv_VlU3USNA",
        "channel_id": "UCRIgIJQWuBJ0Cv_VlU3USNA",
        "uploader_id": "@nbuna",
        "webpage_url": "https://www.youtube.com/@nbuna/releases",
    }

    def test_playlist_metadata(self):
        """[실측] 재생목록은 _type='playlist' + 탭 경로 없음 → playlist."""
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
        from minint.pipeline.classifier_service import ItemClassifier as IC
        return IC.classify(url, info).kind

    @staticmethod
    def classify(url, info):
        from minint.pipeline.classifier_service import ItemClassifier as IC
        return IC.classify(url, info)

    def test_clip_id_flag(self):
        """[실측] clip API는 clip_id를 뱉는다 → URL과 무관하게 CLIP."""
        from minint.pipeline.classifier_service import ContentKind

        # /video/ 경로여도 clip_id가 있으면 clip이다
        assert self._k(
            "https://chzzk.naver.com/video/123456",
            {"clip_id": "abc", "formats": [{"height": 720, "vcodec": "h264"}]},
        ) is ContentKind.CLIP

    def test_live_status_flag(self):
        """[실측] live API는 live_status를 뱉는다 (PROGRESS/CLOSE)."""
        from minint.pipeline.classifier_service import ContentKind

        for st in ("PROGRESS", "CLOSE", "UNKNOWN"):
            assert self._k(
                f"https://chzzk.naver.com/live/x{abs(hash(st))}",
                {"live_status": st, "formats": [{"height": 720, "vcodec": "h264"}]},
            ) is ContentKind.LIVE, f"live_status={st}"

    def test_ended_live_stays_live_kind(self):
        """[기존 계약 유지] 종료(live_status=CLOSE)도 LIVE로 유지."""
        from minint.pipeline.classifier_service import ContentKind

        assert self._k(
            "https://chzzk.naver.com/live/xyz",
            {"live_status": "CLOSE", "formats": []},
        ) is ContentKind.LIVE

    def test_vod_url_with_live_flag_stays_live(self):
        """[핵심] /video/ 경로여도 live 플래그가 있으면 live다.

        URL이 아니라 플래그가 진실이다 — YouTube에서 검증한 것과 동일한
        원칙을 치지직에도 적용한다.
        """
        from minint.pipeline.classifier_service import ContentKind

        assert self._k(
            "https://chzzk.naver.com/video/123456",
            {"live_status": "PROGRESS", "formats": [{"height": 720, "vcodec": "h264"}]},
        ) is ContentKind.LIVE

    def test_vod_without_flags_is_vod(self):
        """[실측] vod API는 live_status를 뱉지 않는다 → VOD."""
        from minint.pipeline.classifier_service import ContentKind

        assert self._k(
            "https://chzzk.naver.com/video/123456",
            {"video_no": "123456", "formats": [{"height": 1080, "vcodec": "h264"}]},
        ) is ContentKind.VOD

    def test_clip_url_fallback_without_api_result(self):
        """[폴백] API 호출 전에는 clip 경로로 판별한다 (호출 경로 결정용)."""
        from minint.pipeline.classifier_service import ContentKind

        assert self._k("https://chzzk.naver.com/clips/abc", {}) is ContentKind.CLIP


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
        """[행위] UI는 count_unit을 하드코딩 'videos'로 덮어쓰지 않는다."""
        from minint.ui.main_window import _playlist_second_line

        assert "11 tracks" in _playlist_second_line(
            {"count": 11, "count_unit": "tracks"})
        assert "11 videos" in _playlist_second_line({"count": 11})
        # 구성 우선 — tracks가 있으면 count_unit 폴백에 닿지 않는다.
        assert "11 tracks" not in _playlist_second_line(
            {"tracks": 5, "count": 11, "count_unit": "tracks"})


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
            ("/Users/jskim/Documents/Minint/main.py", "video"),
        ],
    )
    def test_youtube_routing_boundaries(self, url, expected):
        assert detect_content_type(url) == expected

    def test_unknown(self):
        assert detect_content_type("https://example.com/video") == "video"


class TestStreamedDisplayKind:
    """[T-7] 종료 YT live 표시 — 라우팅(VOD)과 분리, STREAMED 표기, 폴백 없음."""

    def test_was_live_displays_streamed(self):
        assert detect_log_content_kind(
            "https://www.youtube.com/watch?v=x",
            {"is_live": False, "was_live": True}) == "streamed"
        assert detect_log_content_kind(
            "https://www.youtube.com/watch?v=x",
            {"is_live": False, "live_status": "was_live"}) == "streamed"

    def test_ongoing_live_still_live(self):
        assert detect_log_content_kind(
            "https://www.youtube.com/watch?v=x",
            {"is_live": True, "live_status": "is_live"}) == "live"

    def test_streamed_roles_mapped(self):
        import re

        from minint.ui.log_console import _role_color
        from minint.ui.task_card_text import _KIND_ROLE
        from minint.ui.theme import LOG_COLOR_KIND_STREAMED

        assert re.fullmatch(r"#[0-9a-fA-F]{6}", LOG_COLOR_KIND_STREAMED)
        assert _KIND_ROLE["STREAMED"] == "kind_streamed"
        assert _role_color("kind_streamed") == LOG_COLOR_KIND_STREAMED

    def test_entry_end_row_tints_teal(self):
        """END행도 틸 — 치지직 종료 live."""
        from minint.core.media import format_entry_table

        _, _, spans = format_entry_table(
            [{"title": "E", "kind": "END",
              "url": "https://chzzk.naver.com/live/x",
              "live_state": "ended"}],
            checked=set(), focus=0)
        flat = [(t, r) for line in spans for (t, r) in (line or [])]
        assert any("END" in t for (t, r) in flat), flat
        assert any(r == "kind_streamed_dim" for _, r in flat)

    def test_entry_live_row_mint(self):
        """목록 잔류 live행은 [LIVE] 민트 — 비활성 dim과 합성 (T-19).
        종료 틸(STREAMED·END)과 구분된다."""
        from minint.core.media import format_entry_table

        _, _, spans = format_entry_table(
            [{"title": "L", "kind": "LIVE", "url": "u1", "live_state": "live"},
             {"title": "V", "kind": "video", "url": "u2"}],
            checked={1}, focus=1)
        flat = [(t, r) for line in spans for (t, r) in (line or [])]
        assert any("[LIVE]" in t for (t, r) in flat), flat
        assert any(r == "kind_live_dim" for _, r in flat)
        assert any(r == "accent" for _, r in flat)


class TestLiveTextRole:
    def test_entry_live_row_mint(self):
        from minint.core.media import format_entry_table

        _, _, spans = format_entry_table(
            [{"title": "L", "kind": "LIVE",
              "url": "u", "live_state": "live"}],
            checked=set(), focus=0)
        flat = [(t, r) for line in spans for (t, r) in (line or [])]
        assert any("[LIVE]" in t for (t, r) in flat), flat
        assert any(r == "kind_live_dim" for _, r in flat)


class TestNoIsLiveFallback:
    """[T-22] is_live 단독은 근거 아님 — live_status 없이 unknown."""

    def test_is_live_only_is_unknown(self):
        from minint.pipeline.classifier_service import ItemClassifier as IC

        assert IC.resolve_live_state({"is_live": True}) == "unknown"
        assert IC.resolve_live_state({"is_live": False}) == "unknown"


class TestContainerNormalizer:
    """[T-24] 용기 종류 단일 출처 — video|Playlist|clip."""

    def test_tab_is_playlist(self):
        from minint.pipeline.classifier_service import ItemClassifier as IC

        assert IC.normalize_container(
            "https://www.youtube.com/playlist?list=x",
            {"ie_key": "YoutubeTab"}) == "Playlist"

    def test_clip_paths(self):
        from minint.pipeline.classifier_service import ItemClassifier as IC

        assert IC.normalize_container(
            "https://chzzk.naver.com/clips/abc", {}) == "clip"
        assert IC.normalize_container(
            "https://www.youtube.com/clip/abc", {}) == "clip"
        assert IC.normalize_container(
            "https://youtu.be/x", {"clip_id": "c1"}) == "clip"

    def test_video_default_and_shorts_not_guessed(self):
        from minint.pipeline.classifier_service import ItemClassifier as IC

        assert IC.normalize_container(
            "https://www.youtube.com/watch?v=x", {}) == "video"
        # /shorts/ 경로로 쇼츠 추측 금지 (BUG-18).
        assert IC.normalize_container(
            "https://www.youtube.com/shorts/x", {}) == "video"
        assert IC.normalize_container(None, None) == "video"


class TestWasEverLiveBit:
    """[T-23] 종료 증거 비트 — over 뭉뚱그림과 분리."""

    def test_bit(self):
        from minint.pipeline.classifier_service import ItemClassifier as IC

        assert IC.was_ever_live({"was_live": True}) is True
        assert IC.was_ever_live({"live_status": "was_live"}) is True
        assert IC.was_ever_live({"live_status": "not_live"}) is False
        assert IC.was_ever_live({"is_live": True}) is False
        assert IC.was_ever_live({}) is False
        assert IC.was_ever_live(None) is False

    def test_upcoming_passthrough(self):
        from minint.core.content_type import _yt_kind_from_info

        assert _yt_kind_from_info(
            {"is_live": False, "live_status": "is_upcoming"}) == "upcoming"


class TestGateBadges:
    def test_badges_rendered(self):
        from minint.core.media import format_entry_table

        _, _, spans = format_entry_table(
            [{"title": "M", "kind": "video", "url": "u",
              "badges": ["MEMBERSHIP", "ADULT"]}],
            checked={0}, focus=0)
        flat = [(t, r) for line in spans for (t, r) in (line or [])]
        assert any("[MEMBERSHIP]" in t for (t, r) in flat), flat
        assert any("[ADULT]" in t for (t, r) in flat), flat
        assert any(r == "info" for _, r in flat)
