"""치지직 포맷 데이터 계약 — ID·FPS·코덱 실측 고정.

[왜 이 테스트가 있는가]
- 라이브 m3u8 스캔이 CODECS/FRAME-RATE를 버리고 fps=0·H264/AAC
  하드코딩 + 변형 URI 통째를 id로 썼다 → FPS·ACODEC 공란 + 장문 ID.
- 클립 id가 다운로드 URL 통째였다 → 표·카드에 https가 그대로 노출.
- VOD/클립 dict에 ext/protocol이 없어 통합표 열을 채울 수 없었다.
"""

import minint.core.chzzk_client as chzzk


def _urlopen_manifest(monkeypatch, text):
    class _Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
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
    assert row.acodec == "AAC"
    assert row.fps == "60"
    assert row.proto == "m3u8"
    assert row.combined_cells() == (
        "hls-1080p", "mp4", "1080p", "60", "8.4M", "m3u8", "H264", "AAC")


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
        "137", "1080p", "30", "4.2M", "H264", "mp4")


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
