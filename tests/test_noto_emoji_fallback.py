"""Noto Color Emoji 폴백 파일럿 — families 순서 + 줄높이 + 컬러 회귀."""
import os

from PySide6.QtCore import QRectF
from PySide6.QtGui import (
    QAbstractTextDocumentLayout,
    QFontDatabase,
    QImage,
    QPainter,
)

from minint.ui import theme
from minint.ui.log_console import ConciseLogConsole, GridTextEdit

ASSET = os.path.normpath(os.path.join(os.path.dirname(theme.__file__), "..", "..",
                                     "assets", "NotoColorEmoji-Regular.ttf"))


def test_noto_last_in_both_family_lists():
    for fams in (theme.TUI_FONT_FAMILIES, theme.TUI_FONT_FAMILIES_MACOS):
        assert fams[-1] == "Noto Color Emoji"
        assert fams[0] == "Cascadia Mono"


def test_emoji_runs_resolve_to_noto_fit_row_and_stay_color(qapp):
    assert os.path.exists(ASSET), "번들 폰트 없음 — assets/NotoColorEmoji-Regular.ttf"
    assert QFontDatabase.addApplicationFont(os.path.abspath(ASSET)) >= 0
    te = GridTextEdit()
    te.resize(1600, 900)
    te.show()
    qapp.processEvents()
    try:
        con = ConciseLogConsole(te)
        assert te.font().families()[-1] == "Noto Color Emoji"
        con.append("  [•] 01 [video] 1:49:00  [괴양이] \U0001F319\U0001F495 ok",
                   False, False, None, True)
        qapp.processEvents()
        lay = te.document().documentLayout()
        blk = te.document().begin()
        while blk.isValid():
            if blk.text().strip():
                break
            blk = blk.next()
        lay._layout_lines(blk, force=True)
        ln = blk.layout().lineAt(0)
        fams = [r.rawFont().familyName() for r in ln.glyphRuns()]
        assert "Noto Color Emoji" in fams
        assert ".Apple Color Emoji UI" not in fams
        assert "Apple Color Emoji" not in fams
        assert ln.height() <= theme.TUI_ROW_H
        # 컬러 유지 — Twemoji(COLRv0 미렌더)와 달리 CBDT가 찍혀야 한다.
        img = QImage(900, 60, QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(0xFF000000)
        p = QPainter(img)
        ctx = QAbstractTextDocumentLayout.PaintContext()
        ctx.clip = QRectF(0, 0, 900, 60)
        lay.draw(p, ctx)
        p.end()
        colors = set()
        for y in range(0, 60, 4):
            for x in range(0, 900, 4):
                c = img.pixelColor(x, y)
                if c.red() + c.green() + c.blue() > 60:
                    colors.add((round(c.red() / 64), round(c.green() / 64),
                                round(c.blue() / 64)))
        assert len(colors) > 5, f"이모지 무채색 렌더: {sorted(colors)}"
    finally:
        te.hide()
        te.deleteLater()
        qapp.processEvents()
