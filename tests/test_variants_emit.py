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
    monkeypatch.setattr(
        aw_mod, "analyze_chzzk_vod_api",
        lambda url: {"title": "t", "formats": muxed})
    got = []
    w = AnalyzeWorker("https://chzzk.naver.com/video/1", cfg={})
    w.result_ready.connect(got.append)
    w.run()
    data = got[0]
    assert "variants" in data
    rv, ra = split_variant_dicts(data["variants"])
    assert rv == data["v_list"] and ra == data["a_list"]


def test_overlay_accepts_variants():
    """컨트롤러 variants 흡입 == v/a 직접과 동일 행."""
    from minint.ui.components.format_picker_overlay import FormatPickerController

    v = [{"format_id": "399", "height": 1080, "fps": 60, "tbr": 2000,
          "vcodec": "avc1", "acodec": "none", "ext": "mp4", "protocol": "https"}]
    a = [{"format_id": "140", "abr": 128, "acodec": "mp4a.40.2",
          "ext": "m4a", "protocol": "https"}]
    vs = variants_from_lists(v, a)
    c1 = FormatPickerController(v, a)
    c2 = FormatPickerController([], [], variants=vs)
    assert [(r.id, r.res) for r in c2._v_rows] == [(r.id, r.res) for r in c1._v_rows]
    assert [(r.id, r.codec) for r in c2._a_rows] == [(r.id, r.codec) for r in c1._a_rows]
    c2.update_data([], [], variants=vs)
    assert [(r.id, r.res) for r in c2._v_rows] == [(r.id, r.res) for r in c1._v_rows]
