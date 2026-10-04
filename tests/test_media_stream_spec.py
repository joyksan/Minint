# tests/test_media_stream_spec.py
"""Clean 2-Line 스트림 스펙 조판 단위 테스트."""

from minint.core.media import format_clean_stream_spec


def test_format_clean_stream_spec_standard_video():
    """표준 비디오+오디오 스트림 조판 검증.

    [v4.0.0][13] 스펙 줄 형식 변경 — 구형 `1080p60 · 13.2M │ AV1 (1080p60) │
    OPUS (160k) │ VOD (public)` 4컬럼 파이프 형식을 폐지하고
    `[ ID  CODEC  BITRATE ]` 태그 3개 + 메타로 재편했다. 해상도가 두 번
    나오던 중복이 사라졌다.
    """
    v_list = [{
        "format_id": "616", "height": 1080, "fps": 60,
        "tbr": 13000, "vcodec": "av01.0.08m.08",
    }]
    a_list = [{"format_id": "251", "abr": 160, "acodec": "opus"}]

    spec = format_clean_stream_spec(v_list, a_list, media_kind="vod", availability="public")

    assert spec == (
        "[616 AV1 13M]  [251 OPUS 160k]"
        "  [1080p 60]  VOD  (public)"
    ), spec


def test_format_clean_stream_spec_audio_only():
    """오디오 전용 스트림 조판 검증 — 비디오 태그는 비어 있어야 한다."""
    v_list = []
    a_list = [{"format_id": "140", "abr": 128, "acodec": "mp4a.40.2"}]

    spec = format_clean_stream_spec(v_list, a_list, media_kind="audio", availability="-")

    assert spec == (
        "[- - -]  [140 AAC-LC 128k]"
        "  [audio]  AUDIO"
    ), spec


def test_format_clean_stream_spec_shorts_member():
    """쇼츠 및 멤버십 전용 가용성 결합 검증."""
    v_list = [{
        "format_id": "232", "height": 720, "fps": 30,
        "tbr": 2500, "vcodec": "vp09.00.30",
    }]
    a_list = [{"format_id": "140", "abr": 70, "acodec": "opus"}]

    spec = format_clean_stream_spec(v_list, a_list, media_kind="shorts", availability="member")

    assert spec == (
        "[232 VP9 2.5M]  [140 OPUS 70k]"
        "  [720p 30]  SHORTS  (member)"
    ), spec
