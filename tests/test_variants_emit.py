"""M3b-a — variants 방출·흡입 (dual-write, 동작 동일)."""

from minint.media.variant import split_variant_dicts, variants_from_lists


def test_split_roundtrip():
    v = [{"id": "399", "ext": "mp4"}, {"id": "251", "ext": "webm"}]
    a = [{"id": "140", "ext": "m4a"}]
    vs = variants_from_lists(v, a)
    rv, ra = split_variant_dicts(vs)
    assert rv == v and ra == a  # meta 참조 — 동일 객체
    assert split_variant_dicts([]) == ([], [])
    assert split_variant_dicts(None) == ([], [])


def test_chzzk_emission_carries_variants(monkeypatch):
    """분석 방출 dict에 variants 동봉 (v/a와 parity)."""
    import minint.workers.analyzer as aw_mod
    from minint.workers.analyzer import AnalyzeWorker

    muxed = [
        {"id": "1080p", "height": 1080, "fps": 60, "bitrate": 2000,
         "url": "https://cdn.example/v1080.mp4", "ext": "mp4",
         "protocol": "https", "vcodec": "H.264", "acodec": "AAC"},
    ]
    real = {"id": "MP4A02_128", "height": 0, "fps": 0, "bitrate": 128,
            "abr": 128, "asr": 48000,
            "url": "https://cdn.example/a.m4a", "ext": "m4a",
            "protocol": "https", "vcodec": "none", "acodec": "mp4a.40.2"}
    monkeypatch.setattr(
        aw_mod, "analyze_chzzk_vod_api",
        lambda url: {"title": "t", "formats": muxed + [real]})
    got = []
    w = AnalyzeWorker("https://chzzk.naver.com/video/1", cfg={})
    w.result_ready.connect(got.append)
    w.run()
    data = got[0]
    assert "variants" in data
    _rv, ra = split_variant_dicts(data["variants"])
    assert [e["id"] for e in ra] == ["MP4A02_128"]
    assert ra[0]["abr"] == 128 and ra[0]["asr"] == 48000


def test_overlay_accepts_variants():
    """컨트롤러 variants 흡입 == v/a 직접과 동일 행."""
    from minint.ui.components.format_picker_overlay import FormatPickerController

    v = [{"format_id": "399", "height": 1080, "fps": 60, "tbr": 2000,
          "vcodec": "avc1", "acodec": "none", "ext": "mp4", "protocol": "https"}]
    a = [{"format_id": "140", "abr": 128, "acodec": "mp4a.40.2",
          "ext": "m4a", "protocol": "https"}]
    vs = variants_from_lists(v, a)
    c2 = FormatPickerController(variants=vs)
    assert [r.id for r in c2._v_rows] == ["399"]
    assert [r.id for r in c2._a_rows] == ["140"]
    c2.update_data(variants=vs)
    assert [r.id for r in c2._v_rows] == ["399"]
