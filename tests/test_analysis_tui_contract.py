"""분석 TUI 계약 — 봇체크 L3 흡수 + analyzing 생기 + 좀비틱 차단."""
import re

from minint.core.diagnostics.log_event import LogEvent


def _win(qapp):
    from unittest.mock import patch

    from minint.ui.main_window import MainWindow

    with patch.object(MainWindow, "_start_update_check", lambda self: None):
        w = MainWindow()
        if hasattr(w, "_pot_manager") and w._pot_manager:
            w._pot_manager.ensure_ready = lambda *a, **k: None
        return w


def _close_win(qapp, w):
    try:
        if hasattr(w, "_pot_manager") and w._pot_manager:
            w._pot_manager.cancel()
        w._on_destroyed_unsubscribe()
        w.hide()
        w.deleteLater()
    finally:
        qapp.processEvents()


def _seed_failed_card(win, url, tid, msg="analysis timeout (retry)"):
    from minint.core.task_model import DownloadTask, TaskState
    from minint.ui.task_card_console import seed_task_card

    t = DownloadTask(url=url, task_id=tid, state=TaskState.READY)
    win.task_manager.add_task(t, auto_start=False)
    try:
        t.transition_to(TaskState.FAILED)
    except Exception:  # noqa: BLE001 — 전이 실패 시 직접
        t.state = TaskState.FAILED
    t.error_msg = msg
    seed_task_card(win.console, t)
    return t


def _bot_event():
    return LogEvent(stage="DL", status="WARN", scope="YTDL",
                    msg="bot check (retry with PO token (F12))",
                    error_code="bot check", is_continuation=True)


def test_bridge_bot_check_carries_code(monkeypatch):
    from minint.infra.ytdlp.logger_bridge import YtLoggerBridge

    calls = []
    monkeypatch.setattr(
        "minint.core.diagnostics.raw_log_handler.raw",
        lambda *a, **k: calls.append((a, k)),
    )
    YtLoggerBridge().warning(
        "[pot:bgutil:http] Error reaching GET http://127.0.0.1:4416/ping "
        "(caused by TransportError). Please make sure that the server is "
        "reachable: po token missing")
    hits = [(a, k) for a, k in calls if getattr(a[1], "error_code", "") == "bot check"]
    assert len(hits) == 1
    assert hits[0][1].get("to_tui") is True


def test_bot_check_absorbed_into_card(qapp):
    win = _win(qapp)
    try:
        from minint.ui.task_card_console import seed_task_card  # noqa: F401

        url = "https://www.youtube.com/watch?v=Rd78fHWs1j8"
        win.action_bar.url_input.setText(url)
        win.base_anim_url = url
        win.ctrl._set_analyzing(True)
        _seed_failed_card(win, url, "t1")
        qapp.processEvents()
        before = win.console.te.document().blockCount()
        win._render_concise(_bot_event(), False, False)
        qapp.processEvents()
        t = win.task_manager.get_task("t1")
        assert "bot check (retry with PO token (F12))" in t.error_msg
        doc = win.console.te.toPlainText()
        assert doc.count("bot check (retry with PO token (F12))") == 1
        assert win.console.te.document().blockCount() == before
    finally:
        _close_win(qapp, win)


def test_bot_check_schedules_retry_when_worker_gone(qapp):
    win = _win(qapp)
    try:
        url = "https://www.youtube.com/watch?v=Rd78fHWs1j8"
        win.action_bar.url_input.setText(url)
        win.base_anim_url = url
        win.ctrl._set_analyzing(False)
        _seed_failed_card(win, url, "t1")
        qapp.processEvents()
        win._render_concise(_bot_event(), False, False)
        qapp.processEvents()
        assert win._ensure_gate_state().pot_retry_pending is True
    finally:
        _close_win(qapp, win)


def test_bot_check_no_retry_while_analyzing(qapp):
    win = _win(qapp)
    try:
        url = "https://www.youtube.com/watch?v=Rd78fHWs1j8"
        win.action_bar.url_input.setText(url)
        win.base_anim_url = url
        win.ctrl._set_analyzing(True)
        _seed_failed_card(win, url, "t1")
        qapp.processEvents()
        win._render_concise(_bot_event(), False, False)
        qapp.processEvents()
        assert win._ensure_gate_state().pot_retry_pending is False
    finally:
        _close_win(qapp, win)


def test_bot_check_cardless_still_prints(qapp):
    win = _win(qapp)
    try:
        win.action_bar.url_input.setText("https://www.youtube.com/watch?v=zzzz0000000")
        win.base_anim_url = "https://www.youtube.com/watch?v=zzzz0000000"
        qapp.processEvents()
        before = win.console.te.document().blockCount()
        win._render_concise(_bot_event(), False, False)
        qapp.processEvents()
        assert win.console.te.document().blockCount() > before
    finally:
        _close_win(qapp, win)


def test_elapsed_tick_updates_slot_only_while_analyzing(qapp):
    from minint.core.diagnostics import raw_log_handler as raw_mod

    win = _win(qapp)
    try:
        url = "https://www.youtube.com/watch?v=Rd78fHWs1j8"
        win._seed_analysis_status(url)
        win._arm_analysis_watchdog()
        win.ctrl._set_analyzing(True)
        qapp.processEvents()
        win._poll_watchdogs()
        raw_mod.flush(timeout=2.0)
        qapp.processEvents()
        text = win.console.te.toPlainText()
        assert re.search(r"analyzing\.\.\. \d+s", text), text[-200:]
        before = win.console.te.document().blockCount()
        win._poll_watchdogs()
        raw_mod.flush(timeout=2.0)
        qapp.processEvents()
        assert win.console.te.document().blockCount() == before
        win.ctrl._set_analyzing(False)
        win._poll_watchdogs()
        raw_mod.flush(timeout=2.0)
        qapp.processEvents()
        assert win.console.te.document().blockCount() == before
    finally:
        _close_win(qapp, win)
