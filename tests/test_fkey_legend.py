"""U-4d F키 순서 — 정적 문자열 계약."""
from unittest.mock import patch

_DOT = '<font color="#555555">·</font>'


def _win(qapp):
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


def test_fkey_order_path_open_settings_log(qapp):
    win = _win(qapp)
    try:
        assert win.btn_change.text() == "F1:Path" + _DOT
        assert win.btn_open.text() == "F2:Open" + _DOT
        assert win.btn_settings.text() == "F3:Set" + _DOT
        assert win.btn_txt.text() == "F4:.txt" + _DOT
        assert win.btn_full_log.text() == "F12:Log"
    finally:
        _close_win(qapp, win)
