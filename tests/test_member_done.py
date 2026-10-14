"""멤버 DONE 생방송 — 항목 성공 즉시 FINISHED, 카드 [n/N] 전진."""

from types import SimpleNamespace

import pytest

from minint.core.task_model import DownloadTask, TaskState
from minint.ui.main_window import MainWindow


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


def _batch_env(win):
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
        kind="playlist", platform="YOUTUBE",
        entries=[
            {"title": "V1", "url": url1, "duration": 60},
            {"title": "V2", "url": url2, "duration": 60},
        ],
        expanded={}, selected=[],
    )
    return win.task_manager.get_batch(bid), m1, m2


class TestEmitMemberDone:
    def test_member_slot_only(self, monkeypatch) -> None:
        from minint.pipeline import progress_emitter_service as pe

        seen = []
        monkeypatch.setattr(
            pe.raw_log, "raw", lambda tag, ev, **k: seen.append((ev, k)))
        ctx = SimpleNamespace(
            member_map={"https://youtu.be/aaa111BBB22": "m1"},
            current_url="https://youtu.be/aaa111BBB22",
            task_id="", cfg={},
            _pp_last_file=None, _last_finished_path="/tmp/v.mkv",
        )
        pe.emit_member_done(ctx, "https://youtu.be/aaa111BBB22")
        assert len(seen) == 1
        ev, kw = seen[0]
        assert kw.get("component_id") == "dl_task_m1"
        assert kw.get("is_progress") is False
        assert ev.status == "DONE"
        assert ev.media_ref == "/tmp/v.mkv"

    def test_epoch_fallback_quiet(self, monkeypatch) -> None:
        from minint.pipeline import progress_emitter_service as pe

        seen = []
        monkeypatch.setattr(
            pe.raw_log, "raw", lambda tag, ev, **k: seen.append((ev, k)))
        ctx = SimpleNamespace(
            member_map={}, current_url="", task_id="", cfg={})
        pe.emit_member_done(ctx, "https://youtu.be/x")
        assert seen == []


class TestDoneAbsorb:
    def test_done_flips_and_advances(self, win, qapp) -> None:
        from minint.foundation.diagnostics.log_event import LogEvent
        from minint.ui.task_card_console import seed_batch_card
        from minint.ui.task_card_batch import _batch_progress

        batch, m1, m2 = _batch_env(win)
        seed_batch_card(win.console, batch, [m1, m2])
        qapp.processEvents()
        pos, *_ = _batch_progress(
            batch, win.task_manager.batch_members(batch.batch_id))
        assert pos == 1
        ev = LogEvent(stage="DL", status="DONE", scope="YT", msg="done",
                      is_progress=False, component_id="dl_task_m1")
        assert win._render_concise(ev, False, False) is None
        qapp.processEvents()
        assert m1.state == TaskState.FINISHED
        assert m1.progress_pct == 100.0
        assert m2.state == TaskState.DOWNLOADING
        pos, total, cur, succ, *_ = _batch_progress(
            batch, win.task_manager.batch_members(batch.batch_id))
        assert (pos, total, succ) == (2, 2, 1)
        assert cur == "V2"
        assert "[2/2]" in "\n".join(win.console.text_lines())
