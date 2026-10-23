"""단독 자동 재시도 — 배치 없이 FAILED된 재시도 가능분도 카운트다운."""
import time as _time
from unittest.mock import patch

from minint.control.download_coordinator import DownloadCoordinator
from minint.core.task_model import DownloadTask, TaskState
from minint.foundation.diagnostics import raw_log_handler as raw_mod
from minint.ui.main_window import MainWindow


def _win(qapp):
    with patch.object(MainWindow, "_start_update_check", lambda self: None):
        w = MainWindow()
        if hasattr(w, "_pot_manager") and w._pot_manager:
            w._pot_manager.ensure_ready = lambda *a, **k: None
        return w


def _close_win(qapp, w):
    try:
        if hasattr(w, "_pot_manager") and w._pot_manager:
            w._pot_manager.cancel()
        w._on_destroyed_unsubscribe()
        w.hide()
        w.deleteLater()
    finally:
        qapp.processEvents()


def _failed_task(win, url="https://youtu.be/solo_retry1", code="download failed"):
    from minint.ui.task_card_console import seed_task_card

    t = DownloadTask(url=url, state=TaskState.READY)
    win.task_manager.add_task(t, auto_start=False)
    try:
        t.transition_to(TaskState.FAILED)
    except Exception:  # noqa: BLE001 — 전이 실패 시 직접
        t.state = TaskState.FAILED
    t.error_msg = "net down (check network (F12))"
    t.error_code = code
    seed_task_card(win.console, t)
    return t


def _coord(win, wait=0.2):
    coord = DownloadCoordinator(win)
    coord.RETRY_WAIT_SEC = wait
    return coord


def test_single_schedules_countdown_not_red(qapp):
    win = _win(qapp)
    try:
        t = _failed_task(win)
        coord = _coord(win)
        coord._schedule_retry_waits([t])
        raw_mod.flush(timeout=2.0)
        qapp.processEvents()
        assert t.retry_wait_until > _time.monotonic()
        text = "\n".join(win.console.text_lines())
        assert "retry in" in text
        assert "attempt 1/3" in text
        assert "DL FAILED" not in text
    finally:
        _close_win(qapp, win)


def test_single_exhausted_goes_red(qapp):
    win = _win(qapp)
    try:
        t = _failed_task(win)
        t.retry_pass = 2
        coord = _coord(win)
        coord._schedule_retry_waits([t])
        raw_mod.flush(timeout=2.0)
        qapp.processEvents()
        assert t.retry_wait_until <= 0
        assert "DL FAILED" in "\n".join(win.console.text_lines())
    finally:
        _close_win(qapp, win)


def test_single_non_retryable_goes_red(qapp):
    win = _win(qapp)
    try:
        t = _failed_task(win, code="unavailable")
        coord = _coord(win)
        coord._schedule_retry_waits([t])
        raw_mod.flush(timeout=2.0)
        qapp.processEvents()
        assert t.retry_wait_until <= 0
        assert "DL FAILED" in "\n".join(win.console.text_lines())
    finally:
        _close_win(qapp, win)


def test_single_fire_reruns_download(qapp, monkeypatch):
    win = _win(qapp)
    try:
        t = _failed_task(win)
        coord = _coord(win)
        started = []
        monkeypatch.setattr(
            DownloadCoordinator, "_start_download",
            lambda self, targets, v, a: started.append(
                [getattr(x, "url", x) for x in targets]))
        coord._schedule_retry_waits([t])
        _time.sleep(0.35)
        coord._retry_tick()
        qapp.processEvents()
        assert started == [["https://youtu.be/solo_retry1"]]
        assert t.retry_pass == 1
        assert t.retry_wait_until <= 0
    finally:
        _close_win(qapp, win)


def test_single_cancel_restores_red(qapp):
    win = _win(qapp)
    try:
        t = _failed_task(win)
        coord = _coord(win)
        coord._schedule_retry_waits([t])
        assert t.retry_wait_until > 0
        coord._cancel_retry_waits()
        raw_mod.flush(timeout=2.0)
        qapp.processEvents()
        assert t.retry_wait_until <= 0
        assert "DL FAILED" in "\n".join(win.console.text_lines())
    finally:
        _close_win(qapp, win)


def test_batch_member_still_batch_path(qapp):
    """배치 멤버는 배치 대기 경로 유지 (단독 분기 침범 없음)."""
    win = _win(qapp)
    try:
        from minint.core.task_model import DownloadTask, TaskState

        t = DownloadTask(url="https://youtu.be/batch_member1",
                         state=TaskState.READY)
        win.task_manager.add_task(t, auto_start=False)
        try:
            t.transition_to(TaskState.FAILED)
        except Exception:  # noqa: BLE001 — 전이 실패 시 직접
            t.state = TaskState.FAILED
        t.error_msg = "net down"
        t.error_code = "download failed"
        bid = win.task_manager.create_batch([t.task_id], title="b")
        coord = _coord(win)
        coord._schedule_retry_waits([t])
        assert t.retry_wait_until <= 0
        b = win.task_manager.get_batch(bid)
        assert b.retry_wait_until > _time.monotonic()
    finally:
        _close_win(qapp, win)
