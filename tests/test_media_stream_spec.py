# tests/test_media_stream_spec.py
"""Clean 2-Line 스트림 스펙 조판 단위 테스트."""

from minint.core.media import format_clean_stream_spec


def test_format_clean_stream_spec_standard_video():
    """표준 비디오+오디오 스트림 4컬럼 조판 검증."""
    v_list = [{"height": 1080, "fps": 60, "tbr": 13000, "vcodec": "av01.0.08m.08"}]
    a_list = [{"abr": 160, "acodec": "opus"}]

    spec = format_clean_stream_spec(v_list, a_list, media_kind="vod", availability="public")
    parts = [p.strip() for p in spec.split("│")]

    assert len(parts) == 4, f"4개 컬럼이 아님: {spec}"
    assert "1080p60 · 13.2M" in parts[0]
    assert "AV1 (1080p60)" in parts[1]
    assert "OPUS (160k)" in parts[2]
    assert parts[3] == "VOD (public)"


def test_format_clean_stream_spec_audio_only():
    """오디오 전용 스트림 조판 검증."""
    v_list = []
    a_list = [{"abr": 128, "acodec": "mp4a.40.2"}]

    spec = format_clean_stream_spec(v_list, a_list, media_kind="audio", availability="-")
    parts = [p.strip() for p in spec.split("│")]

    assert len(parts) == 4
    assert "Audio · 128k" in parts[0]
    assert parts[1] == "-"
    assert "AAC-LC (128k)" in parts[2]
    assert parts[3] == "AUDIO"


def test_format_clean_stream_spec_shorts_member():
    """쇼츠 및 멤버십 전용 가용성 결합 검증."""
    v_list = [{"height": 720, "fps": 30, "tbr": 2500, "vcodec": "vp09.00.30"}]
    a_list = [{"abr": 70, "acodec": "opus"}]

    spec = format_clean_stream_spec(v_list, a_list, media_kind="shorts", availability="member")
    parts = [p.strip() for p in spec.split("│")]

    assert "720p30 · 2.6M" in parts[0]
    assert "VP9 (720p30)" in parts[1]
    assert "OPUS (70k)" in parts[2]
    assert parts[3] == "SHORTS (member)"
