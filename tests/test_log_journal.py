"""Y-5 저널 — 트림 행 sqlite 보관 + 판독 (Qt-free)."""
from minint.ui.log_journal import LogJournal
from minint.ui.log_rows import Row
from minint.ui.log_store import LogStore


def _row(text, key=0):
    return Row(text=text, spans=((text, "value"),), key=key)


def test_overflow_goes_to_journal_not_dropped(tmp_path):
    j = LogJournal(tmp_path / "j.db")
    s = LogStore(cap=3, journal=j)
    for i in range(5):
        s.append_entry({"msg": f"line-{i}"})
    assert len(s) == 3
    assert j.count() == 2
    assert j.text_lines() == ["line-0", "line-1"]
    j.close()


def test_no_journal_drops_as_before():
    s = LogStore(cap=3)
    for i in range(5):
        s.append_entry({"msg": f"line-{i}"})
    assert len(s) == 3


def test_read_recent_round_trip(tmp_path):
    j = LogJournal(tmp_path / "j.db")
    assert j.append_rows([_row("a", 1), _row("b · [x] · msg", 2)]) == 2
    back = j.read_recent(2)
    assert [r.text for r in back] == ["a", "b · [x] · msg"]
    assert back[1].key == 2
    assert j.read_recent(1)[0].text == "b · [x] · msg"
    j.close()


def test_journal_persists_across_reopen(tmp_path):
    p = tmp_path / "j.db"
    j = LogJournal(p)
    j.append_rows([_row("keep-me")])
    j.close()
    j2 = LogJournal(p)
    assert j2.count() == 1
    assert j2.text_lines() == ["keep-me"]
    j2.close()


def test_journal_failure_is_silent(tmp_path):
    j = LogJournal(tmp_path)  # 디렉터리에 연결 — 실패해야 한다.
    assert j.append_rows([_row("x")]) == 0
    assert j.count() == 0
    assert j.read_recent(5) == []
    assert j.text_lines() == []
    j.close()


def test_console_journal_param_isolated(tmp_path):
    from minint.ui.log_console import ConciseLogConsole

    j = LogJournal(tmp_path / "c.db")
    c = ConciseLogConsole(journal=j)
    assert c.store._journal is j
    c2 = ConciseLogConsole()
    assert c2.store._journal is None
    j.close()
