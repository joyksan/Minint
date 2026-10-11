"""pick 표 클릭/드래그 분리 — press 기록, release 동일행만 토글."""
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

from minint.ui.components.format_picker_overlay import EntryPickerController
from minint.ui.log_console import ConciseLogConsole, GridTextEdit


def _rendered(qapp):
    te = GridTextEdit()
    te.resize(1600, 900)
    te.show()
    qapp.processEvents()
    con = ConciseLogConsole(te)
    ctrl = EntryPickerController(
        [
            {"title": "e1", "url": "https://youtu.be/aaa111BBB22",
             "kind": "video", "duration": 60},
            {"title": "e2", "url": "https://youtu.be/bbb222CCC33",
             "kind": "video", "duration": 120},
        ]
    )
    ctrl.set_console(con)
    ctrl.render_to_console()
    qapp.processEvents()
    return te, con, ctrl


def _pos_at_row(te, want_ri):
    """row_index 행의 viewport 중앙 좌표 — 보이면 스크롤 맞춘다."""
    from PySide6.QtCore import QPoint

    doc = te.document()
    layout = doc.documentLayout()
    blk = doc.begin()
    while blk.isValid():
        ud = blk.userData()
        if ud is not None and getattr(ud, "row_index", None) == want_ri:
            r = layout.blockBoundingRect(blk)
            sb = te.verticalScrollBar()
            sb.setValue(max(0, int(r.top() - 200)))
            QApplication.instance().processEvents()
            r = layout.blockBoundingRect(blk)
            y = int(r.top() - sb.value() + r.height() / 2)
            return QPoint(60, max(1, y))
        blk = blk.next()
    raise AssertionError("row_index %r 없음" % (want_ri,))


def _press(te, qpoint):
    ev = QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(qpoint),
                     Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton,
                     Qt.KeyboardModifier.NoModifier)
    te.mousePressEvent(ev)
    return ev


def _release(te, qpoint):
    ev = QMouseEvent(QEvent.Type.MouseButtonRelease, QPointF(qpoint),
                     Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton,
                     Qt.KeyboardModifier.NoModifier)
    te.mouseReleaseEvent(ev)
    return ev


class TestPickClickDragSplit:
    def test_press_defers_toggle(self, qapp):
        te, _con, _ctrl = _rendered(qapp)
        try:
            calls = []
            te.pick_click_handler = lambda pos: calls.append(pos) or True
            _press(te, _pos_at_row(te, 0))
            assert calls == []
            assert te._pick_press_pos is not None
        finally:
            te.hide()
            te.deleteLater()

    def test_release_same_row_toggles_once(self, qapp):
        te, _con, _ctrl = _rendered(qapp)
        try:
            calls = []
            te.pick_click_handler = lambda pos: calls.append(pos) or True
            p = _pos_at_row(te, 1)
            _press(te, p)
            _release(te, p)
            assert len(calls) == 1
        finally:
            te.hide()
            te.deleteLater()

    def test_drag_across_rows_no_toggle(self, qapp):
        te, _con, _ctrl = _rendered(qapp)
        try:
            calls = []
            te.pick_click_handler = lambda pos: calls.append(pos) or True
            _press(te, _pos_at_row(te, 0))
            _release(te, _pos_at_row(te, 1))
            assert calls == []
        finally:
            te.hide()
            te.deleteLater()

    def test_nondataline_keeps_immediate_path(self, qapp):
        te, _con, _ctrl = _rendered(qapp)
        try:
            calls = []
            # 비데이터행(row_index None)은 종전대로 press 즉시 핸들러.
            te.pick_click_handler = lambda pos: calls.append(pos) or False
            _press(te, _pos_at_row(te, None))
            assert len(calls) == 1
            assert te._pick_press_pos is None
        finally:
            te.hide()
            te.deleteLater()
