"""실제 창 표시, 첫 워치독 폴링, 로그 렌더링 회귀 검증."""
from unittest.mock import patch

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from minint.foundation.diagnostics.log_emitter_service import emit_event
from minint.ui.main_window import MainWindow


def test_window_opens_and_renders_log():
    app = QApplication.instance() or QApplication([])
    with patch.object(MainWindow, "_start_update_check", lambda self: None):
        win = MainWindow()
        try:
            win.show()
            QTest.qWait(100)
            assert win.isVisible() and win.centralWidget() is not None
            win._render_concise(emit_event("SYS", "OK", "MAIN", "startup probe"))
            assert "startup probe" in "\n".join(win.console.text_lines())
        finally:
            if hasattr(win, "_pot_manager") and win._pot_manager:
                win._pot_manager.cancel()
            win.hide()
            win.deleteLater()
            app.processEvents()
