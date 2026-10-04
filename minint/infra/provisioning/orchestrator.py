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

    def run(self, startup_state: State, repair: Callable[[], bool]) -> LifecycleState:
        if self.state is LifecycleState.FAILED_LOCK:
            return self.state

        self._transition(LifecycleState.EVALUATING, "evaluating dependency state")
        if startup_state is State.READY:
            self._transition(LifecycleState.HEALTHY, "dependencies are healthy")
            self._transition(LifecycleState.READY, "dependencies ready")
            return self.state

        if self.repair_attempted:
            self._transition(LifecycleState.FAILED_LOCK, "repair already attempted this startup")
            return self.state

        self.repair_attempted = True
        repair_state = (
            LifecycleState.PROVISIONING
            if startup_state is State.FIRST_RUN
            else LifecycleState.REPAIRING
        )
        self._transition(repair_state, "provisioning dependencies")
        repaired = repair()
        if repaired:
            self._transition(LifecycleState.HEALTHY, "dependency repair completed")
            self._transition(LifecycleState.READY, "dependencies ready")
        else:
            self._transition(LifecycleState.FAILED_LOCK, "dependency repair failed")
        return self.state

    def _transition(self, state: LifecycleState, message: str) -> None:
        self.state = state
        self.history.append(state)
        if self.emit is not None:
            self.emit(state, message)
            return
        status = "OK" if state in {LifecycleState.HEALTHY, LifecycleState.READY} else "RUN"
        raw_log.raw(
            "provisioning",
            emit_component("DEPS", status, "HEAL", message),
            to_tui=False,
        )
