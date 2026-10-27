"""실제 MainWindow 테스트 하네스.

SimpleNamespace 대역 대신 실제 창을 쓰되, 기동 타이머(업데이트/무결성/POT)를
시작하지 않아 네트워크·워커 없이 결정적으로 생성한다.
"""
from unittest.mock import patch

from minint.control.startup_coordinator import StartupCoordinator
from minint.ui.main_window import MainWindow


def make_window() -> MainWindow:
    """기동 부수효과 없이 실제 MainWindow를 만든다."""
    with patch.object(StartupCoordinator, "begin_startup", lambda self: None):
        return MainWindow()
