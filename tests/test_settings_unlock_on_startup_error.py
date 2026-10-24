"""tests/test_settings_unlock_on_startup_error.py.

기동 오류(deps/POT 실패) 상황에서도 설정창(btn_settings / F3)이
잠기지 않고 정상 열리는지 검증하는 단위 테스트.
"""

from unittest.mock import MagicMock, patch

import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication

from minint.control.startup_coordinator import StartupCoordinator
from minint.ui.main_window import MainWindow


@pytest.fixture
def qapp():
    """QApplication 싱글톤 인스턴스 피스처."""
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


def test_settings_accessible_during_startup_error(qapp):
    """기동 오류(deps_error_msg 발생, _startup_completed=False) 상태에서도

    1. btn_settings.isEnabled() 가 True로 유지되어 마우스 클릭이 가능한지
    2. btn_settings 클릭 시 open_settings가 호출되는지
    3. F3 키 입력 시 open_settings가 호출되는지
    4. 실제 open_settings() 호출 시 SettingsDialog가 정상 생성 및 show() 되는지
    전수 검증.
    """
    with patch.object(MainWindow, "_start_update_check", lambda self: None), \
         patch.object(StartupCoordinator, "begin_startup", lambda self: None):
        win = MainWindow()
        try:
            # 1. 기동 오류 상태 시뮬레이션
            win._startup_completed = False
            win._startup_coord._state.deps_error_msg = "binary incompatible: ffmpeg"
            win.update_ui_state()

            # 불변식 검증: 앱 상태는 STARTUP이며 설정 버튼은 반드시 열려 있어야 함 (UX 데드락 방지)
            assert win.get_current_app_state() == "STARTUP"
            assert win.btn_settings.isEnabled() is True, "기동 오류 시에도 btn_settings는 상시 활성화되어야 함"

            # 2. 마우스 클릭 시그널 배선 검증
            with patch.object(win, "open_settings") as m_settings:
                win.btn_settings.clicked.emit()
                assert m_settings.called, "btn_settings 클릭 시 open_settings가 호출되어야 함"

            # 3. F3 단축키 동작 검증
            with patch.object(win, "open_settings") as m_settings:
                event = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_F3, Qt.KeyboardModifier.NoModifier)
                win.keyPressEvent(event)
                assert m_settings.called, "기동 오류 시에도 F3 단축키로 설정창을 열 수 있어야 함"

            # 4. SettingsDialog 인스턴스화 및 show 호출 검증
            with patch("minint.ui.input_surface.SettingsDialog") as mock_dlg_cls:
                mock_dlg_inst = MagicMock()
                mock_dlg_inst.isVisible.return_value = False
                mock_dlg_cls.return_value = mock_dlg_inst

                win.open_settings()
                assert mock_dlg_cls.called, "open_settings() 시 SettingsDialog가 인스턴스화되어야 함"
                assert mock_dlg_inst.show.called, "SettingsDialog.show()가 호출되어야 함"

        finally:
            if hasattr(win, "_pot_manager") and win._pot_manager:
                win._pot_manager.cancel()
            win.deleteLater()
            qapp.processEvents()


def test_retry_deps_moved_to_coordinator(qapp):
    """T-C13 — ENTER 재시도는 검사가 아니라 **수급**이다.

    종전엔 에러 문구만 지우고 `toggle_download()`로 무결성 재검사만 돌았다.
    재검사는 같은 지점에서 다시 막히므로 아무것도 수급되지 않았고, 사용자는
    "restart app" 안내만 반복해서 보았다. 예산(자동 상한)은 수동 재시도를
    막지 않는다 — ENTER는 사람의 결정이다.
    """
    import threading
    from types import SimpleNamespace

    from minint.control.startup_coordinator import StartupCoordinator
    from minint.control.startup_state import StartupState
    from minint.infra.provisioning.orchestrator import (
        DependencyOrchestrator,
        LifecycleState,
    )

    coord = StartupCoordinator.__new__(StartupCoordinator)
    coord._state = StartupState()
    coord._lock = threading.RLock()
    coord._state.deps_error_msg = "deps fail"
    orch = DependencyOrchestrator()
    orch.repair_attempted = True          # 자동 예산 소진
    orch.state = LifecycleState.FAILED_LOCK
    started, toggled = [], []
    coord.start_repair_provisioning = lambda win: started.append(True)
    win = SimpleNamespace(
        action_bar=SimpleNamespace(url_input=SimpleNamespace(setFocus=lambda: None)),
        _dependency_orchestrator=orch,
        toggle_download=lambda: toggled.append(True),
    )

    coord.retry_deps(win)

    assert coord._state.deps_error_msg == ""
    assert orch.state is LifecycleState.REPAIRING
    assert started == [True], "재시도는 수급 사이클을 다시 돌아야 한다"
    assert toggled == [], "재시도는 검사(toggle)가 아니다"


def test_heal_success_consumes_restoring_keeps_fail(qapp):
    """치유 성공 — 중간 restoring 소비, FAIL 잔류, ready만 남김."""
    from types import SimpleNamespace

    from minint.control.startup_coordinator import StartupCoordinator
    from minint.ui.log_console import ConciseLogConsole

    coord = StartupCoordinator.__new__(StartupCoordinator)
    from minint.control.startup_state import StartupState

    coord._state = StartupState()
    coord._env_summary = ""
    coord._upgrade_changed = 0
    coord._upgrade_failed = 0
    coord._upgrade_summary = None
    console = ConciseLogConsole()
    console.append("restoring components — ffmpeg", False, False,
                   component_id="deps-restoring")
    console.append("update failed (check logs (F12))", False, True)
    qapp.processEvents()
    orch = SimpleNamespace(state="IDLE", complete_repair=lambda ok: None)
    win = SimpleNamespace(
        _dependency_orchestrator=orch, _deps_failed=[],
        _pot_prewarm_started=True, console=console,
        update_ui_state=lambda: None)
    import threading

    coord._lock = threading.RLock()
    coord.on_upgrade_done(win, True, "1 components provisioned",
                          changed=1, failed=0)
    qapp.processEvents()
    msgs = [e.get("msg") for e in console._buffer]
    assert not any("restoring components" in (m or "") for m in msgs)
    assert any("update failed" in (m or "") for m in msgs)
