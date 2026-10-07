# tests/test_media_stream_spec.py
"""E4 A안 고정폭 분석 카드 조판 단위 테스트."""

from minint.core.media import format_analysis_card


def test_format_clean_stream_spec_standard_video():
    """표준 비디오+오디오 스트림 조판 검증 (E4 A안)."""
    v_list = [{
        "format_id": "616", "height": 1080, "fps": 60,
        "tbr": 13000, "vcodec": "av01.0.08m.08",
    }]
    a_list = [{"format_id": "251", "abr": 160, "acodec": "opus"}]

    spec = format_analysis_card(v_list, a_list, media_kind="vod", availability="public")

    assert spec == (
        "▪ 1080p60  AV1  13M   · OPUS 160k         (616·251)  VOD (public)"
    ), spec


def test_format_clean_stream_spec_audio_only():
    """오디오 전용 — v 슬롯 공백 + res AUDIO."""
    v_list = []
    a_list = [{"format_id": "140", "abr": 128, "acodec": "mp4a.40.2"}]

    spec = format_analysis_card(v_list, a_list, media_kind="audio", availability="-")

    assert spec == (
        "▪ AUDIO               · AAC-LC 128k         (140)  AUDIO"
    ), spec


def test_format_clean_stream_spec_shorts_member():
    """쇼츠 및 멤버십 전용 가용성 결합 검증."""
    v_list = [{
        "format_id": "232", "height": 720, "fps": 30,
        "tbr": 2500, "vcodec": "vp09.00.30",
    }]
    a_list = [{"format_id": "140", "abr": 70, "acodec": "opus"}]

    spec = format_analysis_card(v_list, a_list, media_kind="shorts", availability="member")

    assert spec == (
        "▪ 720p30   VP9  2.5M  · OPUS 70k          (232·140)  SHORTS (member)"
    ), spec
