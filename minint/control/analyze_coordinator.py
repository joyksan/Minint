### analyze_coordinator.py - 분석 워치독·진행 슬롯 Coordinator
"""[Seam G-2, step 1] MainWindow의 분석 생명주기 책임을 분리하는 모듈.

합성(Composition) 패턴으로 MainWindow(또는 duck-typing 호환 객체)를 주입받아
동일한 동작을 100% 보존하며 수행한다 (Pure Move).
MainWindow에는 위임 껍데기만 남겨 호출부·테스트를 건드리지 않는다.
"""
from __future__ import annotations

from typing import Any


class AnalyzeCoordinator:
    """분석 워치독 무장/해제 및 enrich 진행 슬롯 Coordinator (Seam G-2)."""

    def __init__(self, win: Any) -> None:
        self.win = win

    def arm_analysis_watchdog(self):
        """[Watchdog] 분석 스폰 1회 무장 — 이후 만료 판정은 폴링이 담당한다."""
        win = self.win
        win._ensure_gate_state().arm_analysis()
        try:
            win._analysis_tick_nm = None
        except Exception:  # noqa: BLE001, S110 — 보관 초기화 실패 무시
            pass
        try:
            import time as _time

            win._analysis_started_at = _time.monotonic()
        except Exception:  # noqa: BLE001, S110 — 시각 실패 시 틱 생략
            win._analysis_started_at = None

    def disarm_analysis_watchdog(self):
        """[Watchdog] 분석 마감(성공/실패/만료) 해제 — 만료의 영속 재판정을 끊는다."""
        self.win._ensure_gate_state().disarm_analysis()

    def clear_analysis_progress_slot(self) -> None:
        """enrich (n/N) 슬롯 제거 — 종료 시 TUI 잔류 금지 (S5)."""
        win = self.win
        try:
            win._analysis_tick_nm = None
        except Exception:  # noqa: BLE001, S110 — 보관 초기화 실패 무시
            pass
        try:
            remove = getattr(getattr(win, "console", None), "remove_component", None)
            if callable(remove):
                remove("analysis-progress")
        except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
            pass
