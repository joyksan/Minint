"""TuiTextDocumentLayout — geometry 단일 출처 + draw 스모크."""
from PySide6.QtCore import QPointF, QRectF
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


def test_width_provider_covers_nowrap(qapp):
    """NoWrap 문서(textWidth 0)는 배선처 폭으로 줄을 세운다 (LAY-1d 실측)."""
    doc = QTextDocument()
    lay = TuiTextDocumentLayout(doc, ROW_H, width_provider=lambda: 800.0)
    doc.setDocumentLayout(lay)
    assert doc.textWidth() <= 0.0  # 미설정(-1) — NoWrap 실문서는 0.0
    assert lay._content_width() == 800.0
    assert lay.documentSize().width() == 800.0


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


def test_hittest_uses_mapping_api(qapp):
    from PySide6.QtCore import Qt

    doc, lay = _doc(qapp)
    b0 = doc.findBlockByNumber(0).position()
    b1 = doc.findBlockByNumber(1).position()
    assert lay.hitTest(QPointF(2.0, 2.0), Qt.HitTestAccuracy.FuzzyHit) == b0
    assert lay.hitTest(QPointF(2.0, ROW_H + 2.0), Qt.HitTestAccuracy.FuzzyHit) == b1
    assert lay.hitTest(QPointF(2.0, -5.0), Qt.HitTestAccuracy.FuzzyHit) == -1
    assert lay.hitTest(QPointF(2.0, 10_000.0), Qt.HitTestAccuracy.FuzzyHit) == -1
    empty = QTextDocument()
    empty.setDocumentLayout(TuiTextDocumentLayout(empty, ROW_H))
    assert empty.documentLayout().hitTest(
        QPointF(2.0, 2.0), Qt.HitTestAccuracy.FuzzyHit) == -1


def test_frame_rect_covers_document(qapp):
    """frameBoundingRect — 루트 프레임은 문서 전체 (드래그 경로 실측)."""
    doc, lay = _doc(qapp)
    r = lay.frameBoundingRect(doc.rootFrame())
    assert (r.y(), r.height()) == (0.0, 3 * ROW_H)


def test_drag_path_does_not_raise(qapp):
    """드래그 경로 — frameBoundingRect 미구현 SystemError 재귀 회귀.

    선택 생성 여부는 파일럿 실물로 확인 (offscreen 합성 이벤트는
    선택 앵커를 안 세운다). 여기서는 예외 없이 통과만 본다.
    """
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QTextEdit

    te = QTextEdit()
    te.setTextInteractionFlags(
        Qt.TextInteractionFlag.TextSelectableByMouse
        | Qt.TextInteractionFlag.TextSelectableByKeyboard
    )
    doc = te.document()
    lay = TuiTextDocumentLayout(doc, ROW_H, width_provider=lambda: 800.0)
    doc.setDocumentLayout(lay)
    cur = QTextCursor(doc)
    cur.insertText("drag me across rows")
    te.resize(800, 600)
    te.show()
    QTest.mousePress(te.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(10, 10))
    for x in (60, 120, 200):
        QTest.mouseMove(te.viewport(), QPoint(x, 10 + ROW_H))
    QTest.mouseRelease(te.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(200, 10 + ROW_H))
    assert doc.findBlockByNumber(0).text() == "drag me across rows"
