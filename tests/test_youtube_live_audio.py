"""YouTube 라이브 포맷 — 단일 컬럼화(Combined Table) 계약.

[사용자 확정] YouTube Live는 오디오 컬럼 auto 껍데기가 아니라
단일 컬럼(Combined Table)으로 렌더링되어야 한다.
"""
from minint.core.media import picker_is_combined
from minint.ui.components.format_picker_overlay import (
    normalize_audio_codec,
    normalize_audio_formats,
    normalize_video_formats,
)
from minint.workers.analyzer import _split_youtube_av


def _live_formats():
    """제보 `-F` 재현 — 312(V-only) + 233/234(A-unknown) + sb0."""
    return [
        {"format_id": "312", "ext": "mp4", "vcodec": "avc1.4D402A",
         "acodec": "none", "height": 1080, "fps": 60, "tbr": 5553,
         "protocol": "m3u8", "asr": 0},
        {"format_id": "311", "ext": "mp4", "vcodec": "avc1.4D4020",
         "acodec": "none", "height": 720, "fps": 60, "tbr": 2922,
         "protocol": "m3u8", "asr": 0},
        {"format_id": "233", "ext": "mp4", "vcodec": "none",
         "acodec": None, "height": 0, "fps": 0, "tbr": 0,
         "protocol": "m3u8", "asr": 0},
        {"format_id": "234", "ext": "mp4", "vcodec": "none",
         "acodec": None, "height": 0, "fps": 0, "tbr": 0,
         "protocol": "m3u8", "asr": 0},
        {"format_id": "sb0", "ext": "mhtml", "vcodec": "none",
         "acodec": "none", "height": 0, "fps": 0, "tbr": 0,
         "protocol": "mhtml", "format_note": "storyboard"},
    ]


def test_live_is_single_column_combined():
    """YouTube Live는 오디오 분리 없이 단일 컬럼화된다."""
    v_list, a_list = _split_youtube_av(_live_formats(), "LIVE")
    assert [v["id"] for v in v_list] == ["312", "311"]
    assert a_list == []
    v_rows = normalize_video_formats(v_list)
    a_rows = normalize_audio_formats(a_list)
    assert picker_is_combined(v_rows, a_rows) is True
    # [사용자 확정] yt-dlp 메타데이터에 오디오 코덱이 없으면(None/unknown) 하드코딩 없이 정직하게 '-' 유지
    assert v_rows[0].acodec == "-"
    assert v_rows[1].acodec == "-"


def test_live_explicit_audio_codec_is_reflected():
    """라이브 메타데이터에 오디오 코덱이 명시되어 있으면 단일 행에 반영."""
    fmts = [
        {"format_id": "312", "ext": "mp4", "vcodec": "avc1.4D402A",
         "acodec": "none", "height": 1080, "fps": 60, "tbr": 5553,
         "protocol": "m3u8", "asr": 0},
        {"format_id": "234", "ext": "mp4", "vcodec": "none",
         "acodec": "mp4a.40.2", "height": 0, "fps": 0, "tbr": 0,
         "protocol": "m3u8", "asr": 0},
    ]
    v_list, _ = _split_youtube_av(fmts, "LIVE")
    v_rows = normalize_video_formats(v_list)
    assert v_rows[0].acodec == "AAC-LC"


def test_vod_keeps_audio_split():
    """VOD는 V/A 분할 유지."""
    vod_formats = [
        {"format_id": "137", "ext": "mp4", "vcodec": "avc1.640028", "acodec": "none", "height": 1080, "fps": 30, "tbr": 4200},
        {"format_id": "140", "ext": "m4a", "vcodec": "none", "acodec": "mp4a.40.2", "height": 0, "fps": 0, "tbr": 0, "abr": 128},
    ]
    v_list, a_list = _split_youtube_av(vod_formats, "VOD")
    assert len(v_list) == 1 and len(a_list) == 1
    assert picker_is_combined(normalize_video_formats(v_list), normalize_audio_formats(a_list)) is False


def test_normalize_audio_codec_unknown_vs_none():
    assert normalize_audio_codec(None) == "?"
    assert normalize_audio_codec("") == "?"
    assert normalize_audio_codec("none") == "-"
    assert normalize_audio_codec("NONE") == "-"
    assert normalize_audio_codec("opus") == "OPUS"
