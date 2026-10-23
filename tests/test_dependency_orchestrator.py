import pytest

from minint.infra.provisioning.orchestrator import (
    DependencyOrchestrator,
    LifecycleState,
)
from minint.infra.provisioning.verdict import State


def test_healthy_dependencies_close_ready_loop():
    orchestrator = DependencyOrchestrator()

    result = orchestrator.run(State.READY, lambda: pytest.fail("repair must not run"))

    assert result is LifecycleState.READY
    assert orchestrator.history == [
        LifecycleState.EVALUATING,
        LifecycleState.HEALTHY,
        LifecycleState.READY,
    ]


def test_failed_repair_enters_terminal_lock_and_does_not_retry():
    attempts = 0
    orchestrator = DependencyOrchestrator()

    def repair():
        nonlocal attempts
        attempts += 1
        return False

    assert orchestrator.run(State.DAMAGE, repair) is LifecycleState.FAILED_LOCK
    assert orchestrator.run(State.DAMAGE, repair) is LifecycleState.FAILED_LOCK
    assert attempts == 1


def test_successful_repair_returns_ready():
    emitted = []
    orchestrator = DependencyOrchestrator(emit=lambda state, message: emitted.append((state, message)))

    assert orchestrator.run(State.UPDATE, lambda: True) is LifecycleState.READY
    assert LifecycleState.REPAIRING in orchestrator.history
    assert emitted[-1][0] is LifecycleState.READY


def test_first_run_uses_provisioning_lifecycle():
    orchestrator = DependencyOrchestrator()

    assert orchestrator.run(State.FIRST_RUN, lambda: True) is LifecycleState.READY
    assert LifecycleState.PROVISIONING in orchestrator.history


def test_repair_can_be_completed_by_async_worker():
    orchestrator = DependencyOrchestrator()

    assert orchestrator.begin_repair(State.DAMAGE) is True
    assert orchestrator.complete_repair(False) is LifecycleState.FAILED_LOCK
    assert orchestrator.begin_repair(State.DAMAGE) is False


def test_manual_retry_resets_automatic_budget():
    """[T-C13] 예산은 **자동** 시도 상한 — 사람의 재시도는 잠그지 않는다.

    종전엔 예산이 소진되면 FAILED_LOCK이 영구 잔류해, ENTER를 눌러도
    `begin_repair`가 거부했다. 재시도 경로가 없으니 사용자는 앱을 다시
    띄우는 것 외에 방법이 없었다.
    """
    orchestrator = DependencyOrchestrator()

    assert orchestrator.run(State.DAMAGE, lambda: False) is LifecycleState.FAILED_LOCK
    assert orchestrator.begin_repair(State.DAMAGE) is False

    orchestrator.reset_retry_budget()

    assert orchestrator.state is LifecycleState.IDLE
    assert orchestrator.begin_repair(State.DAMAGE) is True


def test_runtime_fault_enters_repairing_once():
    orchestrator = DependencyOrchestrator()
    fault = type("Fault", (), {"component": "ffmpeg"})()

    assert orchestrator.handle_runtime_fault(fault) is True
    assert orchestrator.state is LifecycleState.REPAIRING
    assert orchestrator.handle_runtime_fault(fault) is False


def test_startup_repair_success_rearms_runtime_heal():
    """[F-03] 기동 수리를 마친 인스턴스도 런타임 자가치유를 할 수 있어야 한다.

    종전엔 `repair_attempted`가 기동 수리 후에도 True로 남아, 다운로드 중
    ffmpeg가 죽어도 "이미 시도함"으로 복구를 영구 거부했다 (state는 READY인데
    자愈만 막히는 자기모순).
    """
    orchestrator = DependencyOrchestrator()
    fault = type("Fault", (), {"component": "ffmpeg"})()

    assert orchestrator.begin_repair(State.DAMAGE) is True
    assert orchestrator.complete_repair(True) is LifecycleState.READY

    assert orchestrator.handle_runtime_fault(fault, lambda _fault: True) is True
    assert orchestrator.state is LifecycleState.READY


def test_runtime_fault_repair_callback_closes_successfully():
    orchestrator = DependencyOrchestrator()
    fault = type("Fault", (), {"component": "ffmpeg"})()
    calls = []

    assert orchestrator.handle_runtime_fault(
        fault,
        lambda received: calls.append(received) or True,
    ) is True
    assert calls == [fault]
    assert orchestrator.state is LifecycleState.READY


def test_runtime_fault_repair_failure_enters_terminal_lock():
    orchestrator = DependencyOrchestrator()
    fault = type("Fault", (), {"component": "ffmpeg"})()

    assert orchestrator.handle_runtime_fault(fault, lambda _fault: False) is False
    assert orchestrator.state is LifecycleState.FAILED_LOCK
