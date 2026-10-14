"""Y-2c1 스토어 — ingest·덮어쓰기·수술·링 (Qt, 미배선)."""
from minint.ui.log_row_view import ROW_ROLE
from minint.ui.log_rows import Row
from minint.ui.log_store import LogStore


def _e(**kw):
    base = {"msg": "", "is_status": False, "is_error": False,
            "fg_color": None, "no_wrap": True, "component_id": None,
            "is_progress": False, "verbatim": False}
    base.update(kw)
    return base


def test_append_and_keys(qapp):
    s = LogStore()
    s.append_entry(_e(msg="a"))
    s.append_entry(_e(msg="b\nc"))
    assert len(s) == 3
    assert [s.model.data(s.model.index(i, 0), ROW_ROLE).key
            for i in range(3)] == [0, 1, 2]


def test_status_overwrites_last_status(qapp):
    s = LogStore()
    s.append_entry(_e(msg="run1", is_status=True))
    s.append_entry(_e(msg="run2", is_status=True))
    assert len(s) == 1
    assert s.model.data(s.model.index(0, 0), ROW_ROLE).text == "run2"
    s.append_entry(_e(msg="done"))
    assert len(s) == 2


def test_separator_and_ring(qapp):
    s = LogStore(cap=4)
    s.append_entry(_e(msg="a"))
    s.append_entry({"is_separator": True})
    s.append_entry(_e(msg="b"))
    s.append_entry(_e(msg="c"))
    s.append_entry(_e(msg="d"))
    assert len(s) == 4


def test_replace_and_remove_component(qapp):
    s = LogStore()
    s.append_entry(_e(msg="bar 1%", component_id="dl", is_progress=True))
    s.append_entry(_e(msg="tail"))
    assert s.replace_component("dl", [Row(text="bar 2%", key=-1)]) is True
    assert s.model.data(s.model.index(0, 0), ROW_ROLE).text == "bar 2%"
    assert s.model.data(s.model.index(1, 0), ROW_ROLE).text == "tail"
    assert s.replace_component("nope", []) is False
    assert s.remove_component("dl") == 1
    assert len(s) == 1
    assert s.remove_component("dl") == 0
