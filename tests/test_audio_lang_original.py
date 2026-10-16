"""원본 오디오 추적 — 선호도 우선 선택 + base id + [lang] 태그."""
from minint.core.media import (
    audio_lang_tag,
    format_analysis_card_spans,
    keep_original_audio_only,
)


def _a(fid, pref=None, lang=None):
    d = {"id": fid, "format_id": fid, "abr": 126, "acodec": "opus"}
    if pref is not None:
        d["language_preference"] = pref
    if lang is not None:
        d["language"] = lang
    return d


def _v():
    return [{"height": 1080, "fps": 60, "tbr": 679.0, "vcodec": "av01",
             "acodec": "none", "format_id": "399", "id": "399"}]


def test_preference_beats_suffix_heuristic():
    """선호도 10이 접미사 최대값(251-4)을 이긴다."""
    items = [_a("251", -1, "id"), _a("251-2", 10, "ko"), _a("251-4", -1, "en")]
    assert [x["id"] for x in keep_original_audio_only(items)] == ["251-2"]


def test_no_preference_falls_back_to_max_suffix():
    """표식 전무 시 구 휴리스틱 그대로 (bare 유지 + 최대 접미사)."""
    items = [_a("251"), _a("251-2"), _a("251-4")]
    assert [x["id"] for x in keep_original_audio_only(items)] == ["251", "251-4"]
    assert [x["id"] for x in keep_original_audio_only([_a("251-drc")])] == ["251-drc"]


def test_lang_tag_normalizes():
    assert audio_lang_tag("en-US") == "en"
    assert audio_lang_tag("ko") == "ko"
    assert audio_lang_tag("id") == "id"
    assert audio_lang_tag(None) is None
    assert audio_lang_tag("") is None
    assert audio_lang_tag("und") is None
    assert audio_lang_tag("english") is None


def _card_text(a_list):
    spans = format_analysis_card_spans(_v(), a_list, media_kind="VOD", availability="public")
    return "".join(t for t, _r in spans)


def test_card_shows_base_id_with_lang_tag():
    assert _card_text([_a("251-2", 10, "ko")]).endswith("(399·251) [ko]")


def test_card_keeps_full_suffix_without_language():
    assert _card_text([_a("251-2")]).endswith("(399·251-2)")


def test_format_sort_pins_lang_first():
    """best-audio 원본 추적 — 소트에 lang 명시."""
    from types import SimpleNamespace

    from minint.pipeline.target_downloader.options import _make_ytdl_opts

    ctx = SimpleNamespace(
        cfg={"download_path": "/tmp", "audio_only": False,
             "max_video_res": "none", "retries": 1, "fragment_retries": 1,
             "concurrent_fragments": 1},
        logger=None, v_sel="auto", a_sel="auto")

    assert _make_ytdl_opts(ctx, {}, "https://youtu.be/x")["format_sort"] == ["lang"]


def test_force_redownload_lifts_nooverwrites():
    """명시 R — force 시 nooverwrites 해제 (덮어쓰기)."""
    from types import SimpleNamespace

    from minint.pipeline.target_downloader.options import _make_ytdl_opts

    def _ctx(force):
        return SimpleNamespace(
            cfg={"download_path": "/tmp", "audio_only": False,
                 "max_video_res": "none", "retries": 1, "fragment_retries": 1,
                 "concurrent_fragments": 1, "force_redownload": force},
            logger=None, v_sel="auto", a_sel="auto")

    assert _make_ytdl_opts(_ctx(False), {}, "https://youtu.be/x")["nooverwrites"] is True
    assert _make_ytdl_opts(_ctx(True), {}, "https://youtu.be/x")["nooverwrites"] is False


def test_live_thumb_url_picks_largest_http():
    """A-5b — info 썸네일 중 최대 해상도 http만."""
    from minint.pipeline.live_recorder_handler import _live_thumb_url

    info = {"thumbnails": [
        {"url": "http://x/s.jpg", "width": 120, "height": 90},
        {"url": "http://x/m.jpg", "width": 640, "height": 480},
        {"url": "http://x/l.jpg", "width": 1280, "height": 720},
        {"url": "file:///local.jpg", "width": 9999, "height": 9999},
    ]}
    assert _live_thumb_url(info) == "http://x/l.jpg"
    assert _live_thumb_url({}) == ""
    assert _live_thumb_url(None) == ""
    assert _live_thumb_url({"thumbnails": "nope"}) == ""
