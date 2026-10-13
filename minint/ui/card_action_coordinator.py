"""card_action_coordinator — 단일 카드 액션 디스패치 (R-4, W-13 M10a).

`MainWindow._on_card_action_requested`의 9-분기 if/elif를 테이블로 —
분기별 핸들러는 깊이 2 이하로 평탄하다. main_window에는 10줄 스텁만 남는다.
TaskManager 직접 기동 금지 (포맷·POT·AppState 우회 방지) — go 계열은
정규 파이프라인(입력+토글)으로만 간다.
"""
from __future__ import annotations

from typing import Any


def handle_card_action(win: Any, action: str, task_id: str) -> None:
    """단일 카드 액션 진입점 — 미지 액션·부재 태스크는 무시."""
    task = win.task_manager.get_task(task_id) if hasattr(win, "task_manager") else None
    if task is None:
        return
    fn = _CARD_ACTIONS.get(action)
    if fn is None:
        return
    fn(win, task, task_id)


def _act_start_retry(win, task, task_id) -> None:
    # 입력에 URL을 걸고 토글 — 미분석이면 분석 체이닝, 분석済み면 시작.
    try:
        win.action_bar.url_input.setText(task.url)
    except Exception:  # noqa: BLE001, S110 — 입력 실패 무시
        pass
    try:
        win.toggle_download()
    except Exception:  # noqa: BLE001, S110 — 토글 실패 무시
        pass


def _act_pause(win, task, task_id) -> None:
    try:
        win.download_coord.pause_download()
    except Exception:  # noqa: BLE001, S110 — 중지 실패 무시
        pass


def _recall_card(win, task, task_id) -> None:
    """카드 4줄 회수 — pick 앵커·카드·스펙줄 정리 (삭제 본체는 별도)."""
    try:
        from minint.ui.task_card_console import (
            card_line_id,
            remove_task_card,
        )

        win._close_pick_if_anchored(card_line_id(task_id, 4))
        remove_task_card(win.console, task)
        win._remove_owned_spec_line("task", task_id)
    except Exception:  # noqa: BLE001, S110 — 줄 제거 실패 무시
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
        pass
    _recall_card(win, task, task_id)


def _abort_paused(win, task, task_id) -> None:
    # PAUSED는 ABORTED 마감 (재[x]로 제거).
    try:
        if getattr(getattr(win, "ctrl", None), "running", False):
            win.ctrl.request_cancel()
    except Exception:  # noqa: BLE001, S110 — 취소 실패 무시
        pass
    try:
        win.task_manager.abort_task(task_id)
        from minint.ui.task_card_console import finalize_task_card

        finalize_task_card(win.console, task)
    except Exception:  # noqa: BLE001, S110 — 마감 실패 무시
        pass


def _act_abort(win, task, task_id) -> None:
    # [④ 중단 stuck 해소] 상태별 분기 — DOWNLOADING은 코디네이터가.
    # [x]는 히스토리 삭제 — 파일이 아니라 카드 4줄이 사라진다.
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
            pass


def _act_copy(win, task, task_id) -> None:
    try:
        from PySide6.QtWidgets import QApplication

        QApplication.clipboard().setText(task.url)
    except Exception:  # noqa: BLE001, S110 — 클립보드 실패 무시
        pass


def _act_log(win, task, task_id) -> None:
    try:
        win.toggle_verbose_log()
    except Exception:  # noqa: BLE001, S110 — 로그창 실패 무시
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
        from minint.infra.os_platform import reveal_in_file_manager as _open

        _open(path)


def _act_play(win, task, task_id) -> None:
    import os as _os

    if task.file_path and _os.path.exists(task.file_path):
        try:
            from minint.infra.os_platform import play_file

            play_file(task.file_path)
        except Exception:  # noqa: BLE001, S110 — 파일 열기 실패 무시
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
        pass
    if hasattr(win, "_start_pick_flow"):
        try:
            win._start_pick_flow(task.url)
        except Exception:  # noqa: BLE001, S110 — 선택기 실패 무시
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
        pass


_CARD_ACTIONS = {
    "start": _act_start_retry,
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
