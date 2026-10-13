# tests/test_format_picker_proposal_design.py
"""포맷 선택기 Proposal 확정 디자인 (entry-picker 통일 언어) 및 YouTube Live 단일화 단위 테스트."""
from minint.core.media import (
    format_picker_table,
    picker_is_combined,
)
from minint.ui.components.format_picker_overlay import (
    FormatPickerController,
    normalize_audio_formats,
    normalize_video_formats,
)


def _youtube_live_formats():
    """사용자가 제공한 YouTube Live (LeqgELm-EYc) 실제 포맷 모사."""
    v_raw = [
        {"format_id": "312", "height": 1080, "fps": 60, "tbr": 5553, "vcodec": "avc1.4D402A", "ext": "mp4", "proto": "m3u8"},
        {"format_id": "311", "height": 720, "fps": 60, "tbr": 2922, "vcodec": "avc1.4D4020", "ext": "mp4", "proto": "m3u8"},
        {"format_id": "231", "height": 480, "fps": 30, "tbr": 1283, "vcodec": "avc1.4D401F", "ext": "mp4", "proto": "m3u8"},
        {"format_id": "230", "height": 360, "fps": 30, "tbr": 962, "vcodec": "avc1.4D401E", "ext": "mp4", "proto": "m3u8"},
        {"format_id": "229", "height": 240, "fps": 30, "tbr": 507, "vcodec": "avc1.4D4015", "ext": "mp4", "proto": "m3u8"},
        {"format_id": "269", "height": 144, "fps": 30, "tbr": 269, "vcodec": "avc1.4D400C", "ext": "mp4", "proto": "m3u8"},
    ]
    # YouTube Live는 오디오가 분리되지 않거나 빈 리스트임
    a_raw = []
    return normalize_video_formats(v_raw), normalize_audio_formats(a_raw)


def _youtube_vod_formats():
    """일반 YouTube VOD 분할 포맷 모사 (401 video + 251 audio)."""
    v_raw = [
        {"format_id": "401", "height": 2160, "fps": 30, "tbr": 10300, "vcodec": "av01.0.12M.08", "ext": "mp4"},
        {"format_id": "337", "height": 2160, "fps": 30, "tbr": 9800, "vcodec": "vp09.00.51.08.01.01.01.01.00", "ext": "webm"},
        {"format_id": "308", "height": 1440, "fps": 30, "tbr": 5400, "vcodec": "vp09.00.41.08", "ext": "webm"},
        {"format_id": "299", "height": 1080, "fps": 60, "tbr": 4800, "vcodec": "avc1.64002a", "ext": "mp4"},
    ]
    a_raw = [
        {"format_id": "251", "abr": 126, "acodec": "opus", "ext": "webm"},
        {"format_id": "140", "abr": 128, "acodec": "mp4a.40.2", "ext": "m4a"},
        {"format_id": "250", "abr": 64, "acodec": "opus", "ext": "webm"},
    ]
    return normalize_video_formats(v_raw), normalize_audio_formats(a_raw)


def test_youtube_live_is_combined_single_column():
    """YouTube Live처럼 오디오 목록이 없으면 audio 컬럼 auto가 아니라 단일 컬럼화된다."""
    v_rows, a_rows = _youtube_live_formats()
    assert picker_is_combined(v_rows, a_rows) is True

    lines, row_ids, spans = format_picker_table(v_rows, a_rows, sel_v=0)
    assert row_ids is not None and len(row_ids) == len(lines)
    assert spans is not None and len(spans) == len(lines)

    text = "\n".join(lines)
    # 우측 분할표의 AUDIO FORMATS가 존재하지 않아야 함
    assert "AUDIO FORMATS" not in text
    assert "▸ FORMATS (COMBINED)" in text

    # 상단 요약 바에 312 포맷 ID 뱃지와 스펙 포함
    assert "[312]" in text
    assert "1080p60" in text
    assert "H264" in text
    assert "Enter: confirm" in text

    # 요약 바의 뱃지는 format_id 분홍, 안내는 subtle
    summary_line_idx = next(i for i, ln in enumerate(lines) if "[312]" in ln)
    summary_spans = spans[summary_line_idx]
    badge_span = next(s for s in summary_spans if "[312]" in s[0])
    assert badge_span[1] == "format_id"
    tail_span = next(s for s in summary_spans if "Enter: confirm" in s[0])
    assert tail_span[1] == "subtle"


def test_dual_table_proposal_design_video_focus():
    """State A: 분할표 비디오 포커스 — 비디오 활성 열 ▸, 둘 다 민트 선택 (Case 2-1)."""
    v_rows, a_rows = _youtube_vod_formats()
    assert picker_is_combined(v_rows, a_rows) is False

    lines, row_ids, spans = format_picker_table(v_rows, a_rows, focus="video", sel_v=0, sel_a=0)
    assert len(lines) == len(row_ids) == len(spans)

    text = "\n".join(lines)
    assert "PICK FORMATS" in text
    assert "[401+251]" in text
    assert "2160p30 AV1 + 126k OPUS" in text
    assert "Enter: confirm" in text

    # 상단 요약 바 spans
    sum_idx = next(i for i, ln in enumerate(lines) if "[401+251]" in ln)
    sum_spans = spans[sum_idx]
    assert any(s[0] == "[401+251] " and s[1] == "format_id" for s in sum_spans)
    assert any("Enter: confirm" in s[0] and s[1] == "subtle" for s in sum_spans)

    # [위치 고정 계약] 다른 행(sel_v=3, sel_a=1)을 선택해도 Enter: confirm의 컬럼 위치는 불변
    l_other, _, _ = format_picker_table(v_rows, a_rows, focus="video", sel_v=3, sel_a=1)
    assert lines[sum_idx].index("Enter: confirm") == l_other[sum_idx].index("Enter: confirm")

    # 섹션 헤더: 비디오에 ▸ 및 pick_sel (민트), 오디오에 dim
    sec_idx = next(i for i, ln in enumerate(lines) if "VIDEO FORMATS" in ln and "AUDIO FORMATS" in ln)
    sec_spans = spans[sec_idx]
    assert any("▸ VIDEO FORMATS" in s[0] and s[1] == "pick_sel" for s in sec_spans)
    assert any("AUDIO FORMATS" in s[0] and s[1] == "dim" for s in sec_spans)

    # 컬럼 헤더는 dim
    col_idx = next(i for i, ln in enumerate(lines) if "ID" in ln and "BITRATE" in ln and "CODEC" in ln)
    col_spans = spans[col_idx]
    assert all(s[1] in ("dim", "value") for s in col_spans)

    # 데이터 첫 행: 비디오 선택행(커서 > 401)과 오디오 선택행(251) 둘 다 pick_sel (민트)
    row0_idx = next(i for i, r in enumerate(row_ids) if r == 0)
    row0_spans = spans[row0_idx]
    v_cell_span = next(s for s in row0_spans if "> 401" in s[0])
    assert v_cell_span[1] == "pick_sel"
    a_cell_span = next(s for s in row0_spans if "251" in s[0])
    assert a_cell_span[1] == "pick_sel"

    # 하단 가이드 (末尾 빈 줄 2개 앞)
    guide_idx = len(lines) - 3
    assert "↑↓ move · ←/→ side · Enter: confirm · ESC: cancel" in lines[guide_idx]
    assert spans[guide_idx][0][1] == "subtle"


def test_dual_table_proposal_design_audio_focus():
    """State B: 분할표 오디오 포커스 — 오디오 활성 열 ▸, 둘 다 민트 선택 유지."""
    v_rows, a_rows = _youtube_vod_formats()
    lines, row_ids, spans = format_picker_table(v_rows, a_rows, focus="audio", sel_v=0, sel_a=0)

    # 섹션 헤더: 오디오에 ▸ 및 pick_sel (민트), 비디오에 dim
    sec_idx = next(i for i, ln in enumerate(lines) if "VIDEO FORMATS" in ln and "AUDIO FORMATS" in ln)
    sec_spans = spans[sec_idx]
    assert any("VIDEO FORMATS" in s[0] and s[1] == "dim" for s in sec_spans)
    assert any("▸ AUDIO FORMATS" in s[0] and s[1] == "pick_sel" for s in sec_spans)

    # 데이터 첫 행: 비디오 선택행(401) pick_sel, 오디오 커서행(> 251) pick_sel
    row0_idx = next(i for i, r in enumerate(row_ids) if r == 0)
    row0_spans = spans[row0_idx]
    v_cell_span = next(s for s in row0_spans if "401" in s[0])
    assert v_cell_span[1] == "pick_sel"
    assert not v_cell_span[0].startswith(">")
    a_cell_span = next(s for s in row0_spans if "> 251" in s[0])
    assert a_cell_span[1] == "pick_sel"


def test_console_render_fragment_colors():
    """콘솔에 실제 적재 시 글자 단위 색상이 proposal 규약(#e8a7c3, #4ec9b0, #565F89 등)과 일치한다."""
    from PySide6.QtWidgets import QApplication

    from minint.ui.log_console import ConciseLogConsole, GridTextEdit
    from minint.ui.theme import (
        LOG_COLOR_ACCENT,
        LOG_COLOR_CARD_DIM,
        LOG_COLOR_CARD_SUBTLE,
        LOG_COLOR_FORMAT_ID,
    )

    QApplication.instance() or QApplication([])
    v_rows, a_rows = _youtube_vod_formats()
    ctrl = FormatPickerController(variants=[])
    ctrl._v_rows = v_rows
    ctrl._a_rows = a_rows
    ctrl.video_index = 0
    ctrl.audio_index = 0
    ctrl.focus_column = "video"

    te = GridTextEdit()
    te.resize(2000, 800)
    te.show()
    console = ConciseLogConsole(te)
    ctrl.set_console(console)
    ctrl.render_to_console()

    # 콘솔의 블록과 프래그먼트 수집
    doc = te.document()
    blocks = []
    blk = doc.firstBlock()
    while blk.isValid():
        it = blk.begin()
        frags = []
        while not it.atEnd():
            frag = it.fragment()
            if frag.isValid():
                fg = frag.charFormat().foreground().color().name().lower()
                frags.append((frag.text(), fg))
            it += 1
        blocks.append((blk.text(), frags))
        blk = blk.next()

    # 1. 상단 요약 바 검증: [401+251]은 분홍(#e8a7c3), 본문은 subtle(#565f89)
    sum_blk = next((text, frags) for (text, frags) in blocks if "[401+251]" in text)
    badge_frag = next((t, c) for (t, c) in sum_blk[1] if "[401+251]" in t)
    assert badge_frag[1].lower() == LOG_COLOR_FORMAT_ID.lower(), f"뱃지 색상 불일치: {badge_frag[1]} != {LOG_COLOR_FORMAT_ID}"
    subtle_frag = next((t, c) for (t, c) in sum_blk[1] if "Enter: confirm" in t)
    assert subtle_frag[1].lower() == LOG_COLOR_CARD_SUBTLE.lower(), f"안내문 색상 불일치: {subtle_frag[1]} != {LOG_COLOR_CARD_SUBTLE}"

    # 2. 섹션 헤더 검증: ▸ VIDEO FORMATS는 민트(#4ec9b0), AUDIO FORMATS는 dim(#808592)
    sec_blk = next((text, frags) for (text, frags) in blocks if "VIDEO FORMATS" in text and "AUDIO FORMATS" in text)
    v_head_frag = next((t, c) for (t, c) in sec_blk[1] if "VIDEO FORMATS" in t)
    assert v_head_frag[1].lower() == LOG_COLOR_ACCENT.lower(), f"활성 헤더 색상 불일치: {v_head_frag[1]} != {LOG_COLOR_ACCENT}"
    a_head_frag = next((t, c) for (t, c) in sec_blk[1] if "AUDIO FORMATS" in t)
    assert a_head_frag[1].lower() == LOG_COLOR_CARD_DIM.lower(), f"비활성 헤더 색상 불일치: {a_head_frag[1]} != {LOG_COLOR_CARD_DIM}"

    # 3. 데이터 첫 행 검증: 401(비디오) 민트, 251(오디오) 민트
    row0_blk = next((text, frags) for (text, frags) in blocks if "> 401" in text)
    v_row_frag = next((t, c) for (t, c) in row0_blk[1] if "> 401" in t)
    assert v_row_frag[1].lower() == LOG_COLOR_ACCENT.lower()
    a_row_frag = next((t, c) for (t, c) in row0_blk[1] if "251" in t)
    assert a_row_frag[1].lower() == LOG_COLOR_ACCENT.lower()

    # 4. 하단 가이드 검증: subtle(#565f89)
    guide_blk = next((text, frags) for (text, frags) in blocks if "↑↓ move" in text)
    guide_frag = next((t, c) for (t, c) in guide_blk[1] if "↑↓ move" in t)
    assert guide_frag[1].lower() == LOG_COLOR_CARD_SUBTLE.lower()


def test_summary_bar_enter_confirm_position_invariant():
    """커서 이동 시 Enter: confirm 시작 컬럼 위치 불변 (Jittering 방지 계약)."""
    # 1. 듀얼 표 (VOD): 모든 (v, a) 행 조합에서 Enter: confirm 인덱스 완전 일치
    v_rows, a_rows = _youtube_vod_formats()
    first_idx = None
    for vi in range(len(v_rows)):
        for ai in range(len(a_rows)):
            lines, _, _ = format_picker_table(v_rows, a_rows, focus="video", sel_v=vi, sel_a=ai)
            sum_line = lines[3]
            pos = sum_line.index("Enter: confirm")
            if first_idx is None:
                first_idx = pos
            assert pos == first_idx, f"위치 흔들림 발생: vi={vi}, ai={ai}, pos={pos} != {first_idx}"

    # 2. 결합 표 (Live): 모든 행에서 Enter: confirm 인덱스 완전 일치
    v_live, a_live = _youtube_live_formats()
    first_live_idx = None
    for vi in range(len(v_live)):
        lines, _, _ = format_picker_table(v_live, a_live, sel_v=vi, combined=True)
        sum_line = lines[3]
        pos = sum_line.index("Enter: confirm")
        if first_live_idx is None:
            first_live_idx = pos
        assert pos == first_live_idx, f"결합표 위치 흔들림: vi={vi}, pos={pos} != {first_live_idx}"



