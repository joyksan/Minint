"""봇차단 우아한 인계 — 즉시 실패 전이, 원인 표시, 자동 재시도 3회."""
from types import SimpleNamespace

import pytest
from PySide6.QtWidgets import QApplication

from minint.core.task_model import DownloadTask, TaskState
from minint.ui.main_window import MainWindow


@pytest.fixture
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def win(qapp):
    from unittest.mock import patch

    with patch.object(MainWindow, "_start_update_check", lambda self: None):
        w = MainWindow()
        if hasattr(w, "_pot_manager") and w._pot_manager:
            w._pot_manager.ensure_ready = lambda *a, **k: None
        try:
            yield w
        finally:
            if hasattr(w, "_pot_manager") and w._pot_manager:
                w._pot_manager.cancel()
            w._on_destroyed_unsubscribe()
            w.hide()
            w.deleteLater()
            qapp.processEvents()


def _log_fail_event(component_id, msg="bot blocked"):
    from minint.foundation.diagnostics.log_event import LogEvent

    return LogEvent(
        stage="DL", status="FAIL", scope="YT", msg=msg,
        is_error=True, error_code="bot check",
        component_id=component_id, is_progress=False,
    )


def _batch(win, kind="playlist", entries=None):
    url1 = "https://youtu.be/aaa111BBB22"
    url2 = "https://youtu.be/bbb222CCC33"
    m1 = DownloadTask(url=url1, task_id="m1", state=TaskState.DOWNLOADING)
    m1.title = "V1"
    m2 = DownloadTask(url=url2, task_id="m2", state=TaskState.DOWNLOADING)
    m2.title = "V2"
    win.task_manager.add_task(m1, auto_start=False)
    win.task_manager.add_task(m2, auto_start=False)
    bid = win.task_manager.create_batch(
        ["m1", "m2"], title="PL",
        source_url="https://www.youtube.com/playlist?list=PLGPghxyurUFI",
        kind=kind, platform="YOUTUBE",
        entries=entries if entries is not None else [
            {"title": "V1", "url": url1, "duration": 60},
            {"title": "V2", "url": url2, "duration": 60},
        ],
        expanded={}, selected=[],
    )
    return win.task_manager.get_batch(bid), m1, m2


class TestPromptFailover:
    def test_fail_event_flips_member(self, win, qapp) -> None:
        from minint.ui.task_card_console import seed_batch_card

        batch, m1, m2 = _batch(win)
        seed_batch_card(win.console, batch, [m1, m2])
        qapp.processEvents()
        win._render_concise(_log_fail_event("dl_task_m1"), False, True)
        qapp.processEvents()
        assert m1.state == TaskState.FAILED
        assert m1.error_code == "bot check"
        assert m2.state == TaskState.DOWNLOADING
        text = "\n".join(win.console.text_lines())
        assert "bot check" in text

    def test_single_fail_flips(self, win, qapp) -> None:
        from minint.ui.task_card_console import seed_task_card

        t = DownloadTask(url="https://youtu.be/aaa111BBB22", task_id="t1",
                         state=TaskState.DOWNLOADING)
        t.title = "V"
        win.task_manager.add_task(t, auto_start=False)
        seed_task_card(win.console, t)
        qapp.processEvents()
        win._render_concise(_log_fail_event("dl_task_t1", "network error"),
                            False, True)
        qapp.processEvents()
        assert t.state == TaskState.FAILED
        assert "network error" in "\n".join(win.console.text_lines())


class TestImmediateFailEvent:
    def test_member_slot_and_code(self, monkeypatch) -> None:
        import minint.pipeline.target_downloader.error as err_mod

        seen = []
        monkeypatch.setattr(
            err_mod.raw_log, "raw", lambda tag, ev, **k: seen.append((ev, k)))
        ctx = SimpleNamespace(
            member_map={"https://youtu.be/aaa111BBB22": "m1"},
            current_url="https://youtu.be/aaa111BBB22",
        )
        failed = []
        err_mod._emit_error_log(
            ctx, "https://youtu.be/aaa111BBB22",
            "Sign in to confirm you're not a bot", failed)
        assert len(failed) == 1
        assert seen, "member귀속 FAIL 틱이 발행되어야 한다"
        ev, kw = seen[-1]
        assert kw.get("component_id") == "dl_task_m1"
        assert ev.error_code == "bot check"

    def test_epoch_fallback_stays_quiet(self, monkeypatch) -> None:
        import minint.pipeline.target_downloader.error as err_mod

        seen = []
        monkeypatch.setattr(
            err_mod.raw_log, "raw", lambda tag, ev, **k: seen.append((ev, k)))
        ctx = SimpleNamespace(member_map={}, current_url="")
        failed = []
        err_mod._emit_error_log(ctx, "https://youtu.be/x", "boom", failed)
        assert len(failed) == 1
        assert seen == []


class TestAutoRepass:
    def _failed_batch(self, win, qapp):
        from minint.ui.task_card_console import seed_batch_card

        batch, m1, m2 = _batch(win)
        m1.state = TaskState.FAILED
        m1.error_code = "bot check"
        m1.error_msg = "bot blocked"
        m2.state = TaskState.FINISHED
        seed_batch_card(win.console, batch, [m1, m2])
        qapp.processEvents()
        return batch, m1, m2

    def test_schedule_sets_wait(self, win, qapp) -> None:
        batch, m1, m2 = self._failed_batch(win, qapp)
        coord = win.download_coord
        scheduled = coord._schedule_retry_waits([m1, m2])
        from minint.ui.task_card_batch import _batch_bar

        assert scheduled == {batch.batch_id}
        assert batch.retry_wait_until > 0
        # [U-4c3] 배치 대기는 warn 펄스로만 — 카운트다운 텍스트 없음.
        assert "retry in" not in "\n".join(win.console.text_lines())
        # [U-4] empty 트랙도 '━' (형태 1종·색 2종) — 대기는 글리프가 아니라
        # role("warn") + pulse_step(남은 초)으로만 말한다.
        _frac, _role, _head, _pulse = _batch_bar(batch, [m1, m2])
        assert _role == "warn", (_role, _pulse)
        assert _pulse is not None, (_role, _pulse)

    def test_terminal_code_not_scheduled(self, win, qapp) -> None:
        batch, m1, m2 = self._failed_batch(win, qapp)
        m1.error_code = "unavailable"
        coord = win.download_coord
        assert coord._schedule_retry_waits([m1, m2]) == set()
        assert batch.retry_wait_until == 0.0

    def test_budget_exhausted_not_scheduled(self, win, qapp) -> None:
        batch, m1, m2 = self._failed_batch(win, qapp)
        batch.retry_pass = 2
        coord = win.download_coord
        assert coord._schedule_retry_waits([m1, m2]) == set()

    def test_fire_respawns_failed_only(self, win, qapp, monkeypatch) -> None:
        batch, m1, m2 = self._failed_batch(win, qapp)
        coord = win.download_coord
        coord._schedule_retry_waits([m1, m2])
        started = []
        monkeypatch.setattr(
            coord, "_start_download",
            lambda targets, v, a: started.append(list(targets)))
        coord._fire_retry(batch.batch_id)
        qapp.processEvents()
        assert started == [[m1.url]]
        assert batch.retry_pass == 1
        assert batch.retry_wait_until == 0.0

    def test_manual_cut_cancels_wait(self, win, qapp) -> None:
        batch, m1, m2 = self._failed_batch(win, qapp)
        coord = win.download_coord
        coord._schedule_retry_waits([m1, m2])
        assert batch.retry_wait_until > 0
        coord._cancel_retry_waits(batch.batch_id)
        assert batch.retry_wait_until == 0.0

    def test_countdown_and_retrying_colors(self) -> None:
        import time as _time

        from minint.core.task_model import BatchGroup
        from minint.ui.log_console import _role_color
        from minint.ui.task_card_batch import batch_card_spans, render_batch_card

        b = BatchGroup(
            title="PL", kind="playlist", platform="YOUTUBE",
            entries=[{"title": "V", "url": "https://youtu.be/aaa111BBB22"}],
        )
        m = DownloadTask(url="https://youtu.be/aaa111BBB22", task_id="m1",
                         state=TaskState.FAILED)
        m.error_code = "bot check"
        b.retry_wait_until = _time.monotonic() + 15.0
        from minint.ui.task_card_batch import _batch_bar
        _frac, role, _head, pulse = _batch_bar(b, [m])
        assert pulse is not None  # 카운트다운 대신 warn 펄스
        assert role == "warn"
        assert _role_color(role).lower() == "#e0af68"
        m.state = TaskState.DOWNLOADING
        m.progress_pct = 10.0
        b.retry_wait_until = 0.0
        b.retry_pass = 1
        _frac, role, head, pulse = _batch_bar(b, [m])
        assert pulse is None and head is True
        assert role == "warn"
        lines = render_batch_card(b, [m])
        spans = batch_card_spans(b, [m])
        for line, sp in zip(lines, spans):
            assert "".join(t for t, _ in sp) == line
