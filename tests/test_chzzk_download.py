"""치지직 다운로드 — 포맷 URL 사용 계약 (실측: 전수 SKIP).

[왜 이 테스트가 있는가]
`_download_chzzk`가 API 결과의 최상위 `stream_url`을 요구했는데,
VOD·클립·라이브 API는 그 키를 절대 안 준다. 결과: 분석 OK 뒤
다운로드 100% `no stream url` SKIP. 포맷별 `url`이 진짜 스트림이다.
"""

from types import SimpleNamespace


def _ctx(tmp_path):
    return SimpleNamespace(
        cfg={"download_path": str(tmp_path)},
        current_item=SimpleNamespace(url="https://chzzk.naver.com/video/1"),
        failed_targets=[],
        v_sel="auto",
        a_sel="auto",
    )


def _vod_info():
    return {
        "title": "t", "video_no": "1", "channel_name": "c",
        "formats": [
            {"id": "PD_720P", "height": 720, "bitrate": 1000,
             "url": "https://cdn.example/v720.mp4",
             "vcodec": "H.264", "acodec": "AAC"},
            {"id": "PD_1080P", "height": 1080, "bitrate": 2000,
             "url": "https://cdn.example/v1080.mp4",
             "vcodec": "H.264", "acodec": "AAC"},
        ],
    }


def test_vod_download_uses_best_format_url(monkeypatch, tmp_path):
    """포맷 url로 받는다 — 최상위 stream_url 요구 금지."""
    import minint.pipeline.target_downloader.chzzk as chzzk_mod

    monkeypatch.setattr(
        chzzk_mod, "analyze_chzzk_vod_api", lambda url: _vod_info())
    got = {}
    monkeypatch.setattr(
        chzzk_mod, "_http_download",
        lambda ctx, url, out: got.setdefault("url", url) or True)

    assert chzzk_mod._download_chzzk(_ctx(tmp_path), "https://x", "vod") is True
    assert got["url"] == "https://cdn.example/v1080.mp4"


def test_vod_download_honors_picked_id(monkeypatch, tmp_path):
    """선택된 포맷 id가 있으면 그것을 받는다."""
    import minint.pipeline.target_downloader.chzzk as chzzk_mod

    monkeypatch.setattr(
        chzzk_mod, "analyze_chzzk_vod_api", lambda url: _vod_info())
    got = {}
    monkeypatch.setattr(
        chzzk_mod, "_http_download",
        lambda ctx, url, out: got.setdefault("url", url) or True)

    ctx = _ctx(tmp_path)
    ctx.v_sel = "PD_720P"
    assert chzzk_mod._download_chzzk(ctx, "https://x", "vod") is True
    assert got["url"] == "https://cdn.example/v720.mp4"


def test_no_usable_format_skips_honestly(monkeypatch, tmp_path):
    """받을 URL이 정말 없으면 스킵 — 침묵 실패가 아니라 명시."""
    import minint.pipeline.target_downloader.chzzk as chzzk_mod

    monkeypatch.setattr(
        chzzk_mod, "analyze_chzzk_vod_api",
        lambda url: {"title": "t", "formats": []})
    assert chzzk_mod._download_chzzk(_ctx(tmp_path), "https://x", "vod") == "skip"


def test_live_url_falls_back_to_live_handler(monkeypatch, tmp_path):
    """VOD API가 빈손이면 /live/ URL은 라이브 핸들러로 넘긴다.

    [왜 핸들러에서 폴백하는가] 분류기는 URL 추측 금지 계약이 있다.
    핸들러는 API 판정(PROGRESS)이 나올 때만 라이브로 간다 — 추측이 아니라
    확인 후 위임이다.
    """
    import minint.pipeline.target_downloader.chzzk as chzzk_mod

    monkeypatch.setattr(
        chzzk_mod, "analyze_chzzk_vod_api",
        lambda url: {"title": "t", "formats": []})
    called = {}
    monkeypatch.setattr(
        chzzk_mod, "_download_chzzk_live",
        lambda ctx, url: called.setdefault("live", True) or True)

    ctx = _ctx(tmp_path)
    assert chzzk_mod._download_chzzk(
        ctx, "https://chzzk.naver.com/live/abc123", "vod") is True
    assert called == {"live": True}


def test_ended_live_skips_not_fails(monkeypatch, tmp_path):
    """종료된 라이브는 FAIL이 아니라 스킵이다 — 다시보기가 없으니까."""
    import minint.pipeline.target_downloader.chzzk as chzzk_mod

    monkeypatch.setattr(
        chzzk_mod, "analyze_chzzk_vod_api",
        lambda url: {"title": "t", "formats": []})
    monkeypatch.setattr(
        chzzk_mod, "_download_chzzk_live",
        lambda ctx, url: (_ for _ in ()).throw(RuntimeError("chzzk live offline")))

    assert chzzk_mod._download_chzzk(
        _ctx(tmp_path), "https://chzzk.naver.com/live/abc123", "vod") == "skip"


def test_output_lands_in_download_path(monkeypatch, tmp_path):
    """출력은 download_path 안 — CWD 낙하 금지 (실측: 프로젝트 폴더행)."""
    import os

    import minint.pipeline.target_downloader.chzzk as chzzk_mod

    monkeypatch.setattr(
        chzzk_mod, "analyze_chzzk_vod_api",
        lambda url: {"title": "t", "video_no": "1", "channel_name": "c",
                     "formats": [{"id": "PD_720P", "height": 720,
                                  "bitrate": 1000,
                                  "url": "https://cdn.example/v.mp4"}]})
    got = {}
    monkeypatch.setattr(
        chzzk_mod, "_http_download",
        lambda ctx, url, out: got.setdefault("out", out) or True)

    sub = tmp_path / "Downloads"
    ctx = _ctx(tmp_path)
    ctx.cfg = {"download_path": str(sub)}
    assert chzzk_mod._download_chzzk(ctx, "https://x", "vod") is True
    assert os.path.dirname(got["out"]) == str(sub)
