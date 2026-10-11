"""분석 TUI 계약 — 생기 틱 + 카드리스 보존 + 정규 링크 재시도."""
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


def test_retry_uses_normalized_link(qapp):
    """재시도는 기존 정규화 링크로 — 입력 폼 드리프트 방지, 매칭 폴백 없음."""
    from types import SimpleNamespace

    import minint.ui.main_window as main_module
    from minint.control.gate_state import GateState
    from minint.core.diagnostics import error_log_handler as log_error

    raw = "https://www.youtube.com/watch?v=Rd78fHWs1j8&pp=xyz&si=abc"
    seen = {}

    class _Bar:
        def __init__(self):
            self._text = raw

        def setText(self, v):
            self._text = v
            seen["input"] = v

        def text(self):
            return self._text

    gs = GateState(None, None)
    fake = SimpleNamespace(
        action_bar=SimpleNamespace(url_input=_Bar()),
        _ensure_gate_state=lambda: gs,
        _pot_manager=SimpleNamespace(
            is_ready=lambda: False,
            ensure_ready=lambda *a, **k: seen.setdefault("gate", True)),
    )
    err = log_error.AnalysisError(log_error.ErrorCode.BOT_CHECK, "x")
    assert main_module.MainWindow._maybe_retry_analysis(fake, err) is True
    assert "pp=" not in gs.pot_retry_url and "si=" not in gs.pot_retry_url
    assert "v=Rd78fHWs1j8" in gs.pot_retry_url
    assert seen.get("gate") is True
    assert seen.get("input") == gs.pot_retry_url


def test_bot_check_cardless_still_prints(qapp):
    win = _win(qapp)
    try:
        win.action_bar.url_input.setText("https://www.youtube.com/watch?v=zzzz0000000")
        win.base_anim_url = "https://www.youtube.com/watch?v=zzzz0000000"
        qapp.processEvents()
        before = win.console.te.document().blockCount()
        win._render_concise(
            LogEvent(stage="DL", status="WARN", scope="YTDL",
                     msg="bot check (retry with PO token (F12))",
                     is_continuation=True),
            False, False)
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
