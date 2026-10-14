"""Grid hrule 유지 — 표가 떠 있는 동안 백그라운드 로그가 와도 밑줄 유지.

(a) `_strip_tail_padding`이 verbatim 블록에서 멈춘다 (표 꼬리 공기 보존).
(b) `_matched_picker_run`이 꼬리 절단을 prefix로 허용한다 (방어선).
"""
from PySide6.QtWidgets import QTextEdit

from minint.ui.log_console import ConciseLogConsole
from minint.ui.tui_grid import TuiGridOverlay


def _table_console(qapp):
    te = QTextEdit()
    te.resize(800, 600)
    te.show()
    qapp.processEvents()
    console = ConciseLogConsole(te)
    grid = TuiGridOverlay(te)
    msg = "hdr\nrow0\nrow1\n\n"
    row_ids = [0, 1, 2, None, None]
    console.append(msg, False, False, None, True, verbatim=True, row_ids=row_ids)
    qapp.processEvents()
    grid.picker_geometry = {"row_ids": row_ids}
    return te, console, grid


def test_hrule_survives_background_log(qapp):
    _te, console, grid = _table_console(qapp)
    assert grid._matched_picker_run(), "표 직후 매칭돼야 한다"
    console.append("bg log line", False, False, None, False)
    qapp.processEvents()
    run = grid._matched_picker_run()
    assert run, "백그라운드 로그 후에도 표 run을 찾아야 한다"
    assert [r[0] for r in run] == [0, 1, 2, None, None]


def test_strip_keeps_verbatim_tail(qapp):
    _te = QTextEdit()
    console = ConciseLogConsole(_te)
    console.append("row\n\n", False, False, None, True,
                   verbatim=True, row_ids=[0, None, None])
    n_verbatim_before = sum(
        1 for e in console._buffer if e.get("verbatim"))
    console.append("bg", False, False, None, False)
    assert any(e.get("verbatim") for e in console._buffer)
    assert sum(1 for e in console._buffer if e.get("verbatim")) == n_verbatim_before
