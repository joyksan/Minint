"""startup_state.py — 앱 시작 시퀀스 상태 단일 공급원 (SRP: 상태만 관리)

[구조] StartupCoordinator, POTManager, MainWindow가 공유하는 불변 상태 컨테이너.
스레드 안전성을 위해 RLock으로 보호하며, 상태 전이 메서드만 제공.
단계별 순차 비교(phase.value >) 대신 플래그 조합으로 동시성 안전성 확보.
"""
import threading
from dataclasses import dataclass, field


@dataclass(slots=True)
class StartupState:
    """앱 시작 시퀀스 상태 단일 공급원."""
    
    # 단계별 완료 플래그
    deps_ok: bool = False
    upgrade_done: bool = False
    pot_status: str = "unknown"   # unknown/running/standby/staged/failed
    pot_ready: bool = False
    ready_emitted: bool = False
    # [v3.8.1] deps 수급 실패 시 원본 에러 메시지 보관 — 폴백 제거로 에러 상태 영구 보관
    deps_error_msg: str = ""
    # [T-C11] 최신 버전 판정 결과 — "fresh" | "unknown".
    # "unknown"은 조회 실패(오프라인)다. 게이트를 닫지는 않는다(판정 불가 ≠ 판정
    # 실패) — READY는 열되 degraded로 고지한다. 기본값 "fresh"는 검사 전
    # (upgrade_done=False)에 관측되지 않으므로 무해하다.
    freshness: str = "fresh"
    
    # 내부 동기화
    _lock: threading.RLock = field(default_factory=threading.RLock, repr=False)

    # ── 상태 변경 메서드 (RLock 보호) ──────────────────────────
    
    def set_deps(self, ok: bool) -> None:
        with self._lock:
            self.deps_ok = ok

    def set_upgrade(self, done: bool) -> None:
        with self._lock:
            self.upgrade_done = done

    def set_pot(self, status: str, ready: bool | None = None) -> None:
        with self._lock:
            self.pot_status = status
            if ready is not None:
                self.pot_ready = ready

    def set_freshness(self, value: str) -> None:
        with self._lock:
            self.freshness = "unknown" if value == "unknown" else "fresh"

    def mark_ready_emitted(self) -> None:
        with self._lock:
            self.ready_emitted = True

    # ── 판정 메서드 ────────────────────────────────────────
    
    def can_emit_ready(self) -> bool:
        """READY 발산 조건 충족 여부.

        [v4.0.0 Strict Serial Gateway — 2026-10-24]
        `upgrade_done`을 다시 게이트에 넣는다. v3.12.7은 "업그레이드는 READY와
        무관"으로 분리했으나, 그 결과 갱신 대상이 있는 정상 기동에서
        `environment ready`가 수급 진행 바보다 **먼저** 나갔다(F-01).
        계약: **deps 정합 + 최신 버전 확인 + 수급 종료**가 모두 참일 때만 ready.

        - 로컬 감사만 끝난 상태(deps_ok)로는 열리지 않는다.
        - PyPI 조회 결과 갱신 대상이 없거나, 수급이 종료(성공/실패)되면
          `report_upgrade`가 upgrade_done을 세운다.
        - 실패는 deps_error_msg가 계속 막는다 (FAIL 잔류 정책).
        """
        with self._lock:
            return (
                self.deps_ok
                and self.pot_ready
                and self.upgrade_done
                and not self.ready_emitted
                and not self.deps_error_msg  # [v3.8.1] deps 에러 있으면 READY 차단
            )

    def is_ready(self) -> bool:
        with self._lock:
            return self.ready_emitted