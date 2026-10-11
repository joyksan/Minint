"""URL 정규화 및 플레이리스트 파라미터 정제 테스트."""

from minint.control.controller import MediaController
from minint.core.url_normalizer import strip_playlist_context
from minint.workers.analyzer import AnalyzeWorker


def test_video_with_list_is_single_video():
    """영상 ID가 있으면 단독 영상 — 목록·추적 파라미터를 벗긴다 (표준 정규화).

    watch?v+list·youtu.be+list·index/pp/si 공존이 모두 단독 영상이다.
    t=시작 위치는 유지한다.
    """
    cases = [
        # youtu.be 단축 URL
        ("https://youtu.be/bEwIW8Ldelk?list=PLGPghxyurUFI",
         "https://youtu.be/bEwIW8Ldelk"),
        ("https://youtu.be/bEwIW8Ldelk?list=PLGPghxyurUFI&si=abc1234&t=10",
         "https://youtu.be/bEwIW8Ldelk?t=10"),
        # watch?v= 표준 URL (사용자 제보 케이스)
        ("https://www.youtube.com/watch?v=02KRAshCG0w&list=PLGPghxyurUFI",
         "https://www.youtube.com/watch?v=02KRAshCG0w"),
        ("https://www.youtube.com/watch?v=02KRAshCG0w&list=PLGPghxyurUFI&pp=sAgC",
         "https://www.youtube.com/watch?v=02KRAshCG0w"),
        ("https://www.youtube.com/watch?v=02KRAshCG0w&list=PLGPghxyurUFI&index=1&pp=iAQB8AUBsAgC",
         "https://www.youtube.com/watch?v=02KRAshCG0w"),
        ("https://www.youtube.com/watch?v=jn4SrymuA7U&list=PLGPghxyurUFI&index=3&pp=iAQB8AUBsAgC",
         "https://www.youtube.com/watch?v=jn4SrymuA7U"),
        ("https://www.youtube.com/watch?list=PLGPghxyurUFI&v=bEwIW8Ldelk",
         "https://www.youtube.com/watch?v=bEwIW8Ldelk"),
        ("https://youtu.be/3UJZ8CndI8Y?si=zV-gs38HzfAogysk",
         "https://youtu.be/3UJZ8CndI8Y"),
        # music.youtube.com
        ("https://music.youtube.com/watch?v=bEwIW8Ldelk&list=PLGPghxyurUFI",
         "https://music.youtube.com/watch?v=bEwIW8Ldelk"),
        # shorts / live + list
        ("https://www.youtube.com/shorts/bEwIW8Ldelk?list=PLGPghxyurUFI",
         "https://www.youtube.com/shorts/bEwIW8Ldelk"),
        ("https://www.youtube.com/live/bEwIW8Ldelk?list=PLGPghxyurUFI",
         "https://www.youtube.com/live/bEwIW8Ldelk"),
    ]

    for url, want in cases:
        assert strip_playlist_context(url) == want, f"실패: {url}"


def test_empty_list_param_still_cleaned():
    """값 없는 list= 는 무의미 파라미터라 기존 규칙으로 벗긴다."""
    assert (
        strip_playlist_context("https://www.youtube.com/watch?v=bEwIW8Ldelk&list=")
        == "https://www.youtube.com/watch?v=bEwIW8Ldelk"
    )


def test_is_playlist_url():
    """목록 URL 판별 — list= 있고 영상 ID 없음. 영상+목록은 단독 영상."""
    from minint.core.url_normalizer import is_playlist_url

    assert is_playlist_url("https://www.youtube.com/playlist?list=PLGPghxyurUFI")
    assert not is_playlist_url(
        "https://www.youtube.com/watch?v=02KRAshCG0w&list=PLGPghxyurUFI&pp=sAgC"
    )
    assert not is_playlist_url("https://youtu.be/bEwIW8Ldelk?list=PLGPghxyurUFI")
    assert not is_playlist_url("https://youtu.be/bEwIW8Ldelk")
    assert not is_playlist_url("https://www.youtube.com/watch?v=bEwIW8Ldelk")
    assert not is_playlist_url("https://chzzk.naver.com/video/1?list=PLx")
    assert not is_playlist_url("")


def test_identity_keys():
    """중복 판정 키 — 영상/목록/페이지."""
    from minint.core.url_normalizer import (
        page_identity_key,
        youtube_playlist_id,
        youtube_video_id,
    )

    assert youtube_video_id(
        "https://www.youtube.com/watch?v=02KRAshCG0w&list=PLGPghxyurUFI"
    ) == "02KRAshCG0w"
    assert youtube_playlist_id(
        "https://www.youtube.com/watch?v=02KRAshCG0w&list=PLGPghxyurUFI"
    ) == "PLGPghxyurUFI"
    assert youtube_playlist_id(
        "https://www.youtube.com/playlist?list=PLGPghxyurUFI"
    ) == "PLGPghxyurUFI"
    assert youtube_playlist_id("https://youtu.be/bEwIW8Ldelk") == ""
    assert page_identity_key("https://www.youtube.com/@nbuna/videos") == "@nbuna|videos"
    assert page_identity_key("https://www.youtube.com/@nbuna/playlists") == "@nbuna|playlists"
    assert page_identity_key("https://www.youtube.com/@NBUNA/videos") == "@nbuna|videos"
    assert page_identity_key("https://www.youtube.com/@nbuna") == "@nbuna|featured"
    assert page_identity_key("https://www.youtube.com/channel/UC123/videos") == "channel/UC123|videos"
    assert page_identity_key("https://www.youtube.com/watch?v=bEwIW8Ldelk") == ""
    assert page_identity_key("https://www.youtube.com/playlist?list=PLX") == ""


def test_page_tab_kind():
    """채널 탭 종류 — 목록 카드 KIND 표시용."""
    from minint.core.url_normalizer import page_tab_kind

    assert page_tab_kind("https://www.youtube.com/@nbuna/videos") == "videos"
    assert page_tab_kind("https://www.youtube.com/@nbuna/shorts") == "shorts"
    assert page_tab_kind("https://www.youtube.com/@nbuna/streams") == "streams"
    assert page_tab_kind("https://www.youtube.com/@nbuna/releases") == "releases"
    assert page_tab_kind("https://www.youtube.com/@nbuna/playlists") == "playlists"
    assert page_tab_kind("https://www.youtube.com/@nbuna/podcasts") == "podcasts"
    assert page_tab_kind("https://www.youtube.com/@nbuna/featured") == "featured"
    assert page_tab_kind("https://www.youtube.com/@nbuna") == "featured"
    assert page_tab_kind("https://www.youtube.com/channel/UC123") == "featured"
    assert page_tab_kind("https://www.youtube.com/user/oldname") == "featured"
    assert page_tab_kind("https://www.youtube.com/watch?v=bEwIW8Ldelk") == ""
    assert page_tab_kind("https://chzzk.naver.com/video/1") == ""


def test_batch_list_fields_default():
    """목록 필드 기본값 — BatchGroup이 표시 SSOT를 든다."""
    from minint.core.task_model import BatchGroup

    b = BatchGroup()
    assert b.entries == [] and b.selected == [] and b.expanded == {}
    assert b.page_tab == "" and b.kind == "" and b.platform == ""


def test_keep_pure_playlist_urls_intact():
    """순수 플레이리스트 URL은 변경 없이 그대로 보존."""
    pure_playlists = [
        "https://www.youtube.com/playlist?list=PLGPghxyurUFI",
        "https://music.youtube.com/playlist?list=PLGPghxyurUFI",
        "https://m.youtube.com/playlist?list=PLGPghxyurUFI",
    ]
    for url in pure_playlists:
        assert strip_playlist_context(url) == url


def test_other_platforms_unaffected():
    """치지직, 트위치 등 타 플랫폼 URL은 영향을 받지 않음."""
    other_urls = [
        "https://chzzk.naver.com/video/12345?list=foo",
        "https://twitch.tv/videos/12345",
    ]
    for url in other_urls:
        assert strip_playlist_context(url) == url


def test_parse_targets_normalizes_video_urls():
    """controller.parse_targets가 영상 URL의 목록 맥락을 벗긴다."""
    raw = (
        "https://youtu.be/bEwIW8Ldelk?list=PLGPghxyurUFI\n"
        "https://www.youtube.com/playlist?list=PLGPghxyurUFI\n"
    )
    targets = MediaController.parse_targets(raw)
    assert targets == [
        "https://youtu.be/bEwIW8Ldelk",
        "https://www.youtube.com/playlist?list=PLGPghxyurUFI",
    ]


def test_analyzer_worker_normalizes_video_url():
    """AnalyzeWorker 생성 시 영상 URL은 목록 맥락을 벗긴다 (단독 분석용)."""
    worker = AnalyzeWorker(
        "https://youtu.be/bEwIW8Ldelk?list=PLGPghxyurUFI",
        cfg={},
    )
    assert worker.target_url == "https://youtu.be/bEwIW8Ldelk"


def test_classify_video_with_list_as_video():
    """영상 ID 있으면 단독 video — 목록+추적 파라미터는 맥락일 뿐."""
    from minint.pipeline.classifier_service import ItemClassifier

    assert (
        ItemClassifier.classify_target_kind(
            "https://www.youtube.com/watch?v=02KRAshCG0w&list=PLGPghxyurUFI&pp=sAgC"
        )
        == "video"
    )
    assert (
        ItemClassifier.classify_target_kind(
            "https://youtu.be/bEwIW8Ldelk?list=PLGPghxyurUFI"
        )
        == "video"
    )
    assert (
        ItemClassifier.classify_target_kind(
            "https://www.youtube.com/playlist?list=PLGPghxyurUFI"
        )
        == "Playlist"
    )
    assert (
        ItemClassifier.classify_target_kind("https://youtu.be/bEwIW8Ldelk")
        == "video"
    )
    assert (
        ItemClassifier.classify_target_kind(
            "https://www.youtube.com/watch?v=bEwIW8Ldelk"
        )
        == "video"
    )


class TestYoutubeVideoId:
    """`youtube_video_id` — 결론·진행줄 `[id]` 접두용 ID 추출."""

    def test_watch_and_short_forms(self):
        from minint.core.url_normalizer import youtube_video_id

        assert youtube_video_id(
            "https://www.youtube.com/watch?v=kW4nifkpgFY") == "kW4nifkpgFY"
        assert youtube_video_id(
            "https://www.youtube.com/watch?v=kW4nifkpgFY&list=PLx&index=11"
        ) == "kW4nifkpgFY"
        assert youtube_video_id("https://youtu.be/kW4nifkpgFY") == "kW4nifkpgFY"
        assert youtube_video_id(
            "https://www.youtube.com/shorts/kW4nifkpgFY") == "kW4nifkpgFY"
        assert youtube_video_id(
            "https://www.youtube.com/live/kW4nifkpgFY") == "kW4nifkpgFY"

    def test_non_video_urls_yield_empty(self):
        from minint.core.url_normalizer import youtube_video_id

        assert youtube_video_id(
            "https://www.youtube.com/playlist?list=PLGPghxyurUFI") == ""
        assert youtube_video_id("https://chzzk.naver.com/video/12345") == ""
        assert youtube_video_id("") == ""
        assert youtube_video_id(None) == ""

