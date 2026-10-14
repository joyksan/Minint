"""Y-2a 모델·delegate — Qt 필요, main_window 미배선."""
from PySide6.QtCore import QModelIndex
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QStyleOptionViewItem

from minint.ui.log_row_view import ROW_ROLE, LogRowModel, RowDelegate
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
