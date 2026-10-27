"""P2-0 실제 창 하네스 계약 — 기동 네트워크 없이 실제 MainWindow를 만든다."""
from tests.harness import make_window


def test_make_window_starts_without_startup_network(qapp):
    win = make_window()
    try:
        coord = getattr(win, "_startup_coord")
        assert win.analyze_coord is not None
        assert getattr(coord, "_startup_timers_started") is False
        assert getattr(coord, "_watchdog_poll_timer") is None
    finally:
        win._on_destroyed_unsubscribe()
        win.hide()
        win.deleteLater()
        qapp.processEvents()
