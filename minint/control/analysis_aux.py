"""analysis_aux — 분석 코디네이터의 워치독·재시도·HUD 표면 (mixin).

[왜 분리했나] `analyze_coordinator.py`가 1000줄을 넘겼다. 여기 있는 것은
분석 **본체**(run_analysis·성공/실패 처리)가 아니라 주변 회로다 —
워치독 무장/만료 판정, POT 재시도 큐, 수급 HUD 줄. self.win만 쓰는
동작이라 mixin으로 그대로 옮겼다(로직 변경 0).
"""
from __future__ import annotations

from minint.core.task_model import InvalidStateTransitionError, TaskState
from minint.core.url_normalizer import normalize_target_url
from minint.foundation.diagnostics import error_log_handler as log_error
from minint.foundation.diagnostics import log_emitter_service as log_emitter
from minint.foundation.diagnostics import raw_log_handler as raw_log


class AnalysisAuxMixin:
    """워치독·POT 재시도·수급 HUD — AnalyzeCoordinator가 상속한다."""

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


    def maybe_retry_analysis(self, err) -> bool:
        """[BUG-27] POT 서버 기동 후 1회만 재분석을 큐잉한다.

        [v3.13.0] 판정 입력은 문자열이 아니라 **ErrorCode**다. 이전엔
        `err_msg.lower()`에 마커가 들어있는지 세었다(§12-48 위반).
        """
        win = self.win
        if not isinstance(err, log_error.AnalysisError):
            err = log_error.classify(str(err))
        if err.code is not log_error.ErrorCode.BOT_CHECK:
            return False
        gs = win._ensure_gate_state()
        if gs.pot_retry_pending:
            return False
        url = win.action_bar.url_input.text().strip()
        # [정규 링크 재시도] 입력 폼 드리프트 방지 — 기존 정규화로 해소한
        # 링크로 스케줄한다 (매칭 폴백 없음).
        try:
            _norm = normalize_target_url(url)
            if _rlink_stripped := (_norm or "").strip():
                url = _rlink_stripped
                try:
                    win.action_bar.url_input.setText(url)
                except Exception:  # noqa: BLE001, S110 — 입력 반영 실패 무시
                    pass
        except Exception:  # noqa: BLE001, S110 — 정규화 실패 시 원문 유지
            pass
        if not gs.schedule_retry(url):
            return False
        # [F12 전용] 재시도 안내는 카드·FAIL 요약이 맡는다 — TUI 중복 방지.
        # 저수준 POT 가동 내역은 상세 로그로만 간다.
        raw_log.raw(
            "pot",
            log_emitter.emit_event("POT", "RUN", "POT",
                                   "bot-check detected — starting pot server, retrying once"),
            to_tui=False,
        )
        if win._pot_manager.is_ready():
            # [다형성] win 경유 호출 — 대역·하위 클래스의 오버라이드를 살린다.
            win._run_pending_retry()
        else:
            win._pot_manager.ensure_ready("gate")
        return True

    def run_pending_retry(self):
        """[Followup-6] POT 준비 완료 후 보류 URL을 명시적으로 재분석한다."""
        win = self.win
        url = win._ensure_gate_state().consume_retry()
        if not url:
            return
        win.action_bar.url_input.setText(url)
        _retry_ev = log_emitter.emit_event("POT", "RUN", "YT", "retrying analysis with po token")
        # [슬롯 씨드] enrich 틱과 한 줄 — 별개 상태줄 고아 방지.
        _retry_ev.component_id = "analysis-progress"
        _retry_ev.is_progress = True
        win.append_concise_log(
            _retry_ev,
            is_status=True,
            is_error=False,
        )
        win._arm_analysis_watchdog()
        if not self.preflight_deps_check():
            return
        win._analysis_seq += 1
        _tm = getattr(win, "task_manager", None)
        win.ctrl.spawn_analyzer(
            url, win.cfg,
            task_id=_tm.task_id_for_url(url) if _tm is not None else "",
        )
        win.update_ui_state()


    def is_stale_analyze_signal(self) -> bool:
        """유령 분석 결과 판별 — 지운 뒤 "stream analyzed"가 한 번 더 뜨는 버그 차단."""
        win = self.win
        if not win.ctrl.state.analyzing:
            return True
        return not bool(win.action_bar.url_input.text().strip())

    def clear_analysis_status_later(self) -> None:
        """지연 상태줄 정리 — singleShot(0)에서 호출된다 (순서 보장).

        카드 시드가 없는 분석(플레이리스트 마감)도 상태줄을 남기지 않는다.
        시드가 있는 분기는 여기서 먼저 치우고 시드가 카드만 쓴다.
        """
        win = self.win
        try:
            clear = getattr(getattr(win, "console", None), "clear_status_line", None)
            if callable(clear):
                clear()
        except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
            pass


    def _hud_anchor(self, console) -> str:
        """HUD 블록 삽입 앵커 — 마지막 스탬프, 없으면 브랜드 헤더.

        [순서 계약] 브랜드 → 스탬프들(도착 순) → HUD. 진행은 HUD 한 줄이
        덮고, 완료는 스탬프 한 줄이 남는다. 카드와는 항상 분리된다.
        """
        anchor = getattr(self, "_stamp_anchor", "brand-header")
        if console._entry_index_of_component(anchor) is None:
            return "brand-header"
        return anchor

    def append_provision_stamp(self, text: str, component_id: str) -> bool:
        """수급 완료 스탬프 1줄 — HUD 블록에 넣는다 (꼬리 금지).

        [왜 꼬리가 아닌가] 수급은 기동 중에도, 카드가 이미 있는 런타임에도
        돈다. 꼬리에 붙이면 카드 **아래**로 밀려 완료가 늦게 보이고,
        진행(HUD)과 결과(스탬프)가 화면에서 갈라진다.
        """
        win = self.win
        try:
            console = getattr(win, "console", None)
            if console is None:
                return False
            anchor = self._hud_anchor(console)
            ok = bool(console.insert_after_component(
                anchor, str(text), component_id=component_id, is_status=True,
                no_wrap=True,
            ))
            if ok:
                self._stamp_anchor = component_id
            return ok
        except Exception:  # noqa: BLE001 — 스탬프 실패는 꼬리 폴백
            return False

    def seed_heal_hud(self, component: str) -> bool:
        """수급 HUD 시드 — 브랜드 헤더 아래 문서 블록 (카드와 1줄 분리).

        바는 DEPS 게이지 규격 정적형 (수급 pct 원천 없음 — 텍스트 중심).
        이미 있으면 False (중복 시드 금지).

        [T-C15] 시드는 분석 heal 전용이 아니다 — 기동 첫수급·갱신 배치도
        같은 블록을 쓴다. 그래서 문구는 동사 중립("provisioning")이고,
        삽입 앵커는 마지막 스탬프(없으면 브랜드 헤더)다.
        """
        win = self.win
        try:
            console = getattr(win, "console", None)
            if console is None:
                return False
            if console._entry_index_of_component("dep-heal-hud") is not None:
                return False
            from minint.foundation.diagnostics.log_emitter_service import (
                BAR_WIDTH,
                bar_spans,
            )

            _bar = "━" * BAR_WIDTH
            _l1 = "provisioning deps…"
            _l2 = f"DEPS       {_bar} · waiting"
            _spans = [[(_l1, "warn")],
                      [("DEPS       ", "value")] + list(bar_spans(0.0, BAR_WIDTH)) + [(" · waiting", "value")],
                      None]
            return bool(console.insert_after_component(
                self._hud_anchor(console),
                _l1 + "\n" + _l2 + "\n",
                component_id="dep-heal-hud",
                no_wrap=True,
                line_spans=_spans,
            ))
        except Exception:  # noqa: BLE001 — HUD 실패 무시
            return False

    def update_heal_hud(self, pct: float = 0.0, speed: str = "",
                        nm: str = "") -> bool:
        """HUD 바 갱신 — DEPS 진행 슬롯 흡수 (카드 바와 동일 원리).

        바 · pct · speed · nm. entry 통째 덮어쓰기 (행 수 불변).
        """
        win = self.win
        try:
            console = getattr(win, "console", None)
            if console is None:
                return False
            if console._entry_index_of_component("dep-heal-hud") is None:
                return False
            from minint.foundation.diagnostics.log_emitter_service import (
                BAR_WIDTH,
                bar_spans,
            )

            _p = max(0.0, min(100.0, float(pct)))
            _bar = "".join(t for t, _ in bar_spans(_p / 100.0, BAR_WIDTH))
            _tail = f" {_p:3.0f}%"
            if speed:
                _tail += f" · {speed}"
            if nm:
                _tail += f" · {nm}"
            _l1 = "provisioning deps…"
            _l2 = f"DEPS       {_bar}{_tail}"
            _runs = ([(_l1, "warn")],)
            _b = ([("DEPS       ", "value")] + list(bar_spans(_p / 100.0, BAR_WIDTH))
                  + [(_tail, "value")])
            console.append(
                _l1 + "\n" + _l2 + "\n",
                component_id="dep-heal-hud",
                is_progress=False,
                no_wrap=True,
                line_spans=[_runs[0], _b, None],
            )
            return True
        except Exception:  # noqa: BLE001 — HUD 실패 무시
            return False

    def remove_heal_hud(self) -> bool:
        """dep-heal HUD 제거 — 종료 시 소멸 (잔류 금지)."""
        try:
            console = getattr(self.win, "console", None)
            if console is None:
                return False
            return bool(console.remove_component("dep-heal-hud"))
        except Exception:  # noqa: BLE001 — 제거 실패 무시
            return False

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

                from minint.foundation.diagnostics import log_emitter_service as _le
                from minint.foundation.diagnostics import raw_log_handler as _raw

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
                from minint.core.url_normalizer import same_target

                if same_target(t.url, url):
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


