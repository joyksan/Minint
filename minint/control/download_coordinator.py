### download_coordinator.py - 다운로드 오케스트레이션 Coordinator
"""[Seam G-1] MainWindow의 다운로드 실행/취소/완료 오케스트레이션 책임을 분리한 모듈.

합성(Composition) 패턴으로 MainWindow(또는 duck-typing 호환 객체)를 주입받아
동일한 동작을 100% 보존하며 수행한다 (Pure Move).
"""
from __future__ import annotations

import logging
from typing import Any

from minint.control.controller import MediaController
from minint.control.gate_state import AppState
from minint.core.task_model import (
    TaskState,
    _is_same_batch,  # noqa: F401 — [W-15] 단일 출처 (하위 호환 재수출)
)
from minint.core.task_model import needs_pot as _needs_pot  # [R-2] 단일 출처
from minint.core.url_normalizer import same_target  # [C-8] 매칭 단일 출처
from minint.foundation.diagnostics import log_emitter_service as log_emitter
from minint.foundation.diagnostics import raw_log_handler as raw_log
from minint.infra.os_platform import reveal_in_file_manager as _open_windows_explorer
from minint.infra.po_client import server_ping

try:
    import winsound
except ImportError:
    winsound = None

_logger = logging.getLogger(__name__)


# [W-10/P-3] 게이트 핑 관측 캐시 (5s) — 판정이 아니라 사실이라 stale 무해.
# stale-True면 다운로드가 시끄럽게 실패하고 재시도 경로가 받는다.
# stale-False면 ensure_ready가 중복 기동하나 멱등이라 무해하다.
_LAST_PING: list = [0.0, False]


def _server_warm() -> bool:
    """서버 생존 — 5s 내 관측 재사용, 없으면 1s 핑 1회."""
    try:
        import time as _time

        now = _time.monotonic()
        if now - float(_LAST_PING[0]) < 5.0:
            return bool(_LAST_PING[1])
        ok = bool(server_ping())
        _LAST_PING[0] = now
        _LAST_PING[1] = ok
        return ok
    except Exception:  # noqa: BLE001 — 관측 실패 시 미기동 취급
        return False


def _tasks_for_urls(win, targets) -> list:
    """URL 집합 매칭 태스크 — POT 대기 표시 귀속용 (부분일치, 빈 URL 제외)."""
    try:
        urls = [getattr(x, "url", x) for x in (targets or [])]
    except Exception:  # noqa: BLE001 — 목록 실패 시 빈손
        return []
    tm = getattr(win, "task_manager", None)
    if tm is None:
        return []
    out = []
    try:
        for t in tm.list_tasks():
            if not getattr(t, "url", ""):
                continue
            if any(same_target(t.url, u) for u in urls):
                out.append(t)
    except Exception:  # noqa: BLE001, S110 — 조회 실패 시 빈손
        logger.debug("noqa: BLE001, S110 — 조회 실패 시 빈손", exc_info=True)
        pass
    return out


class DownloadCoordinator:
    """다운로드 수명주기 및 오케스트레이션 Coordinator (Seam G-1)."""

    # 자동 재시도 예산 — 초기 1회 + 추가 2패스 (총 3 시도).
    MAX_AUTO_RETRY_PASSES = 2
    # 재시도 대기 — 토큰 워밍업 + 사용자 개입 여유.
    RETRY_WAIT_SEC = 20.0
    # 재시도 가능 실패 — 일시적·외부성만. 게이트·부재는 즉시 확정한다.
    RETRYABLE_CODES = frozenset({"bot check", "network error", "download failed"})

    def __init__(self, win: Any) -> None:
        self.win = win
        from minint.control.download_retrier import DownloadRetrier
        from minint.control.download_starter import DownloadStarter

        self.starter = DownloadStarter(self)
        self.retrier = DownloadRetrier(self)

    def toggle_download(self) -> None:
        """다운로드 시작 / 재개 토글."""
        win = self.win
        # [v3.12.8 BUG-3] 분석 실패 게이트 — 키보드·버튼·자동 큐잉이 전부 이 경로를
        # 통과하므로 진입부에서 한 번만 막으면 된다.
        if getattr(win, "_analysis_failed", False):
            win.append_concise_log(
                log_emitter.emit_event(
                    "DL", "SKIP", "MAIN", "analysis failed (fix url)"
                ),
                is_status=False,
                is_error=False,
            )
            return

        state = win.get_current_app_state()
        if state == AppState.PICKING:
            win._submit_pick()
            return
        if state == AppState.ANALYZING:
            # [분석 중 Start 잠금 — 2026-10-05]
            # 분석 중 Start/Enter는 조용히 무반응으로 잠긴다.
            win.update_ui_state()
            return
        if state != AppState.IDLE:
            return

        if not win._preflight_deps_check():
            return

        # [ENTRY] 확정 subset 우선 — 같은 분석 세대 + 같은 URL일 때만.
        targets = win._confirmed_entry_targets()
        if targets is not None:
            targets = win._wrap_confirmed_targets(targets)
        if targets is None:
            raw_in = win.action_bar.url_input.text().strip()
            batch = win._split_batch_lines(raw_in)
            if len(batch) > 1:
                # [v4.0.0 Task 4.1] 복수 URL 입력 시 TaskManager에 카드로 큐잉하여 대기 상태로 안착
                if hasattr(win, "enqueue_urls_to_task_manager"):
                    win.enqueue_urls_to_task_manager(batch)
                    win.action_bar.url_input.clear()
                win._open_batch_entry(batch)
                return
            try:
                targets = MediaController.parse_targets(
                    raw_in,
                    dedup=win.cfg.get("remove_duplicates"),
                )
            except ValueError:
                # [v3.8.0 게이트] 비URL 임의 문자열 등 — analysis-error 슬롯
                # 덮어쓰기 (카드 스폰 전 1줄 정책, 연타 스팸 방지).
                _ev = log_emitter.emit_event(
                    "ANAL", "FAIL", "-", "invalid url (fix url)")
                _ev.is_continuation = True
                _ev.component_id = "analysis-error"
                win.append_concise_log(_ev, False, True)
                return

            # [미분석/취소 URL Start 체이닝 — 방안 A]
            if targets and len(targets) == 1:
                first_url = getattr(targets[0], "url", targets[0])
                # [배치 확장] 목록 배치 출처면 멤버로 기동한다 — 원 URL을
                # yt-dlp에 통째로 넘기면 배치 카드가 영원히 얼고 (실측),
                # 멤버 실패 재시도도 귀속을 잃는다. 배치 경로로 위임.
                try:
                    _bb_fn = getattr(win, "_batch_for_source_url", None)
                    _bb = _bb_fn(first_url) if callable(_bb_fn) else None
                except Exception:  # noqa: BLE001 — 조회 실패 시 단일 경로
                    _bb = None
                if _bb is not None:
                    try:
                        win._on_batch_action("start", _bb.batch_id)
                    except Exception:  # noqa: BLE001, S110 — 기동 실패 무시
                        logger.debug("noqa: BLE001, S110 — 기동 실패 무시", exc_info=True)
                        pass
                    return
                if hasattr(win, "enqueue_urls_to_task_manager"):
                    win.enqueue_urls_to_task_manager([first_url])
                if (
                    hasattr(win, "run_analysis")
                    and callable(win.run_analysis)
                    and hasattr(win, "_is_url_analyzed")
                    and not win._is_url_analyzed(first_url)
                ):
                    win.run_analysis()
                    return
        if not targets:
            return

        # [E3] Enter=다운로드만 — pick 자동 분기 폐지. Format 버튼이 pick flow 담당.
        info = (win.extracted_data or {}).get("info") or {}
        needs_pot = _needs_pot(info)
        if needs_pot and win._pot_manager.is_busy():
            win._pending_download = (targets, *win._start_ids_for(targets))
            for _t in _tasks_for_urls(win, targets):
                _t.pot_wait = True
                _t.gated = True
            win.append_concise_log(
                log_emitter.emit_event("SYS", "RUN", "POT", "queued"),
                is_status=True,
                is_error=False,
            )
            return
        if needs_pot:
            self._wait_pot_if_needed()
            if not win._pot_manager.is_ready():
                win._pending_download = (targets, *win._start_ids_for(targets))
                for _t in _tasks_for_urls(win, targets):
                    _t.pot_wait = True
                    _t.gated = True
                win.append_concise_log(
                    log_emitter.emit_event("SYS", "RUN", "POT", "queued"),
                    is_status=True,
                    is_error=False,
                )
                return

        # [보류 stale 제거 — 실측] 직접 기동이면 보류분은 폐기한다.
        if getattr(win, "_pending_download", None) is not None:
            win._pending_download = None
            try:
                from minint.foundation.diagnostics.log_event import LogEvent

                raw_log.raw(
                    "dl",
                    LogEvent(stage="DL", status="SKIP", scope="POT",
                             msg="stale queued download dropped — manual start wins"),
                    to_tui=False,
                )
            except Exception:  # noqa: BLE001, S110 — 진단 실패 무시
                logger.debug("noqa: BLE001, S110 — 진단 실패 무시", exc_info=True)
                pass
        # [카드 우선] 타깃 전원이 카드 보유면 기동하지 않는다 — 카드 `>`
        # (단일) / 배치 액션이 유일 기동점. 헤더는 입력·분석 진입까지만.
        try:
            _have = _tasks_for_urls(win, targets)
            _urls = [getattr(x, "url", x) for x in (targets or [])]
            if _urls and _have and len(_have) >= len(_urls):
                # [X-1] 카드 보유 판정은 View 소유 — control→ui import 금지.
                check = getattr(win, "_all_targets_have_cards", None)
                if callable(check) and check(_have):
                    return
        except Exception:  # noqa: BLE001, S110 — 판정 실패 시 종전 경로
            logger.debug("noqa: BLE001, S110 — 판정 실패 시 종전 경로", exc_info=True)
            pass
        win._start_download(targets, *win._start_ids_for(targets))

    def _start_download(self, targets, v_id, a_id) -> None:
        """검증 완료된 타겟군과 포맷 ID로 다운로드 워커 구동 (starter 위임)."""
        return self.starter._start_download(targets, v_id, a_id)
    def abort_download(self) -> None:
        """진행 중인 다운로드 중단 및 피드백 방출."""
        win = self.win
        # [TaskCard 단일 진실] 태스크 소유 다운로드는 ctrl과 무관하게 중단한다 —
        # 구 경로 게이트(`ctrl.running`)가 신 경로 중단을 막던 결함 수정.
        # [v4.0.0 TaskCard] 다운로드 중단 시 TaskManager 태스크 ABORTED 전이.
        # 태스크 소유 다운로드는 카드가 동결줄을 갖는다 — 기동부
        # (_start_download `_task_owned`)와 같은 규칙으로 epoch 동결을
        # 생략한다. 워커 결론(태스크 슬롯 흡수)은 그대로 온다.
        _task_owned = False
        if hasattr(win, "task_manager"):
            _ab_bids: set = set()
            for t in win.task_manager.list_tasks():
                if t.state == TaskState.DOWNLOADING:
                    _task_owned = True
                    win.task_manager.abort_task(t.task_id)
                    from minint.control.card_events import emit_card

                    emit_card("finalize", task_id=t.task_id)
                    try:
                        _b = win.task_manager.batch_of_task(t.task_id)
                    except Exception:  # noqa: BLE001 — 조회 실패 무시
                        _b = None
                    if _b is not None and _b.batch_id not in _ab_bids:
                        _ab_bids.add(_b.batch_id)
                        emit_card("finalize", batch_id=_b.batch_id)
        if not win.ctrl.running:
            return
        if win.ctrl.state.canceled:
            return
        win.ctrl.request_cancel()
        win._last_dl_aborted = True
        from minint.foundation.diagnostics.log_emitter_service import emit_dl
        from minint.pipeline.progress_emitter_service import (
            dl_slot_for_epoch,
        )

        try:
            _epoch = int(getattr(win, "_dl_epoch", 0) or 0)
        except Exception:  # noqa: BLE001 — 판정 실패 시 0세대
            _epoch = 0

        _pct = 0.0
        _speed = ""
        _title = ""
        _total = 0
        _is_live = False
        _live_step = 0
        try:
            _w = getattr(getattr(win, "ctrl", None), "worker_dl", None)
            _ctx = getattr(_w, "_ctx", None)
            if _ctx is not None:
                try:
                    _pct = float(getattr(_ctx, "_last_pct", 0.0) or 0.0)
                except Exception:  # noqa: BLE001 — 기록 실패 시 0 동결
                    _pct = 0.0
                _speed = str(getattr(_ctx, "_last_speed", "") or "")
                _title = str(getattr(_ctx, "_last_title", "") or "")
                try:
                    _total = int(getattr(_ctx, "total_count", 0) or 0)
                except Exception:  # noqa: BLE001 — 판정 실패 시 단일
                    _total = 0
                _live_step = int(getattr(_ctx, "_live_tick_step", 0) or 0)
                _is_live = bool(
                    getattr(_ctx, "is_live_hint", False)
                    or _live_step > 0
                )
        except Exception:  # noqa: BLE001, S110 — 조회 실패 시 0 동결
            logger.debug("noqa: BLE001, S110 — 조회 실패 시 0 동결", exc_info=True)
            pass

        if _is_live:
            from minint.foundation.diagnostics.log_emitter_service import (
                make_bouncing_bar,
            )

            bar = make_bouncing_bar(_live_step)
            _msg = f"{bar} · user canceled"
            _pct = None
            _bar_frac = None
            _speed = ""
        else:
            _pct = max(0.0, min(_pct, 100.0))
            _bar_frac = _pct / 100.0
            _msg = "user canceled"
            if _title.strip() and _total > 1:
                _msg = f"{_title.strip()} · user canceled"

        _ab = emit_dl(
            status="ABORT",
            scope=win._platform_of_url() if hasattr(win, "_platform_of_url") else "-",
            msg=_msg,
            speed=_speed,
            pct=_pct,
            bar_frac=_bar_frac,
            is_error=True,
        )
        _ab.is_continuation = True
        if not _task_owned:
            raw_log.raw(
                "dl",
                _ab,
                to_tui=True,
                component_id=dl_slot_for_epoch(_epoch),
                is_progress=True,
            )

    def pause_download(self) -> None:
        """일시중지 — 바를 멈추고 .part는 남긴다 (F5)."""
        win = self.win
        # [TaskCard 단일 진실] 태스크 소유는 ctrl과 무관하게 멈춘다.
        _task_owned = False
        if hasattr(win, "task_manager"):
            _pz_bids: set = set()
            for t in win.task_manager.list_tasks():
                if t.state == TaskState.DOWNLOADING:
                    _task_owned = True
                    win.task_manager.pause_task(t.task_id)
                    from minint.control.card_events import emit_card, pick_open_of

                    emit_card("refresh", task_id=t.task_id,
                              pick_open=pick_open_of(win, "task", t.task_id))
                    try:
                        _b = win.task_manager.batch_of_task(t.task_id)
                    except Exception:  # noqa: BLE001 — 조회 실패 무시
                        _b = None
                    if _b is not None and _b.batch_id not in _pz_bids:
                        _pz_bids.add(_b.batch_id)
                        emit_card("refresh", batch_id=_b.batch_id,
                                  pick_open=pick_open_of(win, "batch", _b.batch_id))
        if _task_owned:
            return
        if not win.ctrl.running:
            return
        try:
            _w = getattr(getattr(win, "ctrl", None), "worker_dl", None)
            _ctx = getattr(_w, "_ctx", None)
            _step = int(getattr(_ctx, "_live_tick_step", 0) or 0) \
                if _ctx is not None else 0
            _live = bool(
                (getattr(_ctx, "is_live_hint", False)
                 if _ctx is not None else False)
                or _step > 0
            )
        except Exception:  # noqa: BLE001 — 판정 실패 시 VOD 경로(안전측)
            _live = False
        if _live:
            win.abort_download()
            return
        win.ctrl.request_pause()
        win._last_dl_paused = True
        # [v4.0.0 TaskCard] 태스크 소유는 위에서 처리済み — 여기는 구 경로만.
        # 동결줄 규칙 동일: 태스크 소유면 카드가 동결줄을 가지므로 epoch 동결 생략.
        _task_owned = False
        from minint.foundation.diagnostics.log_emitter_service import emit_dl
        from minint.pipeline.progress_emitter_service import (
            dl_slot_for_epoch,
        )

        try:
            _epoch = int(getattr(win, "_dl_epoch", 0) or 0)
        except Exception:  # noqa: BLE001 — 판정 실패 시 0세대
            _epoch = 0

        _pct = 0.0
        _speed = ""
        _title = ""
        _total = 0
        try:
            _w = getattr(getattr(win, "ctrl", None), "worker_dl", None)
            _ctx = getattr(_w, "_ctx", None)
            if _ctx is not None:
                try:
                    _pct = float(getattr(_ctx, "_last_pct", 0.0) or 0.0)
                except Exception:  # noqa: BLE001 — 기록 실패 시 0 동결
                    _pct = 0.0
                _speed = str(getattr(_ctx, "_last_speed", "") or "")
                _title = str(getattr(_ctx, "_last_title", "") or "")
                try:
                    _total = int(getattr(_ctx, "total_count", 0) or 0)
                except Exception:  # noqa: BLE001 — 판정 실패 시 단일
                    _total = 0
        except Exception:  # noqa: BLE001, S110 — 조회 실패 시 0 동결
            logger.debug("noqa: BLE001, S110 — 조회 실패 시 0 동결", exc_info=True)
            pass
        _pct = max(0.0, min(_pct, 100.0))
        _msg = "paused"
        if _title.strip() and _total > 1:
            _msg = f"{_title.strip()} · paused"
        _pz = emit_dl(
            status="RUN",
            scope=win._platform_of_url() if hasattr(win, "_platform_of_url") else "-",
            msg=_msg,
            speed=_speed,
            pct=_pct,
            bar_frac=_pct / 100.0,
        )
        _pz.is_continuation = True
        if not _task_owned:
            raw_log.raw(
                "dl",
                _pz,
                to_tui=True,
                component_id=dl_slot_for_epoch(_epoch),
                is_progress=True,
            )

    def _esc_action(self) -> None:
        """ESC 키 액션 라우팅 — 열린 표가 먼저 닫힌다 (다운로드 계속).

        RUNNING+PICKING 동시에는 상태가 RUNNING이라 표가 열려도 abort로
        갔다 (실측). 표가 열려 있으면 cancel이 먼저다.
        [카드 우선] 다운로드 중단은 카드 X가 담당 — ESC는 RUNNING에도
        중단하지 않는다 (입력 청소만).
        """
        win = self.win
        try:
            if callable(getattr(win, "_pick_active", None)) and win._pick_active():
                win._cancel_pick()
                return
        except Exception:  # noqa: BLE001, S110 — 판정 실패 시 상태 분기
            logger.debug("noqa: BLE001, S110 — 판정 실패 시 상태 분기", exc_info=True)
            pass
        state = win.get_current_app_state()
        if state == AppState.PICKING:
            win._cancel_pick()
        elif state == AppState.ANALYZING:
            win._disarm_analysis_watchdog()

            win.ctrl.request_cancel()
            if hasattr(win, "console") and hasattr(win.console, "clear_status_line"):
                win.console.clear_status_line()
            win.extracted_data = {"info": None, "variants": []}
            win.base_anim_url = ""
            win._analysis_failed = False
            win.update_ui_state()
        else:
            win.action_bar.url_input.clear()
            self.retrier._close_dl_batch()

    def _wait_pot_if_needed(self) -> None:
        """PO 토큰 필요 시 서버 기동 대기."""
        win = self.win
        info = (win.extracted_data or {}).get("info") or {}
        if not _needs_pot(info):
            return

        if _server_warm():
            win._pot_manager.use_existing()
            return

        win.append_concise_log(
            log_emitter.emit_event("POT", "RUN", "POT", "starting..."),
            is_status=True,
            is_error=False,
        )
        win._pot_manager.ensure_ready("gate")

    def _attach_live_info(self, targets: list) -> list:
        """단일 타겟 라이브 승격 — 같은 분석 세대의 live info를 동봉한다."""
        win = self.win
        try:
            if not targets or len(targets) != 1:
                return targets
            first = targets[0]
            if not isinstance(first, str):
                return targets
            info = (getattr(win, "extracted_data", None) or {}).get("info") or {}
            if not isinstance(info, dict):
                return targets
            vid = str(info.get("id") or info.get("live_id") or "")
            if not vid or vid not in str(first):
                return targets
            from minint.pipeline.classifier_service import (
                ContentKind,
                ItemClassifier,
            )
            cls = ItemClassifier.classify(first, raw_info=info)
            if cls.kind is ContentKind.LIVE:
                return [cls]
        except Exception:  # noqa: BLE001, S110 — 승격 실패 시 원본 경로 유지
            logger.debug("noqa: BLE001, S110 — 승격 실패 시 원본 경로 유지", exc_info=True)
            pass
        return targets

    def _close_dl_batch(self) -> None:
        return self.retrier._close_dl_batch()

    def _cancel_retry_waits(self, batch_id: str | None = None) -> None:
        return self.retrier._cancel_retry_waits(batch_id)

    def _retry_tick(self) -> None:
        return self.retrier._retry_tick()

    def _schedule_retry_waits(self, closed_tasks: list) -> set:
        return self.retrier._schedule_retry_waits(closed_tasks)

    def _fire_retry(self, batch_id: str) -> None:
        return self.retrier._fire_retry(batch_id)

    def _fire_single_retry(self, task_id: str) -> None:
        return self.retrier._fire_single_retry(task_id)
    def on_download_finished(self, success_count: int, fail_count: int) -> None:
        """다운로드 완료 콜백 및 후속 처리."""
        win = self.win
        win.ctrl.on_download_finished(success_count, fail_count)
        # [v4.0.0 TaskCard] 다운로드 완료 시 TaskManager 태스크 FINISHED/FAILED 전이
        # 실패 URL은 워커 ctx 적재분으로 멤버 단위 귀속 (모르면 기존 배치 판정)
        closed_tasks: list = []
        failed_urls: set = set()
        try:
            _w = getattr(getattr(win, "ctrl", None), "worker_dl", None)
            _ctx = getattr(_w, "_ctx", None)
            for _u in (getattr(_ctx, "failed_urls", None) or []):
                failed_urls.add(str(_u))
        except Exception:  # noqa: BLE001, S110 — 조회 실패 시 배치 판정 폴백
            logger.debug("noqa: BLE001, S110 — 조회 실패 시 배치 판정 폴백", exc_info=True)
            pass
        if hasattr(win, "task_manager"):
            for t in win.task_manager.list_tasks():
                if t.state == TaskState.DOWNLOADING:
                    # 1) 실패 명단에 있으면 FAILED (정밀 귀속)
                    # 2) fail 0·정상 종료거나, 명단이 신뢰 가능(비어 있지 않음)한데
                    #    없으면 FINISHED (남이 실패)
                    # 3) 그 외(명단 없이 fail>0·중단) FAILED — 종전 안전측
                    if t.url in failed_urls:
                        _to_failed = True
                    elif (fail_count == 0 and not getattr(win, "_last_dl_aborted", False)) or failed_urls:
                        _to_failed = False
                    else:
                        _to_failed = True
                    try:
                        t.transition_to(
                            TaskState.FAILED if _to_failed else TaskState.FINISHED
                        )
                    except Exception:  # noqa: BLE001
                        t.state = TaskState.FAILED if _to_failed else TaskState.FINISHED
                    win.task_manager.task_state_changed.emit(t.task_id, t.state)
                    closed_tasks.append(t)
        # [TaskCard] 종료 카드는 히스토리로 굳힌다 — 멤버는 단일 마감,
        # 배치는 부모 카드 1장으로 (가드: 미시드 무시).
        # 재시도 대기 배치는 굳히지 않는다 — 생방송 유지 + 카운트다운.
        _waiting: set = set()
        try:
            _waiting = self._schedule_retry_waits(closed_tasks)
        except Exception:  # noqa: BLE001 — 예약 실패 시 전량 마감
            _waiting = set()
        if closed_tasks:
            from minint.control.card_events import emit_card

            try:
                seen_batches: set = set()
                for t in closed_tasks:
                    # 재시도 대기 태스크는 굳히지 않는다 — 생방송 유지 + 카운트다운.
                    # (배치는 아래 batch_id 집합으로, 단독은 대기 시각으로 판정)
                    _skip_finalize = False
                    try:
                        import time as _time

                        _tw = float(getattr(t, "retry_wait_until", 0.0) or 0.0)
                        _skip_finalize = bool(_tw > 0 and _tw > _time.monotonic())
                    except Exception:  # noqa: BLE001 — 판정 실패 시 마감(안전측)
                        _skip_finalize = False
                    if _skip_finalize:
                        continue
                    emit_card("finalize", task_id=t.task_id)
                    try:
                        batch = win.task_manager.batch_of_task(t.task_id)
                    except Exception:  # noqa: BLE001 — 조회 실패 무시
                        batch = None
                    if batch is not None and batch.batch_id not in seen_batches:
                        seen_batches.add(batch.batch_id)
                        if batch.batch_id in _waiting:
                            continue
                        emit_card("finalize", batch_id=batch.batch_id)
            except Exception:  # noqa: BLE001, S110 — 마감 실패 무시
                logger.debug("noqa: BLE001, S110 — 마감 실패 무시", exc_info=True)
                pass
        _closed = (fail_count == 0 and not getattr(win, "_last_dl_aborted", False)
                   and not getattr(win, "_last_dl_paused", False))
        if _closed:
            self.retrier._close_dl_batch()
        win._last_dl_aborted = False
        try:
            win._last_dl_failed = bool(fail_count)
        except Exception:  # noqa: BLE001 — 판정 실패 시 닫힘(안전측)
            win._last_dl_failed = False
        win.update_ui_state()

        if _closed:
            win.action_bar.url_input.clear()
        # 후속 패스가 예약됐으면 알림·폴더는 최종회에서만.
        if success_count > 0 and not _waiting:
            if win.cfg.get("play_sound") and winsound:
                try:
                    winsound.MessageBeep(winsound.MB_ICONASTERISK)
                except OSError:
                    logger.debug("silent OSError", exc_info=True)
                    pass
            if win.cfg.get("auto_open_folder"):
                _open_windows_explorer(win.cfg["download_path"])

    def _on_bus_download_finished(self, event: Any) -> None:
        """EventBus DownloadFinished 이벤트 처리."""
        from minint.core.event_bus import DownloadFinished
        assert isinstance(event, DownloadFinished)
        self.on_download_finished(event.success_count, event.fail_count)
