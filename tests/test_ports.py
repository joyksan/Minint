"""P2-6 포트 계약 — 실제 창이 control 포트를 만족하는지 고정한다."""
from __future__ import annotations

from minint.control.ports import CardView, InputView, LogView
from tests.harness import make_window


def test_main_window_satisfies_view_ports(qapp):
    win = make_window()
    try:
        assert isinstance(win, LogView)
        assert isinstance(win, CardView)
        assert isinstance(win, InputView)
    finally:
        win.hide()
        win.deleteLater()
