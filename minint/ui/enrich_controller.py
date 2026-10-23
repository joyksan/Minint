"""enrich_controller — TXT enrich 워커 수명주기 (X-2b God 분할).

MainWindow의 TXT enrich 클러스터 이관. 상태(_txt_enrichers 등)는
win에 두고 로직만 여기로. win의 동명 메서드는 아래로 위임한다.
"""
from __future__ import annotations

from typing import Any

from minint.foundation.diagnostics import raw_log_handler as raw_log
from minint.foundation.diagnostics.log_event import LogEvent


def _stale_enrich_rows(batch) -> list[dict]:
    """재검사 대상행 — 미검증·실패·상태변화 가능행만. (순수, Qt 무의존)

    - video행: 길이도 probe 표식도 없음 → 미검증.
    - unreachable행: 부활 확인 (재시도 1회분).
    - Playlist행: 전개분 없음 → 미전개.
    - live/upcoming행: 상태 전이(live→종료) 확인.
    - chzzk-live행: API 재확인 (安価).
    - chzzk其他행·종료(ended)행·검증済み행: 제외 (불변).
    """
    try:
        from minint.workers.txt_enrich import is_chzzk_row
    except Exception:  # noqa: BLE001 — 임포트 실패 시 빈손
        return []
    try:
        entries = list(getattr(batch, "entries", None) or [])
        expanded = getattr(batch, "expanded", None) or {}
    except Exception:  # noqa: BLE001 — 조회 실패 시 빈손
        return []
    out = []
    for e in entries:
        try:
            if not isinstance(e, dict):
                continue
            u = str(e.get("url") or "")
            if not u:
                continue
            if is_chzzk_row(u):
                if "/live/" in u.lower():
                    out.append(e)
                continue
            if bool(e.get("unreachable")):
                out.append(e)
                continue
            _ls = str(e.get("live_state") or "")
            if _ls in ("live", "upcoming"):
                out.append(e)
                continue
            if _ls == "ended":
                continue
            if str(e.get("kind") or "") == "Playlist":
                if u not in (expanded or {}):
                    out.append(e)
                continue
            if (not isinstance(e.get("duration"), (int, float))
                    and "live_state" not in e):
                out.append(e)
        except Exception:  # noqa: BLE001 — 행 실패 무시
            continue
    return out

class EnrichController:
    """TXT enrich 드라이버 등록부 + 워커 수명주기."""

    def __init__(self, win: Any) -> None:
        self.win = win

    def _start_txt_enrich(self, batch_id: str, stale_only: bool = False,
                          _after=None) -> None:
        """enrich 기동 — (0/m) 선행 후 백그라운드 enrich.

        분모는 줄 수라 공짜다. 헤드는 이미 landed, 완료 시 refresh한다
        (재시드 아님). 중복 기동이면旧 워커를 먼저 멈춘다.
        stale_only면 재검사 대상행만 (`_stale_enrich_rows`) — [R] 연쇄용.
        _after가 있으면 완료 후 1회 호출한다 (재시작 연쇄).
        """
        from minint.foundation.diagnostics import log_emitter_service as _le
        from minint.foundation.diagnostics import raw_log_handler as _raw

        tm = getattr(self.win, "task_manager", None)
        batch = tm.get_batch(batch_id) if tm is not None else None
        if batch is None:
            return
        entries = list(getattr(batch, "entries", None) or [])
        if not entries:
            return
        from minint.workers.txt_enrich import (
            TxtEnrichWorker,
            is_chzzk_row,
            txt_slot_id,
        )

        # [chzzk 우회] yt-dlp probe가 chzzk custom 경로를 못 풀어
        # 전원 unreachable 오표식된다. T-18 API enrich까지 껍데기 유지·활성.
        # 분모는 enrich 대상만 (치지직행 제외).
        # stale_only([R] 연쇄): 재검사 대상행만 — 나머지는 스냅샷 고정 존중.
        if stale_only:
            targets = _stale_enrich_rows(batch)
        else:
            targets = entries
        driven = [e for e in targets
                  if isinstance(e, dict)
                  and not is_chzzk_row(e.get("url") or "")]
        _has_chz_live = any(
            isinstance(e, dict)
            and is_chzzk_row(str(e.get("url") or ""))
            and "/live/" in str(e.get("url") or "").lower()
            for e in targets)
        if not driven and not _has_chz_live:
            return
        self._stop_txt_enrich(batch_id)
        try:
            _gen = getattr(self.win, "_txt_gen", None)
            if _gen is None:
                _gen = self.win._txt_gen = {}
            gen = int(_gen.get(batch_id, 0) or 0) + 1
            _gen[batch_id] = gen
        except Exception:  # noqa: BLE001 — 세대 실패 시 1 (가드 무력화, 구 동작)
            gen = 1
        worker = TxtEnrichWorker(
            batch_id, targets, getattr(self.win, "cfg", None) or {}, gen=gen)
        if _after is not None:
            try:
                _aft = getattr(self.win, "_txt_after", None)
                if _aft is None:
                    _aft = self.win._txt_after = {}
                _aft[batch_id] = _after
            except Exception:  # noqa: BLE001, S110 — 연쇄 등록 실패 무시
                logger.debug("noqa: BLE001, S110 — 연쇄 등록 실패 무시", exc_info=True)
                pass
        worker.finished_enrich.connect(self._on_txt_enrich_finished)
        try:
            _regs = getattr(self.win, "_txt_enrichers", None)
            if _regs is None:
                _regs = self.win._txt_enrichers = {}
            _regs[batch_id] = worker
            _act = getattr(self.win, "_txt_enrich_active", None)
            if _act is None:
                _act = self.win._txt_enrich_active = set()
            _act.add(batch_id)
        except Exception:  # noqa: BLE001, S110 — 등록 실패 시 기동 계속
            logger.debug("noqa: BLE001, S110 — 등록 실패 시 기동 계속", exc_info=True)
            pass
        _ev = _le.emit_event(
            "ANAL", "RUN", "YT",
            _le.analysis_tick_msg(0, len(driven), None, "loading..."),
            is_status=True)
        _raw.raw("txt", _ev, component_id=txt_slot_id(batch_id),
                 is_progress=True)
        worker.finished.connect(
            lambda: getattr(self.win, "_txt_enrichers", {}).pop(batch_id, None))
        try:
            worker.finished.connect(worker.deleteLater)
        except Exception:  # noqa: BLE001, S110 — 정리 연결 실패 무시
            logger.debug("noqa: BLE001, S110 — 정리 연결 실패 무시", exc_info=True)
            pass
        worker.start()

    def _on_txt_enrich_finished(self, batch_id, entries, expanded, gen=0) -> None:
        """enrich 인도 — 전개 병합 + 카드 refresh + 슬롯 정리.

        entries는 배치와 공유된 동일 객체라 제자리 반영済み — 대입하지
        않는다 (우회행 삭제 버그 방지). 취소분도 부분 그대로 refresh한다.
        배치가 없으면 버린다 (슬롯 잔류 포함).
        [A-1] 세대가 현행과 다르면旧 인도로 버린다 — 슬롯·_after도
        건드리지 않는다 (신 워커 소유).
        """
        from minint.ui.task_card_console import refresh_batch_card
        from minint.workers.txt_enrich import txt_slot_id

        try:
            _cur = int((getattr(self.win, "_txt_gen", None) or {}).get(batch_id, 0) or 0)
        except Exception:  # noqa: BLE001 — 조회 실패 시 현행으로 간주
            _cur = int(gen or 0)
        if int(gen or 0) != _cur:
            return
        try:
            getattr(self.win, "_txt_enrich_active", set()).discard(batch_id)
        except Exception:  # noqa: BLE001, S110 — 해제 실패 무시
            logger.debug("noqa: BLE001, S110 — 해제 실패 무시", exc_info=True)
            pass
        try:
            remove = getattr(getattr(self.win, "console", None),
                             "remove_component", None)
            if callable(remove):
                remove(txt_slot_id(batch_id))
        except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
            logger.debug("noqa: BLE001, S110 — 정리 실패 무시", exc_info=True)
            pass
        try:
            tm = getattr(self.win, "task_manager", None)
            batch = tm.get_batch(batch_id) if tm is not None else None
            if batch is None:
                return
            try:
                batch.expanded = {**(getattr(batch, "expanded", None) or {}),
                                  **(expanded or {})}
            except Exception:  # noqa: BLE001, S110 — 전개 병합 실패 무시
                logger.debug("noqa: BLE001, S110 — 전개 병합 실패 무시", exc_info=True)
                pass
            refresh_batch_card(
                self.win.console, batch, tm.batch_members(batch_id),
                pick_open=self.win._pick_ctrl._batch_pick_open(batch_id),
            )
        except Exception:  # noqa: BLE001, S110 — 반영 실패 무시
            logger.debug("noqa: BLE001, S110 — 반영 실패 무시", exc_info=True)
            pass
        # [R] 연쇄 — 등록된 1회 콜백을 소비한다.
        try:
            _cb = getattr(self.win, "_txt_after", {}).pop(batch_id, None)
        except Exception:  # noqa: BLE001 — 조회 실패 시 없음
            _cb = None
        if callable(_cb):
            try:
                _cb()
            except Exception:  # noqa: BLE001, S110 — 연쇄 실패 무시
                logger.debug("noqa: BLE001, S110 — 연쇄 실패 무시", exc_info=True)
                pass

    def _stop_txt_enrich(self, batch_id: str) -> None:
        """드라이버 중단 — 최대 probe 1회 뒤 스레드가 스스로 끝난다."""
        # [A-1] 세대 무효화 — 중단 후 늦게 도착한旧 인도는 버려진다.
        try:
            _gen = getattr(self.win, "_txt_gen", None)
            if _gen is None:
                _gen = self.win._txt_gen = {}
            _gen[batch_id] = int(_gen.get(batch_id, 0) or 0) + 1
        except Exception:  # noqa: BLE001, S110 — 무효화 실패 무시
            logger.debug("noqa: BLE001, S110 — 무효화 실패 무시", exc_info=True)
            pass
        try:
            worker = getattr(self.win, "_txt_enrichers", {}).pop(batch_id, None)
        except Exception:  # noqa: BLE001 — 조회 실패 시 없음
            worker = None
        try:
            getattr(self.win, "_txt_after", {}).pop(batch_id, None)
        except Exception:  # noqa: BLE001, S110 — 연쇄 파기 실패 무시
            logger.debug("noqa: BLE001, S110 — 연쇄 파기 실패 무시", exc_info=True)
            pass
        try:
            getattr(self.win, "_txt_enrich_active", set()).discard(batch_id)
        except Exception:  # noqa: BLE001, S110 — 해제 실패 무시
            logger.debug("noqa: BLE001, S110 — 해제 실패 무시", exc_info=True)
            pass
        # [A-1] 진행 슬롯은 중단 시점이 치운다 — 늦은旧 인도가 버려져도 잔류 없음.
        try:
            from minint.workers.txt_enrich import txt_slot_id

            remove = getattr(getattr(self.win, "console", None),
                             "remove_component", None)
            if callable(remove):
                remove(txt_slot_id(batch_id))
        except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
            logger.debug("noqa: BLE001, S110 — 정리 실패 무시", exc_info=True)
            pass
        if worker is None:
            return
        try:
            worker.stop()
        except Exception:  # noqa: BLE001, S110 — 중단 실패 무시
            logger.debug("noqa: BLE001, S110 — 중단 실패 무시", exc_info=True)
            pass

    def _stop_all_txt_enrich(self) -> None:
        """창 종료용 — 대기 없이 취소 플래그만 (스레드는 스스로 종료).

        [A-2] 중단 핸들은 `_txt_stopping`에 보관 — 종료 확정 시
        `_wait_txt_stopping`이 bounded wait로 회수한다 (좀비 패턴 회피).
        """
        try:
            workers = list(getattr(self.win, "_txt_enrichers", {}).values())
        except Exception:  # noqa: BLE001 — 조회 실패 시 없음
            workers = []
        try:
            ids = list(getattr(self.win, "_txt_enrichers", {}).keys())
        except Exception:  # noqa: BLE001 — 조회 실패 시 없음
            ids = []
        for _bid in ids:
            try:
                self._stop_txt_enrich(_bid)
            except Exception:  # noqa: BLE001, S110 — 개별 실패 무시
                logger.debug("noqa: BLE001, S110 — 개별 실패 무시", exc_info=True)
                pass
        try:
            self.win._txt_stopping = [w for w in workers if w is not None]
        except Exception:  # noqa: BLE001, S110 — 보관 실패 무시
            logger.debug("noqa: BLE001, S110 — 보관 실패 무시", exc_info=True)
            pass

    def _wait_txt_stopping(self, timeout_ms: int = 1500) -> None:
        """[A-2] 종료 대기 — 취소된 TXT 워커 bounded wait.

        취소 플래그 후 최대 probe 1회면 끝나므로 보통 즉시 반환한다.
        타임아웃을 넘긴 워커는 WARN 1줄만 남기고 강제 종료한다
        (terminate 금지 — 좀비 QThread 경고 방지용 대기일 뿐).
        """
        try:
            pending = list(getattr(self.win, "_txt_stopping", None) or [])
            self.win._txt_stopping = []
        except Exception:  # noqa: BLE001 — 조회 실패 시 없음
            return
        for w in pending:
            try:
                if w is not None and w.isRunning():
                    w.wait(int(timeout_ms))
            except Exception:  # noqa: BLE001 — 대기 실패 무시
                continue
            try:
                if w is not None and w.isRunning():
                    raw_log.raw(
                        "shutdown",
                        LogEvent(
                            stage="SYS", status="WARN",
                            msg="shutdown: txt enrich worker not stopped "
                                "(1.5s) — forcing exit",
                            is_error=False,
                        ),
                        to_tui=False,
                    )
            except Exception:  # noqa: BLE001, S110 — 기록 실패 무시
                logger.debug("noqa: BLE001, S110 — 기록 실패 무시", exc_info=True)
                pass
