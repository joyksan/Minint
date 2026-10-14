"""완료 잠금 후 리프레시 복제 방지 — 재입양 회귀."""
from minint.ui.log_console import ConciseLogConsole


def _console(qapp):
    console = ConciseLogConsole()
    console.view.resize(1600, 900)
    console.view.show()
    qapp.processEvents()
    return console.view, console


def _cid_count(con, cid):
    return sum(1 for e in con._buffer if e.get("component_id") == cid)


def test_locked_entry_is_readopted_not_duplicated(qapp):
    """완료 잠금→리프레시→완료→리프레시 후에도 component당 버퍼 1건."""
    te, con = _console(qapp)
    try:
        cid = "card_t1#l3"
        con.append("L3 v1", component_id=cid, is_progress=True, no_wrap=True)
        qapp.processEvents()
        assert _cid_count(con, cid) == 1
        # 완료 잠금 (히스토리 확정 경로)
        con.append("L3 done", component_id=cid, is_progress=False, no_wrap=True)
        qapp.processEvents()
        assert _cid_count(con, cid) == 1
        # 리프레시 — 복제 push면 2건이 된다 (버그)
        con.append("L3 v2", component_id=cid, is_progress=True, no_wrap=True)
        qapp.processEvents()
        assert _cid_count(con, cid) == 1
        # 한 사이클 더 — 누적 방지
        con.append("L3 done2", component_id=cid, is_progress=False, no_wrap=True)
        con.append("L3 v3", component_id=cid, is_progress=True, no_wrap=True)
        qapp.processEvents()
        assert _cid_count(con, cid) == 1
        # 화면에도 한 행만
        from minint.ui.log_row_view import ROW_ROLE

        m = con.view.model()
        n = sum(1 for i in range(m.rowCount())
                if m.data(m.index(i, 0), ROW_ROLE).component_id == cid)
        assert n == 1
    finally:
        te.hide()
        te.deleteLater()
        qapp.processEvents()


def test_fresh_component_still_appends(qapp):
    """미등록 component 첫 append는 그대로 추가 (정상 경로 보존)."""
    te, con = _console(qapp)
    try:
        before = len(con._buffer)
        con.append("hello", component_id="new-comp", is_progress=True, no_wrap=True)
        qapp.processEvents()
        assert len(con._buffer) == before + 1
        assert _cid_count(con, "new-comp") == 1
    finally:
        te.hide()
        te.deleteLater()
        qapp.processEvents()
