"""치지직 포맷 데이터 계약 — ID·FPS·코덱 실측 고정.

[왜 이 테스트가 있는가]
- 라이브 m3u8 스캔이 CODECS/FRAME-RATE를 버리고 fps=0·H264/AAC
  하드코딩 + 변형 URI 통째를 id로 썼다 → FPS·ACODEC 공란 + 장문 ID.
- 클립 id가 다운로드 URL 통째였다 → 표·카드에 https가 그대로 노출.
- VOD/클립 dict에 ext/protocol이 없어 통합표 열을 채울 수 없었다.
"""

import minint.sites.chzzk_api as chzzk
from minint.media.variant import variants_from_lists


def _urlopen_manifest(monkeypatch, text):
    class _Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self, size=None):
            return text.encode("utf-8")

    monkeypatch.setattr(
        "urllib.request.urlopen", lambda req, timeout=None: _Resp())


_MANIFEST = """#EXTM3U
#EXT-X-STREAM-INF:BANDWIDTH=8384000,RESOLUTION=1920x1080,CODECS="avc1.64002A,mp4a.40.2",FRAME-RATE=60.000
chunklist_1080.m3u8?hdntl=exp123
#EXT-X-STREAM-INF:BANDWIDTH=192000,RESOLUTION=256x144,CODECS="avc1.4D000C,mp4a.40.2",FRAME-RATE=30.000
chunklist_144.m3u8?hdntl=exp123
"""


def test_live_m3u8_keeps_codecs_fps_and_short_ids(monkeypatch):
    """CODECS→v/acodec, FRAME-RATE→fps, id는 `hls-{height}p`."""
    _urlopen_manifest(monkeypatch, _MANIFEST)
    fmts = chzzk._fetch_m3u8_streams("https://live.example/master.m3u8", {})
    assert [f["id"] for f in fmts] == ["hls-1080p", "hls-144p"]
    top = fmts[0]
    assert top["fps"] == 60
    assert top["vcodec"] == "avc1.64002A"
    assert top["acodec"] == "mp4a.40.2"
    assert top["url"].endswith("chunklist_1080.m3u8?hdntl=exp123")
    assert all("hdntl" not in f["id"] for f in fmts)
    assert all(f["protocol"] == "m3u8" and f["ext"] == "mp4" for f in fmts)
    assert fmts[1]["fps"] == 30


def _patch_chzzk_net(monkeypatch, handler):
    monkeypatch.setattr(chzzk, "_chzzk_headers", lambda: {})
    monkeypatch.setattr(chzzk, "_get_json_with_auth_check", handler)


def test_clip_ids_are_short_not_urls(monkeypatch):
    """클립 id는 인코딩명 — URL 통째 금지, url은 따로 산다."""
    def _fake(url, headers):
        if "/detail" in url:
            return {"content": {
                "clipTitle": "t", "createdDate": "2026-01-01 00:00:00",
                "ownerChannel": {"channelName": "c"}}}
        if "play-info" in url:
            return {"content": {"inKey": "k", "videoId": "v"}}
        return {"videos": {"list": [
            {"encodingOption": {"name": "1080p", "height": 1080,
                                "fps": 30, "vcodec": "H.264",
                                "acodec": "AAC"},
             "bitrate": {"video": 8000},
             "source": "https://cdn.example/" + "x" * 80 + ".mp4"},
            {"encodingOption": {"name": "720p", "height": 720,
                                "fps": 30, "vcodec": "H.264",
                                "acodec": "AAC"},
             "bitrate": {"video": 4000},
             "source": "https://cdn.example/" + "y" * 80 + ".mp4"},
        ]}}

    _patch_chzzk_net(monkeypatch, _fake)
    info = chzzk.analyze_chzzk_clip_api("https://chzzk.naver.com/clips/abc123")
    ids = [f["id"] for f in info["formats"]]
    assert ids == ["1080p", "720p"]
    assert all("https" not in i for i in ids)
    assert all(f["url"].startswith("https://cdn.example/") for f in info["formats"])
    assert all(f["fps"] == 30 and f["acodec"] == "AAC" for f in info["formats"])
    assert all(f["ext"] == "mp4" and f["protocol"] == "https"
               for f in info["formats"])


def test_clip_duplicate_heights_stay_unique(monkeypatch):
    """같은 화질이 둘 나오면 `-2` 접미 — 다운로드 매칭 유일성."""
    def _fake(url, headers):
        if "/detail" in url:
            return {"content": {"clipTitle": "t"}}
        if "play-info" in url:
            return {"content": {"inKey": "k", "videoId": "v"}}
        item = {"encodingOption": {"name": "1080p", "height": 1080},
                "bitrate": {"video": 8000}, "source": "https://cdn.example/a.mp4"}
        return {"videos": {"list": [dict(item), dict(item)]}}

    _patch_chzzk_net(monkeypatch, _fake)
    info = chzzk.analyze_chzzk_clip_api("https://chzzk.naver.com/clips/abc123")
    assert [f["id"] for f in info["formats"]] == ["1080p", "1080p-2"]


def test_row_keeps_acodec_and_proto_for_combined():
    """결합형 행은 V+A+proto를 함께 기억한다 — 분리 표시 때 버림 금지."""
    from minint.ui.components.format_picker_overlay import (
        normalize_video_formats,
    )

    rows = normalize_video_formats([{
        "format_id": "hls-1080p", "height": 1080, "fps": 60,
        "tbr": 8384, "vcodec": "avc1.64002A", "acodec": "mp4a.40.2",
        "ext": "mp4", "protocol": "m3u8",
    }])
    (row,) = rows
    assert row.codec == "H264"
    assert row.acodec == "AAC-LC"
    assert row.fps == "60"
    assert row.proto == "m3u8"
    assert row.combined_cells() == (
        "hls-1080p", "mp4", "1080p", "60", "8.4M", "m3u8", "H264", "AAC-LC")


def test_plain_video_row_leaves_acodec_blank():
    """일반 영상(acodec none)은 결합 셀이 `-` — 기존 분리 표시 불변."""
    from minint.ui.components.format_picker_overlay import (
        normalize_video_formats,
    )

    (row,) = normalize_video_formats([{
        "format_id": "137", "height": 1080, "fps": 30,
        "tbr": 4200, "vcodec": "avc1.640028", "acodec": "none",
        "ext": "mp4",
    }])
    assert row.acodec == "-"
    assert row.video_cells() == (
        "137", "1080p", "30", "4.2M", "H264")


def test_vod_rep_id_kept_with_ext_proto(monkeypatch):
    """VOD `PD_…`는 표현식별자(코덱 아님) — 그대로 두고 ext/proto를 덧댄다."""
    def _fake(url, headers):
        if "neonplayer" in url:
            return {"period": [{"adaptationSet": [{"representation": [{
                "id": "PD_1080P_1920_8000_192", "height": 1080,
                "frameRate": 60, "bandwidth": 8200000,
                "codecs": "avc1.64002A,mp4a.40.2",
                "baseURL": [{"value": "https://cdn.example/v.mp4?x=1"}],
            }]}]}]}
        return {"content": {"videoTitle": "t", "publishDate": "2026-01-01",
                            "duration": 10, "videoId": "vid", "inKey": "key",
                            "channel": {"channelName": "c"}}}

    _patch_chzzk_net(monkeypatch, _fake)
    info = chzzk.analyze_chzzk_vod_api("https://chzzk.naver.com/video/15557383")
    (fmt,) = info["formats"]
    assert fmt["id"] == "PD_1080P_1920_8000_192"
    assert fmt["fps"] == 60
    assert fmt["vcodec"] == "avc1.64002A" and fmt["acodec"] == "mp4a.40.2"
    assert fmt["ext"] == "mp4" and fmt["protocol"] == "https"


def _combined_rows():
    from minint.ui.components.format_picker_overlay import (
        normalize_audio_formats,
        normalize_video_formats,
    )

    v = normalize_video_formats([{
        "format_id": "hls-1080p", "height": 1080, "fps": 60,
        "tbr": 8384, "vcodec": "avc1.64002A", "acodec": "mp4a.40.2",
        "ext": "mp4", "protocol": "m3u8",
    }, {
        "format_id": "hls-144p", "height": 144, "fps": 30,
        "tbr": 192, "vcodec": "avc1.4D000C", "acodec": "mp4a.40.2",
        "ext": "mp4", "protocol": "m3u8",
    }])
    return v, normalize_audio_formats([])


def test_combined_table_auto_detect_and_headers():
    """V+A 한 행이면 단일표 — yt-dlp -F 열 순서, 오디오는 행 안에."""
    from minint.core.media import format_picker_block, picker_is_combined

    v, a = _combined_rows()
    assert picker_is_combined(v, a) is True
    lines, row_ids = format_picker_block(v, a)
    assert row_ids is not None and len(row_ids) == len(lines)
    text = "\n".join(lines)
    assert "VIDEO FORMATS" not in text and "AUDIO FORMATS" not in text
    for head in ("ID", "EXT", "RES", "FPS", "TBR", "PROTO", "VCODEC", "ACODEC"):
        assert head in text
    data = [ln for ln, rid in zip(lines, row_ids) if rid is not None and "hls-" in ln]
    assert len(data) == 2
    assert "60" in data[0] and "AAC" in data[0] and "m3u8" in data[0]
    assert "H264" in data[0]
    assert len({len(ln) for ln in lines}) == 1


def test_dual_table_kept_for_split_av():
    """V 따로 A 따로면 기존 좌우 분할 — 회귀 금지."""
    from minint.core.media import picker_is_combined
    from minint.ui.components.format_picker_overlay import (
        normalize_audio_formats,
        normalize_video_formats,
    )

    v = normalize_video_formats([{
        "format_id": "137", "height": 1080, "fps": 30,
        "tbr": 4200, "vcodec": "avc1.640028", "acodec": "none",
        "ext": "mp4",
    }])
    a = normalize_audio_formats([{
        "format_id": "140", "abr": 128, "acodec": "mp4a.40.2",
        "ext": "m4a",
    }])
    assert picker_is_combined(v, a) is False


def test_long_id_not_truncated_by_dynamic_width():
    """`PD_…`(21자)는 통째로 — 고정폭 절단 회귀 금지."""
    from minint.core.media import format_picker_lines
    from minint.ui.components.format_picker_overlay import (
        normalize_audio_formats,
        normalize_video_formats,
    )

    v = normalize_video_formats([{
        "format_id": "PD_1080P_1920_8000_192", "height": 1080, "fps": 60,
        "tbr": 8200, "vcodec": "avc1.64002A", "acodec": "none",
        "ext": "mp4",
    }])
    lines = format_picker_lines(v, normalize_audio_formats([]),
                                combined=False)
    assert any("PD_1080P_1920_8000_192" in ln for ln in lines)
    assert not any("PD_1080…" in ln or "PD_1080P_…" in ln for ln in lines)


def test_combined_controller_tab_is_noop():
    """단일표에는 옮길 열이 없다 — Tab·좌우 무시, 상하는 그대로."""
    from PySide6.QtWidgets import QApplication

    from minint.ui.components.format_picker_overlay import (
        FormatPickerController,
    )

    QApplication.instance() or QApplication([])
    v, _a = _combined_rows()
    ctrl = FormatPickerController(
        variants=variants_from_lists(
            [{"format_id": r.id, "height": 1080 if "1080" in r.id else 144,
              "fps": 60 if "1080" in r.id else 30, "tbr": 100,
              "vcodec": "avc1", "acodec": "mp4a.40.2",
              "ext": "mp4", "protocol": "m3u8"} for r in v], []))
    assert ctrl.is_combined is True
    ctrl.on_tab()
    ctrl.on_right()
    assert ctrl.focus_column == "video"
    ctrl.on_down()
    assert ctrl.video_index == 1
    assert ctrl.selected_video_id == "hls-144p"


def test_vod_audio_adaptation_set_parsed(monkeypatch):
    """VOD `audio/mp4` 셋은 진짜 오디오행 — abr/asr 실값, .m4a URL."""
    def _fake(url, headers):
        if "neonplayer" in url:
            return {"period": [{"adaptationSet": [
                {"mimeType": "video/mp4", "representation": [{
                    "id": "PD_1080P", "height": 1080, "frameRate": 60,
                    "bandwidth": 8200000, "codecs": "avc1.64002A,mp4a.40.2",
                    "baseURL": [{"value": "https://cdn.example/v.mp4?x=1"}],
                }]},
                {"mimeType": "audio/mp4", "representation": [{
                    "bandwidth": 128000, "codecs": "mp4a.40.2",
                    "audioSamplingRate": "48000",
                    "any": [{"kind": "qualityId", "value": "MP4A02_128_SEGBASE"}],
                    "baseURL": [{"value": "https://cdn.example/a.m4a?x=1"}],
                }]},
            ]}]}
        return {"content": {"videoTitle": "t", "publishDate": "2026-01-01",
                            "duration": 10, "videoId": "vid", "inKey": "key",
                            "channel": {"channelName": "c"}}}

    _patch_chzzk_net(monkeypatch, _fake)
    info = chzzk.analyze_chzzk_vod_api("https://chzzk.naver.com/video/15557383")
    auds = [f for f in info["formats"] if f.get("vcodec") == "none"]
    assert len(auds) == 1, [f["id"] for f in info["formats"]]
    a = auds[0]
    assert a["acodec"] == "mp4a.40.2"
    assert a["url"].split("?")[0].endswith(".m4a")


def test_vod_real_audio_wins_over_derived(qapp, monkeypatch):
    """진짜 오디오행이 있으면 파생은 버린다 — 단일 트랙 우선."""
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
    from minint.media.variant import split_variant_dicts

    _rv, ra = split_variant_dicts(data["variants"])
    assert [e["id"] for e in ra] == ["MP4A02_128"]
    assert ra[0]["abr"] == 128
    assert ra[0]["asr"] == 48000
    assert all("muxed_src" not in e for e in ra)


def test_normal_mode_chzzk_picker_is_combined():
    """일반 모드 치지직 표는 결합단일 — AUDIO 섹션 없음 (폭 예산)."""
    from minint.core.media import format_picker_lines
    from minint.ui.components.format_picker_overlay import (
        normalize_audio_formats,
        normalize_video_formats,
    )

    v = normalize_video_formats([{
        "format_id": "1080p", "height": 1080, "fps": 60, "tbr": 2000,
        "vcodec": "H.264", "acodec": "AAC", "ext": "mp4", "protocol": "https",
    }])
    a = normalize_audio_formats([])
    lines = format_picker_lines(v, a, "video", 0, 0, audio_only=False)
    text = "\n".join(lines)
    assert "AUDIO FORMATS" not in text
    assert "VIDEO FORMATS" not in text  # 결합표는 FORMATS 단일
    assert "FORMATS" in text
