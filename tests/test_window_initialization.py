"""기동 초기화는 생성자에서 1회, 워치독 폴링은 기존 상태를 보존한다.

[배경] `_poll_watchdogs()`가 `init_ui()`, 폴백/게이트 QTimer 생성,
`QTimer.singleShot(500, _start_update_check)`, 재시도 상태 초기화를 함께
수행하고 있었다. 폴링은 1초 주기이므로 위젯·타이머가 매초 교체되고
업데이트 확인이 반복 예약되며 `_pot_retry_done`(URL당 1회 계약)이
날아간다. 초기화를 생성자로 옮기고 폴링은 판정만 남긴다.

GUI 검증은 자식 프로세스에서 수행한다 — 다른 테스트가 QCoreApplication을
선점하므로 같은 프로세스에서 QApplication을 만들 수 없다.
"""
import os
import subprocess
import sys
from pathlib import Path

_PROBE = '''
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from minint.ui.main_window import MainWindow


class ProbeWindow(MainWindow):
    """실제 위젯을 만들되 기동 부수효과(업데이트 확인)만 계수한다."""

    init_calls = 0
    update_calls = 0

    def init_ui(self):
        ProbeWindow.init_calls += 1
        super().init_ui()

    def _start_update_check(self):
        ProbeWindow.update_calls += 1


app = QApplication([])
window = ProbeWindow()

# POT prewarm 비활성화 (테스트 중 QThread 정리 문제 방지)
window._pot_manager.ensure_ready = lambda *a, **k: None

assert ProbeWindow.init_calls == 1, ProbeWindow.init_calls
# [v4.0.0 Phase 2] 폴링 타이머 소유는 StartupCoordinator다.
assert window._startup_coord._watchdog_poll_timer.isActive()
assert not hasattr(window, "_watchdog_poll_timer")
assert not hasattr(window, "_fallback_timer")
assert not window.state.provisioning.analysis_active
assert not hasattr(window, "_gate_watchdog_timer")
assert not hasattr(window, "_fallback_watchdog")
assert not window.state.provisioning.analysis_active
assert not hasattr(window.state.provisioning, "gate_watchdog")

widgets = (window.action_bar.url_input, window.state.provisioning.analysis_watchdog)
window.state.provisioning.pot_retry_done.add("retained-url")
window.state.provisioning.pot_retry_pending = True
window.state.provisioning.pot_retry_url = "retained-url"

for _ in range(3):
    window._poll_watchdogs()

assert ProbeWindow.init_calls == 1, ProbeWindow.init_calls
assert (window.action_bar.url_input, window.state.provisioning.analysis_watchdog) == widgets
assert window.state.provisioning.pot_retry_done == {"retained-url"}
assert window.state.provisioning.pot_retry_pending is True
assert window.state.provisioning.pot_retry_url == "retained-url"

QTimer.singleShot(700, app.quit)
app.exec()
assert ProbeWindow.update_calls == 1, ProbeWindow.update_calls

# [v4.0.0 Phase 2] 게이트 워치독 회로는 제거됐다 — B1/Q1 결정(b).
# 잔재가 남으면 다음 사람이 되살린다. 코드에 정의가 없어야 한다.
assert not hasattr(MainWindow, "_start_gate_watchdog")
assert not hasattr(MainWindow, "_stop_gate_watchdog")
assert not hasattr(MainWindow, "_on_gate_timeout")

for timer in (
    window._startup_coord._watchdog_poll_timer,

):
    timer.stop()
print("initialization and polling contract verified")
'''


def test_polling_preserves_initialized_window():
    root = Path(__file__).resolve().parents[1]
    pylib_path = str(root / ".pylib")
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "PYTHONPATH": pylib_path + os.pathsep + os.environ.get("PYTHONPATH", "")}
    result = subprocess.run(
        [sys.executable, "-c", _PROBE],
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,  # PLW1510: returncode는 아래 assert로 직접 판정
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "initialization and polling contract verified" in result.stdout
