"""download_retrier — 재시도 스케줄러 (W-15).

DownloadCoordinator에서 분리 — 대기·티커·발화·마감.
기동은 starter 경유 (coordinator 위임).
"""
from __future__ import annotations

from typing import Any

from minint.core.task_model import TaskState


class DownloadRetrier:
    """자동 재시도 대기열 — 상태를 갖지 않는다 (win/task이 진실)."""

    def __init__(self, coord: Any) -> None:
        self._coord = coord

    def _close_dl_batch(self) -> None:
        """배치 닫기 — ESC 등 명시적 종료 신호에서만 호출한다."""
        win = self._coord.win
        win._last_dl_key = None
        win._last_dl_seq = None
        win._last_dl_aborted = False
        win._last_dl_failed = False
        win._last_dl_paused = False
        win._pending_download = None

    # ── 자동 재시도 (봇차단 우아한 인계) ──────────────────────────
    def _waiting_batches(self) -> list:
        """재시도 대기 중 배치 — 화면 갱신·발화 대상."""
        win = self._coord.win
        out = []
        tm = getattr(win, "task_manager", None)
        if tm is None:
            return out
        for b in list(tm._batches.values()):
            try:
                # [발화 도달성] 만료분도 명단에 둔다 — tick이 발화한다.
                # 종전 `> now` 조건은 만료분을 명단에서 빼서 발화 분기가
                # 영원히 안 탔다 (카운트다운 0초 뒤 조용히 정지 실측).
                # 소비(발화·취소)는 wait=0으로 명단에서 내린다.
                if float(getattr(b, "retry_wait_until", 0.0) or 0.0) > 0:
                    out.append(b)
            except Exception:  # noqa: BLE001 — 파손 배치 스킵
                continue
        return out

    def _waiting_singles(self) -> list:
        """재시도 대기 중 단독 태스크 — 배치 없이 FAILED된 재시도 가능분."""
        win = self._coord.win
        out = []
        tm = getattr(win, "task_manager", None)
        if tm is None:
            return out
        try:
            tasks = tm.list_tasks()
        except Exception:  # noqa: BLE001 — 조회 실패 시 없음
            return out
        for t in tasks or []:
            try:
                if tm.batch_of_task(t.task_id) is not None:
                    continue
                # 배치와 동일 — 만료분도 명단에 둬야 tick이 발화한다.
                if float(getattr(t, "retry_wait_until", 0.0) or 0.0) > 0:
                    out.append(t)
            except Exception:  # noqa: BLE001 — 파손 태스크 스킵
                continue
        return out

    def _cancel_retry_waits(self, batch_id: str | None = None) -> None:
        """재시도 대기 취소 — 사용자 명시 조작이 자동 시도를 이긴다.

        batch_id가 있으면 그 배치만, 없으면 전량 취소한다.
        단독 태스크 대기는 배치 귀속이 없어 전체 취소 때만 함께 내린다.
        """
        win = self._coord.win
        tm = getattr(win, "task_manager", None)
        if tm is None:
            return
        try:
            for b in list(tm._batches.values()):
                if batch_id is not None and b.batch_id != batch_id:
                    continue
                if float(getattr(b, "retry_wait_until", 0.0) or 0.0) > 0:
                    b.retry_wait_until = 0.0
                    try:
                        from minint.ui.task_card_console import refresh_batch_card

                        _pick = False
                        try:
                            _pick_fn = getattr(win, "_batch_pick_open", None)
                            if callable(_pick_fn):
                                _pick = bool(_pick_fn(b.batch_id))
                        except Exception:  # noqa: BLE001, S110 — 판정 무시
                            pass
                        refresh_batch_card(
                            win.console, b, tm.batch_members(b.batch_id),
                            pick_open=_pick)
                    except Exception:  # noqa: BLE001, S110 — 갱신 실패 무시
                        pass
        except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
            pass
        if batch_id is not None:
            return
        try:
            from minint.ui.task_card_console import refresh_task_card

            for t in tm.list_tasks() or []:
                try:
                    if float(getattr(t, "retry_wait_until", 0.0) or 0.0) <= 0:
                        continue
                    t.retry_wait_until = 0.0
                    refresh_task_card(
                        win.console, t,
                        pick_open=win._task_pick_open(t.task_id)
                        if hasattr(win, "_task_pick_open") else False)
                except Exception:  # noqa: BLE001 — 항목 실패 무시
                    continue
        except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
            pass

    def _ensure_retry_ticker(self) -> None:
        """1초 카운트다운 티커 — 대기자 있을 때만 돈다 (win 소유)."""
        win = self._coord.win
        try:
            from PySide6.QtCore import QTimer

            ticker = getattr(win, "_retry_ticker", None)
            if ticker is None:
                ticker = QTimer(win)
                ticker.setInterval(1000)
                ticker.timeout.connect(win._on_retry_tick)
                win._retry_ticker = ticker
            if not ticker.isActive():
                ticker.start()
        except Exception:  # noqa: BLE001, S110 — 티커 실패 시 대기만 (발화는 다음 기회에)
            pass

    def _schedule_retry_waits(self, closed_tasks: list) -> set:
        """재시도 가능 실패를 배치별 대기열에 올린다 — 대기 배치 ID 집합 반환."""
        import time as _time

        win = self._coord.win
        scheduled: set = set()
        if getattr(win, "_last_dl_aborted", False) or getattr(win, "_last_dl_paused", False):
            return scheduled
        tm = getattr(win, "task_manager", None)
        if tm is None:
            return scheduled
        try:
            now = _time.monotonic()
        except Exception:  # noqa: BLE001 — 시계 실패 시 예약 없음
            return scheduled
        per_batch: dict[str, list] = {}
        singles: list = []
        for t in closed_tasks or []:
            try:
                if t.state != TaskState.FAILED:
                    continue
                if str(getattr(t, "error_code", "") or "") not in self._coord.RETRYABLE_CODES:
                    continue
                b = tm.batch_of_task(t.task_id)
                if b is None:
                    # 단독 — 배치 없이 같은 계약으로 대기한다.
                    if int(getattr(t, "retry_pass", 0) or 0) >= self._coord.MAX_AUTO_RETRY_PASSES:
                        continue
                    singles.append(t)
                    continue
                if int(getattr(b, "retry_pass", 0) or 0) >= self._coord.MAX_AUTO_RETRY_PASSES:
                    continue
                per_batch.setdefault(b.batch_id, []).append(t)
            except Exception:  # noqa: BLE001 — 항목 실패 무시
                continue
        if singles:
            try:
                from minint.ui.task_card_console import refresh_task_card
            except Exception:  # noqa: BLE001 — 임포트 실패 시 단독 예약 없음
                refresh_task_card = None
            for t in singles:
                try:
                    t.retry_wait_until = now + float(self._coord.RETRY_WAIT_SEC)
                    if refresh_task_card is not None:
                        refresh_task_card(
                            win.console, t,
                            pick_open=win._task_pick_open(t.task_id)
                            if hasattr(win, "_task_pick_open") else False)
                except Exception:  # noqa: BLE001 — 항목 실패 무시
                    continue
            try:
                self._ensure_retry_ticker()
            except Exception:  # noqa: BLE001, S110 — 티커 실패 무시
                pass
        if not per_batch:
            return scheduled
        try:
            from minint.ui.task_card_console import refresh_batch_card
        except Exception:  # noqa: BLE001 — 임포트 실패 시 예약 없음
            return scheduled
        for bid in per_batch:
            try:
                b = tm.get_batch(bid)
                if b is None:
                    continue
                b.retry_wait_until = now + float(self._coord.RETRY_WAIT_SEC)
                scheduled.add(bid)
                _pick = False
                try:
                    _pick_fn = getattr(win, "_batch_pick_open", None)
                    if callable(_pick_fn):
                        _pick = bool(_pick_fn(bid))
                except Exception:  # noqa: BLE001, S110 — 판정 무시
                    pass
                refresh_batch_card(win.console, b, tm.batch_members(bid),
                                   pick_open=_pick)
            except Exception:  # noqa: BLE001 — 배치 실패 무시
                continue
        if scheduled:
            self._ensure_retry_ticker()
        return scheduled

    def _retry_tick(self) -> None:
        """1초 카운트다운 — 만료 발화 + 남은 시간 갱신. 대기자 없으면 정지."""
        win = self._coord.win
        tm = getattr(win, "task_manager", None)
        waiting = self._waiting_batches()
        try:
            waiting_singles = self._waiting_singles()
        except Exception:  # noqa: BLE001 — 조회 실패 시 배치만
            waiting_singles = []
        if not waiting and not waiting_singles:
            try:
                ticker = getattr(win, "_retry_ticker", None)
                if ticker is not None and ticker.isActive():
                    ticker.stop()
            except Exception:  # noqa: BLE001, S110 — 정지 실패 무시
                pass
            return
        try:
            from minint.ui.task_card_console import refresh_batch_card
        except Exception:  # noqa: BLE001 — 임포트 실패 시 발화만
            refresh_batch_card = None
        for b in waiting:
            try:
                import time as _time

                if _time.monotonic() >= float(b.retry_wait_until or 0.0):
                    self._fire_retry(b.batch_id)
                elif refresh_batch_card is not None and tm is not None:
                    _pick = False
                    try:
                        _pick_fn = getattr(win, "_batch_pick_open", None)
                        if callable(_pick_fn):
                            _pick = bool(_pick_fn(b.batch_id))
                    except Exception:  # noqa: BLE001, S110 — 판정 무시
                        pass
                    refresh_batch_card(
                        win.console, b, tm.batch_members(b.batch_id),
                        pick_open=_pick)
            except Exception:  # noqa: BLE001 — 배치 실패 무시
                continue
        try:
            from minint.ui.task_card_console import refresh_task_card
        except Exception:  # noqa: BLE001 — 임포트 실패 시 발화만
            refresh_task_card = None
        for t in waiting_singles:
            try:
                import time as _time

                if _time.monotonic() >= float(
                        getattr(t, "retry_wait_until", 0.0) or 0.0):
                    self._fire_single_retry(t.task_id)
                elif refresh_task_card is not None:
                    refresh_task_card(
                        win.console, t,
                        pick_open=win._task_pick_open(t.task_id)
                        if hasattr(win, "_task_pick_open") else False)
            except Exception:  # noqa: BLE001 — 단독 실패 무시
                continue

    def _fire_single_retry(self, task_id: str) -> None:
        """단독 대기 만료 — 같은 카드로 다시 기동한다 (보관 포맷 우선)."""
        win = self._coord.win
        tm = getattr(win, "task_manager", None)
        if tm is None:
            return
        try:
            t = tm.get_task(task_id)
            if t is None or not t.url:
                return
            # 보류 소비를 먼저 — _start_download 진입 시 전체 취소가
            # 막 발사된 대기를 쓸어내린다 ("수동 시작 우선"과 동일).
            t.retry_wait_until = 0.0
            try:
                t.retry_pass = int(getattr(t, "retry_pass", 0) or 0) + 1
            except Exception:  # noqa: BLE001, S110 — 계수 실패 무시
                pass
            self._coord._start_download(
                [t.url],
                getattr(t, "selected_v_id", None) or "auto",
                getattr(t, "selected_a_id", None) or "auto",
            )
        except Exception:  # noqa: BLE001, S110 — 발화 실패 무시
            pass

    def _fire_retry(self, batch_id: str) -> None:
        """대기 만료 — 실패 멤버만 다시 기동한다 (입양으로 같은 카드)."""
        win = self._coord.win
        tm = getattr(win, "task_manager", None)
        if tm is None:
            return
        try:
            b = tm.get_batch(batch_id)
            if b is None:
                return
            b.retry_wait_until = 0.0
            members = tm.batch_members(batch_id)
            failed = [t.url for t in members
                      if t.state == TaskState.FAILED and t.url
                      and str(getattr(t, "error_code", "") or "") in self._coord.RETRYABLE_CODES]
            if not failed:
                try:
                    from minint.ui.task_card_console import refresh_batch_card

                    _pick = False
                    try:
                        _pick_fn = getattr(win, "_batch_pick_open", None)
                        if callable(_pick_fn):
                            _pick = bool(_pick_fn(batch_id))
                    except Exception:  # noqa: BLE001, S110 — 판정 무시
                        pass
                    refresh_batch_card(win.console, b, members, pick_open=_pick)
                except Exception:  # noqa: BLE001, S110 — 갱신 실패 무시
                    pass
                return
            try:
                b.retry_pass = int(getattr(b, "retry_pass", 0) or 0) + 1
            except Exception:  # noqa: BLE001, S110 — 계수 실패 무시
                pass
            self._coord._start_download(
                list(failed),
                getattr(b, "v_id", None) or "auto",
                getattr(b, "a_id", None) or "auto",
            )
            # 마감됐던 카드를 생방송으로 복귀 (추적 재개).
            try:
                from minint.ui.task_card_console import seed_batch_card

                _nb = tm.get_batch(batch_id)
                if _nb is not None:
                    seed_batch_card(win.console, _nb, tm.batch_members(batch_id))
            except Exception:  # noqa: BLE001, S110 — 시드 실패 무시
                pass
        except Exception:  # noqa: BLE001, S110 — 발화 실패 무시
            pass
