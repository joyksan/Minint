"""포맷 선택행 하이라이트 — 선택한 줄만 민트, 이동하면 따라간다.

[왜 이 테스트가 있는가]
선택은 `>` 쐐기 하나로만 보였다. 키보드·마우스 이동 시 어느 줄이
잡혔는지 색으로 보여야 한다 (U14). verbatim 유일 생산자가 pick
표이므로 `> ` 접두 줄만 민트로 찍는다.
"""

_VDICTS = [
    {"format_id": "hls-1080p", "height": 1080, "fps": 60, "tbr": 8384,
     "vcodec": "avc1.64002A", "acodec": "mp4a.40.2",
     "ext": "mp4", "protocol": "m3u8"},
    {"format_id": "hls-144p", "height": 144, "fps": 30, "tbr": 192,
     "vcodec": "avc1.4D000C", "acodec": "mp4a.40.2",
     "ext": "mp4", "protocol": "m3u8"},
]


def _mint_texts(console):
    from PySide6.QtGui import QTextCursor

    from minint.ui.theme import LOG_COLOR_ACCENT

    doc = console.te.document()
    blk = doc.begin()
    hits = []
    while blk.isValid():
        text = blk.text()
        if text.strip():
            cur = QTextCursor(blk)
            cur.setPosition(blk.position())
            fg = cur.charFormat().foreground().color().name()
            if fg == LOG_COLOR_ACCENT:
                hits.append(text)
        blk = blk.next()
    return hits


def test_selected_row_is_mint_and_follows_move():
    from PySide6.QtWidgets import QApplication

    from minint.ui.components.format_picker_overlay import (
        FormatPickerController,
    )
    from minint.ui.log_console import ConciseLogConsole, GridTextEdit

    QApplication.instance() or QApplication([])
    ctrl = FormatPickerController(list(_VDICTS), [])
    assert ctrl.is_combined is True
    console = ConciseLogConsole(GridTextEdit())
    ctrl.set_console(console)
    ctrl.render_to_console()

    hits = _mint_texts(console)
    assert len(hits) == 1
    assert "hls-1080p" in hits[0]

    ctrl.on_down()  # 재조판 → replace → reflow, 민트가 따라간다
    hits = _mint_texts(console)
    assert len(hits) == 1
    assert "hls-144p" in hits[0]
