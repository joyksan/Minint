# tests/test_format_picker_pixel_render.py (Task 3 추가분)
"""[v4.0.0][12] Task 3 — 포맷 선택 표 순수 문자열 조판 포매터.

[왜 이 테스트가 존재하는가] 포맷 선택기는 조판 소유권을 앱 코드로 옮긴다.
Qt 위젯이 컬럼 폭·행 높이·선 위치를 정하면 TUI 정설과 어긋나고, 테스트가
위젯 API에 결합되어 그 위반을 못 잡는다. 여기서는 **문자열 계약**만 검증한다.

[핵심 불변식]
1. 모든 행이 동일 문자 폭 — 모노스페이스에서 열이 수직으로 안 돌아야 한다.
2. `│`(U+2502) 글리프 0건 — BUG-7 재발 방지. 선은 QPainter가 그린다.
3. Qt 미사용 — `media.py`는 core 계층이라 Qt를 import하면 계층이 뒤집힌다.
"""

import pytest

from minint.core.media import format_picker_lines
from minint.ui.components.format_picker_overlay import (
    AUDIO_COL_WIDTHS,
    COLUMN_GAP_SLOTS,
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


def _sample():
    v = normalize_video_formats([
        {"format_id": "137", "height": 1080, "fps": 30, "vcodec": "avc1",
         "ext": "mp4", "tbr": 4000},
    ])
    a = normalize_audio_formats([
        {"format_id": "140", "abr": 160, "acodec": "mp4a", "ext": "m4a",
         "asr": 48000},
    ])
    return v, a


class TestFormatPickerLinesContract:
    def test_returns_list_of_str(self):
        v, a = _sample()
        lines = format_picker_lines(v, a, "video", 0, 0)
        assert isinstance(lines, list)
        assert all(isinstance(x, str) for x in lines)

    def test_all_rows_same_char_width(self):
        """모든 행이 동일 문자 폭 — 모노스페이스 열 정렬의 전제."""
        v, a = _sample()
        lines = format_picker_lines(v, a, "video", 0, 0)
        widths = {len(x) for x in lines}
        assert len(widths) == 1, f"행마다 폭이 다르다: {widths}"

    def test_no_vertical_bar_glyph(self):
        """BUG-7 재발 방지 — 구분선 글리프 금지."""
        v, a = _sample()
        lines = format_picker_lines(v, a, "video", 0, 0)
        assert not any("│" in x for x in lines)

    def test_gap_slot_is_blank(self):
        """컬럼 사이는 공백 슬롯이어야 한다 (QPainter 선의 홈).

        [왜 인덱스를 상수로 재지 않는가] 좌측 컬럼 폭은
        마커 슬롯 + Σ셀폭 + 셀 간격(len(widths)-1) 이다. 여기서 손으로 세면
        구현과 어긋나 테스트가 검증이 아니라 오탐이 된다. 그래서
        포매터가 쓰는 것과 **같은 산식**으로 계산한다.
        """
        from minint.core.media import (
            PICKER_COLUMN_GAP,
            PICKER_MARKER_SLOTS,
            PICKER_VIDEO_COL_WIDTHS,
        )

        v, a = _sample()
        lines = format_picker_lines(v, a, "video", 0, 0)
        # [데이터 행 대상] "1080p" 부분일치는 상단 요약 바에도 걸려
        # 구분 슬롯 바깥(자유 텍스트)을 재게 된다 — 선택 마커 행을 잡는다.
        row = next(x for x in lines if x.lstrip().startswith(">"))

        vb = sum(PICKER_VIDEO_COL_WIDTHS) + len(PICKER_VIDEO_COL_WIDTHS) - 1
        lo = PICKER_MARKER_SLOTS + vb
        hi = lo + PICKER_COLUMN_GAP

        assert set(row[lo:hi]) == {" "}, f"구분 슬롯이 비지 않았다: {row[lo:hi]!r}"
        # 선은 이 슬롯의 가운데에 그려진다 (BUG-7: 글리프 금지)
        assert "│" not in row

    def test_selected_row_has_marker(self):
        v, a = _sample()
        marked = format_picker_lines(v, a, "video", 0, 0)
        assert any(x.lstrip().startswith(">") for x in marked)

    def test_focus_word_removed_color_takes_over(self):
        """(Focus) 텍스트 폐지 — 포커스는 색(spans 후속)으로만 구분한다."""
        v, a = _sample()
        vf = format_picker_lines(v, a, "video", 0, 0)
        af = format_picker_lines(v, a, "audio", 0, 0)
        assert not any("(Focus)" in x for x in vf)
        assert not any("(Focus)" in x for x in af)

    def test_single_wedge_on_focused_side_only(self):
        """쐐기는 포커스 컬럼에만 하나 — 양쪽 표시는 혼란이 된다."""
        v, a = _sample()
        vf = format_picker_lines(v, a, "video", 0, 0)
        assert sum(x.count(">") for x in vf) == 1
        af = format_picker_lines(v, a, "audio", 0, 0)
        assert sum(x.count(">") for x in af) == 1

    def test_separator_and_key_guide_present(self):
        """로그 경계 구분선 + 키 가이드가 블록에 포함된다."""
        v, a = _sample()
        lines = format_picker_lines(v, a, "video", 0, 0)
        assert any(set(x.strip()) == {"─"} for x in lines)
        assert any("Enter: confirm" in x or "Enter: pick" in x for x in lines)

    def test_short_side_has_no_dash_fillers(self):
        """짧은 쪽 패딩은 빈 여백 — 대시 나열은 누락으로 오독된다."""
        v, a = _sample()
        lines = format_picker_lines(v, a, "video", 0, 0)
        assert not any(" - " in x or x.rstrip().endswith(" -") for x in lines)

    def test_block_row_map_aligns_with_lines(self):
        """줄별 행 번호 — 클릭 매핑용. 데이터 행만 인덱스, 나머지는 None."""
        from minint.core.media import format_picker_block

        v, a = _sample()
        lines, row_ids = format_picker_block(v, a, "video", 0, 0)
        assert len(lines) == len(row_ids)
        data_rows = [r for r in row_ids if r is not None]
        assert data_rows == list(range(max(len(v), len(a))))
        assert row_ids[0] is None  # 여백
        assert any("Enter: confirm" in x or "Enter: pick" in x for x in lines)

    def test_header_directly_leads_to_first_row(self):
        """[밀집형 계약] 컬럼 헤더 바로 다음 줄에 첫 데이터 행 배치 — 빈 줄 없는 CLI 표준."""
        v, a = _sample()
        lines = format_picker_lines(v, a, "video", 0, 0)
        hi = next(i for i, x in enumerate(lines) if "BITRATE" in x and "RES" in x)
        assert "1080p" in lines[hi + 1]

    def test_empty_input_yields_fallback_rows(self):
        """빈 입력에도 none/auto fallback 행이 문자열로 조판된다."""
        v = normalize_video_formats([])
        a = normalize_audio_formats([])
        lines = format_picker_lines(v, a, "video", 0, 0)
        assert any("none" in x for x in lines)
        assert any("auto" in x for x in lines)

    def test_does_not_import_qt(self):
        """core 계층 계약 — media.py가 Qt를 import하면 계층이 뒤집힌다."""
        import subprocess
        import sys

        code = (
            "import sys;"
            "import minint.core.media;"
            "bad=[m for m in sys.modules if m.split('.')[0] in "
            "('PySide6','PyQt5','PyQt6')];"
            "print(bad); sys.exit(1 if bad else 0)"
        )
        r = subprocess.run(
            [sys.executable, "-c", code], capture_output=True, check=False
        )
        assert r.returncode == 0, f"Qt가 import됐다: {r.stdout.decode()}"

    def test_audio_column_widths_used(self):
        """오디오 컬럼 폭이 실제 산출 폭에 반영되는지 검증.

        [왜 이전 버전이 약했나] 상수 길이만 확인하는 테스트였다. 값이
        포매터에 반영되지 않아도 통과하므로 검증력이 없었다. 이제 **출력 문자열의
        길이**로 실제 반영을 확인한다.
        """
        from minint.core.media import (
            PICKER_COLUMN_GAP,
            PICKER_MARKER_SLOTS,
            picker_dual_widths,
        )

        v, a = _sample()
        lines = format_picker_lines(v, a, "audio", 0, 0)
        row = lines[-1]

        # [하한·88바닥 반영] 출력폭은 상수가 아니라 실제 산출폭이다.
        # 구 산식은 하한 합만 재서, 하한 총합이 88 바닥 아래로 내려가자 깨졌다.
        # +3 하드코딩도 상수로 (또 어긋날 이유가 없다).
        vw, aw = picker_dual_widths(v, a)
        section = (lambda w: sum(w) + len(w) - 1)
        expected = max(
            88,
            PICKER_MARKER_SLOTS + section(vw)
            + PICKER_COLUMN_GAP
            + PICKER_MARKER_SLOTS + section(aw),
        )
        assert len(row) == expected, f"총 폭 불일치: {len(row)} != {expected}"

    def test_widths_match_task2_geometry(self):
        """core 포매터와 ui geometry의 셀 폭이 **같아야** 한다.

        [왜 두 곳에 상수가 있는가] core는 ui를 import할 수 없어(계층 역전)
        Task 2의 `VIDEO_COL_WIDTHS` 를 참조하지 못하고 값을 자체 보유한다.
        그 대가는 두 상수가 어긋날 수 있다는 것이고, 어긋나면 헤더와 데이터가
        다른 열에 그려져 표가 통째로 무너진다. 이 테스트가 그 어긋남을 막는다.
        """
        from minint.core.media import (
            PICKER_AUDIO_COL_WIDTHS,
            PICKER_COLUMN_GAP,
            PICKER_VIDEO_COL_WIDTHS,
        )

        assert PICKER_VIDEO_COL_WIDTHS == tuple(VIDEO_COL_WIDTHS), (
            f"비디오 셀 폭 불일치: core={PICKER_VIDEO_COL_WIDTHS} "
            f"ui={tuple(VIDEO_COL_WIDTHS)}"
        )
        assert PICKER_AUDIO_COL_WIDTHS == tuple(AUDIO_COL_WIDTHS), (
            f"오디오 셀 폭 불일치: core={PICKER_AUDIO_COL_WIDTHS} "
            f"ui={tuple(AUDIO_COL_WIDTHS)}"
        )
        assert PICKER_COLUMN_GAP == COLUMN_GAP_SLOTS, (
            f"구분 슬롯 불일치: core={PICKER_COLUMN_GAP} ui={COLUMN_GAP_SLOTS}"
        )

    def test_header_cells_align_with_data_cells(self):
        """헤더 셀과 데이터 셀이 **같은 문자 인덱스**에서 시작해야 한다.

        [왜 이게 본질인가] 모노스페이스에서 헤더가 한 칸만 밀려도 사람이
        읽을 때 다른 열로 오해한다. 헤더 줄과 데이터 줄의 셀 시작 인덱스를
        직접 비교해 수직 정렬을 보장한다.
        """
        v, a = _sample()
        lines = format_picker_lines(v, a, "video", 0, 0)
        # [2026-10-07] 좌우 헤더는 같은 줄을 공유한다 (높이 어긋남 구조 제거).
        headers = [x for x in lines if "BITRATE" in x and "CODEC" in x]
        assert len(headers) == 1
        header = headers[0]
        data = next(x for x in lines if "1080p" in x and not x.strip().startswith("["))

        # RES 헤더의 'R' 과 데이터의 res 값('1080p')이 같은 인덱스
        assert header.index("RES") == data.index("1080p")
        # ID 헤더가 마커 슬롯 직후에서 시작
        assert header.index("ID") == 2
        # 오디오 ID와 데이터 오디오 ID가 같은 인덱스 (두 번째 ID 출현)
        assert header.index("ID", 3) == data.index("140")



# tests/test_format_picker_pixel_render.py
"""[v4.0.0][12] 포맷 선택기 순수 조판 계층 단위 테스트.

검증 대상은 Qt 위젯이 아니라 **앱 소유 조판 모델**이다:
- `FormatRow` 행 모델과 `normalize_*_formats()` 정규화 규칙
- geometry 좌표 산출과 hit-test

모든 테스트는 headless(offscreen)에서 동작하며 QApplication 인스턴스를 요구하지 않는다.
"""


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
        assert row.video_cells() == ("616", "1080p", "60", "13.0M", "AV1")

    def test_audio_cells_order(self):
        row = FormatRow(id="251", bitrate="160k", codec="OPUS", ext="webm",
                        asr="48kHz")
        assert row.audio_cells() == ("251", "160k", "OPUS", "48kHz")

    def test_dual_headers_use_asr_not_ext(self):
        """분할표 헤더 — EXT 폐지·ASR (2026-10-10 사용자 지정)."""
        v, a = _sample()
        lines = format_picker_lines(v, a, "video", 0, 0)
        head = next(x for x in lines if "BITRATE" in x and "RES" in x)
        assert "ASR" in head, f"ASR열 없음: {head!r}"
        assert "EXT" not in head, f"EXT 잔존: {head!r}"
        data = next(x for x in lines if x.lstrip().startswith(">"))
        assert "48kHz" in data, f"ASR값 미렌더: {data!r}"


class TestAudioOnlyPicker:
    """[A-2] 오디오 전용 단일열 — VIDEO 섹션 없음."""

    def _rows(self):
        v = normalize_video_formats([
            {"format_id": "401", "height": 2160, "fps": 60, "vcodec": "av01",
             "ext": "mp4", "tbr": 9000},
        ])
        a = normalize_audio_formats([
            {"format_id": "251", "abr": 141, "acodec": "opus", "ext": "webm",
             "asr": 48000},
            {"format_id": "139", "abr": 48, "acodec": "mp4a.40.5",
             "ext": "m4a", "asr": 44100},
        ])
        return v, a

    def test_audio_table_has_no_video_section(self):
        from minint.core.media import format_picker_lines

        v, a = self._rows()
        lines = format_picker_lines(v, a, "video", 0, 1, audio_only=True)
        text = "\n".join(lines)
        assert "VIDEO FORMATS" not in text
        assert "AUDIO FORMATS" in text
        assert "EXT" not in text
        assert "401" not in text  # 비디오 ID 노출 금지
        assert "251" in text and "139" in text
        assert len({len(x) for x in lines}) == 1, "행폭 불일치"

    def test_audio_table_marks_single_selection(self):
        from minint.core.media import format_picker_lines

        v, a = self._rows()
        lines = format_picker_lines(v, a, "video", 0, 1, audio_only=True)
        marked = [x for x in lines if x.lstrip().startswith(">")]
        assert len(marked) == 1
        assert "139" in marked[0]

    def test_audio_table_row_ids_match_audio(self):
        from minint.core.media import format_picker_table

        v, a = self._rows()
        lines, row_ids, line_spans = format_picker_table(
            v, a, "video", 0, 1, audio_only=True)
        assert row_ids is not None and len(row_ids) == len(lines) == len(line_spans)
        assert [r for r in row_ids if r is not None] == [0, 1]

    def test_controller_locks_to_audio(self):
        from minint.ui.components.format_picker_overlay import (
            FormatPickerController,
        )

        # 컨트롤러는 raw dict를 받는다 (내부에서 정규화).
        v_raw = [{"format_id": "401", "height": 2160, "fps": 60,
                  "vcodec": "av01", "ext": "mp4", "tbr": 9000}]
        a_raw = [{"format_id": "251", "abr": 141, "acodec": "opus",
                  "ext": "webm", "asr": 48000}]
        ctrl = FormatPickerController(v_raw, a_raw, audio_only=True)
        assert ctrl._v_rows == []
        assert ctrl.focus_column == "audio"
        assert ctrl.selected_video_id == ""
        ctrl.on_left()
        ctrl.on_right()
        ctrl.on_tab()
        assert ctrl.focus_column == "audio"
        assert ctrl.is_combined is False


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

    def test_storyboard_and_mhtml_excluded(self):
        rows = normalize_video_formats([
            {"format_id": "sb0", "ext": "mhtml", "format_note": "storyboard"},
            {"format_id": "399", "height": 1080, "vcodec": "av01"},
        ])
        assert [r.id for r in rows] == ["399"]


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

    def test_specs_expose_five_and_four_cells(self):
        video, audio = compute_section_specs(8)
        assert video.cell_count == 5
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


class TestPickerGapGeometry:
    """구분 슬롯 수직선 기하 — 클릭 판정과 같은 산식 단일 출처."""

    def test_dual_gap_is_middle_of_blank_slot(self) -> None:
        from minint.core.media import (
            PICKER_COLUMN_GAP,
            PICKER_MARKER_SLOTS,
            _row_width,
            format_picker_table,
            picker_audio_start,
            picker_dual_widths,
            picker_gap_char,
        )

        v, a = _sample()
        gap = picker_gap_char(v, a)
        assert gap is not None
        vw, _aw = picker_dual_widths(v, a)
        vb = _row_width(vw)
        # 슬롯 [M+vb, M+vb+2) 의 가운데 경계 (첫 칸 뒤)
        assert gap == PICKER_MARKER_SLOTS + vb + PICKER_COLUMN_GAP // 2
        assert gap == picker_audio_start(v, a) - PICKER_MARKER_SLOTS - 1
        # 그 경계 양옆은 모든 데이터행에서 공백이다
        lines, _, _ = format_picker_table(v, a, "video", 0, 0)
        rows = [x for x in lines if x.lstrip().startswith(">")]
        assert rows
        for x in rows:
            assert x[gap - 1] == " " and x[gap] == " "

    def test_no_gap_for_combined_audio_empty(self) -> None:
        from minint.core.media import picker_gap_char

        assert picker_gap_char([], []) is None
        v, _a = _sample()
        assert picker_gap_char(v, [], audio_only=True) is None