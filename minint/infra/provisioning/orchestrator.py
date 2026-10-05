"""Closed-loop dependency repair orchestration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum

from minint.core.diagnostics import raw_log_handler as raw_log
from minint.core.diagnostics.log_emitter_service import emit_component
from minint.infra.provisioning.verdict import State


class LifecycleState(Enum):
    IDLE = "idle"
    EVALUATING = "evaluating"
    HEALTHY = "healthy"
    PROVISIONING = "provisioning"
    REPAIRING = "repairing"
    READY = "ready"
    FAILED_LOCK = "failed_lock"


@dataclass
class DependencyOrchestrator:
    """Run one dependency evaluation/repair cycle per application startup."""

    emit: Callable[[LifecycleState, str], None] | None = None
    state: LifecycleState = LifecycleState.IDLE
    repair_attempted: bool = False
    history: list[LifecycleState] = field(default_factory=list)

    def begin_repair(self, startup_state: State) -> bool:
        """Reserve the single startup repair attempt and expose its lifecycle."""
        if self.state is LifecycleState.FAILED_LOCK or self.repair_attempted:
            self._transition(
                LifecycleState.FAILED_LOCK,
                "repair already attempted this startup",
            )
            return False
        if startup_state is State.READY:
            self._transition(LifecycleState.HEALTHY, "dependencies are healthy")
            self._transition(LifecycleState.READY, "dependencies ready")
            return False

        self.repair_attempted = True
        repair_state = (
            LifecycleState.PROVISIONING
            if startup_state is State.FIRST_RUN
            else LifecycleState.REPAIRING
        )
        self._transition(repair_state, "provisioning dependencies")
        return True

    def handle_runtime_fault(
        self,
        fault: object,
        repair: Callable[[object], bool] | None = None,
    ) -> bool:
        """Reserve and execute one runtime-fault repair through the lifecycle."""
        if self.state is LifecycleState.FAILED_LOCK or self.repair_attempted:
            self._transition(
                LifecycleState.FAILED_LOCK,
                "runtime fault repair already attempted",
            )
            return False
        self.repair_attempted = True
        component = getattr(fault, "component", "") or "dependency"
        self._transition(
            LifecycleState.REPAIRING,
            f"runtime fault detected in {component}",
        )
        if repair is None:
            return True
        try:
            success = bool(repair(fault))
        except Exception as error:  # noqa: BLE001 — repair boundary must close the lifecycle
            self._transition(
                LifecycleState.FAILED_LOCK,
                f"runtime fault repair raised {type(error).__name__}",
            )
            return False
        self.complete_repair(success)
        return success

    def complete_repair(self, success: bool) -> LifecycleState:
        """Close an in-flight startup repair without starting a second one."""
        if self.state not in {
            LifecycleState.PROVISIONING,
            LifecycleState.REPAIRING,
        }:
            return self.state
        if success:
            self._transition(LifecycleState.HEALTHY, "dependency repair completed")
            self._transition(LifecycleState.READY, "dependencies ready")
        else:
            self._transition(LifecycleState.FAILED_LOCK, "dependency repair failed")
        return self.state

    def run(self, startup_state: State, repair: Callable[[], bool]) -> LifecycleState:
        if self.state is LifecycleState.FAILED_LOCK:
            return self.state

        self._transition(LifecycleState.EVALUATING, "evaluating dependency state")
        if startup_state is State.READY:
            self._transition(LifecycleState.HEALTHY, "dependencies are healthy")
            self._transition(LifecycleState.READY, "dependencies ready")
            return self.state

        if self.begin_repair(startup_state):
            self.complete_repair(repair())
        return self.state

    def _transition(self, state: LifecycleState, message: str) -> None:
        self.state = state
        self.history.append(state)
        if self.emit is not None:
            self.emit(state, message)
            return
        # [PLAN-20261005-DEPS-13 Task 3.2]
        # repair 생애주기는 TUI n+2 슬롯의 aggregate 2줄(시작 1 + 완료 1)이다.
        # 종전 to_tui=False라 heal이 돌아도 화면에 aggregate가 없었다.
        # REPAIRING/PROVISIONING → WARN 복구중, READY/HEALTHY → OK 완료,
        # FAILED_LOCK → FAIL 잠금. F12 원문은 동일 이벤트가 자동 투영된다.
        # LOGGING_POLICY §2.5: HEAL scope는 실제 손상 복구에만 사용한다.
        if state in {LifecycleState.REPAIRING, LifecycleState.PROVISIONING}:
            status = "WARN"
        elif state in {LifecycleState.HEALTHY, LifecycleState.READY}:
            status = "OK"
        elif state is LifecycleState.FAILED_LOCK:
            status = "FAIL"
        else:
            status = "RUN"
        raw_log.raw(
            "provisioning",
            emit_component("DEPS", status, "HEAL", message),
            to_tui=status in {"WARN", "OK", "FAIL"},
        )
