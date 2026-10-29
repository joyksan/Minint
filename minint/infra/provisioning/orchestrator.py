"""Closed-loop dependency repair orchestration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum

from minint.foundation.diagnostics import raw_log_handler as raw_log
from minint.foundation.diagnostics.log_emitter_service import emit_component
from minint.foundation.errors import Boundary, guard
from minint.infra.provisioning.verdict import State


class LifecycleState(Enum):
    """수리 상태기계 판정 어휘 (SSOT — F-ENUM: 도메인별 enum 유지).

    verdict.State(의존성 상태)와 값(ready/failed_lock)이 겹쳐도 합치지 않는다.
    상태기계의 "수리 중"과 의존성의 "준비됨"은 다른 판정이다 (ADR-018)."""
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
    # [F-03] 런타임 수리 예산은 기동 예산과 별개다. 하나의 플래그를 공유하면
    # 기동 수리를 마친 인스턴스가 다운로드 중 ffmpeg 결함을 영구 거부한다.
    # 두 예산 모두 상한 1회이며 실패 시 FAILED_LOCK (ADR-026).
    runtime_repair_attempted: bool = False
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

    def reset_retry_budget(self) -> None:
        """[T-C13] 수동 재시도(ENTER) — 자동 예산을 되돌린다.

        예산은 **자동** 시도 상한이다. 사람이 ENTER를 누른 것은 같은 자동
        루프의 반복이 아니라 새 결정이므로, 상한이 사용자를 영구히 잠그면
        안 된다. 종전에는 이 경로가 없어 ENTER가 `toggle_download()`로
        무결성 재검사만 돌았고, 재검사는 다시 막혀 "restart app"만 반복했다.
        """
        self.repair_attempted = False
        self.runtime_repair_attempted = False
        if self.state is LifecycleState.FAILED_LOCK:
            self._transition(LifecycleState.IDLE, "manual retry — budget reset")

    def handle_runtime_fault(
        self,
        fault: object,
        repair: Callable[[object], bool] | None = None,
    ) -> bool:
        """Reserve and execute one runtime-fault repair through the lifecycle."""
        if self.state is LifecycleState.FAILED_LOCK or self.runtime_repair_attempted:
            self._transition(
                LifecycleState.FAILED_LOCK,
                "runtime fault repair already attempted",
            )
            return False
        self.runtime_repair_attempted = True
        component = getattr(fault, "component", "") or "dependency"
        self._transition(
            LifecycleState.REPAIRING,
            f"runtime fault detected in {component}",
        )
        # [F12] 실행 실패 시 내용 대조 1회 — 존재는 intact가 봤으므로 변조만
        # 묻는다. 기록이 없으면 조용히 정상 복구로 진행한다. heal 흐름 불변.
        self._log_content_verdict(component)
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

    @staticmethod
    def _log_content_verdict(component: str) -> None:
        """실행 실패 1회성 내용 대조 — F12 진단용, heal 흐름 불변.

        기록된 해시가 있으면 변조/결손을, 없으면 조용히 넘어간다.
        어떤 경우에도 예외를 밖으로 내지 않는다 (복구를 막지 않는다).
        """
        with guard(Boundary.PROCESS, "orchestrator._log_content_verdict:117"):
            from pathlib import Path

            from minint.foundation.config import writable_base
            from minint.infra.provisioning.manifest import (
                ProvisionManifest,
                verify_content,
            )

            base = Path(writable_base())
            manifest = ProvisionManifest.load(base)
            record = manifest.components.get(component)
            if record is None or not record.file_sha256:
                return
            mismatched, missing = verify_content(manifest, component, base)
            if mismatched:
                raw_log.raw(
                    "DEPS",
                    f"content mismatch for {component}: {', '.join(mismatched)}",
                    is_error=True, to_tui=False,
                )
            elif missing:
                raw_log.raw(
                    "DEPS",
                    f"content missing for {component}: {', '.join(missing)}",
                    is_error=True, to_tui=False,
                )
            else:
                raw_log.raw(
                    "DEPS",
                    f"content intact for {component} — failure is elsewhere",
                    to_tui=False,
                )

    def complete_repair(self, success: bool) -> LifecycleState:
        """Close an in-flight repair without starting a second one."""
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
        # [PLAN-20261005-DEPS-13 Task 3.2 정정]
        # repair 생애주기는 F12 전용 감사로 격리한다 (Zero Redundancy).
        # TUI 3줄 목표: WARN 1줄(worker 요약) + progress n줄 + READY 1줄.
        # aggregate 시작/완료를 TUI에 올리면 8줄 팽창의 주범이 된다.
        # F12 원문은 동일 이벤트가 자동 투영된다.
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
            to_tui=False,
        )
