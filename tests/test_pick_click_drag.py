"""pick 표 클릭/드래그 분리 — press 기록, release 동일행만 토글."""
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent

from minint.ui.components.format_picker_overlay import EntryPickerController
from minint.ui.log_console import ConciseLogConsole


def _rendered(qapp):
    con = ConciseLogConsole()
    view = con.view
    view.resize(1600, 900)
    view.show()
    qapp.processEvents()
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
    return view, con, ctrl


def _pos_at_row(view, want_ri):
    """row_id 행의 viewport 중앙 좌표."""
    from PySide6.QtCore import QPoint

    from minint.ui.log_row_view import ROW_ROLE

    m = view.model()
    for i in range(m.rowCount()):
        r = m.data(m.index(i, 0), ROW_ROLE)
        if r.verbatim and r.row_id == want_ri:
            rect = view.visualRect(m.index(i, 0))
            return QPoint(60, max(1, rect.center().y()))
    raise AssertionError("row_index %r 없음" % (want_ri,))


def _press(view, qpoint):
    ev = QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(qpoint),
                     Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton,
                     Qt.KeyboardModifier.NoModifier)
    view.mousePressEvent(ev)
    return ev


def _release(view, qpoint):
    ev = QMouseEvent(QEvent.Type.MouseButtonRelease, QPointF(qpoint),
                     Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton,
                     Qt.KeyboardModifier.NoModifier)
    view.mouseReleaseEvent(ev)
    return ev


class TestPickClickDragSplit:
    def test_press_defers_toggle(self, qapp):
        view, _con, _ctrl = _rendered(qapp)
        try:
            calls = []
            view.pick_click_handler = lambda pos: calls.append(pos) or True
            _press(view, _pos_at_row(view, 0))
            assert calls == []
            assert view._pick_press is not None
        finally:
            view.hide()
            view.deleteLater()

    def test_release_same_row_toggles_once(self, qapp):
        view, _con, _ctrl = _rendered(qapp)
        try:
            calls = []
            view.pick_click_handler = lambda pos: calls.append(pos) or True
            p = _pos_at_row(view, 1)
            _press(view, p)
            _release(view, p)
            assert len(calls) == 1
        finally:
            view.hide()
            view.deleteLater()

    def test_drag_across_rows_no_toggle(self, qapp):
        view, _con, _ctrl = _rendered(qapp)
        try:
            calls = []
            view.pick_click_handler = lambda pos: calls.append(pos) or True
            _press(view, _pos_at_row(view, 0))
            _release(view, _pos_at_row(view, 1))
            assert calls == []
        finally:
            view.hide()
            view.deleteLater()

    def test_nondataline_keeps_immediate_path(self, qapp):
        view, _con, _ctrl = _rendered(qapp)
        try:
            calls = []
            # 비데이터행(row_index None)은 종전대로 press 즉시 핸들러.
            view.pick_click_handler = lambda pos: calls.append(pos) or False
            _press(view, _pos_at_row(view, None))
            assert len(calls) == 1
            assert view._pick_press is None
        finally:
            view.hide()
            view.deleteLater()
