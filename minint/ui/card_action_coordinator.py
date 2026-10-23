"""card_action_coordinator — 단일 카드 액션 디스패치 (R-4, W-13 M10a).

`MainWindow._on_card_action_requested`의 9-분기 if/elif를 테이블로 —
분기별 핸들러는 깊이 2 이하로 평탄하다. main_window에는 10줄 스텁만 남는다.
TaskManager 직접 기동 금지 (포맷·POT·AppState 우회 방지) — go 계열은
정규 파이프라인(입력+토글)으로만 간다.
"""
from __future__ import annotations

from typing import Any

from minint.infra.os_platform import reveal_in_file_manager as _open


def handle_card_action(win: Any, action: str, task_id: str) -> None:
    """단일 카드 액션 진입점 — 미지 액션·부재 태스크는 무시."""
    task = win.task_manager.get_task(task_id) if hasattr(win, "task_manager") else None
    if task is None:
        return
    fn = _CARD_ACTIONS.get(action)
    if fn is None:
        return
    fn(win, task, task_id)


def _intact_on_disk(win: Any, url: str) -> bool:
    """온전품 디스크 확인 — `[vid]` 포함·0바이트 초과·조각 제외.

    판정 실패 시 True (기존 스킵 계약 유지 — 의혹은 yt-dlp 최종 판정).
    재생▶ 스킵은 온전품만, 결함·삭제분은 통과가 원칙이나, 폴더·ID를
    모르면 네트워크 절약 쪽으로 둔다.
    """
    try:
        import os
        import re

        from minint.core.url_normalizer import youtube_video_id

        vid = str(youtube_video_id(url or "") or "")
        if not vid:
            return True
        folder = str((getattr(win, "cfg", None) or {}).get("download_path") or "")
        if not folder or not os.path.isdir(folder):
            return True
        tag = f"[{vid}]"
        for name in os.listdir(folder):
            try:
                if tag not in name:
                    continue
                if name.endswith((".part", ".ytdl", ".temp")):
                    continue
                if re.search(r"\.f\d+\.", name):
                    continue
                path = os.path.join(folder, name)
                if os.path.isfile(path) and os.path.getsize(path) > 0:
                    return True
            except OSError:  # 항목 실패 무시
                continue
        return False
    except Exception:  # noqa: BLE001 — 판정 실패 시 스킵 유지
        return True


def enqueue_urls_to_task_manager(win: Any, urls: list[str]) -> list:
    """[Seam G-CARD] URL 목록 TaskManager 등록 — 중복/아카이브/메타 동기화."""
    from minint.core.task_model import (
        DownloadTask,
        InvalidStateTransitionError,
        TaskState,
    )
    from minint.foundation.diagnostics import log_emitter_service as log_emitter

    """URL 목록을 TaskManager 큐에 등록하고 TaskListView 카드로 안착시킨다."""
    created: list[DownloadTask] = []
    if not hasattr(win, "task_manager"):
        return created
    _skipped: list[str] = []

    from minint.core.url_normalizer import youtube_video_id

    # [P-6] 중복 검사용 색인 1회 구축 — URL당 전수 스캔 O(U×T) 제거.
    _by_url: dict = {}
    _by_vid: dict = {}
    _index_ok = True
    try:
        for _t in win.task_manager.list_tasks():
            if getattr(_t, "url", None):
                _by_url.setdefault(_t.url, _t)
                try:
                    _v = youtube_video_id(_t.url or "")
                except Exception:  # noqa: BLE001 — ID 실패 시 문자열 비교만
                    _v = ""
                if _v:
                    _by_vid.setdefault(_v, _t)
    except Exception:  # noqa: BLE001 — 색인 실패 시 건별 대조로 폴백
        _by_url = {}
        _by_vid = {}
        _index_ok = False

    for u in urls:
        u_clean = u.strip()
        if not u_clean:
            continue

        # [중복 카드 방지] 문자열 동등 + 유튜브 영상 ID 동등.
        # youtu.be/xxx와 watch?v=xxx는 같은 영상이라 1장으로 합친다
        # (플레이리스트 전개·붙여넣기가 형식을 섞어 내놓는다).
        # [중복 카드 방지] 전 상태 매칭 — 끝난 것도 재사용한다.
        # 겹치면 새로 만들지 않는다 (단독·목록 공통).
        existing = _by_url.get(u_clean)
        if existing is None and _index_ok:
            try:
                vid_clean = youtube_video_id(u_clean)
            except Exception:  # noqa: BLE001 — ID 실패 시 문자열 비교만
                vid_clean = ""
            if vid_clean:
                existing = _by_vid.get(vid_clean)
        if existing is None and not _index_ok:
            # 색인 실패 폴백 — 건별 대조.
            for _t in win.task_manager.list_tasks():
                if _t.url == u_clean:
                    existing = _t
                    break
        if existing:
            created.append(existing)
            continue

        # [안1] 아카이브 적중 — 과거 완료분은 카드 없이 스킵 (중복방지 겸용).
        # 단 온전한 파일이 디스크에 있을 때만 — 삭제·결함이면 통과시켜
        # yt-dlp 최종 판정(재수급·이어받기)에 맡긴다. 재생▶은 온전품만
        # 건너뛴다 (R 강제 경로와 동일 계약).
        try:
            from minint.core.download_archive import get_archive

            _archived = get_archive().check(u_clean)
        except Exception:  # noqa: BLE001 — 조회 실패 시 정상 enqueue
            _archived = False
        if _archived and not _intact_on_disk(win, u_clean):
            _archived = False
        if _archived:
            # [스킵 합산] 건별 줄 대신 마지막에 1줄 — 58연타 스팸 방지.
            _skipped.append(u_clean)
            continue

        task = DownloadTask(url=u_clean, state=TaskState.QUEUED)
        if hasattr(win, "_platform_of_url"):
            try:
                task.platform = str(win._platform_of_url(u_clean))
            except Exception:  # noqa: BLE001, S110
                logger.debug("noqa: BLE001, S110", exc_info=True)
                pass

        # 현재 분석 완료된 데이터와 동일한 URL이면 즉시 메타데이터 동기화
        if (
            getattr(win, "extracted_data", None)
            and getattr(win, "base_anim_url", "") == u_clean
        ):
            info = win.extracted_data.get("info") or {}
            task.title = str(info.get("title") or "")
            task.author = str(info.get("uploader") or "")
            task.resolution = str(info.get("resolution") or "")
            task.kind = str(info.get("kind") or "vod")
            task.vcodec = str(info.get("vcodec") or "")
            task.acodec = str(info.get("acodec") or "")
            task.format_id = str(info.get("format_id") or "")
            task.info = dict(info)
            task.variants = list(win.extracted_data.get("variants") or [])
            try:
                task.transition_to(TaskState.READY)
            except InvalidStateTransitionError:
                task.state = TaskState.READY

        win.task_manager.add_task(task, auto_start=False)
        # [호출内 중복] 이번 호출에서 만든 것도 색인 — 혼합형 붙여넣기가 1장으로 합쳐진다.
        _by_url.setdefault(u_clean, task)
        if _index_ok:
            try:
                _nv = youtube_video_id(u_clean)
            except Exception:  # noqa: BLE001 — ID 실패 시 무시
                _nv = ""
            if _nv:
                _by_vid.setdefault(_nv, task)
        created.append(task)

    if _skipped:
        # [스킵 합산] TUI 줄 없음 — 배치 L2·완료줄이 집계한다. F12에만 남긴다.
        try:
            from minint.foundation.diagnostics import raw_log_handler as raw_log

            raw_log.raw(
                "dl",
                log_emitter.emit_event(
                    "DL", "SKIP", "MAIN",
                    f"{len(_skipped)} already downloaded (skipped)"),
                to_tui=False,
            )
        except Exception:  # noqa: BLE001, S110 — 안내 실패 무시
            logger.debug("noqa: BLE001, S110 — 안내 실패 무시", exc_info=True)
            pass
    return created

def pick_txt_from_path(win: Any, path) -> None:
    """[Seam G-CARD] TXT 일괄 로드 — 입력 주입·헤드 배치·enrich 기동."""
    import os as _os

    from minint.foundation.diagnostics import log_emitter_service as log_emitter
    from minint.foundation.diagnostics import raw_log_handler as raw_log
    from minint.foundation.diagnostics.log_event import LogEvent
    from minint.ui.main_window import _txt_pseudo_entries
    try:
        with open(path, "r", encoding="utf-8") as f:
            lines = [raw.strip() for raw in f if raw.strip() and not raw.strip().startswith("#")]
        if lines:
            win.action_bar.url_input.setText("\n".join(lines))
                # [v4.0.0 TaskCard] 로드된 TXT URL 목록을 TaskManager 대기열 카드로 안착
            created = win.enqueue_urls_to_task_manager(lines)
                # [TXT 헤드] 목록 배치 카드 1장 — 멤버는 조용히, 표시는 카드가.
                # 같은 파일은 헤드를 새로 만들지 않는다.
            try:
                if hasattr(win, "task_manager") and created:
                    _dup_txt = None
                    try:
                        for _b in list(win.task_manager._batches.values()):
                            if (getattr(_b, "kind", "") == "txt"
                                    and (getattr(_b, "source_url", "") or "") == path):
                                _dup_txt = _b
                                break
                    except Exception:  # noqa: BLE001 — 검사 실패 시 생성 계속
                        _dup_txt = None
                    if _dup_txt is None:
                        from minint.ui.task_card_console import seed_batch_card

                        _plats = {t.platform for t in created if t.platform}
                        _bent = _txt_pseudo_entries(
                            [t.url for t in created if t.url])
                        _bid = win.task_manager.create_batch(
                            [t.task_id for t in created],
                            title=_os.path.basename(path),
                            source_url=path,
                            kind="txt",
                            platform=next(iter(_plats)) if len(_plats) == 1 else "",
                            entries=_bent,
                            expanded={},
                            selected=[],
                        )
                        _batch = win.task_manager.get_batch(_bid)
                        if _batch is not None:
                            seed_batch_card(win.console, _batch, created)
                                # [T-3] enrich 기동 — 헤드는 즉시 landed, 진실은
                                # 점진 refresh. (0/m) 선행은 분모 공짜(줄 수).
                            try:
                                win._enrich_ctrl._start_txt_enrich(_bid)
                            except Exception:  # noqa: BLE001, S110 — 기동 실패 무시
                                logger.debug("noqa: BLE001, S110 — 기동 실패 무시", exc_info=True)
                                pass
            except Exception:  # noqa: BLE001, S110 — 헤드 실패 무시
                logger.debug("noqa: BLE001, S110 — 헤드 실패 무시", exc_info=True)
                pass
                # [v4.0.0 Zero Redundancy] 일괄 TXT는 분석 후 데이터가 표시되므로 TUI 배제, F12/파일에만 기록
            raw_log.raw(
                "txt",
                LogEvent(stage="BATCH", status="OK", scope="TXT", msg=f"loaded {len(lines)} urls from {_os.path.basename(path)}", audit_only=True),
            )
    except OSError:
        win.append_concise_log(
            log_emitter.emit_event("BATCH", "FAIL", "TXT", "failed to read txt file"),
            is_status=False,
            is_error=True,
        )

def clear_finished(win: Any) -> int:
    """완료 카드 일괄 회수 (Hitomi식 수동 정리) — 회수 건수 반환."""
    from minint.core.task_model import TaskState

    if not hasattr(win, "task_manager"):
        return 0
    try:
        ids = [t.task_id for t in win.task_manager.list_tasks()
               if t.state == TaskState.FINISHED]
    except Exception:  # noqa: BLE001 — 조회 실패 시 0건
        return 0
    n = 0
    for tid in ids:
        try:
            handle_card_action(win, "abort", tid)
            n += 1
        except Exception:  # noqa: BLE001, S110 — 개별 실패 무시
            logger.debug("noqa: BLE001, S110 — 개별 실패 무시", exc_info=True)
            pass
    return n


def _act_start(win, task, task_id) -> None:
    # 재생 — 분석済み면 태스크 직접 기동 (입력 재진입 없음, 새 카드 없음).
    # 미분석이면 입력+토글 체이닝. 중복이면 정상 스킵 계약.
    try:
        analyzed = bool(getattr(task, "resolution", None)
                        or getattr(task, "selected_v_id", None))
        direct_ok = (analyzed and hasattr(win, "task_manager")
                     and win.task_manager.start_task(task_id))
    except Exception:  # noqa: BLE001 — 판정 실패 시 종전 경로
        direct_ok = False
    if direct_ok:
        try:
            from minint.ui.task_card_console import refresh_task_card

            refresh_task_card(win.console, task)
        except Exception:  # noqa: BLE001, S110 — 카드 갱신 실패 무시
            logger.debug("noqa: BLE001, S110 — 카드 갱신 실패 무시", exc_info=True)
            pass
        return
    try:
        win.action_bar.url_input.setText(task.url)
    except Exception:  # noqa: BLE001, S110 — 입력 실패 무시
        logger.debug("noqa: BLE001, S110 — 입력 실패 무시", exc_info=True)
        pass
    try:
        win.toggle_download()
    except Exception:  # noqa: BLE001, S110 — 토글 실패 무시
        logger.debug("noqa: BLE001, S110 — 토글 실패 무시", exc_info=True)
        pass


def _act_start_retry(win, task, task_id) -> None:
    # 분석済み면 같은 카드에서 다시 받는다 (덮어쓰기, 스킵 우회).
    # 미분석이면 입력+토글 체이닝 (종전 경로).
    try:
        analyzed = bool(getattr(task, "resolution", None)
                        or getattr(task, "selected_v_id", None))
        retry_ok = (analyzed and hasattr(win, "task_manager")
                    and win.task_manager.retry_task(task_id, force=True))
    except Exception:  # noqa: BLE001 — 판정 실패 시 종전 경로
        retry_ok = False
    if retry_ok:
        try:
            from minint.ui.task_card_console import refresh_task_card

            refresh_task_card(win.console, task)
        except Exception:  # noqa: BLE001, S110 — 카드 갱신 실패 무시
            logger.debug("noqa: BLE001, S110 — 카드 갱신 실패 무시", exc_info=True)
            pass
        return
    # 입력에 URL을 걸고 토글 — 미분석이면 분석 체이닝, 분석済み면 시작.
    try:
        win.action_bar.url_input.setText(task.url)
    except Exception:  # noqa: BLE001, S110 — 입력 실패 무시
        logger.debug("noqa: BLE001, S110 — 입력 실패 무시", exc_info=True)
        pass
    try:
        win.toggle_download()
    except Exception:  # noqa: BLE001, S110 — 토글 실패 무시
        logger.debug("noqa: BLE001, S110 — 토글 실패 무시", exc_info=True)
        pass


def _act_pause(win, task, task_id) -> None:
    try:
        win.download_coord.pause_download()
    except Exception:  # noqa: BLE001, S110 — 중지 실패 무시
        logger.debug("noqa: BLE001, S110 — 중지 실패 무시", exc_info=True)
        pass


def _recall_card(win, task, task_id) -> None:
    """카드 3줄 회수 — pick 앵커·카드·스펙줄 정리 (삭제 본체는 별도)."""
    try:
        from minint.ui.task_card_console import (
            card_line_id,
            remove_task_card,
        )

        win._close_pick_if_anchored(card_line_id(task_id, 4))
        remove_task_card(win.console, task)
        win._remove_owned_spec_line("task", task_id)
    except Exception:  # noqa: BLE001, S110 — 줄 제거 실패 무시
        logger.debug("noqa: BLE001, S110 — 줄 제거 실패 무시", exc_info=True)
        pass


def _abort_terminal(win, task, task_id) -> None:
    # QUEUED/READY는 워커가 없으니 제거 + 카드 4줄 회수.
    _recall_card(win, task, task_id)
    win.task_manager.remove_task(task_id)


def _abort_analyzing(win, task, task_id) -> None:
    # 제거 + 진행 중 분석이 우리 URL이면 함께 유기 (입력은 보존).
    win.task_manager.remove_task(task_id)
    try:
        from minint.core.url_normalizer import strip_playlist_context

        base = getattr(win, "base_anim_url", "") or ""
        base_cleaned = strip_playlist_context(base)
        turl_cleaned = strip_playlist_context(task.url or "")
        if base and (task.url == base or turl_cleaned == base_cleaned):
            win.ctrl.abandon_analysis()
            win._disarm_analysis_watchdog()
            # 유기된 분석의 슬롯은 결과가 안 온다 — 여기서 닫는다.
            win._clear_analysis_progress_slot()
    except Exception:  # noqa: BLE001, S110 — 유기 실패 무시
        logger.debug("noqa: BLE001, S110 — 유기 실패 무시", exc_info=True)
        pass
    _recall_card(win, task, task_id)


def _abort_paused(win, task, task_id) -> None:
    # PAUSED는 ABORTED 마감 (재[x]로 제거).
    try:
        if getattr(getattr(win, "ctrl", None), "running", False):
            win.ctrl.request_cancel()
    except Exception:  # noqa: BLE001, S110 — 취소 실패 무시
        logger.debug("noqa: BLE001, S110 — 취소 실패 무시", exc_info=True)
        pass
    try:
        win.task_manager.abort_task(task_id)
        from minint.ui.task_card_console import finalize_task_card

        finalize_task_card(win.console, task)
    except Exception:  # noqa: BLE001, S110 — 마감 실패 무시
        logger.debug("noqa: BLE001, S110 — 마감 실패 무시", exc_info=True)
        pass


def _act_abort(win, task, task_id) -> None:
    # [④ 중단 stuck 해소] 상태별 분기 — DOWNLOADING은 코디네이터가.
    # [X]는 히스토리 삭제 — 파일이 아니라 카드 3줄이 사라진다.
    from minint.core.task_model import TaskState

    if task.state in (
        TaskState.FINISHED,
        TaskState.FAILED,
        TaskState.ABORTED,
        TaskState.QUEUED,
        TaskState.READY,
    ):
        _abort_terminal(win, task, task_id)
    elif task.state == TaskState.ANALYZING:
        _abort_analyzing(win, task, task_id)
    elif task.state == TaskState.PAUSED:
        _abort_paused(win, task, task_id)
    else:
        try:
            win.download_coord.abort_download()
        except Exception:  # noqa: BLE001, S110 — 중단 실패 무시
            logger.debug("noqa: BLE001, S110 — 중단 실패 무시", exc_info=True)
            pass


def _act_copy(win, task, task_id) -> None:
    try:
        from PySide6.QtWidgets import QApplication

        QApplication.clipboard().setText(task.url)
    except Exception:  # noqa: BLE001, S110 — 클립보드 실패 무시
        logger.debug("noqa: BLE001, S110 — 클립보드 실패 무시", exc_info=True)
        pass


def _act_log(win, task, task_id) -> None:
    try:
        win.toggle_verbose_log()
    except Exception:  # noqa: BLE001, S110 — 로그창 실패 무시
        logger.debug("noqa: BLE001, S110 — 로그창 실패 무시", exc_info=True)
        pass


def _act_folder(win, task, task_id) -> None:
    from minint.core.task_model import TaskState

    if task.state in (TaskState.QUEUED, TaskState.READY):
        from PySide6.QtWidgets import QFileDialog

        folder = QFileDialog.getExistingDirectory(
            win, "Select Download Folder", win.cfg.get("download_path", "")
        )
        if folder:
            task.file_path = folder
    else:
        path = task.file_path or win.cfg.get("download_path", "")
        _open(path)


def _act_play(win, task, task_id) -> None:
    import os as _os

    if task.file_path and _os.path.exists(task.file_path):
        try:
            from minint.infra.os_platform import play_file

            play_file(task.file_path)
        except Exception:  # noqa: BLE001, S110 — 파일 열기 실패 무시
            logger.debug("noqa: BLE001, S110 — 파일 열기 실패 무시", exc_info=True)
            pass


def _act_options(win, task, task_id) -> None:
    if not task.url:
        return
    # fmt 토글 — 열려 있으면 닫고, 닫혀 있으면 연다.
    try:
        from minint.control.gate_state import AppState

        if win.get_current_app_state() == AppState.PICKING:
            win._cancel_pick()
            return
    except Exception:  # noqa: BLE001, S110 — 상태 조회 실패 무시
        logger.debug("noqa: BLE001, S110 — 상태 조회 실패 무시", exc_info=True)
        pass
    if hasattr(win, "_start_pick_flow"):
        try:
            win._start_pick_flow(task.url)
        except Exception:  # noqa: BLE001, S110 — 선택기 실패 무시
            logger.debug("noqa: BLE001, S110 — 선택기 실패 무시", exc_info=True)
            pass


def _act_save(win, task, task_id) -> None:
    if not task.url:
        return
    # [sav] 저장 확정 — 이 카드 표가 열려 있을 때만 동작한다.
    try:
        if win._task_pick_open(task_id):
            ctrl = getattr(win, "_format_picker_controller", None)
            if ctrl is not None and hasattr(ctrl, "on_enter"):
                ctrl.on_enter()
    except Exception:  # noqa: BLE001, S110 — 확정 실패 무시
        logger.debug("noqa: BLE001, S110 — 확정 실패 무시", exc_info=True)
        pass


_CARD_ACTIONS = {
    "start": _act_start,
    "retry": _act_start_retry,
    "pause": _act_pause,
    "abort": _act_abort,
    "copy": _act_copy,
    "log": _act_log,
    "folder": _act_folder,
    "play": _act_play,
    "options": _act_options,
    "save": _act_save,
}


def handle_batch_action(win: Any, action: str, batch_id: str) -> None:
    """배치 카드 액션 진입점 — 미지 액션·부재 배치·TM 부재는 무시."""
    tm = getattr(win, "task_manager", None)
    if tm is None:
        return
    try:
        batch = tm.get_batch(batch_id)
    except Exception:  # noqa: BLE001 — 조회 실패 무시
        return
    if batch is None:
        return
    fn = _BATCH_ACTIONS.get(action)
    if fn is None:
        return
    fn(win, tm, batch, batch_id)


def _batch_excluded_urls(batch) -> tuple[list, dict]:
    """[T-2] 고정-비활성 실행 제외 — live·ended·upcoming·dead 분리."""
    from minint.core.batch_query import _batch_selected_videos

    vids = _batch_selected_videos(batch)
    counts = {"live": 0, "ended": 0, "upcoming": 0, "dead": 0}
    try:
        _flagged: dict = {}
        for _e in list(getattr(batch, "entries", None) or []):
            if not isinstance(_e, dict) or not _e.get("url"):
                continue
            _ls = str(_e.get("live_state") or "")
            if _ls == "live":
                _flagged[str(_e.get("url"))] = "live"
            elif _ls == "ended":
                _flagged[str(_e.get("url"))] = "ended"
            elif _ls == "upcoming":
                _flagged[str(_e.get("url"))] = "upcoming"
            elif bool(_e.get("unreachable")):
                _flagged[str(_e.get("url"))] = "dead"
        if _flagged:
            _kept = []
            for _u in vids:
                _f = _flagged.get(str(_u or ""))
                if _f in counts:
                    counts[_f] += 1
                else:
                    _kept.append(_u)
            vids = _kept
    except Exception:  # noqa: BLE001, S110 — 판정 실패 시 제외 없음
        logger.debug("noqa: BLE001, S110 — 판정 실패 시 제외 없음", exc_info=True)
        pass
    return vids, counts


def _batch_announce_excluded(win, batch, counts) -> None:
    if not any(counts.values()):
        return
    try:
        from minint.foundation.diagnostics import log_emitter_service as _le
        from minint.foundation.diagnostics import raw_log_handler as _raw

        _bits = []
        if counts["live"]:
            _bits.append(f"live {counts['live']} excluded")
        if counts["ended"]:
            _bits.append(f"ended {counts['ended']} excluded")
        if counts["upcoming"]:
            _bits.append(f"upcoming {counts['upcoming']} excluded")
        if counts["dead"]:
            _bits.append(f"{counts['dead']} unreachable")
        _msg = " · ".join(_bits) + " (single input)"
        _ev = _le.emit_event(
            "BATCH", "SKIP",
            getattr(batch, "platform", "") or "YT", _msg)
        _ev.is_continuation = True
        win.append_concise_log(_ev, False, False)
        _raw.raw(
            "batch",
            _le.emit_event(
                "BATCH", "SKIP",
                getattr(batch, "platform", "") or "YT",
                f"{_msg} :: {batch.batch_id}"),
            to_tui=False)
    except Exception:  # noqa: BLE001, S110 — 고지 실패 무시
        logger.debug("noqa: BLE001, S110 — 고지 실패 무시", exc_info=True)
        pass


def _bact_start(win, tm, batch, batch_id) -> None:
    # [배치 기동] selected 멤버 URL로 직접 기동 — 입력 우회.
    # entries 없는 구 배치는 기존 토글 경로 유지.
    try:
        vids, counts = _batch_excluded_urls(batch)
    except Exception:  # noqa: BLE001 — 판정 실패 시 토글 폴백
        vids, counts = [], {}
    _batch_announce_excluded(win, batch, counts)
    if not vids:
        # 전원 제외면 토글 폴백 금지 — 빈손 분석으로 엉뚱한 카드가 난다.
        if any((counts or {}).values()):
            return
        try:
            win.toggle_download()
        except Exception:  # noqa: BLE001, S110 — 토글 실패 무시
            logger.debug("noqa: BLE001, S110 — 토글 실패 무시", exc_info=True)
            pass
        return
    try:
        tasks = win.enqueue_urls_to_task_manager(vids)
        try:
            _tmap: dict = {}
            for _e in list(getattr(batch, "entries", None) or []):
                if isinstance(_e, dict) and _e.get("url"):
                    _tmap[str(_e.get("url"))] = str(_e.get("title") or "")
            for _vids in (getattr(batch, "expanded", None) or {}).values():
                for _v in _vids or []:
                    if isinstance(_v, dict) and _v.get("url"):
                        _tmap.setdefault(str(_v.get("url")), str(_v.get("title") or ""))
            for _t in tasks or []:
                if not _t.title and _t.url in _tmap and _tmap[_t.url]:
                    _t.title = _tmap[_t.url]
        except Exception:  # noqa: BLE001, S110 — 제목 실패 무시
            logger.debug("noqa: BLE001, S110 — 제목 실패 무시", exc_info=True)
            pass
        win._start_download(
            vids, getattr(batch, "v_id", None) or "auto",
            getattr(batch, "a_id", None) or "auto",
        )
    except Exception:  # noqa: BLE001, S110 — 기동 실패 무시
        logger.debug("noqa: BLE001, S110 — 기동 실패 무시", exc_info=True)
        pass


def _bact_pause(win, tm, batch, batch_id) -> None:
    # 대기 중 자동 재시도는 사용자 중지가 이긴다.
    try:
        win.download_coord._cancel_retry_waits(batch_id)
    except Exception:  # noqa: BLE001, S110 — 취소 실패 무시
        logger.debug("noqa: BLE001, S110 — 취소 실패 무시", exc_info=True)
        pass
    try:
        win.download_coord.pause_download()
    except Exception:  # noqa: BLE001, S110 — 중지 실패 무시
        logger.debug("noqa: BLE001, S110 — 중지 실패 무시", exc_info=True)
        pass


def _bact_abort(win, tm, batch, batch_id) -> None:
    from minint.core.task_model import TaskState

    members = tm.batch_members(batch_id)
    active = any(
        t.state in (TaskState.DOWNLOADING, TaskState.PAUSED)
        for t in members
    )
    # [X]는 히스토리 삭제 — 진행 중이면 워커 중단, 끝나면 카드 3줄이
    # 사라지고 빈자리는 다른 카드가 메운다 (파일 삭제 아님).
    if not active:
        # [T-3] enrich 중 파기면 드라이버 먼저 멈춘다.
        try:
            win._stop_txt_enrich(batch_id)
        except Exception:  # noqa: BLE001, S110 — 중단 실패 무시
            logger.debug("noqa: BLE001, S110 — 중단 실패 무시", exc_info=True)
            pass
        try:
            from minint.ui.task_card_console import (
                batch_line_id,
                remove_batch_card,
            )

            win._close_pick_if_anchored(batch_line_id(batch_id, 4))
            remove_batch_card(win.console, batch)
        except Exception:  # noqa: BLE001, S110 — 줄 제거 실패 무시
            logger.debug("noqa: BLE001, S110 — 줄 제거 실패 무시", exc_info=True)
            pass
        try:
            if getattr(win, "_entry_batch_id", None) == batch_id:
                win._entry_batch_id = None
        except Exception:  # noqa: BLE001, S110 — 연결 정리 실패 무시
            logger.debug("noqa: BLE001, S110 — 연결 정리 실패 무시", exc_info=True)
            pass
        try:
            tm.discard_batch(batch_id)
        except Exception:  # noqa: BLE001, S110 — 파기 실패 무시
            logger.debug("noqa: BLE001, S110 — 파기 실패 무시", exc_info=True)
            pass
    else:
        try:
            win.download_coord.abort_download()
        except Exception:  # noqa: BLE001, S110 — 중단 실패 무시
            logger.debug("noqa: BLE001, S110 — 중단 실패 무시", exc_info=True)
            pass


def _bact_retry(win, tm, batch, batch_id) -> None:
    # [완주 후 전체 재기동] 실패분만이 아니라 멤버 전원 — 수신済み는
    # 시작부 프리필터가 스킵한다. 다운 중 호출은 noop이 막는다.
    win._restart_batch_download(batch, refresh_first=True)


def _bact_select(win, tm, batch, batch_id) -> None:
    # [목록 ENTRY] 배치 보유 entries로 연다 (제목·시간 보존).
    # 없으면(구 배치) 멤버 URL로 폴백한다.
    try:
        win._entry_batch_id = batch.batch_id
    except Exception:  # noqa: BLE001, S110 — 연결 실패 무시
        logger.debug("noqa: BLE001, S110 — 연결 실패 무시", exc_info=True)
        pass
    try:
        _bent = list(getattr(batch, "entries", None) or [])
        if _bent:
            win._open_entry({
                "entries": _bent,
                "expanded": dict(getattr(batch, "expanded", None) or {}),
            })
            return
    except Exception:  # noqa: BLE001, S110 — 보유분 실패 시 폴백
        logger.debug("noqa: BLE001, S110 — 보유분 실패 시 폴백", exc_info=True)
        pass
    try:
        urls = [t.url for t in tm.batch_members(batch_id) if t.url]
        if urls:
            win._open_batch_entry(list(urls))
    except Exception:  # noqa: BLE001, S110 — 선택기 실패 무시
        logger.debug("noqa: BLE001, S110 — 선택기 실패 무시", exc_info=True)
        pass


def _bact_save(win, tm, batch, batch_id) -> None:
    # [sav] 저장 확정 — 이 배치 표가 열려 있을 때만 동작한다.
    try:
        if win._batch_pick_open(batch_id):
            ctrl = getattr(win, "_format_picker_controller", None)
            if ctrl is not None and hasattr(ctrl, "on_enter"):
                ctrl.on_enter()
    except Exception:  # noqa: BLE001, S110 — 확정 실패 무시
        logger.debug("noqa: BLE001, S110 — 확정 실패 무시", exc_info=True)
        pass


def _bact_folder_play(win, tm, batch, batch_id) -> None:
    # [③ 배치 play] 배치 재생은 없다 — 전체완료 [>]는 폴더로 간다.
    try:
        _open(win.cfg.get("download_path", ""))
    except Exception:  # noqa: BLE001, S110 — 탐색기 실패 무시
        logger.debug("noqa: BLE001, S110 — 탐색기 실패 무시", exc_info=True)
        pass


def _bact_log(win, tm, batch, batch_id) -> None:
    try:
        win.toggle_verbose_log()
    except Exception:  # noqa: BLE001, S110 — 로그창 실패 무시
        logger.debug("noqa: BLE001, S110 — 로그창 실패 무시", exc_info=True)
        pass


def _bact_copy(win, tm, batch, batch_id) -> None:
    try:
        from PySide6.QtWidgets import QApplication

        members = tm.batch_members(batch_id)
        QApplication.clipboard().setText(
            batch.source_url or (members[0].url if members else "")
        )
    except Exception:  # noqa: BLE001, S110 — 클립보드 실패 무시
        logger.debug("noqa: BLE001, S110 — 클립보드 실패 무시", exc_info=True)
        pass


_BATCH_ACTIONS = {
    "start": _bact_start,
    "pause": _bact_pause,
    "abort": _bact_abort,
    "retry": _bact_retry,
    "select": _bact_select,
    "save": _bact_save,
    "folder": _bact_folder_play,
    "play": _bact_folder_play,
    "log": _bact_log,
    "copy": _bact_copy,
}
