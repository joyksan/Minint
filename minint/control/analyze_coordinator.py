### analyze_coordinator.py - 분석 워치독·진행 슬롯 Coordinator
"""[Seam G-2, step 1] MainWindow의 분석 생명주기 책임을 분리하는 모듈.

합성(Composition) 패턴으로 MainWindow(또는 duck-typing 호환 객체)를 주입받아
동일한 동작을 100% 보존하며 수행한다 (Pure Move).
MainWindow에는 위임 껍데기만 남겨 호출부·테스트를 건드리지 않는다.
"""
from __future__ import annotations

from typing import Any

from minint.core.diagnostics import log_emitter_service as log_emitter
from minint.core.task_model import InvalidStateTransitionError, TaskState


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
        except Exception:  # noqa: BLE001 — 시각 실패 시 틱 생략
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

    def poll_watchdogs(self):
        """1초마다 분석 워치독 타임아웃을 폴링해 발화 조건 충족 시 처리.

        [v4.0.0 Phase 2] 게이트 항목 제거 — B1/Q1 종결. POT 완료는
        `pot_finished` 이벤트가 단독으로 알린다.
        [호출] 주기 소유는 StartupCoordinator다 — `watchdog_poll` 신호가 부른다.
        """
        win = self.win
        gs = win._ensure_gate_state()
        # 분석 워치독 — 워커의 activity 신호가 수명을 연장하고,
        # 만료 시 여기서 복구(워커 유기 + FAIL 마감)를 단독 수행한다.
        # [다형성] win 경유 호출 — 대역·하위 클래스의 오버라이드를 살린다.
        if gs.analysis_active and gs.analysis_watchdog.check_timeout():
            win._on_analysis_timeout()
            return
        # [분석 생기] analyzing 중 슬롯에 경과초 + 최신 (n/N) 공존 조립.
        # enrich 틱과 같은 슬롯 제자리 갱신 (줄 추가 없음, 교대 없음).
        # 좀비 틱은 _render_concise 가드가 버린다 (analyzing False).
        try:
            _t0 = getattr(win, "_analysis_started_at", None)
            _on = bool(gs.analysis_active
                       and getattr(getattr(win, "ctrl", None), "analyzing", False))
        except Exception:  # noqa: BLE001 — 조회 실패 시 침묵
            _on, _t0 = False, None
        if _on and _t0 is not None:
            try:
                import time as _time

                from minint.core.diagnostics import log_emitter_service as _le
                from minint.core.diagnostics import raw_log_handler as _raw

                _n = max(0, int(_time.monotonic() - _t0))
                _nm = getattr(win, "_analysis_tick_nm", None)
                _pn, _pm = (_nm if isinstance(_nm, tuple) else (None, None))
                _ev = _le.emit_event(
                    "ANAL", "RUN", "YT",
                    _le.analysis_tick_msg(_pn, _pm, _n),
                    is_status=True)
                _raw.raw("analyze", _ev, component_id="analysis-progress",
                         is_progress=True)
            except Exception:  # noqa: BLE001, S110 — 틱 실패 무시
                pass

    def on_analysis_timeout(self):
        """[Watchdog] 분석 무응답 — 워커를 유기하고 FAIL로 마감한다.

        강제 terminate() 금지. 유기된 워커는 좀비 패턴으로 자연 종료를 기다리고,
        늦게 도착한 결과는 `_is_stale_analyze_signal()`이 폐기한다.
        """
        win = self.win
        # [다형성] win 경유 호출 — 대역·하위 클래스의 오버라이드를 살린다.
        win._disarm_analysis_watchdog()
        if not win.ctrl.analyzing:
            return
        win.ctrl.abandon_analysis()
        win._pick_pending = False
        win._pick_targets = []
        win.ctrl._set_picking(False)
        win._clear_pick_key_handler()
        try:
            _clear = getattr(win, "_clear_analysis_progress_slot", None)
            if callable(_clear):
                _clear()
        except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
            pass
        # [pick 상태줄 정리] 죽은 analyzing 줄을 치운다 (카드·FAIL줄 고아 방지).
        try:
            _cs = getattr(getattr(win, "console", None), "clear_status_line", None)
            if callable(_cs):
                _cs()
        except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
            pass
        win.update_ui_state()
        # [P1] 타임아웃은 카드 없이 — 매칭 태스크를 FAILED로 닫고 bare
        # 1줄이 말한다. 비정상 분석에서 카드를 만들지 않는다 (ID L1 노출·
        # 자동 재시도 경합의 공장). 재시도·성공-fill은 태스크를 잇는다.
        if hasattr(win, "task_manager"):
            url = getattr(win, "base_anim_url", "") or ""
            for t in win.task_manager.list_tasks():
                if not t.url or not url:
                    continue
                if t.url == url or (t.url in url or url in t.url):
                    t.error_msg = "analysis timeout (retry)"
                    if t.state in (TaskState.QUEUED, TaskState.ANALYZING):
                        try:
                            t.transition_to(TaskState.FAILED)
                        except InvalidStateTransitionError:
                            t.state = TaskState.FAILED
                        win.task_manager.task_state_changed.emit(t.task_id, TaskState.FAILED)
        win.append_concise_log(
            log_emitter.emit_event(
                "ANAL", "FAIL",
                win._platform_of_url() if hasattr(win, "_platform_of_url") else "YT",
                "analysis timeout (retry)",
            ),
            True,
            True,
        )
