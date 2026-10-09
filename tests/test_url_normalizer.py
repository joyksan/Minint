"""URL 정규화 및 플레이리스트 파라미터 정제 테스트."""

from minint.control.controller import MediaController
from minint.core.url_normalizer import strip_playlist_context
from minint.workers.analyzer import AnalyzeWorker


def test_strip_playlist_from_single_video_urls():
    """비디오 ID가 존재하는 단독 영상 URL에서 플레이리스트 파라미터 제거."""
    cases = [
        # youtu.be 단축 URL
        (
            "https://youtu.be/bEwIW8Ldelk?list=PLGPghxyurUFI",
            "https://youtu.be/bEwIW8Ldelk",
        ),
        (
            "https://youtu.be/bEwIW8Ldelk?list=PLGPghxyurUFI&si=abc1234&t=10",
            "https://youtu.be/bEwIW8Ldelk?si=abc1234&t=10",
        ),
        # watch?v= 표준 URL
        (
            "https://www.youtube.com/watch?v=bEwIW8Ldelk&list=PLGPghxyurUFI&index=3",
            "https://www.youtube.com/watch?v=bEwIW8Ldelk",
        ),
        (
            "https://www.youtube.com/watch?list=PLGPghxyurUFI&v=bEwIW8Ldelk",
            "https://www.youtube.com/watch?v=bEwIW8Ldelk",
        ),
        # music.youtube.com
        (
            "https://music.youtube.com/watch?v=bEwIW8Ldelk&list=PLGPghxyurUFI",
            "https://music.youtube.com/watch?v=bEwIW8Ldelk",
        ),
        # shorts
        (
            "https://www.youtube.com/shorts/bEwIW8Ldelk?list=PLGPghxyurUFI",
            "https://www.youtube.com/shorts/bEwIW8Ldelk",
        ),
        # live
        (
            "https://www.youtube.com/live/bEwIW8Ldelk?list=PLGPghxyurUFI",
            "https://www.youtube.com/live/bEwIW8Ldelk",
        ),
    ]

    for input_url, expected in cases:
        assert strip_playlist_context(input_url) == expected, f"실패: {input_url}"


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


def test_parse_targets_cleans_single_video_with_playlist():
    """controller.parse_targets가 youtu.be 등 단독 영상의 playlist 쿼리를 정규화."""
    raw = (
        "https://youtu.be/bEwIW8Ldelk?list=PLGPghxyurUFI\n"
        "https://www.youtube.com/playlist?list=PLGPghxyurUFI\n"
    )
    targets = MediaController.parse_targets(raw)
    assert targets == [
        "https://youtu.be/bEwIW8Ldelk",
        "https://www.youtube.com/playlist?list=PLGPghxyurUFI",
    ]


def test_analyzer_worker_normalizes_url():
    """AnalyzeWorker 생성 시 target_url이 단독 영상으로 자동 정규화."""
    worker = AnalyzeWorker(
        "https://youtu.be/bEwIW8Ldelk?list=PLGPghxyurUFI",
        cfg={},
    )
    assert worker.target_url == "https://youtu.be/bEwIW8Ldelk"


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

