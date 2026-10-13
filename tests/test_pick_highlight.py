"""포맷 선택행 하이라이트 — 선택한 줄만 민트, 이동하면 따라간다.

[왜 이 테스트가 있는가]
선택은 `>` 쐐기 하나로만 보였다. 키보드·마우스 이동 시 어느 줄이
잡혔는지 색으로 보여야 한다 (U14). verbatim 유일 생산자가 pick
표이므로 `> ` 접두 줄만 민트로 찍는다.
"""

from PySide6.QtWidgets import QApplication

from minint.media.variant import variants_from_lists
from minint.ui.components.format_picker_overlay import FormatPickerController
from minint.ui.log_console import ConciseLogConsole, GridTextEdit
from minint.ui.theme import LOG_COLOR_ACCENT

_VDICTS = [
    {"format_id": "hls-1080p", "height": 1080, "fps": 60, "tbr": 8384,
     "vcodec": "avc1.64002A", "acodec": "mp4a.40.2",
     "ext": "mp4", "protocol": "m3u8"},
    {"format_id": "hls-144p", "height": 144, "fps": 30, "tbr": 192,
     "vcodec": "avc1.4D000C", "acodec": "mp4a.40.2",
     "ext": "mp4", "protocol": "m3u8"},
]


def _mint_texts(console):

    doc = console.te.document()
    blk = doc.begin()
    hits = []
    while blk.isValid():
        text = blk.text()
        if text.strip():
            it = blk.begin()
            mint_here = []
            while not it.atEnd():
                frag = it.fragment()
                if frag.isValid():
                    fg = frag.charFormat().foreground().color().name()
                    if fg == LOG_COLOR_ACCENT:
                        mint_here.append(frag.text())
                it += 1
            if mint_here:
                hits.append("".join(mint_here))
        blk = blk.next()
    return hits


def test_selected_row_is_mint_and_follows_move():


    QApplication.instance() or QApplication([])
    ctrl = FormatPickerController(
        variants=variants_from_lists(list(_VDICTS), []))
    assert ctrl.is_combined is True
    console = ConciseLogConsole(GridTextEdit())
    ctrl.set_console(console)
    ctrl.render_to_console()

    hits = _mint_texts(console)
    data_hits = [h for h in hits if "FORMATS" not in h]
    assert len(data_hits) == 1
    assert "hls-1080p" in data_hits[0]

    ctrl.on_down()  # 재조판 → replace → reflow, 민트가 따라간다
    hits = _mint_texts(console)
    data_hits = [h for h in hits if "FORMATS" not in h]
    assert len(data_hits) == 1
    assert "hls-144p" in data_hits[0]


_DUAL_V = [
    {"format_id": "298", "height": 720, "fps": 60, "tbr": 1100,
     "vcodec": "avc1", "acodec": "none", "ext": "mp4"},
    {"format_id": "302", "height": 720, "fps": 60, "tbr": 715,
     "vcodec": "vp09", "acodec": "none", "ext": "webm"},
]
_DUAL_A = [
    {"format_id": "251-0", "abr": 128, "acodec": "opus", "ext": "webm"},
    {"format_id": "250-1", "abr": 61, "acodec": "opus", "ext": "webm"},
]


def _block_fragments(console):
    """블록별 [(텍스트, 전경색)] — 좌우 구간 색 판정용."""
    doc = console.te.document()
    blk = doc.begin()
    out = []
    while blk.isValid():
        frags = []
        it = blk.begin()
        while not it.atEnd():
            frag = it.fragment()
            if frag.isValid():
                fg = frag.charFormat().foreground().color().name()
                frags.append((frag.text(), fg))
            it += 1
        out.append((blk.text(), frags))
        blk = blk.next()
    return out


def test_dual_mints_each_side_without_bleed():
    """분할표 — 비디오 선택은 비디오 구간만 민트 (오디오 전염 금지)."""


    QApplication.instance() or QApplication([])
    ctrl = FormatPickerController(
        variants=variants_from_lists(list(_DUAL_V), list(_DUAL_A)))
    assert ctrl.is_combined is False

    te = GridTextEdit()
    te.resize(2000, 800)  # 오프스크린 기본 폭에선 장표가 클램프된다
    te.show()
    console = ConciseLogConsole(te)
    ctrl.set_console(console)

    ctrl.video_index = 0
    ctrl.audio_index = 1
    ctrl.render_to_console()
    rows = [(t, f) for (t, f) in _block_fragments(console) if "298" in t and not t.strip().startswith("[")]
    assert len(rows) == 1
    _text, frags = rows[0]
    mint = "".join(t for (t, c) in frags if c == LOG_COLOR_ACCENT)
    plain = "".join(t for (t, c) in frags if c != LOG_COLOR_ACCENT)
    # [U24] 표기는 베이스 ID — 매칭용 풀 ID(`251-0`)는 행 데이터에 산다.
    assert "298" in mint and "251-0" not in mint
    assert "251" in plain

    # 오디오로 넘어가도 비디오 민트는 꺼지지 않는다 (선택≠포커스).
    ctrl.on_right()
    ctrl.on_up()
    rows = [(t, f) for (t, f) in _block_fragments(console) if "298" in t and not t.strip().startswith("[")]
    assert len(rows) == 1
    _text, frags = rows[0]
    mint = "".join(t for (t, c) in frags if c == LOG_COLOR_ACCENT)
    assert "298" in mint and "251" in mint
    rows_a = [(t, f) for (t, f) in _block_fragments(console) if "250" in t and not t.strip().startswith("[")]
    assert len(rows_a) == 1
    _text_a, frags_a = rows_a[0]
    mint_a = "".join(t for (t, c) in frags_a if c == LOG_COLOR_ACCENT)
    assert "250" not in mint_a


def test_audio_sorted_by_codec_rank_before_bitrate():
    """opus 128k > AAC 129k — 압축 효율이 비트레이트를 이긴다 (U22)."""
    from minint.core.media import audio_quality_key

    rows = [
        {"id": "140-0", "abr": 129, "acodec": "mp4a.40.2"},
        {"id": "251-0", "abr": 128, "acodec": "opus"},
        {"id": "250-1", "abr": 61, "acodec": "opus"},
    ]
    assert [r["id"] for r in sorted(
        rows, key=audio_quality_key, reverse=True)] == [
        "251-0", "250-1", "140-0"]


def test_original_audio_only_keeps_max_suffix():
    """2트랙이면 -1, 21트랙이면 -20 — 원본은 맨 끝 (U23)."""
    from minint.core.media import keep_original_audio_only as keep

    rows = [
        {"id": "251-0", "abr": 128}, {"id": "251-1", "abr": 109},
        {"id": "140-0", "abr": 129}, {"id": "140-20", "abr": 129},
        {"id": "251", "abr": 128}, {"id": "251-drc", "abr": 100},
    ]
    assert [r["id"] for r in keep(rows)] == [
        "251-1", "140-20", "251", "251-drc"]
    assert keep([]) == []


def _tall_console(line_count=120):
    from minint.ui.log_console import ConciseLogConsole, GridTextEdit

    te = GridTextEdit()
    te.resize(1200, 300)
    te.show()
    console = ConciseLogConsole(te)
    for i in range(line_count):
        console.append(f"filler line {i:03d}", False, False, None, True)
    return console


def test_picker_refresh_preserves_scroll():
    """표 안 스크롤은 재조판에도 그대로 — 바닥 점프 금지 (U25)."""
    from minint.ui.components.format_picker_overlay import (
        FormatPickerController,
    )
    from minint.ui.log_console import ConciseLogConsole, GridTextEdit

    te = GridTextEdit()
    te.resize(1200, 300)
    te.show()
    console = ConciseLogConsole(te)
    vdicts = [
        {"format_id": f"hls-{h}p", "height": h, "fps": 30, "tbr": 500,
         "vcodec": "avc1", "acodec": "mp4a.40.2",
         "ext": "mp4", "protocol": "m3u8"}
        for h in range(100, 100 + 40 * 24, 24)
    ]
    ctrl = FormatPickerController(
        variants=variants_from_lists(vdicts, []))
    ctrl.set_console(console)
    ctrl.video_index = 20
    ctrl.render_to_console()
    sb = console.te.verticalScrollBar()
    before = sb.value()
    ctrl.on_down()  # 21행 — 이웃이라 뷰포트 안에 있다
    assert console.te.verticalScrollBar().value() == before


def test_keyboard_selection_scrolls_into_view():
    """화면 밖 선택은 뷰포트로 데려온다 (U25)."""
    from minint.ui.components.format_picker_overlay import (
        FormatPickerController,
    )

    console = _tall_console()
    vdicts = [
        {"format_id": f"hls-{h}p", "height": h, "fps": 30, "tbr": 500,
         "vcodec": "avc1", "acodec": "mp4a.40.2",
         "ext": "mp4", "protocol": "m3u8"}
        for h in range(144, 144 + 40 * 36, 36)
    ]
    ctrl = FormatPickerController(
        variants=variants_from_lists(vdicts, []))
    assert ctrl.is_combined is True
    ctrl.set_console(console)
    ctrl.render_to_console()

    for _ in range(len(vdicts) - 1):
        ctrl.on_down()
    assert ctrl.video_index == len(vdicts) - 1

    doc = console.te.document()
    blk = doc.begin()
    found = None
    while blk.isValid():
        ud = blk.userData()
        if (getattr(ud, "verbatim", False)
                and getattr(ud, "row_index", None) == ctrl.video_index):
            found = blk
        blk = blk.next()
    assert found is not None
    sb = console.te.verticalScrollBar()
    rect = doc.documentLayout().blockBoundingRect(found)
    top = rect.top() - sb.value()
    vh = console.te.viewport().height()
    assert 0 <= top <= vh, f"선택행이 뷰포트 밖: top={top} vh={vh}"


def test_append_sticks_only_at_bottom():
    """밑에 붙어 있을 때만 따라가고, 올라가 있으면 가만히 (U26)."""
    from minint.ui.log_console import ConciseLogConsole, GridTextEdit

    te = GridTextEdit()
    te.resize(1200, 300)
    te.show()
    console = ConciseLogConsole(te)
    sb = console.te.verticalScrollBar()
    for i in range(150):
        console.append(f"filler line {i:03d}", False, False, None, True)
    assert sb.value() == sb.maximum()

    sb.setValue(sb.maximum() // 2)
    mid = sb.value()
    assert 0 < mid < sb.maximum()
    console.append("background log while reading", False, False, None, True)
    assert sb.value() == mid

    sb.setValue(sb.maximum())
    console.append("fresh log at bottom", False, False, None, True)
    assert sb.value() == sb.maximum()
