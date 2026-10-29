"""ENTER 다역 라우팅·잠금 검증 (T-C13 후속).

ENTER는 세 역할을 겸한다.
  1. PICKING — 포맷 표 확정 (`ctrl.on_enter`)
  2. deps 실패 — 수급 재시도 (`retry_deps`) — 기동/런타임 동일
  3. 잠금 해제 후 — 다운로드 시작 (`toggle_download`, 입력 포커스 한정)

잠금은 STARTUP 하나로 닫히고, 실패는 그 잠금을 유지한 채 ENTER 표면만
재시도로 연다. 여기서 라우팅 **순서**와 잠금 해제 지점을 고정한다.
"""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from minint.control.startup_coordinator import StartupCoordinator
from minint.control.state import AppPhase, ProvisioningState
from minint.infra.provisioning.orchestrator import LifecycleState
from minint.ui.main_window import MainWindow


class _Event:
    def __init__(self, key):
        self._key = key
        self.accepted = False

    def key(self):
        return self._key

    def modifiers(self):
        return Qt.KeyboardModifier.NoModifier

    def accept(self):
        self.accepted = True


def _enter():
    return _Event(Qt.Key.Key_Return)


def _key_stub(calls, **over):
    """keyPressEvent 전용 스텁 — 조기 반환 분기만 구동한다(super() 미도달)."""
    base = {
        "get_current_app_state": lambda: AppPhase.IDLE,
        "_startup_coord": SimpleNamespace(_state=ProvisioningState()),
        "_startup_completed": True,
        "action_bar": SimpleNamespace(url_input=object()),
        "_pick_ctrl": SimpleNamespace(),
        "_format_picker_controller": None,
        "_retry_deps": lambda: calls.append("retry"),
        "download_coord": SimpleNamespace(
            toggle_download=lambda: calls.append("download")),
        "_refresh_pick_spec": lambda: None,
    }
    base.update(over)
    return SimpleNamespace(**base)


# ── 1. 라우팅 ────────────────────────────────────────────────


def test_enter_with_deps_error_retries_instead_of_downloading():
    calls = []
    ui = _key_stub(calls)
    ui._startup_coord._state.deps_error_msg = "deps fail: boom"

    ev = _enter()
    MainWindow.keyPressEvent(ui, ev)

    assert calls == ["retry"]
    assert ev.accepted


def test_enter_in_pick_confirms_selection_only():
    calls = []
    ctrl = SimpleNamespace(on_enter=lambda: calls.append("confirm"))
    ui = _key_stub(
        calls,
        get_current_app_state=lambda: AppPhase.PICKING,
        _format_picker_controller=ctrl,
    )

    ev = _enter()
    MainWindow.keyPressEvent(ui, ev)

    assert calls == ["confirm"]
    assert ev.accepted


def test_enter_after_unlock_starts_download_when_input_focused(monkeypatch):
    calls = []
    ui = _key_stub(calls)
    monkeypatch.setattr(
        QApplication, "focusWidget", staticmethod(lambda: ui.action_bar.url_input)
    )

    ev = _enter()
    MainWindow.keyPressEvent(ui, ev)

    assert calls == ["download"]
    assert ev.accepted


# ── 2. 재시도 = 수급 (이중 배치 금지) ────────────────────────


def _retry_win(state, *, started, budget, begun):
    return SimpleNamespace(
        _dependency_orchestrator=SimpleNamespace(
            state=state,
            reset_retry_budget=lambda: budget.append(1),
            begin_repair=lambda s: begun.append(s) or True,
        ),
        action_bar=SimpleNamespace(
            url_input=SimpleNamespace(setFocus=lambda: None),
        ),
        _started=started,
    )


@pytest.mark.parametrize("state", [LifecycleState.PROVISIONING, LifecycleState.REPAIRING])
def test_retry_deps_while_provisioning_does_not_start_second_batch(state):
    """진행 중인 배치가 결론을 낸다 — 워커를 하나 더 띄우면 같은 의존성을 두 번 받는다."""
    coord = StartupCoordinator(Mock())
    coord._state.deps_error_msg = "deps fail: boom"
    coord._state.set_deps(False)
    started, budget, begun = [], [], []
    coord.start_repair_provisioning = lambda win: started.append(win)
    win = _retry_win(state, started=started, budget=budget, begun=begun)

    coord.retry_deps(win)

    assert started == []
    assert budget == []
    assert begun == []
    assert coord._state.deps_error_msg == "deps fail: boom"


def test_retry_deps_when_idle_restarts_provisioning():
    from minint.infra.provisioning.verdict import State

    coord = StartupCoordinator(Mock())
    coord._state.deps_error_msg = "deps fail: boom"
    coord._state.set_deps(False)
    started, budget, begun = [], [], []
    coord.start_repair_provisioning = lambda win: started.append(win)
    win = _retry_win(LifecycleState.IDLE, started=started, budget=budget, begun=begun)

    coord.retry_deps(win)

    assert budget == [1]              # 사람의 결정 — 자동 예산 리셋
    assert begun == [State.DAMAGE]
    assert started == [win]
    assert coord._state.deps_error_msg == ""
    assert coord._state.deps_ok is False   # 수급이 끝나야 게이트가 열린다


# ── 3. 잠금 해제 지점 ───────────────────────────────────────


def test_get_current_app_state_is_startup_until_unlocked():
    ui = SimpleNamespace(
        _startup_completed=False,
        ctrl=SimpleNamespace(running=False, analyzing=False, picking=False),
    )
    assert MainWindow.get_current_app_state(ui) is AppPhase.STARTUP

    ui._startup_completed = True
    assert MainWindow.get_current_app_state(ui) is AppPhase.IDLE
