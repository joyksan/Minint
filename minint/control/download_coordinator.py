### download_coordinator.py - 다운로드 오케스트레이션 Coordinator
"""[Seam G-1] MainWindow의 다운로드 실행/취소/완료 오케스트레이션 책임을 분리한 모듈.

합성(Composition) 패턴으로 MainWindow(또는 duck-typing 호환 객체)를 주입받아
동일한 동작을 100% 보존하며 수행한다 (Pure Move).
"""
from __future__ import annotations

import copy
import logging
from typing import Any

from minint.control.controller import MediaController, _is_valid_url
from minint.control.gate_state import AppState
from minint.core.diagnostics import log_emitter_service as log_emitter
from minint.core.diagnostics import raw_log_handler as raw_log
from minint.core.task_model import TaskState
from minint.core.task_model import needs_pot as _needs_pot  # [R-2] 단일 출처
from minint.core.url_normalizer import same_target  # [C-8] 매칭 단일 출처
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


def _is_same_batch(last_key, last_seq, was_aborted, was_failed, key, seq,
                   was_paused: bool = False) -> bool:
    """같은 배치 재진입인가 — 슬롯 재사용 판정 단일 출처.

    중단 재개(abort→resume)·일시중지 계속(pause→resume) 또는 전패 실패
    재시도(fail→retry)면 같은 슬롯을 제자리 갱신한다 (4줄 유지).
    성공·스킵·부분실패 뒤는 새 배치다 —
    스킵은 닫힌 것으로 보고 다음 Start가 새 줄을 낸다 (쌓임이 증거).
    """
    if last_key is None or key != last_key or seq != last_seq:
        return False
    return bool(was_aborted or was_failed or was_paused)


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
                # [v3.8.0 게이트] 비URL 임의 문자열 등 — 파이프라인 진입 전 1회 경고 후 중단.
                win.append_concise_log(
                    log_emitter.emit_event("ANAL", "FAIL", "-", "invalid url (fix url)"),
                    False,
                    True,
                )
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
                from minint.core.diagnostics.log_event import LogEvent

                raw_log.raw(
                    "dl",
                    LogEvent(stage="DL", status="SKIP", scope="POT",
                             msg="stale queued download dropped — manual start wins"),
                    to_tui=False,
                )
            except Exception:  # noqa: BLE001, S110 — 진단 실패 무시
                pass
        win._start_download(targets, *win._start_ids_for(targets))

    def _validate_start_targets(self, targets) -> bool:
        """기동 전 검증 (R-5a) — 재시도 취소 + URL 재검증. 불가면 False."""
        win = self.win
        # [명시 우선] 새 기동은 대기 중 자동 재시도를 취소한다 (좀비 방지).
        # _fire_retry는 자기 대기를 먼저 소비하므로 영향 없다.
        try:
            self._cancel_retry_waits()
        except Exception:  # noqa: BLE001, S110 — 취소 실패 무시
            pass
        # [v3.8.0 2차 방어선] 워커 구동 직전 URL 재검증
        bad = [t for t in targets or [] if not _is_valid_url(getattr(t, "url", t))]
        if bad:
            win.append_concise_log(
                log_emitter.emit_event(
                    "ANAL", "FAIL", "-",
                    f"Invalid URL format: {bad[0][:40]}",
                ),
                False,
                True,
            )
            return False
        return True

    def _mark_start_tasks(self, targets, first_url):
        """기동 태스크 DOWNLOADING 전이 (R-5a) — (첫 태스크, 명단) 반환.

        [v4.0.0 TaskCard] 배치는 전원 매칭 (단일은 첫 URL과 동일 결과).
        [재시도 계승] FAILED/ABORTED도 기동 명단에 — 빼면 재시도가
        미매칭→epoch 종자로 빠져 카드 밖에 고아 줄을 낳는다.
        """
        win = self.win
        _STARTABLE = (
            TaskState.READY,
            TaskState.QUEUED,
            TaskState.PAUSED,
            TaskState.FAILED,
            TaskState.ABORTED,
        )
        started_task = None
        started_tasks: list = []
        if hasattr(win, "task_manager") and first_url:
            try:
                _urls = [getattr(x, "url", x) for x in (targets or [])]
            except Exception:  # noqa: BLE001 — 목록 실패 시 첫 URL만
                _urls = [first_url]
            for t in win.task_manager.list_tasks():
                if t.state not in _STARTABLE:
                    continue
                if not t.url:
                    continue
                if any(
                    same_target(t.url, u) for u in _urls
                ):
                    try:
                        t.transition_to(TaskState.DOWNLOADING)
                    except Exception:  # noqa: BLE001
                        t.state = TaskState.DOWNLOADING
                    # 게이트 통과분 표시 — 틱 전 L3이 서버 상태를 말한다.
                    # pot_wait 해제는 transition_to가 담당한다.
                    try:
                        if _needs_pot(getattr(t, "info", None)):
                            t.gated = True
                    except Exception:  # noqa: BLE001, S110 — 표시 실패 무시
                        pass
                    win.task_manager.task_state_changed.emit(t.task_id, TaskState.DOWNLOADING)
                    started_tasks.append(t)
            started_task = started_tasks[0] if started_tasks else None
        return started_task, started_tasks

    def _reap_orphan_downloads(self, started_tasks) -> None:
        """고아 정리 (R-5a) — 이번 기동에 안 탄 DOWNLOADING은 죽은 워커분.

        교체 스폰이 결론 신호를 가로채(세대 차단) 영원히 보고하지 않는다.
        카드가 [P]에 고착되면 전 버튼이 죽은 것처럼 보인다 (실측).
        PAUSED·FAILED·FINISHED는 손대지 않는다 (일시중지·재시도 무해).
        """
        win = self.win
        if hasattr(win, "task_manager") and started_tasks is not None:
            try:
                _live_ids = {t.task_id for t in started_tasks}
                for _t in win.task_manager.list_tasks():
                    if _t.state != TaskState.DOWNLOADING:
                        continue
                    if _t.task_id in _live_ids:
                        continue
                    try:
                        win.task_manager.abort_task(_t.task_id)
                    except Exception:  # noqa: BLE001, S110 — 전이 실패 무시
                        pass
                    try:
                        from minint.ui.task_card_console import (
                            finalize_task_card,
                            refresh_batch_card,
                        )

                        finalize_task_card(win.console, _t)
                        _ob = win.task_manager.batch_of_task(_t.task_id)
                        if _ob is not None:
                            _pick = False
                            try:
                                _pick_fn = getattr(win, "_batch_pick_open", None)
                                if callable(_pick_fn):
                                    _pick = bool(_pick_fn(_ob.batch_id))
                            except Exception:  # noqa: BLE001, S110 — 판정 무시
                                pass
                            refresh_batch_card(
                                win.console, _ob,
                                win.task_manager.batch_members(_ob.batch_id),
                                pick_open=_pick,
                            )
                    except Exception:  # noqa: BLE001, S110 — 마감 실패 무시
                        pass
            except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
                pass

    def _seed_start_ticks(self, targets, first_url, started_task, _epoch):
        """기동 틱 시드 (R-5b) — live 판정 + 2종 진행줄. live_hint 반환.

        [TaskCard 중복 제거] 태스크 소유 다운로드는 카드가 진행줄을 갖는다 —
        epoch 시드 2종을 생략한다. LIVE도 카드 녹화형으로 통일. 미매칭만 구 경로.
        """
        win = self.win
        from minint.pipeline.classifier_service import ContentKind, ItemClassifier

        try:
            _info_live = ItemClassifier.resolve_live_state(
                win.extracted_data.get("info") or {}) == "live"
        except Exception:  # noqa: BLE001 — 판정 실패 시 기존 힌트만
            _info_live = bool(
                (win.extracted_data.get("info") or {}).get("is_live"))
        live_hint = len(targets) == 1 and bool(
            _info_live
            or getattr(targets[0], "kind", None) in (ContentKind.LIVE_CHZZK, ContentKind.LIVE_YOUTUBE)
        )
        _task_owned = started_task is not None

        from minint.pipeline.progress_emitter_service import (
            batch_slot_for_epoch,
            dl_slot_for_epoch,
        )

        # [라이브 초기 시드 — 0% 빈 바 플래시 완전 제거]
        if live_hint:
            from minint.core.diagnostics.log_emitter_service import (
                make_bouncing_bar,
            )
            _bar = make_bouncing_bar(0)
            _seed = log_emitter.emit_dl(
                "RUN",
                win._platform_of_url(first_url) if hasattr(win, "_platform_of_url") else "YT",
                f"{_bar} · recording",
                pct=None,
                bar_frac=None,
            )
        else:
            _seed = log_emitter.emit_dl(
                "RUN",
                win._platform_of_url(first_url) if hasattr(win, "_platform_of_url") else "YT",
                "downloading...",
                pct=0.0,
                bar_frac=0.0,
            )
        _seed.is_continuation = True
        if not _task_owned:
            raw_log.raw(
                "dl",
                _seed,
                to_tui=True,
                component_id=dl_slot_for_epoch(_epoch),
                is_progress=True,
            )

        from minint.pipeline.finalizer_handler import (
            format_live_in_progress_msg,
        )

        if live_hint:
            _in_progress_msg = format_live_in_progress_msg(
                win._live_session_stats, is_restarting=True
            )
        else:
            _in_progress_msg = "downloading..."
        if not live_hint and len(targets or []) == 1:
            from minint.core.url_normalizer import youtube_video_id

            _seed_id = youtube_video_id(
                getattr(targets[0], "url", targets[0]))
            if _seed_id:
                _in_progress_msg = f"[{_seed_id}] {_in_progress_msg}"
        _progress_seed = log_emitter.emit_dl(
            "RUN",
            win._platform_of_url(first_url) if hasattr(win, "_platform_of_url") else "YT",
            _in_progress_msg,
            pct=None,
            bar_frac=None,
        )
        _progress_seed.is_continuation = True
        if not _task_owned:
            raw_log.raw(
                "dl",
                _progress_seed,
                to_tui=True,
                component_id=batch_slot_for_epoch(_epoch),
                is_progress=True,
            )
        return live_hint

    def _adopt_start_batch(self, started_tasks, targets, worker_cfg):
        """배치 입양 (R-5b) — 시작 집합을 가장 좁게 품은 기존 배치.

        재생성 금지. entry 확정 subset 재기동도 같은 카드를 잇는다.
        (입양 배치, 배치 ID) 반환 — 실패 시 (None, None).
        """
        win = self.win
        _batch_id = None
        try:
            from minint.ui.task_card_batch import _batch_selected_videos

            _want = {getattr(t, "url", t) for t in (started_tasks or []) if getattr(t, "url", t)}
            _adopted = None
            _adopted_size = None
            if _want and hasattr(win, "task_manager"):
                for _b in list(win.task_manager._batches.values()):
                    try:
                        _flat = set(_batch_selected_videos(_b))
                    except Exception:  # noqa: BLE001 — 판정 실패 시 스킵
                        continue
                    if not _flat or not _want <= _flat:
                        continue
                    if _adopted_size is None or len(_flat) < _adopted_size:
                        _adopted, _adopted_size = _b, len(_flat)
            if _adopted is not None:
                _batch_id = _adopted.batch_id
                worker_cfg["batch_id"] = _batch_id
                try:
                    win.task_manager.attach_members(
                        _batch_id, [t.task_id for t in started_tasks]
                    )
                    _adopted.selected = sorted(_want)
                except Exception:  # noqa: BLE001, S110 — 귀속 실패 무시
                    pass
                if len(targets or []) > 1 and len(started_tasks) > 1:
                    worker_cfg["member_map"] = {
                        t.url: t.task_id for t in started_tasks if t.url
                    }
                    # [플리 폴더] 배치 멤버는 배치명 폴더로 — _download_subdir가
                    # item metadata.playlist를 읽는다. 단일 다운로드는 평시 경로.
                    # 중첩(페이지 하위 플리)은 멤버별 2단, 그 외 배치 1단 폴백.
                    try:
                        from minint.ui.task_card_batch import batch_playlist_map

                        _pmap = batch_playlist_map(_adopted)
                        if _pmap:
                            worker_cfg["playlist_map"] = _pmap
                        _pl_title = str(getattr(_adopted, "title", "") or "").strip()
                        _pl_url = str(getattr(_adopted, "source_url", "") or "").strip()
                        if _pl_title or _pl_url:
                            worker_cfg["playlist"] = {
                                "title": _pl_title, "url": _pl_url}
                    except Exception:  # noqa: BLE001, S110 — 폴더 실패 무시
                        pass
                try:
                    from minint.ui.task_card_console import refresh_batch_card

                    _pick = False
                    try:
                        _pick_fn = getattr(win, "_batch_pick_open", None)
                        if callable(_pick_fn):
                            _pick = bool(_pick_fn(_batch_id))
                    except Exception:  # noqa: BLE001, S110 — 판정 실패 시 닫힘
                        pass
                    refresh_batch_card(
                        win.console, _adopted,
                        win.task_manager.batch_members(_batch_id),
                        pick_open=_pick,
                    )
                except Exception:  # noqa: BLE001, S110 — 모프 실패 무시
                    pass
        except Exception:  # noqa: BLE001 — 입양 실패 시 기존 경로
            _adopted = None
            _batch_id = None
        return _adopted, _batch_id

    def _start_download(self, targets, v_id, a_id) -> None:
        """검증 완료된 타겟군과 포맷 ID로 다운로드 워커 구동."""
        win = self.win
        if not self._validate_start_targets(targets):
            return

        targets = win._attach_live_info(targets)
        try:
            _key = tuple(getattr(t, "url", t) for t in targets)
        except Exception:  # noqa: BLE001 — 키 실패 시 재사용(안전측)
            _key = None

        current_seq = (
            int(getattr(win, "_analysis_seq", 0) or 0),
            int(getattr(win, "_extracted_seq", 0) or 0),
        )
        last_key = getattr(win, "_last_dl_key", None)
        last_seq = getattr(win, "_last_dl_seq", None)
        was_aborted = getattr(win, "_last_dl_aborted", False)
        was_failed = getattr(win, "_last_dl_failed", False)
        was_paused = getattr(win, "_last_dl_paused", False)

        is_same_batch = _is_same_batch(
            last_key, last_seq, was_aborted, was_failed, _key, current_seq,
            was_paused)

        if not is_same_batch:
            try:
                _detach = getattr(getattr(win, "console", None),
                                  "detach_batch_slots", None)
                if callable(_detach):
                    _detach()
            except Exception:  # noqa: BLE001, S110 — 굳히기 실패 무시
                pass
            try:
                if getattr(win, "_dl_epoch_used", False):
                    win._dl_epoch = int(getattr(win, "_dl_epoch", 0) or 0) + 1
                else:
                    win._dl_epoch_used = True
                win._last_dl_key = _key
                win._last_dl_seq = current_seq
                win._last_dl_aborted = False
                win._last_dl_failed = False
                win._last_dl_paused = False
            except Exception:  # noqa: BLE001, S110 — 기록 실패 무시
                pass
        else:
            win._last_dl_aborted = False
            win._last_dl_failed = False
            win._last_dl_paused = False

        try:
            _epoch = int(getattr(win, "_dl_epoch", 0) or 0)
        except Exception:  # noqa: BLE001 — 판정 실패 시 0세대
            _epoch = 0
        win.ctrl.begin_download()
        first_url = getattr(targets[0], "url", targets[0]) if targets else ""

        started_task, started_tasks = self._mark_start_tasks(targets, first_url)

        self._reap_orphan_downloads(started_tasks)

        live_hint = self._seed_start_ticks(
            targets, first_url, started_task, _epoch)

        win.update_ui_state()

        worker_cfg = copy.deepcopy(win.cfg)
        _adopted, _batch_id = self._adopt_start_batch(
            started_tasks, targets, worker_cfg)
        try:
            worker_cfg["_slot_epoch"] = _epoch
            # [TaskSlot] 단일 경로 워커에도 태스크를 운반 — 틱이 epoch 대신
            # 태스크 슬롯으로 귀속된다. 미매칭은 epoch 호환 유지.
            if started_task is not None:
                worker_cfg["task_id"] = started_task.task_id
            # [BatchMember] 복수 타겟이면 멤버 매핑 + 배치 소유로 운반한다.
            # 단일 타겟은 기존 단일 카드 경로를 탄다.
            # 입양된 배치는 재생성하지 않는다 (위에서 처리됨).
            if _adopted is None and len(targets or []) > 1 and len(started_tasks) > 1:
                worker_cfg["member_map"] = {
                    t.url: t.task_id for t in started_tasks if t.url
                }
                try:
                    from minint.ui.task_card_console import seed_batch_card

                    _data = getattr(win, "extracted_data", None) or {}
                    if _data.get("is_playlist") and str(_data.get("title") or ""):
                        _title = str(_data.get("title"))
                    else:
                        _title = started_tasks[0].title or first_url
                    _batch_id = win.task_manager.create_batch(
                        [t.task_id for t in started_tasks],
                        title=_title,
                        source_url=first_url,
                        v_id=v_id,
                        a_id=a_id,
                    )
                    worker_cfg["batch_id"] = _batch_id
                    # [플리 폴더] 구 배치 멤버도 배치명 폴더로 (입양 경로와 동일).
                    try:
                        if str(_title or "").strip() or str(first_url or "").strip():
                            worker_cfg["playlist"] = {
                                "title": str(_title or "").strip(),
                                "url": str(first_url or "").strip(),
                            }
                    except Exception:  # noqa: BLE001, S110 — 폴더 실패 무시
                        pass
                    seed_batch_card(
                        win.console,
                        win.task_manager.get_batch(_batch_id),
                        started_tasks,
                    )
                except Exception:  # noqa: BLE001 — 배치 실패 시 단일 경로 유지
                    _batch_id = None
        except Exception:  # noqa: BLE001, S110 — 운반 실패 시 0세대(기본 ID)
            pass
        # [정보 운반] 오프라인 프리필터용 flat 저장자산 — 추가 요청 없음.
        # 제목·길이·업로더·자막 유무를 워커에 실어 디스크와 대조한다.
        try:
            _ib = _adopted
            if _ib is None and _batch_id:
                try:
                    _ib = win.task_manager.get_batch(_batch_id)
                except Exception:  # noqa: BLE001 — 조회 실패 무시
                    _ib = None
            if _ib is not None:
                from minint.ui.task_card_batch import batch_member_info

                _mi = batch_member_info(_ib)
                if _mi:
                    worker_cfg["member_info"] = _mi
        except Exception:  # noqa: BLE001, S110 — 운반 실패 무시
            pass
        win.ctrl.spawn_worker(
            targets,
            worker_cfg,
            v_id,
            a_id,
            is_live_hint=live_hint,
            # [C-4] v_spec 하드코딩(None) 폐지 — task_manager 경로와 동일하게
            # 분석 해상도를 운반해야 POT 승격 판정이 산다.
            v_spec=({"height": started_task.resolution}
                    if started_task is not None
                    and getattr(started_task, "resolution", "") else None),
            audio_desc="",
            live_session_stats=win._live_session_stats,
        )
        # [TaskCard] 기동 시 카드 4줄 시드 — 배치는 부모 카드만 (단일 카드 중복 방지)
        if started_task is not None and _batch_id is None:
            try:
                from minint.ui.task_card_console import seed_task_card

                seed_task_card(win.console, started_task)
            except Exception:  # noqa: BLE001, S110 — 시드 실패 무시
                pass

    def abort_download(self) -> None:
        """진행 중인 다운로드 중단 및 피드백 방출."""
        win = self.win
        if win.ctrl.running:
            if win.ctrl.state.canceled:
                return
            win.ctrl.request_cancel()
            win._last_dl_aborted = True
            # [v4.0.0 TaskCard] 다운로드 중단 시 TaskManager 태스크 ABORTED 전이
            # [TaskCard 단일 진실] 태스크 소유 다운로드는 카드가 동결줄을 갖는다 —
            # 기동부(_start_download `_task_owned`)와 같은 규칙으로 epoch 동결을
            # 생략한다. 워커 결론(태스크 슬롯 흡수)은 그대로 온다.
            _task_owned = False
            if hasattr(win, "task_manager"):
                _ab_bids: set = set()
                for t in win.task_manager.list_tasks():
                    if t.state == TaskState.DOWNLOADING:
                        _task_owned = True
                        win.task_manager.abort_task(t.task_id)
                        try:
                            from minint.ui.task_card_console import (
                                finalize_batch_card,
                                finalize_task_card,
                            )

                            finalize_task_card(win.console, t)
                            _b = win.task_manager.batch_of_task(t.task_id)
                            if _b is not None and _b.batch_id not in _ab_bids:
                                _ab_bids.add(_b.batch_id)
                                finalize_batch_card(
                                    win.console,
                                    _b,
                                    win.task_manager.batch_members(_b.batch_id),
                                )
                        except Exception:  # noqa: BLE001, S110 — 마감 실패 무시
                            pass
            from minint.core.diagnostics.log_emitter_service import emit_dl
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
                pass

            if _is_live:
                from minint.core.diagnostics.log_emitter_service import (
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
        # [v4.0.0 TaskCard] 다운로드 일시정지 시 TaskManager 태스크 PAUSED 전이
        # [TaskCard 단일 진실] 중단과 같은 규칙 — 태스크 소유면 카드가 동결줄을
        # 가지므로 epoch 동결을 생략한다. 워커 결론(태스크 슬롯 흡수)은 그대로.
        _task_owned = False
        if hasattr(win, "task_manager"):
            _pz_bids: set = set()
            for t in win.task_manager.list_tasks():
                if t.state == TaskState.DOWNLOADING:
                    _task_owned = True
                    win.task_manager.pause_task(t.task_id)
                    try:
                        from minint.ui.task_card_console import (
                            refresh_batch_card,
                            refresh_task_card,
                        )

                        _topen = False
                        try:
                            _topen_fn = getattr(win, "_task_pick_open", None)
                            if callable(_topen_fn):
                                _topen = bool(_topen_fn(t.task_id))
                        except Exception:  # noqa: BLE001, S110 — 판정 무시
                            pass
                        refresh_task_card(win.console, t, pick_open=_topen)
                        _b = win.task_manager.batch_of_task(t.task_id)
                        if _b is not None and _b.batch_id not in _pz_bids:
                            _pz_bids.add(_b.batch_id)
                            _pick = False
                            try:
                                _pick_fn = getattr(win, "_batch_pick_open", None)
                                if callable(_pick_fn):
                                    _pick = bool(_pick_fn(_b.batch_id))
                            except Exception:  # noqa: BLE001, S110 — 판정 무시
                                pass
                            refresh_batch_card(
                                win.console,
                                _b,
                                win.task_manager.batch_members(_b.batch_id),
                                pick_open=_pick,
                            )
                    except Exception:  # noqa: BLE001, S110 — 갱신 실패 무시
                        pass
        from minint.core.diagnostics.log_emitter_service import emit_dl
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
        """
        win = self.win
        try:
            if callable(getattr(win, "_pick_active", None)) and win._pick_active():
                win._cancel_pick()
                return
        except Exception:  # noqa: BLE001, S110 — 판정 실패 시 상태 분기
            pass
        state = win.get_current_app_state()
        if state == AppState.RUNNING:
            win.abort_download()
        elif state == AppState.PICKING:
            win._cancel_pick()
        elif state == AppState.ANALYZING:
            win._disarm_analysis_watchdog()

            win.ctrl.request_cancel()
            if hasattr(win, "console") and hasattr(win.console, "clear_status_line"):
                win.console.clear_status_line()
            win.extracted_data = {"info": None, "v_list": [], "a_list": []}
            win.base_anim_url = ""
            win._analysis_failed = False
            win.update_ui_state()
        else:
            win.action_bar.url_input.clear()
            self._close_dl_batch()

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
            if cls.kind in (ContentKind.LIVE_YOUTUBE, ContentKind.LIVE_CHZZK):
                return [cls]
        except Exception:  # noqa: BLE001, S110 — 승격 실패 시 원본 경로 유지
            pass
        return targets

    def _close_dl_batch(self) -> None:
        """배치 닫기 — ESC 등 명시적 종료 신호에서만 호출한다."""
        win = self.win
        win._last_dl_key = None
        win._last_dl_seq = None
        win._last_dl_aborted = False
        win._last_dl_failed = False
        win._last_dl_paused = False
        win._pending_download = None

    # ── 자동 재시도 (봇차단 우아한 인계) ──────────────────────────
    def _waiting_batches(self) -> list:
        """재시도 대기 중 배치 — 화면 갱신·발화 대상."""
        win = self.win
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
        win = self.win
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
        win = self.win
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
        win = self.win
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

        win = self.win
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
                if str(getattr(t, "error_code", "") or "") not in self.RETRYABLE_CODES:
                    continue
                b = tm.batch_of_task(t.task_id)
                if b is None:
                    # 단독 — 배치 없이 같은 계약으로 대기한다.
                    if int(getattr(t, "retry_pass", 0) or 0) >= self.MAX_AUTO_RETRY_PASSES:
                        continue
                    singles.append(t)
                    continue
                if int(getattr(b, "retry_pass", 0) or 0) >= self.MAX_AUTO_RETRY_PASSES:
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
                    t.retry_wait_until = now + float(self.RETRY_WAIT_SEC)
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
                b.retry_wait_until = now + float(self.RETRY_WAIT_SEC)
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
        win = self.win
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
        win = self.win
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
            self._start_download(
                [t.url],
                getattr(t, "selected_v_id", None) or "auto",
                getattr(t, "selected_a_id", None) or "auto",
            )
        except Exception:  # noqa: BLE001, S110 — 발화 실패 무시
            pass

    def _fire_retry(self, batch_id: str) -> None:
        """대기 만료 — 실패 멤버만 다시 기동한다 (입양으로 같은 카드)."""
        win = self.win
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
                      and str(getattr(t, "error_code", "") or "") in self.RETRYABLE_CODES]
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
            self._start_download(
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
            try:
                from minint.ui.task_card_console import (
                    finalize_batch_card,
                    finalize_task_card,
                )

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
                    finalize_task_card(win.console, t)
                    try:
                        batch = win.task_manager.batch_of_task(t.task_id)
                    except Exception:  # noqa: BLE001 — 조회 실패 무시
                        batch = None
                    if batch is not None and batch.batch_id not in seen_batches:
                        seen_batches.add(batch.batch_id)
                        if batch.batch_id in _waiting:
                            continue
                        finalize_batch_card(
                            win.console,
                            batch,
                            win.task_manager.batch_members(batch.batch_id),
                        )
            except Exception:  # noqa: BLE001, S110 — 마감 실패 무시
                pass
        _closed = (fail_count == 0 and not getattr(win, "_last_dl_aborted", False)
                   and not getattr(win, "_last_dl_paused", False))
        if _closed:
            self._close_dl_batch()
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
                    pass
            if win.cfg.get("auto_open_folder"):
                _open_windows_explorer(win.cfg["download_path"])

    def _on_bus_download_finished(self, event: Any) -> None:
        """EventBus DownloadFinished 이벤트 처리."""
        from minint.core.event_bus import DownloadFinished
        assert isinstance(event, DownloadFinished)
        self.on_download_finished(event.success_count, event.fail_count)
