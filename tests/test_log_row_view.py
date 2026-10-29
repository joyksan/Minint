"""Y-2a 모델·delegate — Qt 필요, main_window 미배선."""
import time

from PySide6.QtCore import QModelIndex, QRect, Qt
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


def test_delegate_paints_visible_ink(qapp):
    """[P4-2] paint가 실제로 잉크를 남기는지 픽셀로 고정한다."""
    m = LogRowModel()
    m.append_rows([Row(text="WWWW", spans=(("WWWW", "#ff0000"),), key=0)])
    d = RowDelegate()
    opt = QStyleOptionViewItem()
    opt.rect = QRect(0, 0, 400, int(TUI_ROW_H))
    img = QImage(400, int(TUI_ROW_H), QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.white)
    p = QPainter(img)
    try:
        d.paint(p, opt, m.index(0, 0))
    finally:
        p.end()
    reds = sum(
        1
        for y in range(img.height())
        for x in range(img.width())
        if (c := img.pixelColor(x, y)).red() > 180
        and c.green() < 120
        and c.blue() < 120
    )
    assert reds > 0, "paint가 아무 픽셀도 칠하지 않았다"


def test_model_public_rows_and_text_lines(qapp):
    m = LogRowModel()
    m.append_rows(_rows(3))
    assert [r.text for r in m.rows()] == ["l0", "l1", "l2"]
    assert m.text_lines() == ["l0", "l1", "l2"]
    m.rows().clear()
    assert m.rowCount() == 3, "rows()는 내부를 복사해야 한다"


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


def test_live_row_lookup_is_under_budget_at_full_buffer(qapp):
    """[§66] 진행틱 경로 — 4,096행에서 live 행 조회 예산 2ms.

    2026-10-25 실측: `data(index(i,0))` 왕복은 5.62ms/call, `_rows` 직접
    순회는 0.14ms/call. 틱 1회가 이 조회를 4번 하므로 Qt 인덱스 스캔이
    돌아오면 틱당 22ms — 프레임 예산(16.7ms)을 넘겨 화면이 끊긴다.
    """
    m = LogRowModel()
    m.append_rows([
        Row(text=f"l{i}", component_id="c0" if i == 0 else None, live=(i == 0))
        for i in range(4096)
    ])

    times = []
    for _ in range(5):
        t0 = time.perf_counter()
        idx = m.live_row_index_of("c0")
        times.append(time.perf_counter() - t0)

    assert idx == 0, "live 행을 못 찾았다 — 최악(전체 스캔) 경로를 재려면 0이어야 한다"
    best = min(times)
    assert best < 0.002, (
        f"live 행 조회 {best*1000:.2f}ms (예산 2ms) — "
        "Qt 인덱스 왕복으로 퇴행했는지 확인"
    )


def test_group_bounds_and_count(qapp):
    """엔트리 그룹 = 같은 `group`의 연속 행 — `_row_counts` 대체."""
    from minint.ui.log_rows import entry_to_rows

    m = LogRowModel()
    m.append_rows(entry_to_rows({"msg": "a1\na2"}, first_key=0)
                  + entry_to_rows({"msg": "b1"}, first_key=10))

    assert m.group_bounds(0) == (0, 2)
    assert m.group_bounds(1) == (0, 2)
    assert m.group_bounds(2) == (2, 1)
    assert m.group_count() == 2
    assert [r.text for r in m.snapshot()] == ["a1", "a2", "b1"]


def test_last_row_index_of_picks_latest_generation(qapp):
    """재입양은 최신 세대를 깨운다 — row_index_of(첫)와 다르다."""
    m = LogRowModel()
    m.append_rows([
        Row(text="old", component_id="c", group=0),
        Row(text="new", component_id="c", live=True, group=1),
    ])
    assert m.row_index_of("c") == 0
    assert m.last_row_index_of("c") == 1
    assert m.last_row_index_of(None) is None


def test_col_at_px_measures_glyphs(qapp):
    """px 매핑 — 구분자 `|` 위는 정확히 해당 컬럼 (중립)."""
    from PySide6.QtGui import QFontMetrics

    from minint.ui.row_interact import col_at_px
    from minint.ui.theme import get_tui_font

    fm = QFontMetrics(get_tui_font())
    row = "            > | R | X"
    w = fm.horizontalAdvance
    # `>` 획 가운데 → 12번 컬럼.
    mid_go = sum(fm.horizontalAdvance(c) for c in row[:12]) + w(">") / 2
    assert col_at_px(row, fm, mid_go) == 12
    # `|` 위 → 14번 컬럼 (zone 판정은 호출부 몫).
    pipe_x = sum(fm.horizontalAdvance(c) for c in row[:14]) + w("|") / 2
    assert col_at_px(row, fm, pipe_x) == 14
    # 공백 → 13번 컬럼.
    sp_x = sum(fm.horizontalAdvance(c) for c in row[:13]) + w(" ") / 2
    assert col_at_px(row, fm, sp_x) == 13
