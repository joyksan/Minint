# tests/test_format_picker_pixel_render.py
"""[v4.0.0][12] 포맷 선택기 순수 조판 계층 단위 테스트.

검증 대상은 Qt 위젯이 아니라 **앱 소유 조판 모델**이다:
- `FormatRow` 행 모델과 `normalize_*_formats()` 정규화 규칙
- geometry 좌표 산출과 hit-test

모든 테스트는 headless(offscreen)에서 동작하며 QApplication 인스턴스를 요구하지 않는다.
"""

import pytest

from minint.ui.components.format_picker_overlay import (
    PAD_X,
    ROW_HEIGHT,
    TAG_BEST,
    TAG_COMPAT,
    VIDEO_COL_WIDTHS,
    FormatRow,
    compute_column_x,
    compute_row_y,
    compute_section_specs,
    get_row_rect,
    hit_test,
    normalize_audio_formats,
    normalize_video_formats,
)


def _sample_formats():
    v_list = [
        {
            "format_id": "616",
            "height": 1080,
            "fps": 60,
            "tbr": 13000,
            "vcodec": "av01.0.08M.08",
            "ext": "mp4",
        },
        {
            "format_id": "303",
            "height": 1080,
            "fps": 60,
            "tbr": 9500,
            "vcodec": "vp09.00.41.08",
            "ext": "webm",
        },
        {
            "format_id": "137",
            "height": 1080,
            "fps": 30,
            "tbr": 4200,
            "vcodec": "avc1.640028",
            "ext": "mp4",
        },
    ]
    a_list = [
        {"format_id": "251", "abr": 160, "acodec": "opus", "ext": "webm"},
        {"format_id": "140", "abr": 128, "acodec": "mp4a.40.2", "ext": "m4a"},
    ]
    return v_list, a_list


class TestFormatRowModel:
    """Task 1 — 행 데이터 모델 계약."""

    def test_row_is_frozen(self):
        row = FormatRow(id="616")
        with pytest.raises(Exception):
            row.id = "999"  # type: ignore[misc]

    def test_row_defaults_are_display_placeholders(self):
        row = FormatRow(id="none")
        assert row.res == "-"
        assert row.fps == "-"
        assert row.codec == "-"
        assert row.ext == "-"
        assert row.bitrate == "-"
        assert row.tag == ""
        assert row.is_fallback is False

    def test_video_cells_order(self):
        row = FormatRow(id="616", res="1080p", fps="60", bitrate="13.0M",
                        codec="AV1", ext="mp4")
        assert row.video_cells() == ("616", "1080p", "60", "13.0M", "AV1", "mp4")

    def test_audio_cells_order(self):
        row = FormatRow(id="251", bitrate="160k", codec="OPUS", ext="webm")
        assert row.audio_cells() == ("251", "160k", "OPUS", "webm")


class TestNormalizeVideoFormats:
    """Task 1 — 비디오 정규화 규칙."""

    def test_row_count_and_ids(self):
        v_list, _ = _sample_formats()
        rows = normalize_video_formats(v_list)
        assert [r.id for r in rows] == ["616", "303", "137"]

    def test_first_row_gets_best_tag(self):
        v_list, _ = _sample_formats()
        assert normalize_video_formats(v_list)[0].tag == TAG_BEST

    def test_h264_row_gets_compat_tag(self):
        v_list, _ = _sample_formats()
        rows = normalize_video_formats(v_list)
        assert rows[2].codec == "H264"
        assert rows[2].tag == TAG_COMPAT

    def test_vp9_row_has_no_tag(self):
        v_list, _ = _sample_formats()
        assert normalize_video_formats(v_list)[1].tag == ""

    def test_bitrate_formats_m_and_k(self):
        v_list, _ = _sample_formats()
        rows = normalize_video_formats(v_list)
        assert rows[0].bitrate == "13.0M"  # 13000 → 13.0M
        assert rows[1].bitrate == "9.5M"  # 9500 → 9.5M
        assert rows[2].bitrate == "4.2M"  # 4200 → 4.2M

    def test_small_bitrate_uses_k(self):
        rows = normalize_video_formats([{"format_id": "x", "tbr": 500}])
        assert rows[0].bitrate == "500k"

    def test_missing_bitrate_is_placeholder(self):
        rows = normalize_video_formats([{"format_id": "x"}])
        assert rows[0].bitrate == "-"

    def test_missing_resolution_is_audio(self):
        rows = normalize_video_formats([{"format_id": "x"}])
        assert rows[0].res == "audio"

    def test_empty_input_returns_none_fallback(self):
        rows = normalize_video_formats([])
        assert len(rows) == 1
        assert rows[0].id == "none"
        assert rows[0].is_fallback is True

    def test_none_input_returns_fallback(self):
        rows = normalize_video_formats(None)
        assert rows[0].id == "none"

    def test_source_dicts_not_mutated(self):
        v_list, _ = _sample_formats()
        before = [dict(f) for f in v_list]
        normalize_video_formats(v_list)
        assert v_list == before


class TestGeometryModel:
    """Task 2 — 좌표 산출 및 hit-test 계약."""

    def test_compute_column_x_returns_two_ints(self):
        xs = compute_column_x(sum(VIDEO_COL_WIDTHS), 8)
        assert len(xs) == 2
        assert all(isinstance(v, int) for v in xs)

    def test_audio_column_is_right_of_video(self):
        video_x, audio_x = compute_column_x(sum(VIDEO_COL_WIDTHS), 8)
        assert audio_x > video_x

    def test_column_x_is_deterministic(self):
        a = compute_column_x(sum(VIDEO_COL_WIDTHS), 8)
        b = compute_column_x(sum(VIDEO_COL_WIDTHS), 8)
        assert a == b

    def test_zero_char_width_is_clamped(self):
        video_x, audio_x = compute_column_x(sum(VIDEO_COL_WIDTHS), 0)
        assert video_x == PAD_X
        assert audio_x > video_x

    def test_specs_expose_four_and_six_cells(self):
        video, audio = compute_section_specs(8)
        assert video.cell_count == 6
        assert audio.cell_count == 4

    def test_header_and_row_share_column_x(self):
        """헤더와 데이터 행이 같은 ColumnSpec 를 쓰므로 열 정렬이 보장된다."""
        video, _ = compute_section_specs(8)
        # 헤더 문자열은 각 셀 폭을 따르므로, 헤더 셀 0 x == 데이터 셀 0 x
        assert video.cell_x(0) == video.x
        for cell in range(video.cell_count):
            assert isinstance(video.cell_x(cell), int)

    def test_cells_are_monotonic_and_non_overlapping(self):
        video, _ = compute_section_specs(8)
        xs = [video.cell_x(i) for i in range(video.cell_count)]
        assert xs == sorted(xs)
        assert len(set(xs)) == len(xs)

    def test_row_y_increases_by_row_height(self):
        y0 = compute_row_y(0, 8, 5)
        y1 = compute_row_y(1, 8, 5)
        assert y1 - y0 == ROW_HEIGHT

    def test_row_y_clamps_out_of_range(self):
        assert compute_row_y(99, 8, 3) == compute_row_y(2, 8, 3)

    def test_row_y_clamps_negative(self):
        assert compute_row_y(-5, 8, 3) == compute_row_y(0, 8, 3)

    def test_row_rects_do_not_overlap(self):
        video, _ = compute_section_specs(8)
        r0 = get_row_rect(video, 0, 8)
        r1 = get_row_rect(video, 1, 8)
        assert r0[1] + r0[3] <= r1[1]

    def test_row_rect_components_are_int(self):
        video, _ = compute_section_specs(8)
        assert all(isinstance(v, int) for v in get_row_rect(video, 0, 8))

    def test_hit_test_resolves_video_cell(self):
        video, audio = compute_section_specs(8)
        rect = get_row_rect(video, 1, 8)
        hit = hit_test(rect[0] + 2, rect[1] + 2, (video, audio), 8, 3)
        assert hit == ("video", 1)

    def test_hit_test_resolves_audio_cell(self):
        video, audio = compute_section_specs(8)
        rect = get_row_rect(audio, 0, 8)
        hit = hit_test(rect[0] + 2, rect[1] + 2, (video, audio), 8, 3)
        assert hit == ("audio", 0)

    def test_hit_test_returns_none_above_body(self):
        video, audio = compute_section_specs(8)
        assert hit_test(video.x, 0, (video, audio), 8, 3) is None

    def test_hit_test_returns_none_below_last_row(self):
        video, audio = compute_section_specs(8)
        rect = get_row_rect(video, 2, 8)
        y = rect[1] + rect[3] + 5
        assert hit_test(rect[0] + 1, y, (video, audio), 8, 3) is None

    def test_hit_test_returns_none_in_column_gap(self):
        """컬럼 사이 빈 간격은 어느 컬럼에도 귀속되지 않는다."""
        video, audio = compute_section_specs(8)
        gap_x = video.x + video.width_px + 1
        rect = get_row_rect(video, 0, 8)
        assert hit_test(gap_x, rect[1] + 1, (video, audio), 8, 3) is None

    def test_hit_test_never_exceeds_row_count(self):
        video, audio = compute_section_specs(8)
        rect = get_row_rect(video, 0, 8)
        hit = hit_test(rect[0] + 1, rect[1] + 1, (video, audio), 8, 3)
        assert hit is not None
        assert hit[1] < 3

    def test_hit_test_is_deterministic(self):
        video, audio = compute_section_specs(8)
        rect = get_row_rect(audio, 2, 8)
        args = (rect[0] + 3, rect[1] + 3, (video, audio), 8, 5)
        assert hit_test(*args) == hit_test(*args)

    def test_hit_test_matches_row_rect_exactly(self):
        """paint 가 쓰는 사각형과 hit-test 가 쓰는 사각형이 동일해야 한다."""
        video, audio = compute_section_specs(8)
        for col, spec in (("video", video), ("audio", audio)):
            rect = get_row_rect(spec, 2, 8)
            hit = hit_test(rect[0], rect[1], (video, audio), 8, 5)
            assert hit == (col, 2)


class TestNormalizeAudioFormats:
    """Task 1 — 오디오 정규화 규칙."""

    def test_row_count_and_ids(self):
        _, a_list = _sample_formats()
        assert [r.id for r in normalize_audio_formats(a_list)] == ["251", "140"]

    def test_first_row_gets_best_tag(self):
        _, a_list = _sample_formats()
        assert normalize_audio_formats(a_list)[0].tag == TAG_BEST

    def test_aac_row_gets_compat_tag(self):
        _, a_list = _sample_formats()
        rows = normalize_audio_formats(a_list)
        assert "AAC" in rows[1].codec
        assert rows[1].tag == TAG_COMPAT

    def test_bitrate_format(self):
        _, a_list = _sample_formats()
        rows = normalize_audio_formats(a_list)
        assert rows[0].bitrate == "160k"
        assert rows[1].bitrate == "128k"

    def test_large_bitrate_rounds_to_k(self):
        rows = normalize_audio_formats([{"format_id": "x", "abr": 3200}])
        assert rows[0].bitrate == "3k"

    def test_empty_input_returns_auto_fallback(self):
        rows = normalize_audio_formats([])
        assert len(rows) == 1
        assert rows[0].id == "auto"
        assert rows[0].is_fallback is True

    def test_source_dicts_not_mutated(self):
        _, a_list = _sample_formats()
        before = [dict(f) for f in a_list]
        normalize_audio_formats(a_list)
        assert a_list == before