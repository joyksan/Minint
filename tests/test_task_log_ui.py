"""카드별 로그 — 저장소·창·카드 액션 배선 (v4.0.0 Phase 6).

[계약] 카드 log 버튼은 통합 F12가 아니라 그 태스크의 상세를 연다.
배치 카드는 멤버 로그를 순서대로 이어 붙인다 (배치 이벤트만 보면 빈 창).
"""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

import pytest
from PySide6.QtWidgets import QApplication

from minint.core.task_model import DownloadTask
from minint.ui.main_window import MainWindow
from minint.ui.task_log_store import TaskLogStore


@pytest.fixture
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def win(qapp):
    with patch.object(MainWindow, "_start_update_check", lambda self: None):
        w = MainWindow()
        if hasattr(w, "_pot_manager") and w._pot_manager:
            w._pot_manager.ensure_ready = lambda *a, **k: None
        try:
            yield w
        finally:
            if hasattr(w, "_pot_manager") and w._pot_manager:
                w._pot_manager.cancel()
            w._on_destroyed_unsubscribe()
            w.hide()
            w.deleteLater()
            qapp.processEvents()


class TestTaskLogStore:
    def test_cap_drops_oldest(self):
        store = TaskLogStore(cap=3)
        for i in range(5):
            store.record("t1", f"line{i}")
        assert store.lines("t1") == ["line2", "line3", "line4"]

    def test_forget(self):
        store = TaskLogStore()
        store.record("t1", "x")
        store.forget("t1")
        assert store.lines("t1") == []

    def test_adopt_moves_lines_in_order(self):
        store = TaskLogStore()
        store.record("old", "a")
        store.record("batch:b1", "b")
        store.adopt("old", "batch:b1")
        assert store.lines("old") == []
        assert store.lines("batch:b1") == ["b", "a"]

    def test_empty_keys_are_noop(self):
        store = TaskLogStore()
        store.record("", "x")
        store.adopt("", "k")
        assert store.keys() == []


class TestTaskLogUi:
    def test_on_task_event_records_and_appends_live(self, win, qapp):
        from minint.foundation.diagnostics.log_event import LogEvent

        win.open_task_log("t1", "Title")
        qapp.processEvents()
        assert win._task_log_win is not None and win._task_log_win[0] == "t1"

        win._on_task_event(
            "t1", LogEvent(stage="DL", status="OK", scope="YT", msg="hello"))
        assert any("hello" in line for line in win.task_logs.lines("t1"))

        # 다른 태스크 이벤트는 열린 창에 섞이지 않는다.
        win._on_task_event(
            "t2", LogEvent(stage="DL", status="OK", scope="YT", msg="other"))
        assert win.task_logs.lines("t2")
        assert not any("other" in line for line in win.task_logs.lines("t1"))

    def test_act_log_opens_task_window_not_f12(self, win, qapp):
        from minint.ui.card_action_coordinator import _act_log

        task = DownloadTask(url="https://youtu.be/x", title="My Task")
        _act_log(win, task, "t1")
        qapp.processEvents()

        assert win._task_log_win is not None
        assert win._task_log_win[0] == "t1"
        assert win._task_log_win[1].windowTitle() == "Task Log — My Task"
        assert win.verbose_win is None or not win.verbose_win.isVisible()

    def test_forget_card_log_drops_lines_and_closes_window(self, win, qapp):
        win.open_task_log("t1", "T")
        win.task_logs.record("t1", "x")
        qapp.processEvents()
        assert win._task_log_win is not None

        win.forget_card_log("t1")
        assert win.task_logs.lines("t1") == []
        assert win._task_log_win is None, "카드가 사라졌는데 로그 창이 남았다"

    def test_bact_log_interleaves_member_logs(self, win, qapp, monkeypatch):
        from minint.ui.card_action_coordinator import _bact_log

        members = [
            SimpleNamespace(task_id="m1", title="one"),
            SimpleNamespace(task_id="m2", title="two"),
        ]
        monkeypatch.setattr(
            win.task_manager, "list_tasks", lambda: list(members), raising=False)
        win.task_logs.record("batch:b1", "analysis raw")
        win.task_logs.record("m1", "first item")
        win.task_logs.record("m2", "second item")

        batch = SimpleNamespace(title="Playlist", member_ids=["m1", "m2"])
        _bact_log(win, win.task_manager, batch, "b1")
        qapp.processEvents()

        assert win._task_log_win is not None
        text = win._task_log_win[1].te.toPlainText()
        assert "analysis raw" in text
        assert text.index("first item") < text.index("second item")
        assert "[1/2] one" in text and "[2/2] two" in text
