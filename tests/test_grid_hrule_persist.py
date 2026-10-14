"""Grid hrule 유지 — 표가 떠 있는 동안 백그라운드 로그가 와도 밑줄 유지.

[Y-2c4] 문서 strip/match 삭제 — 모델 run 매칭으로 대체.
표 꼬리 공기는 Row로 보존되고, run 매칭은 row_id prefix 허용.
"""
from minint.ui.log_console import ConciseLogConsole
from minint.ui.log_row_view import match_picker_run


def _rows(console):
    from minint.ui.log_row_view import ROW_ROLE

    m = console.view.model()
    return [m.data(m.index(i, 0), ROW_ROLE) for i in range(m.rowCount())]


def _table_console(qapp):
    console = ConciseLogConsole()
    console.view.resize(800, 600)
    console.view.show()
    qapp.processEvents()
    msg = "hdr\nrow0\nrow1\n\n"
    row_ids = [0, 1, 2, None, None]
    console.append(msg, False, False, None, True, verbatim=True, row_ids=row_ids)
    qapp.processEvents()
    console.view.picker_row_ids = row_ids
    return console


def test_hrule_survives_background_log(qapp):
    console = _table_console(qapp)
    assert match_picker_run(_rows(console), [0, 1, 2, None, None])
    console.append("bg log line", False, False, None, False)
    qapp.processEvents()
    run = match_picker_run(_rows(console), [0, 1, 2, None, None])
    assert run, "백그라운드 로그 후에도 표 run을 찾아야 한다"
    rows = _rows(console)
    assert [rows[i].row_id for i in run] == [0, 1, 2, None, None]


def test_verbatim_tail_kept(qapp):
    console = ConciseLogConsole()
    console.append("row\n\n", False, False, None, True,
                   verbatim=True, row_ids=[0, None, None])
    n_verbatim_before = sum(
        1 for e in console._buffer if e.get("verbatim"))
    console.append("bg", False, False, None, False)
    assert any(e.get("verbatim") for e in console._buffer)
    assert sum(1 for e in console._buffer if e.get("verbatim")) == n_verbatim_before
    rows = _rows(console)
    assert sum(1 for r in rows if r.verbatim) == 3
