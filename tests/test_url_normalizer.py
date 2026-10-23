"""URL 정규화 및 플레이리스트 의도 해소 테스트."""

import pytest

from minint.control.controller import MediaController
from minint.core.url_normalizer import (
    normalize_target_url,
    strip_playlist_context,
)
from minint.workers.analyzer import AnalyzeWorker


def test_tracking_strip_preserves_functional_params():
    """추적 정리 — pp/si는 벗기고 v/list/index/t는 보존한다 (의미 보존)."""
    cases = [
        ("https://www.youtube.com/watch?v=02KRAshCG0w&list=PLGPghxyurUFI&pp=sAgC",
         "https://www.youtube.com/watch?v=02KRAshCG0w&list=PLGPghxyurUFI"),
        ("https://youtu.be/bEwIW8Ldelk?list=PLGPghxyurUFI&si=abc1234&t=10",
         "https://youtu.be/bEwIW8Ldelk?list=PLGPghxyurUFI&t=10"),
        ("https://youtu.be/3UJZ8CndI8Y?si=zV-gs38HzfAogysk",
         "https://youtu.be/3UJZ8CndI8Y"),
        ("https://www.youtube.com/watch?v=02KRAshCG0w&list=PLGPghxyurUFI",
         "https://www.youtube.com/watch?v=02KRAshCG0w&list=PLGPghxyurUFI"),
        ("https://music.youtube.com/watch?v=bEwIW8Ldelk&list=PLGPghxyurUFI",
         "https://music.youtube.com/watch?v=bEwIW8Ldelk&list=PLGPghxyurUFI"),
    ]
    for url, want in cases:
        assert strip_playlist_context(url) == want, f"실패: {url}"


def test_video_with_list_intent_resolution():
    """의도 해소 — 카드 출처(pp)는 통째로, 맨몸·회차·믹스는 단독으로."""
    # 카드 우클릭 (pp 동반) → playlist 통째
    assert normalize_target_url(
        "https://www.youtube.com/watch?v=XoziXabRRus&list=PLUQKJP1sVuNPoxl23F2bY3sy0HsQlCfwd&pp=8AUB"
    ) == "https://www.youtube.com/playlist?list=PLUQKJP1sVuNPoxl23F2bY3sy0HsQlCfwd"
    # 주소창 복사 (맨몸) → 단독
    assert normalize_target_url(
        "https://www.youtube.com/watch?v=XoziXabRRus&list=PLUQKJP1sVuNPoxl23F2bY3sy0HsQlCfwd"
    ) == "https://www.youtube.com/watch?v=XoziXabRRus"
    # 특정 회차 지정 → 단독
    assert normalize_target_url(
        "https://www.youtube.com/watch?v=03oWQK--buY&list=PLUQKJP1sVuNPoxl23F2bY3sy0HsQlCfwd&index=8&pp=iAQB8AUB"
    ) == "https://www.youtube.com/watch?v=03oWQK--buY"
    # 사적 목록(LL) → 보존 후 차단 (단독 폴백 없음)
    assert normalize_target_url(
        "https://www.youtube.com/watch?v=k0ZyU1IFArU&list=LL&pp=iAQB0gcJCR4DOCosWNinsAgC"
    ) == "https://www.youtube.com/watch?v=k0ZyU1IFArU&list=LL"
    # 순수 목록 → 그대로
    assert normalize_target_url(
        "https://www.youtube.com/playlist?list=PLUQKJP1sVuNPoxl23F2bY3sy0HsQlCfwd"
    ) == "https://www.youtube.com/playlist?list=PLUQKJP1sVuNPoxl23F2bY3sy0HsQlCfwd"


def test_radio_mix_falls_back_to_single():
    """RD 믹스는 단독 폴백 — 전곡 확장이 사고다."""
    from minint.core.url_normalizer import is_radio_mix

    url = "https://www.youtube.com/watch?v=dQw4w9WgXcQ&list=RDEMx1234567890&start_radio=1"
    assert is_radio_mix(url)
    assert normalize_target_url(url) == "https://www.youtube.com/watch?v=dQw4w9WgXcQ"


def test_system_lists_blocked_not_fallback():
    """LL/WL은 보존 후 차단 — 단독 폴백 없음 (worker가 막는다)."""
    from minint.core.url_normalizer import system_blocked_list

    ll = "https://www.youtube.com/watch?v=k0ZyU1IFArU&list=LL&pp=iAQB0gcJCR4DOCosWNinsAgC"
    wl = "https://www.youtube.com/playlist?list=WL"
    assert system_blocked_list(ll) == "LL"
    assert system_blocked_list(wl) == "WL"
    assert system_blocked_list(
        "https://www.youtube.com/watch?v=XoziXabRRus&list=PLUQKJP1sVuNPoxl23F2bY3sy0HsQlCfwd"
    ) == ""
    # 차단 대상은 목록 맥락을 유지한다 (조용한 단독 전환 금지)
    assert "list=LL" in normalize_target_url(ll)


def test_normalize_is_idempotent():
    """멱등 — 2회 적용해도 동일 (입력창 재기입·워커 이중 정규화 안전)."""
    raws = [
        "https://www.youtube.com/watch?v=XoziXabRRus&list=PLUQKJP1sVuNPoxl23F2bY3sy0HsQlCfwd&pp=8AUB",
        "https://www.youtube.com/watch?v=XoziXabRRus&list=PLUQKJP1sVuNPoxl23F2bY3sy0HsQlCfwd",
        "https://www.youtube.com/playlist?list=PLUQKJP1sVuNPoxl23F2bY3sy0HsQlCfwd",
        "https://www.youtube.com/watch?v=bEwIW8Ldelk",
    ]
    for url in raws:
        once = normalize_target_url(url)
        assert normalize_target_url(once) == once, f"비멱등: {url}"


def test_empty_list_param_still_cleaned():
    """값 없는 list= 는 무의미 파라미터라 벗긴다."""
    assert (
        strip_playlist_context("https://www.youtube.com/watch?v=bEwIW8Ldelk&list=")
        == "https://www.youtube.com/watch?v=bEwIW8Ldelk"
    )


def test_is_playlist_url():
    """목록 형태 판별 — list= 있고 사적(LL/WL) 아님. 의도 해소는 별도."""
    from minint.core.url_normalizer import is_playlist_url

    assert is_playlist_url("https://www.youtube.com/playlist?list=PLGPghxyurUFI")
    assert is_playlist_url(
        "https://www.youtube.com/watch?v=02KRAshCG0w&list=PLGPghxyurUFI&pp=sAgC"
    )
    assert not is_playlist_url(
        "https://www.youtube.com/watch?v=k0ZyU1IFArU&list=LL")
    assert not is_playlist_url("https://www.youtube.com/playlist?list=WL")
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
    """controller.parse_targets가 의도를 해소한다."""
    raw = (
        "https://youtu.be/bEwIW8Ldelk?list=PLGPghxyurUFI\n"
        "https://www.youtube.com/playlist?list=PLGPghxyurUFI\n"
    )
    targets = MediaController.parse_targets(raw)
    assert targets == [
        "https://youtu.be/bEwIW8Ldelk",
        "https://www.youtube.com/playlist?list=PLGPghxyurUFI",
    ]


def test_parse_targets_card_origin_becomes_playlist():
    """카드 출처(v+list+pp)는 통째 playlist로 수렴한다."""
    raw = "https://www.youtube.com/watch?v=XoziXabRRus&list=PLUQKJP1sVuNPoxl23F2bY3sy0HsQlCfwd&pp=8AUB\n"
    assert MediaController.parse_targets(raw) == [
        "https://www.youtube.com/playlist?list=PLUQKJP1sVuNPoxl23F2bY3sy0HsQlCfwd"
    ]


def test_analyzer_worker_normalizes_video_url():
    """AnalyzeWorker 생성 시 맨몸 영상 URL은 단독으로 해소된다."""
    worker = AnalyzeWorker(
        "https://youtu.be/bEwIW8Ldelk?list=PLGPghxyurUFI",
        cfg={},
    )
    assert worker.target_url == "https://youtu.be/bEwIW8Ldelk"


def test_analyzer_worker_blocks_system_list_precard():
    """LL/WL은 네트워크 전에 차단 사건으로 — 카드 이전 문지기."""
    from minint.core.url_normalizer import system_blocked_list
    from minint.foundation.diagnostics import error_log_handler as log_error

    assert system_blocked_list(
        "https://www.youtube.com/watch?v=k0ZyU1IFArU&list=LL") == "LL"
    err = log_error.AnalysisError(log_error.ErrorCode.LIKED_LIST, "")
    assert err.summary() == '"Liked videos" are not supported'
    assert err.detail == ""
    err2 = log_error.AnalysisError(log_error.ErrorCode.WATCH_LATER, "")
    assert err2.summary() == '"Watch later" are not supported'


def test_classify_intent_kinds():
    """원시 줄 종류 — 카드 출처·list 단독은 Playlist, 나머지는 video."""
    from minint.pipeline.classifier_service import ItemClassifier

    assert (
        ItemClassifier.classify_target_kind(
            "https://www.youtube.com/watch?v=02KRAshCG0w&list=PLGPghxyurUFI&pp=sAgC"
        )
        == "Playlist"
    )
    assert (
        ItemClassifier.classify_target_kind(
            "https://www.youtube.com/watch?v=02KRAshCG0w&list=PLGPghxyurUFI"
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


def test_private_playlist_markers():
    """사적 플리 yt-dlp 원문 → PRIVATE_PLAYLIST (F12 원문 보존)."""
    from minint.foundation.diagnostics import error_log_handler as log_error

    err = log_error.classify(
        "ERROR: [youtube:tab] PLUQKJP1sVuN: This playlist is private, "
        "use --cookies to access")
    assert err.code is log_error.ErrorCode.PRIVATE_PLAYLIST
    assert err.detail != ""
    assert err.summary() == "private/unknown playlist (set up account cookies)"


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


class TestSchemeGate:
    """[G-1] 비-http(s) 스킴은 normalize 진입에서 거부한다 (단일 초크)."""

    @pytest.mark.parametrize("bad", [
        "file:///etc/passwd",
        "file://C:/Windows/win.ini",
        "javascript:alert(1)",
        "data:text/html,<h1>x</h1>",
        "ftp://youtu.be/abcDEFghijk",
        "C:\\Users\\x\\video.mp4",
    ])
    def test_rejects_non_http_scheme(self, bad):
        with pytest.raises(ValueError):
            normalize_target_url(bad)

    def test_http_and_schemeless_unchanged(self):
        assert normalize_target_url(
            "https://youtu.be/bEwIW8Ldelk?si=abc1234"
        ) == "https://youtu.be/bEwIW8Ldelk"
        # 스킴 없는 문자열은 기존 동작 유지 (UI 게이트가 담당)
        assert normalize_target_url("afqweqasd") == "afqweqasd"


class TestBlockedHost:
    """[SEC] 사설호스트는 normalize 진입에서 거부한다 (DNS 없이 리터럴만)."""

    @pytest.mark.parametrize("bad", [
        "http://127.0.0.1/watch?v=abc",
        "http://localhost:4416/ping",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.5/x",
        "http://192.168.1.1/x",
        "http://[::1]/x",
        "http://0.0.0.0/x",
    ])
    def test_rejects_private_host(self, bad):
        with pytest.raises(ValueError):
            normalize_target_url(bad)

    def test_public_ip_and_domain_pass(self):
        assert normalize_target_url("http://93.184.216.34/x") == "http://93.184.216.34/x"
        assert normalize_target_url("https://chzzk.naver.com/video/123") == "https://chzzk.naver.com/video/123"
