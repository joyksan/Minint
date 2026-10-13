"""download_starter — 기동 단계 오케스트레이션 (W-15).

DownloadCoordinator에서 분리 — 검증·매칭·고아·시드·입양·스폰.
win/재시도 같은 타 클러스터는 coordinator 경유 (단방향).
"""
from __future__ import annotations

import copy
from typing import Any

from minint.control.controller import _is_valid_url
from minint.foundation.diagnostics import log_emitter_service as log_emitter
from minint.foundation.diagnostics import raw_log_handler as raw_log
from minint.core.task_model import TaskState, _is_same_batch
from minint.core.task_model import needs_pot as _needs_pot
from minint.core.url_normalizer import same_target


class DownloadStarter:
    """다운로드 기동 1회분 — 상태를 갖지 않는다 (win이 진실)."""

    def __init__(self, coord: Any) -> None:
        self._coord = coord

    def _validate_start_targets(self, targets) -> bool:
        """기동 전 검증 (R-5a) — 재시도 취소 + URL 재검증. 불가면 False."""
        win = self._coord.win
        # [명시 우선] 새 기동은 대기 중 자동 재시도를 취소한다 (좀비 방지).
        # _fire_retry는 자기 대기를 먼저 소비하므로 영향 없다.
        try:
            self._coord._cancel_retry_waits()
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
        win = self._coord.win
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
        win = self._coord.win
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
        win = self._coord.win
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
            from minint.foundation.diagnostics.log_emitter_service import (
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
        win = self._coord.win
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
        win = self._coord.win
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
