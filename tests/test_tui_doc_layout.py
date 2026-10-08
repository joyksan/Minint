"""TuiTextDocumentLayout — geometry 단일 출처 + draw 스모크."""
from PySide6.QtCore import QRectF
from PySide6.QtGui import (
    QAbstractTextDocumentLayout,
    QImage,
    QPainter,
    QTextCursor,
    QTextDocument,
)

from minint.ui.tui_doc_layout import TuiTextDocumentLayout

ROW_H = 24.0


def _doc(qapp):
    doc = QTextDocument()
    lay = TuiTextDocumentLayout(doc, ROW_H)
    doc.setDocumentLayout(lay)
    cur = QTextCursor(doc)
    for i, txt in enumerate(["AAA", "A\U0001F3AEA", "A心A"]):
        if i > 0:
            cur.insertBlock()
        cur.insertText(txt)
    doc.setTextWidth(800)
    return doc, lay


def test_row_geometry_is_uniform(qapp):
    doc, lay = _doc(qapp)
    assert doc.blockCount() == 3
    assert lay.documentSize().height() == 3 * ROW_H
    for n in range(3):
        r = lay.blockBoundingRect(doc.findBlockByNumber(n))
        assert (r.y(), r.height()) == (n * ROW_H, ROW_H)
    assert lay.row_at(0.0) == 0
    assert lay.row_at(25.0) == 1
    assert lay.row_at(10_000.0) is None
    assert lay.block_for_row(1).blockNumber() == 1
    assert lay.block_for_row(99) is None
    assert lay.pageCount() == 1


def test_draw_with_selection_does_not_crash(qapp):
    doc, lay = _doc(qapp)
    img = QImage(800, 200, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(0)
    p = QPainter(img)
    ctx = QAbstractTextDocumentLayout.PaintContext()
    ctx.clip = QRectF(0, 0, 800, 200)
    cur = QTextCursor(doc)
    cur.setPosition(0)
    cur.setPosition(5, QTextCursor.MoveMode.KeepAnchor)
    sel = QAbstractTextDocumentLayout.Selection()
    sel.cursor = cur
    sel.format.setBackground(p.background())
    ctx.selections = [sel]
    try:
        lay.draw(p, ctx)
    finally:
        p.end()
