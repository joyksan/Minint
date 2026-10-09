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
    # 반각·실측 tall 행 포함 — 구 shrink 계약 코퍼스 승계 (LAY-4b).
    for i, txt in enumerate(["AAA", "A\U0001F3AEA", "A心A", "AｶA",
                             "ﾚよ″っ＜ぁっ､ζ､° / ｶゝ､ﾅねτ⊂"]):
        if i > 0:
            cur.insertBlock()
        cur.insertText(txt)
    doc.setTextWidth(800)
    return doc, lay


def test_row_geometry_is_uniform(qapp):
    doc, lay = _doc(qapp)
    assert doc.blockCount() == 5
    assert lay.documentSize().height() == 5 * ROW_H
    for n in range(5):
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
    # ExactHit 분기도 커버 — OnCharacters 오기 회귀 (실측 F12).
    assert lay.hitTest(QPointF(2.0, 2.0), Qt.HitTestAccuracy.ExactHit) == b0
    assert lay.hitTest(QPointF(2.0, 10_000.0), Qt.HitTestAccuracy.FuzzyHit) == -1
    empty = QTextDocument()
    empty.setDocumentLayout(TuiTextDocumentLayout(empty, ROW_H))
    assert empty.documentLayout().hitTest(
        QPointF(2.0, 2.0), Qt.HitTestAccuracy.FuzzyHit) == -1


def test_frame_rect_covers_document(qapp):
    """frameBoundingRect — 루트 프레임은 문서 전체 (드래그 경로 실측)."""
    doc, lay = _doc(qapp)
    r = lay.frameBoundingRect(doc.rootFrame())
    assert (r.y(), r.height()) == (0.0, 5 * ROW_H)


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


def test_change_emits_repaint_reservation(qapp):
    """documentChanged — 바뀐 블록 updateBlock + 크기 신호 (paint 억제 회귀)."""
    doc = QTextDocument()
    lay = TuiTextDocumentLayout(doc, ROW_H, width_provider=lambda: 800.0)
    blocks, sizes = [], []
    lay.updateBlock.connect(lambda b: blocks.append(b.blockNumber()))
    lay.documentSizeChanged.connect(lambda s: sizes.append(round(s.height(), 1)))
    doc.setDocumentLayout(lay)
    cur = QTextCursor(doc)
    cur.insertText("AAA")
    assert blocks, "updateBlock 미발행 — repaint 예약 안 됨"
    assert sizes == [ROW_H]


def test_append_repaints_without_interaction(qapp):
    """바닥 고착 상태 append도 paint 예약 (Alt+Tab 강제만으로 살던 증상)."""
    from PySide6.QtCore import QEvent, QObject
    from PySide6.QtWidgets import QTextEdit

    from minint.ui.log_console import ConciseLogConsole

    class PaintCounter(QObject):
        def __init__(self):
            super().__init__()
            self.n = 0

        def eventFilter(self, o, e):
            if e.type() == QEvent.Type.Paint:
                self.n += 1
            return False

    te = QTextEdit()
    te.resize(800, 600)
    te.show()
    con = ConciseLogConsole(te)
    con.append("line one", False, False, None, True)
    qapp.processEvents()
    counter = PaintCounter()
    te.viewport().installEventFilter(counter)
    sb = te.verticalScrollBar()
    sb.setValue(sb.maximum())  # 바닥 고착 — 스크롤 유발 paint 없음
    qapp.processEvents()
    counter.n = 0
    con.append("line two arrives", False, False, None, True)
    qapp.processEvents()
    assert counter.n > 0, "paint 미예약 — 화면 멈춤"
