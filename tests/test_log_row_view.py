"""Y-2a 모델·delegate — Qt 필요, main_window 미배선."""
from PySide6.QtCore import QModelIndex
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QListView, QStyleOptionViewItem

from minint.ui.log_row_view import (
    ROW_ROLE,
    LogRowModel,
    RowDelegate,
    StickyFollower,
    content_ranges,
    match_picker_run,
    rows_text,
    vline_xs,
)
from minint.ui.log_rows import Row
from minint.ui.theme import TUI_ROW_H


def _rows(n, cid=None):
    return [Row(text=f"l{i}", spans=((f"l{i}", "#e8eaed"),),
                component_id=cid if i == 0 else None, key=i)
            for i in range(n)]


def test_model_append_and_data(qapp):
    m = LogRowModel()
    assert m.rowCount() == 0
    m.append_rows(_rows(3))
    assert m.rowCount() == 3
    idx = m.index(1, 0)
    assert m.data(idx, ROW_ROLE).text == "l1"
    assert m.data(QModelIndex(), ROW_ROLE) is None


def test_model_update_emits(qapp):
    m = LogRowModel()
    m.append_rows(_rows(2, cid="dl"))
    hits = []
    m.dataChanged.connect(lambda *a: hits.append(a))
    assert m.update_row(0, Row(text="l0b", key=0)) is True
    assert m.data(m.index(0, 0), ROW_ROLE).text == "l0b"
    assert len(hits) == 1
    assert m.update_row(9, Row(text="x")) is False


def test_row_index_of(qapp):
    m = LogRowModel()
    m.append_rows(_rows(3, cid="dl"))
    assert m.row_index_of("dl") == 0
    assert m.row_index_of("nope") is None
    assert m.row_index_of(None) is None


def test_remove_rows(qapp):
    m = LogRowModel()
    m.append_rows(_rows(4))
    assert m.remove_rows_at(1, 2) is True
    assert m.rowCount() == 2
    assert m.data(m.index(1, 0), ROW_ROLE).text == "l3"
    assert m.remove_rows_at(9, 1) is False


def test_delegate_size_and_paint(qapp):
    m = LogRowModel()
    m.append_rows([Row(text="hi", spans=(("hi", "#ff0000"),), key=0)])
    d = RowDelegate()
    opt = QStyleOptionViewItem()
    opt.rect.setWidth(400)
    assert d.sizeHint(opt, m.index(0, 0)).height() == int(TUI_ROW_H)
    img = QImage(400, int(TUI_ROW_H) + 4, QImage.Format.Format_ARGB32)
    img.fill(0)
    p = QPainter(img)
    try:
        d.paint(p, opt, m.index(0, 0))
    finally:
        p.end()


def test_vline_xs_math(qapp):
    xs = vline_xs(8.0, 800, 4.0, 3)
    assert xs == [4 + 10 * 8 + 4, 4 + 22 * 8 + 4, 4 + 34 * 8 + 4]
    assert vline_xs(0, 800, 4.0, 3) == []
    assert vline_xs(8.0, 0, 4.0, 3) == []


def test_content_ranges_skip(qapp):
    g = [(0.0, 18.0, Row(text="a")), (18.0, 36.0, Row(text="")),
         (36.0, 54.0, Row(text="t", verbatim=True)),
         (54.0, 72.0, Row(text="b"))]
    assert content_ranges(g) == [(0.0, 18.0), (54.0, 72.0)]


def test_match_picker_run(qapp):
    rows = [Row(text="x"),
            Row(text="r0", verbatim=True, row_id=0),
            Row(text="r1", verbatim=True, row_id=1),
            Row(text="", verbatim=True, row_id=None),
            Row(text="y")]
    assert match_picker_run(rows, [0, 1, None]) == [1, 2, 3]
    assert match_picker_run(rows, [0, 1, None, None]) == [1, 2, 3]
    assert match_picker_run(rows, [9]) == []
    assert match_picker_run(rows, []) == []


def test_rows_text():
    assert rows_text([Row(text="a"), Row(text="b")]) == "a\nb"


def test_sticky_follower(qapp):
    from minint.ui.log_rows import Row as _R

    view = QListView()
    view.resize(400, 300)
    m = LogRowModel()
    view.setModel(m)
    StickyFollower(view)
    view.show()
    qapp.processEvents()
    m.append_rows([_R(text=f"l{i}") for i in range(50)])
    qapp.processEvents()
    view.scrollToBottom()
    qapp.processEvents()
    sb = view.verticalScrollBar()
    assert sb.value() == sb.maximum()
    sb.setValue(0)
    qapp.processEvents()
    m.append_rows([_R(text="top")])
    qapp.processEvents()
    assert sb.value() == 0
