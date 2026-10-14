### test_task_card_console.py - 콘솔 카드 시드/갱신/마감 단위 테스트
"""Slice 2b: 카드 3줄의 버퍼 수명주기 + 슬롯→태스크 역귀속.

- 시드 1회 = 진행형 엔트리 3개, 문서에 3줄 렌더.
- 갱신(틱·상태)은 줄을 늘리지 않고 제자리에서 바뀐다.
- 마감은 진행 추적을 풀고 내용은 보존한다.
"""
from __future__ import annotations

from PySide6.QtWidgets import QTextEdit

from minint.core.task_model import DownloadTask, TaskState
from minint.ui.log_console import ConciseLogConsole
from minint.ui.task_card_console import (
    card_line_id,
    finalize_task_card,
    refresh_task_card,
    seed_task_card,
    task_id_from_slot,
    update_task_bar,
)
from minint.ui.task_card_text import render_task_card


def _console() -> ConciseLogConsole:
    console = ConciseLogConsole()
    console.view.resize(1600, 900)
    return console


def _sig_counts(console):
    """모델 시그널 계수기 — (removed, inserted, changed, layout)."""
    m = console.view.model()
    c = {"removed": 0, "inserted": 0, "changed": 0, "layout": 0}
    m.rowsRemoved.connect(lambda *a: c.__setitem__("removed", c["removed"] + 1))
    m.rowsInserted.connect(lambda *a: c.__setitem__("inserted", c["inserted"] + 1))
    m.dataChanged.connect(lambda *a: c.__setitem__("changed", c["changed"] + 1))
    m.layoutChanged.connect(lambda *a: c.__setitem__("layout", c["layout"] + 1))
    return c


def _task(**kwargs) -> DownloadTask:
    base = {
        "url": "https://youtu.be/k9Xm2P80aL",
        "task_id": "k9Xm2P80aL",
        "platform": "YOUTUBE",
        "author": "Studio 4SHOP",
        "title": "도아이역",
        "resolution": "1080p60",
        "kind": "VOD",
        "vcodec": "AV1 2.8M",
        "acodec": "OPUS 128k",
        "format_id": "401+251",
        "state": TaskState.READY,
    }
    base.update(kwargs)
    return DownloadTask(**base)


def _progress_entries(console: ConciseLogConsole) -> list:
    return [e for e in console._buffer if e.get("is_progress")]


class TestSlotParsing:
    def test_task_slots_resolve(self) -> None:
        assert task_id_from_slot("dl_task_abc123") == "abc123"
        assert task_id_from_slot("batch_task_abc123") == "abc123"
        assert task_id_from_slot("card_abc123#l3") == "abc123"

    def test_epoch_slots_do_not_resolve(self) -> None:
        assert task_id_from_slot("dl_progress") is None
        assert task_id_from_slot("dl_progress#3") is None
        assert task_id_from_slot("batch-result") is None
        assert task_id_from_slot(None) is None
        assert task_id_from_slot("") is None

    def test_line_id_format(self) -> None:
        assert card_line_id("abc123", 3) == "card_abc123#l3"


class TestSeed:
    def test_seed_creates_three_progress_entries(self, qapp) -> None:
        console = _console()
        seed_task_card(console, _task())
        assert len(_progress_entries(console)) == 3

    def test_seed_renders_all_lines(self, qapp) -> None:
        console = _console()
        task = _task()
        seed_task_card(console, task)
        doc = "\n".join(console.text_lines())
        for line in render_task_card(task):
            assert line in doc

    def test_seed_consumes_tail_status_line(self, qapp) -> None:
        console = _console()
        task = _task(state=TaskState.READY)
        console.append("analyzing...", is_status=True)
        assert "analyzing..." in "\n".join(console.text_lines())
        seed_task_card(console, task)
        doc = "\n".join(console.text_lines())
        assert "analyzing..." not in doc
        assert "»" in doc


class TestRefresh:
    def test_refresh_does_not_grow_entries(self, qapp) -> None:
        console = _console()
        task = _task()
        seed_task_card(console, task)
        task.state = TaskState.DOWNLOADING
        task.update_progress(45.0, "14.8 MB/s")
        refresh_task_card(console, task)
        assert len(_progress_entries(console)) == 3

    def test_refresh_updates_bar_in_place(self, qapp) -> None:
        console = _console()
        task = _task()
        seed_task_card(console, task)
        task.state = TaskState.DOWNLOADING
        task.update_progress(45.0, "14.8 MB/s")
        refresh_task_card(console, task)
        assert "45%" in "\n".join(console.text_lines())


class TestBarUpdate:
    def test_bar_update_keeps_three_entries(self, qapp) -> None:
        console = _console()
        task = _task()
        seed_task_card(console, task)
        task.state = TaskState.DOWNLOADING
        task.update_progress(55.0, "12 MB/s")
        update_task_bar(console, task)
        assert len(_progress_entries(console)) == 3
        l3 = next(
            e
            for e in console._buffer
            if e.get("component_id") == card_line_id(task.task_id, 3)
        )
        assert "55%" in l3["msg"]


class TestBatchLifecycle:
    def _batch(self, tm):
        from minint.core.task_model import DownloadTask

        tasks = [
            DownloadTask(url=f"https://youtu.be/batch_{i}", task_id=f"bb{i}", title=f"멤버{i}")
            for i in range(3)
        ]
        for t in tasks:
            tm.add_task(t, auto_start=False)
        bid = tm.create_batch([t.task_id for t in tasks], title="묶음")
        return tm.get_batch(bid), tasks

    def test_batch_seed_refresh_finalize(self, qapp) -> None:
        from minint.control.task_manager import TaskManager
        from minint.ui.task_card_console import (
            batch_line_id,
            finalize_batch_card,
            refresh_batch_card,
            seed_batch_card,
        )

        te = QTextEdit()
        te.resize(1600, 900)
        console = ConciseLogConsole(te)
        tm = TaskManager(max_concurrent=1)
        batch, members = self._batch(tm)
        seed_batch_card(console, batch, members)
        assert len([e for e in console._buffer if e.get("is_progress")]) == 3
        members[0].state = TaskState.DOWNLOADING
        members[0].update_progress(32.0)
        refresh_batch_card(console, batch, members)
        assert len([e for e in console._buffer if e.get("is_progress")]) == 3
        # [U-4c3] L3 bar-only — 진행 수치는 바가 말한다 (모양 변화로 틱 확인).
        l3_before = next(
            e
            for e in console._buffer
            if e.get("component_id") == batch_line_id(batch.batch_id, 3)
        )["msg"]
        members[0].update_progress(90.0)
        refresh_batch_card(console, batch, members)
        l3_after = next(
            e
            for e in console._buffer
            if e.get("component_id") == batch_line_id(batch.batch_id, 3)
        )["msg"]
        assert l3_before != l3_after
        assert " 11%" not in l3_after and "downloading..." not in l3_after
        for t in members:
            t.state = TaskState.FINISHED
        finalize_batch_card(console, batch, members)
        assert [e for e in console._buffer if e.get("is_progress")] == []
        # [U-4c3] 완료는 full 바로 — "done" 텍스트 없음.
        assert "━━━━━━━━━━━━━━━━━━━━━━" in "\n".join(console.text_lines())


class TestUnseededGuards:
    def test_refresh_finalize_bar_ignore_unseeded(self, qapp) -> None:
        from minint.ui.task_card_console import update_task_bar

        console = _console()
        task = _task(state=TaskState.PAUSED)
        refresh_task_card(console, task)
        finalize_task_card(console, task)
        update_task_bar(console, task)
        assert not [
            e
            for e in console._buffer
            if (e.get("component_id") or "").startswith("card_")
        ]


class TestCardLedger:
    """U-4'' 존재 원장 — 카드 생사는 렌더 인덱스가 아니라 원장이 안다."""

    def test_seed_registers_finalize_drops(self, qapp) -> None:
        from minint.ui.task_card_console import _card_root, _ledger

        console = _console()
        task = _task()
        seed_task_card(console, task)
        assert _card_root(task.task_id) in _ledger(console)
        finalize_task_card(console, task)
        assert _card_root(task.task_id) not in _ledger(console)
        # 마감 후 갱신·재마감은 무반응 (히스토리 되살리기 금지).
        n = len(console._buffer)
        refresh_task_card(console, task)
        finalize_task_card(console, task)
        assert len(console._buffer) == n

    def test_remove_drops(self, qapp) -> None:
        from minint.ui.task_card_console import (
            _card_root,
            _ledger,
            remove_task_card,
        )

        console = _console()
        task = _task()
        seed_task_card(console, task)
        assert remove_task_card(console, task) is True
        assert _card_root(task.task_id) not in _ledger(console)

    def test_reseed_after_finalize(self, qapp) -> None:
        from minint.ui.task_card_console import _card_root, _ledger

        console = _console()
        task = _task()
        seed_task_card(console, task)
        finalize_task_card(console, task)
        seed_task_card(console, task)
        assert _card_root(task.task_id) in _ledger(console)


class TestFinalize:
    def test_finalize_locks_history(self, qapp) -> None:
        console = _console()
        task = _task()
        seed_task_card(console, task)
        task.state = TaskState.FINISHED
        task.file_size = 14889779
        finalize_task_card(console, task)
        assert _progress_entries(console) == []
        doc = "\n".join(console.text_lines())
        assert "done (14.2 MB)" in doc
        assert "» | R | / | L | C | O | X" in doc


class TestP1SingleReflow:
    """[P-1] 마감/삭제는 reflow 1회 — 4연발 폭풍 회귀 방지."""

    def test_finalize_single_reflow(self, qapp, monkeypatch) -> None:
        from minint.ui.task_card_console import finalize_task_card, seed_task_card

        console = _console()
        task = _task()
        seed_task_card(console, task)
        task.state = TaskState.FINISHED
        calls = _sig_counts(console)
        finalize_task_card(console, task)
        assert calls["layout"] == 0
        assert calls["removed"] == 0 and calls["inserted"] == 0
        assert calls["changed"] == 3
        assert _progress_entries(console) == []

    def test_remove_single_reflow(self, qapp, monkeypatch) -> None:
        from minint.ui.task_card_console import remove_task_card, seed_task_card

        console = _console()
        seed_task_card(console, _task())
        calls = _sig_counts(console)
        assert remove_task_card(console, _task()) is True
        assert calls["layout"] == 0
        assert calls["removed"] >= 1 and calls["inserted"] == 0


class TestPickerSurgical:
    """[W-9/P-1b] 피커 K블록 제자리 치환 — reflow 0회 + 표식 보존."""

    def _picker(self, qapp, k=8):
        from minint.ui.log_console import ConciseLogConsole

        console = ConciseLogConsole()
        for i in range(200):
            console.append(f"history {i:03d} filler")
        lines = [f"  row {i}" for i in range(k)]
        console.append(
            "\n".join(lines), no_wrap=True, component_id="pick",
            is_progress=False, verbatim=True, row_ids=list(range(k)),
            line_spans=[[(x, "value")] for x in lines])
        calls = _sig_counts(console)
        return console, calls

    def _marks(self, console):
        from minint.ui.log_row_view import ROW_ROLE

        out = []
        m = console.view.model()
        for i in range(m.rowCount()):
            r = m.data(m.index(i, 0), ROW_ROLE)
            if r.verbatim:
                out.append((r.row_id, r.component_id))
        return [x for x in out if x[1] == "pick"]

    def test_nav_no_reflow_marks_kept(self, qapp) -> None:
        console, calls = self._picker(qapp)
        ls = [(f"> row {i}" if i == 3 else f"  row {i}") for i in range(8)]
        console.replace_component(
            "pick", "\n".join(ls), line_spans=[[(x, "value")] for x in ls])
        assert calls["inserted"] == 0 and calls["removed"] == 0
        assert calls["layout"] == 0
        assert "> row 3" in "\n".join(console.text_lines())
        assert self._marks(console) == [(i, "pick") for i in range(8)]

    def test_k_change_falls_back(self, qapp) -> None:
        console, calls = self._picker(qapp)
        console.replace_component("pick", "a\nb\nc")
        assert calls["removed"] >= 1 and calls["inserted"] >= 1


def test_l3_matches_full_card(qapp) -> None:
    """[W-10/P-4] L3 전용 조판 == 전체 카드 3행."""
    from minint.ui.task_card_text import (
        card_spans,
        render_task_card,
        render_task_l3,
    )

    task = _task()
    task.state = TaskState.DOWNLOADING
    task.update_progress(55.0, "12 MB/s")
    full_lines = render_task_card(task, False)
    full_spans = card_spans(task, None, False, lines=full_lines)
    line, spans = render_task_l3(task)
    assert line == full_lines[2]
    assert spans == full_spans[2]
