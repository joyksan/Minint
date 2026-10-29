"""다운로드 중 목록 열기 보존 — 틱이 S를 덮지 않고, ESC는 표 취소."""
import pytest

from minint.core.task_model import DownloadTask, TaskState
from minint.ui.main_window import MainWindow
from tests.support import call_view


@pytest.fixture
def win(qapp):
    from unittest.mock import patch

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


def _batch_env(win):
    url1 = "https://youtu.be/aaa111BBB22"
    url2 = "https://youtu.be/bbb222CCC33"
    m1 = DownloadTask(url=url1, task_id="m1", state=TaskState.DOWNLOADING)
    m1.title = "V1"
    m2 = DownloadTask(url=url2, task_id="m2", state=TaskState.DOWNLOADING)
    m2.title = "V2"
    win.task_manager.add_task(m1, auto_start=False)
    win.task_manager.add_task(m2, auto_start=False)
    bid = win.task_manager.create_batch(
        ["m1", "m2"], title="PL",
        source_url="https://www.youtube.com/playlist?list=PLGPghxyurUFI",
        kind="playlist", platform="YOUTUBE",
        entries=[
            {"title": "V1", "url": url1, "duration": 60,
             "ie_key": "Youtube"},
            {"title": "V2", "url": url2, "duration": 60,
             "ie_key": "Youtube"},
        ],
        expanded={}, selected=[],
    )
    return win.task_manager.get_batch(bid), m1, m2


def _open_list(win, batch):
    from minint.ui.task_card_console import seed_batch_card

    seed_batch_card(
        win.console, batch, win.task_manager.batch_members(batch.batch_id))
    win._entry_batch_id = batch.batch_id
    call_view(win, '_open_entry', {'entries': list(batch.entries or []), 'expanded': dict(batch.expanded or {})})


class TestTickPreservesPick:
    def test_progress_tick_keeps_sav(self, win, qapp) -> None:
        from minint.foundation.diagnostics.log_event import LogEvent
        from minint.ui.task_card_console import batch_line_id

        batch, _m1, _m2 = _batch_env(win)
        _open_list(win, batch)
        qapp.processEvents()
        assert call_view(win, '_batch_pick_open', batch.batch_id) is True
        l4 = next(
            r for r in win.console.rows()
            if r.component_id == batch_line_id(batch.batch_id, 4))
        assert " | S | " in l4.text

        tick = LogEvent(msg="downloading...", pct=55.0, speed="3.0M/s",
                        is_progress=True)
        tick.component_id = "dl_task_m1"
        assert win._render_concise(tick, False, False) is None
        qapp.processEvents()

        assert call_view(win, '_batch_pick_open', batch.batch_id) is True
        l4 = next(
            r for r in win.console.rows()
            if r.component_id == batch_line_id(batch.batch_id, 4))
        assert " | S | " in l4.text, "틱이 S를 E로 덮으면 클릭이 죽는다"

    def test_done_absorb_keeps_sav(self, win, qapp) -> None:
        from minint.foundation.diagnostics.log_event import LogEvent
        from minint.ui.task_card_console import batch_line_id

        batch, m1, _m2 = _batch_env(win)
        _open_list(win, batch)
        qapp.processEvents()
        ev = LogEvent(stage="DL", status="DONE", scope="YT", msg="done",
                      is_progress=False, component_id="dl_task_m1")
        assert win._render_concise(ev, False, False) is None
        qapp.processEvents()
        assert m1.state == TaskState.FINISHED
        l4 = next(
            r for r in win.console.rows()
            if r.component_id == batch_line_id(batch.batch_id, 4))
        assert " | S | " in l4.text


class TestEscPickFirst:
    def test_esc_closes_pick_not_abort(self, win, qapp, monkeypatch) -> None:
        from minint.control.state import AppPhase

        batch, m1, _m2 = _batch_env(win)
        _open_list(win, batch)
        qapp.processEvents()
        assert call_view(win, '_batch_pick_open', batch.batch_id) is True

        aborted = []
        monkeypatch.setattr(
            win, "abort_download", lambda: aborted.append(True))
        monkeypatch.setattr(
            win, "get_current_app_state", lambda: AppPhase.RUNNING)
        win.download_coord._esc_action()
        qapp.processEvents()

        assert aborted == [], "표가 열려 있으면 abort가 아니라 표 취소다"
        assert call_view(win, '_batch_pick_open', batch.batch_id) is False
        assert m1.state == TaskState.DOWNLOADING

    def test_esc_label_cancel_while_running_with_pick(
            self, win, qapp, monkeypatch) -> None:
        from minint.control.state import AppPhase

        batch, _m1, _m2 = _batch_env(win)
        _open_list(win, batch)
        qapp.processEvents()
        monkeypatch.setattr(
            win, "get_current_app_state", lambda: AppPhase.RUNNING)
        win.update_ui_state()
        qapp.processEvents()
        assert win.action_bar.btn_esc.isEnabled()
