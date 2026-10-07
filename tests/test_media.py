"""minint.core.media 단위 테스트 — 순수 헬퍼 함수."""
import pytest

from minint.core.media import (
    audio_spec,
    format_bytes,
    get_video_codec_rank,
    short_codec,
)


class TestFormatBytes:
    @pytest.mark.parametrize(
        "size,expected",
        [
            (0, "0.00 B"),
            (512, "512.00 B"),
            (1024, "1.00 KB"),
            (1536, "1.50 KB"),
            (1048576, "1.00 MB"),
            (1073741824, "1.00 GB"),
            (104857600, "100.00 MB"),
        ],
    )
    def test_format(self, size, expected):
        assert format_bytes(size) == expected


class TestShortCodec:
    @pytest.mark.parametrize(
        "codec,expected",
        [
            ("avc1", "H264"),
            ("avc1.640028", "H264"),
            ("hev1.1.6.L93.B0", "HEV1.1.6.L93.B0"),
            ("opus", "OPUS"),
            ("mp4a", "AAC"),
            ("", "?"),
        ],
    )
    def test_shorten(self, codec, expected):
        assert short_codec(codec) == expected


class TestVideoCodecRank:
    def test_av1_highest(self):
        # av1(3) > avc1(1)
        assert get_video_codec_rank("av1") > get_video_codec_rank("avc1")

    def test_unknown_lowest(self):
        assert get_video_codec_rank("xyz") == get_video_codec_rank("")


class TestAudioSpec:
    def test_aac(self):
        assert audio_spec("aac") == "AAC"

    def test_opus(self):
        assert audio_spec("opus") == "OPUS"

    def test_empty(self):
        assert audio_spec("") == "?"


class TestFormatCleanStreamSpecIsSingleSource:
    """[v4.0.0][13] 스펙 줄 SSOT 단일화 — 구형 포매터는 폐기되었다.

    자동 분석 · 수동 선택 · 셀렉터 실시간 프리뷰가 모두
    `format_clean_stream_spec()` 하나를 쓴다. 구형 `format_stream_summary()` /
    `format_codec_spec()` 는 죽은 `_emit_format_logs()` 경로 전용이었고,
    출력 형식이 달라 "자동/수동이 다르게 보인다" 문제를 만들었다.
    """

    def test_legacy_formatters_are_gone(self):
        from minint.core import media

        assert not hasattr(media, "format_stream_summary"), (
            "구형 format_stream_summary() 가 남아 있다 — 스펙 줄 이갈림 재발"
        )
        assert not hasattr(media, "format_codec_spec"), (
            "구형 format_codec_spec() 가 남아 있다"
        )

    def test_emit_format_logs_is_gone(self):
        from minint.ui.main_window import MainWindow

        assert not hasattr(MainWindow, "_emit_format_logs"), (
            "호출부 0건인 _emit_format_logs() 가 남아 있다"
        )

    def test_spec_line_structure(self):
        """[E4] 분석 카드 구조 — 쐐기 + 고정폭 + ID 쌍 + 상태.

        자동 분석 · 수동 선택 · 셀렉터 실시간 프리뷰가 모두
        `format_analysis_card()` 하나를 쓴다.
        """
        from minint.core.media import format_analysis_card

        v_list = [{"format_id": "616", "height": 1080, "fps": 60,
                   "tbr": 13000, "vcodec": "av01.0.08m.08"}]
        a_list = [{"format_id": "251", "abr": 160, "acodec": "opus"}]
        spec = format_analysis_card(v_list, a_list, media_kind="vod",
                                    availability="public")
        assert spec == (
            "▪ 1080p60  AV1  13M   · OPUS 160k         (616·251)  VOD (public)"
        ), spec

    def test_spec_line_has_no_bracket_tag_spam(self):
        """해상도는 정확히 한 번만 나와야 한다 (중복 금지).

        종전 `1080p60` 이 맨 앞과 `AV1 (1080p60)` 안에서 두 번 나왔다.
        """
        from minint.core.media import format_analysis_card

        v_list = [{"format_id": "398", "height": 720, "fps": 25,
                   "tbr": 51, "vcodec": "av01.0.05M.08"}]
        a_list = [{"format_id": "251", "abr": 143, "acodec": "opus"}]
        spec = format_analysis_card(v_list, a_list, media_kind="VOD",
                                    availability="public")
        assert spec.count("720p") == 1, f"해상도 중복: {spec!r}"
        assert "[720p25]" not in spec
        assert spec == (
            "▪ 720p25   AV1  51k   · OPUS 143k         (398·251)  VOD (public)"
        ), spec