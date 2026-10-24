"""태스크 카드 조판·클릭·호버·버스 구독 — 카드가 곧 뷰다.

    [분할 근거] main_window.py 2,324줄 → 1,000줄 미만. 순수 이동이며
    동작 변경은 없다. MainWindow가 이 믹신을 상속해 메서드 해석 순서만
    바뀐다 — 호출부는 여전히 `win.<method>()`다.
"""
from __future__ import annotations

from minint.core.task_model import TaskState
from minint.ui.enrich_controller import _stale_enrich_rows

try:
    import winsound
except ImportError:
    winsound = None



class MainWindowCardsMixin:
    def _on_task_card_click(self, pos) -> bool:
        """카드 버튼 클릭 판정 — 모델 zone 판정 (Y-2c4)."""
        _clear_hover = getattr(self, "_clear_task_hover", None)
        if callable(_clear_hover):
            try:
                _clear_hover()
            except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
                pass
        try:
            from minint.ui.row_interact import hit_action_at, paint_metrics
            from minint.ui.task_card_batch import batch_noop, batch_visual_state
            from minint.ui.task_card_console import (
                batch_id_from_slot,
                task_id_from_slot,
            )
            from minint.ui.task_card_text import noop_actions

            view = self.console.view
            _idx, row = view._row_at(pos)
            if row is None or not getattr(row, "zones", None):
                return False
            cid = getattr(row, "component_id", None)
            if not cid or not str(cid).startswith("card_"):
                return False
            if not hasattr(self, "task_manager"):
                return False
            action = hit_action_at(row, float(pos.x()), paint_metrics(view))
            if action is None:
                return False
            bid = batch_id_from_slot(cid)
            if bid is not None:
                batch = self.task_manager.get_batch(bid)
                if batch is None:
                    return False
                members = self.task_manager.batch_members(bid)
                bstate = batch_visual_state(members)
                has_failed = any(
                    t.state == TaskState.FAILED for t in members
                )
                if action in batch_noop(bstate, has_failed):
                    return True
                self._on_batch_action(action, bid)
                return True
            tid = task_id_from_slot(cid)
            if tid is None:
                return False
            task = self.task_manager.get_task(tid)
            if task is None:
                return False
            if action in noop_actions(task.state):
                return True
            self._on_card_action_requested(action, tid)
            return True
        except Exception:  # noqa: BLE001 — 클릭 판정 실패는 무반응
            return False

    def _clear_task_hover(self) -> None:
        """호버 하이라이트+툴팁 정리 — 이전 카드만 다시 그린다."""
        try:
            from PySide6.QtWidgets import QToolTip

            QToolTip.hideText()
        except Exception:  # noqa: BLE001, S110 — 숨기기 실패 무시
            pass
        key = getattr(self, "_hover_key", None)
        self._hover_key = None
        if not key:
            return
        cid, _index = key
        try:
            from minint.ui.task_card_console import (
                batch_id_from_slot,
                refresh_batch_card,
                refresh_task_card,
                task_id_from_slot,
            )

            if not hasattr(self, "task_manager"):
                return
            bid = batch_id_from_slot(cid)
            if bid is not None:
                batch = self.task_manager.get_batch(bid)
                if batch is None:
                    return
                refresh_batch_card(
                    self.console, batch, self.task_manager.batch_members(bid),
                    pick_open=self._pick_ctrl._batch_pick_open(bid),
                )
                return
            tid = task_id_from_slot(cid)
            if tid is None:
                return
            task = self.task_manager.get_task(tid)
            if task is None:
                return
            refresh_task_card(
                self.console, task,
                pick_open=(self._pick_ctrl._task_pick_open(tid)
                           if callable(getattr(self, "_task_pick_open", None)) else False),
            )
        except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
            pass

    def _on_task_hover(self, pos) -> bool:
        """카드 버튼 호버 — 하이라이트만 (U-4b 툴팁 폐지). 구역 안이면 True."""
        try:
            from minint.ui.row_interact import hit_zone_at, paint_metrics
            from minint.ui.task_card_console import (
                batch_id_from_slot,
                refresh_batch_card,
                refresh_task_card,
                task_id_from_slot,
            )

            view = self.console.view
            _idx, row = view._row_at(pos)
            hit = None
            if row is not None and getattr(row, "zones", None):
                cid = getattr(row, "component_id", None)
                if cid and str(cid).startswith("card_") and hasattr(self, "task_manager"):
                    _i, _a = hit_zone_at(row, float(pos.x()), paint_metrics(view))
                    if _i is not None:
                        hit = (cid, _i, _a)
            key = (hit[0], hit[1]) if hit is not None else None
            if key == getattr(self, "_hover_key", None):
                return key is not None
            _clear_hover = getattr(self, "_clear_task_hover", None)
            if callable(_clear_hover):
                _clear_hover()
            if hit is None:
                return False
            cid, index, _action = hit
            self._hover_key = key
            bid = batch_id_from_slot(cid)
            if bid is not None:
                batch = self.task_manager.get_batch(bid)
                if batch is not None:
                    refresh_batch_card(
                        self.console, batch,
                        self.task_manager.batch_members(bid),
                        hover_index=index,
                        pick_open=self._pick_ctrl._batch_pick_open(bid),
                    )
            else:
                task = self.task_manager.get_task(task_id_from_slot(cid))
                if task is not None:
                    _to = (self._pick_ctrl._task_pick_open(task.task_id)
                           if callable(getattr(self, "_task_pick_open", None))
                           else False)
                    refresh_task_card(
                        self.console, task, hover_index=index,
                        pick_open=_to,
                    )
            # [U-4b] 카드 툴팁 폐지 — S-4 라벨이 자명하다. hover 하이라이트만 유지.
            return True
        except Exception:  # noqa: BLE001 — 호버 판정 실패는 무반응
            return False

    def _on_card_action_requested(self, action: str, task_id: str) -> None:
        """단일 카드 액션 — go 계열은 정규 파이프라인(입력+토글)으로 위임한다.

        TaskManager 직접 기동은 포맷·POT·AppState를 우회하는 규격 외
        다운로드가 되므로 쓰지 않는다. 일시정지·중단은 실행 중 워커를
        가진 코디네이터가 담당한다.
        """
        from minint.ui.card_action_coordinator import handle_card_action

        handle_card_action(self, action, task_id)

    def clear_finished_tasks(self) -> int:
        """완료 카드 일괄 회수 — 설정 대화상자의 수동 정리 버튼용."""
        from minint.ui.card_action_coordinator import clear_finished

        return clear_finished(self)

    def _on_analysis_adopted_view(self, task_id: str) -> None:
        """[G-2a] 분석 귀속 뷰 반응 — 묵은 실패줄 정리 + READY 카드 시드 예약."""
        # 묵은 실패 요약줄이 있으면 치운다 — 성공이 덮은 자리다.
        try:
            clear_slot = getattr(self.console, "clear_component", None)
            if callable(clear_slot):
                clear_slot(f"analfail_{task_id}")
        except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
            pass
        # [순서 보장] F12 감사줄은 버스 큐에 대기 중이라 직접 append하면
        # 새치기한다. singleShot(0)으로 큐를 비운 뒤 시드한다.
        try:
            from PySide6.QtCore import QTimer

            QTimer.singleShot(
                0, lambda _tid=task_id: self._seed_task_card_later(_tid)
            )
        except Exception:  # noqa: BLE001, S110 — 시드 예약 실패 무시
            pass

    def _restart_batch_download(self, batch, refresh_first: bool = True) -> None:
        """배치 전체 재기동 — 수신済み는 시작부 프리필터가 스킵한다.

        refresh_first면 stale행 enrich를 먼저 돌리고 완료 후 기동한다
        ([R] 1회에 스냅샷 교체 + 재기동 연쇄). stale 없으면 즉시 기동.
        수동 재시도가 예약 대기를 대체한다 (이중 기동 방지).
        """
        try:
            tm = getattr(self, "task_manager", None)
            _bid = getattr(batch, "batch_id", "")
            members = tm.batch_members(_bid) if tm is not None else []
        except Exception:  # noqa: BLE001 — 조회 실패 시 중단
            return
        if refresh_first:
            try:
                if _stale_enrich_rows(batch):
                    self._enrich_ctrl._start_txt_enrich(
                        _bid, stale_only=True,
                        _after=lambda _b=batch: self._restart_batch_download(
                            _b, refresh_first=False))
                    return
            except Exception:  # noqa: BLE001, S110 — 판정 실패 시 즉시 기동
                pass
        try:
            self.download_coord._cancel_retry_waits(_bid)
        except Exception:  # noqa: BLE001, S110 — 취소 실패 무시
            pass
        try:
            _all_urls = [t.url for t in members if t.url]
            if not _all_urls:
                return
            self._start_download(
                _all_urls, getattr(batch, "v_id", None) or "auto",
                getattr(batch, "a_id", None) or "auto",
            )
        except Exception:  # noqa: BLE001, S110 — 재시작 실패 무시
            pass

    def _on_batch_action(self, action: str, batch_id: str) -> None:
        """배치 카드 액션 — 배치 스코프로 단일 카드와 같은 규칙을 적용한다.

        [x]는 상태로 갈린다: 진행·일시중지 중이면 워커 중단, 끝나면
        멤버 제거 + 카드 마감. [R]은 완주 후 전체 재기동한다.
        """
        from minint.ui.card_action_coordinator import handle_batch_action

        handle_batch_action(self, action, batch_id)

    def _refresh_task_card(self, task, pick_open=False) -> None:
        """카드 1장 갱신 — coordinator의 refresh 주입점."""
        from minint.ui.task_card_console import refresh_task_card

        if not pick_open and hasattr(self, "_task_pick_open"):
            try:
                pick_open = bool(self._task_pick_open(task.task_id))
            except Exception:  # noqa: BLE001 — 조회 실패 시 닫힘 취급
                pick_open = False
        refresh_task_card(self.console, task, pick_open=pick_open)

    def _all_targets_have_cards(self, tasks) -> bool:
        """전 타깃이 콘솔 카드 보유인가 — 카드 우선 게이트 (ui 소유 판정)."""
        from minint.ui.task_card_console import (
            _batch_root,
            _card_root,
            _ledger,
        )

        led = _ledger(self.console)
        for t in tasks:
            try:
                b = self.task_manager.batch_of_task(t.task_id)
            except Exception:  # noqa: BLE001 — 조회 실패 시 단독 취급
                b = None
            root = _batch_root(b.batch_id) if b is not None else _card_root(t.task_id)
            if root not in led:
                return False
        return True

    def _seed_task_card_later(self, task_id: str) -> None:
        """지연 카드 시드 — singleShot(0)에서 호출된다.

        태스크가 그 사이 제거됐으면 조용히 끝낸다.
        """
        coord = getattr(self, "analyze_coord", None)
        if coord is None:
            from minint.control.analyze_coordinator import AnalyzeCoordinator

            coord = self.analyze_coord = AnalyzeCoordinator(self)
        return coord.seed_task_card_later(task_id)

    def _on_bus_task_card(self, event) -> None:
        """X-1 카드 view 구독 — ID만 받아 task_manager에서 해소 후 조판한다.

        control은 ui를 모른다. 핸들러 예외는 버스를 깨지 않게 여기서 삼킨다
        (기존 호출부 UI 예외 무시와 동일).
        """
        try:
            from minint.core.event_bus import TaskCardEvent
            if not isinstance(event, TaskCardEvent):
                return
            from minint.ui.task_card_console import (
                finalize_batch_card,
                finalize_task_card,
                refresh_batch_card,
                refresh_task_card,
                remove_task_card,
                seed_batch_card,
                seed_task_card,
            )
            tm = getattr(self, "task_manager", None)
            if tm is None:
                return
            if event.batch_id:
                try:
                    batch = tm.get_batch(event.batch_id)
                except Exception:  # noqa: BLE001 — 조회 실패 무시
                    batch = None
                if batch is None:
                    return
                members = tm.batch_members(event.batch_id)
                if event.op == "seed":
                    seed_batch_card(self.console, batch, members)
                elif event.op == "refresh":
                    refresh_batch_card(
                        self.console, batch, members,
                        pick_open=bool(event.pick_open))
                elif event.op == "finalize":
                    finalize_batch_card(self.console, batch, members)
                return
            if not event.task_id:
                return
            try:
                task = tm.get_task(event.task_id)
            except Exception:  # noqa: BLE001 — 조회 실패 무시
                task = None
            if task is None:
                return
            if event.op == "seed":
                seed_task_card(self.console, task)
            elif event.op == "refresh":
                refresh_task_card(
                    self.console, task, pick_open=bool(event.pick_open))
            elif event.op == "finalize":
                finalize_task_card(self.console, task)
                # [안1] 완료 즉시 제거 토글 (기본 OFF) — 켜져 있으면 카드 회수.
                try:
                    if bool(self.cfg.get("auto_remove_finished", False)):
                        from minint.ui.card_action_coordinator import (
                            handle_card_action,
                        )

                        handle_card_action(self, "abort", event.task_id)
                except Exception:  # noqa: BLE001, S110 — 자동 제거 실패 무시
                    pass
            elif event.op == "remove":
                remove_task_card(self.console, task)
                self.forget_card_log(event.task_id)
        except Exception:  # noqa: BLE001, S110 — 구독 실패 무시
            pass

    def on_download_finished(self, success_count, fail_count):
        self.download_coord.on_download_finished(success_count, fail_count)

    def _on_bus_download_finished(self, event) -> None:
        self.download_coord._on_bus_download_finished(event)
