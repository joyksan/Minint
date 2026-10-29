"""Start 배치 확장 + 고아 정리 — 원 URL 단일 호출 금지, 좀비 [P] 방지."""
import pytest

from minint.core.task_model import DownloadTask, TaskState
from minint.ui.main_window import MainWindow
from tests.support import call_view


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


PL_URL = "https://www.youtube.com/playlist?list=PLGPghxyurUFI"
VIDS = [
    "https://www.youtube.com/watch?v=jn4SrymuA7U",
    "https://www.youtube.com/watch?v=fGvPNpGOPf8",
    "https://www.youtube.com/watch?v=Y296rfHu44A",
]


def _head(win, kind="playlist", entries=True):
    bid = win.task_manager.create_batch(
        [], title="PL", source_url=PL_URL, kind=kind, platform="YOUTUBE",
        entries=(
            [{"title": f"V{i}", "url": u, "duration": 60}
             for i, u in enumerate(VIDS)] if entries else []),
        expanded={}, selected=[],
    )
    return win.task_manager.get_batch(bid)


class TestBatchForSourceUrl:
    def test_match_playlist(self, win) -> None:
        b = _head(win)
        assert call_view(win, '_batch_for_source_url', PL_URL) is b

    def test_no_match_single(self, win) -> None:
        _head(win)
        assert call_view(win, '_batch_for_source_url', VIDS[0]) is None

    def test_empty_entries_ignored(self, win) -> None:
        _head(win, entries=False)
        assert call_view(win, '_batch_for_source_url', PL_URL) is None

    def test_txt_kind_ignored(self, win) -> None:
        _head(win, kind="txt")
        assert call_view(win, '_batch_for_source_url', PL_URL) is None


class TestToggleExpands:
    def test_playlist_url_spawns_members(self, win, qapp, monkeypatch) -> None:
        _head(win)
        win.action_bar.url_input.setText(PL_URL)
        win._startup_completed = True
        monkeypatch.setattr(win, "_preflight_deps_check", lambda: True)
        monkeypatch.setattr(win.analyze_coord, "_confirmed_entry_targets",
                            lambda: None)
        spawned = {}
        monkeypatch.setattr(
            win.ctrl, "spawn_worker",
            lambda targets, cfg, *a, **k: spawned.update(
                urls=[getattr(t, "url", t) for t in targets], cfg=cfg))
        call_view(win.download_coord, 'toggle_download')
        qapp.processEvents()
        assert sorted(spawned["urls"]) == sorted(VIDS)
        assert PL_URL not in spawned["urls"]
        assert len(spawned["cfg"].get("member_map") or {}) == 3
        assert spawned["cfg"].get("batch_id")
        _mi = spawned["cfg"].get("member_info") or {}
        assert sorted(_mi) == sorted(VIDS)
        assert _mi[VIDS[0]]["title"] == "V0"
        assert _mi[VIDS[0]]["duration"] == 60

    def test_single_url_untouched(self, win, qapp, monkeypatch) -> None:
        _head(win)
        win.action_bar.url_input.setText(VIDS[0])
        win._startup_completed = True
        monkeypatch.setattr(win, "_preflight_deps_check", lambda: True)
        monkeypatch.setattr(win, "_is_url_analyzed", lambda u=None: True)
        monkeypatch.setattr(win.analyze_coord, "_confirmed_entry_targets",
                            lambda: None)
        spawned = {}
        monkeypatch.setattr(
            win.ctrl, "spawn_worker",
            lambda targets, cfg, *a, **k: spawned.update(
                urls=[getattr(t, "url", t) for t in targets], cfg=cfg))
        call_view(win.download_coord, 'toggle_download')
        qapp.processEvents()
        assert spawned["urls"] == [VIDS[0]]
        assert "member_map" not in spawned["cfg"]


class TestOrphanSweep:
    def test_stuck_downloading_aborted(self, win, qapp, monkeypatch) -> None:
        from minint.ui.task_card_console import seed_batch_card

        zombie = DownloadTask(url=VIDS[0], task_id="z1",
                              state=TaskState.DOWNLOADING)
        zombie.title = "Z"
        win.task_manager.add_task(zombie, auto_start=False)
        fresh = DownloadTask(url=VIDS[1], task_id="f1",
                             state=TaskState.QUEUED)
        fresh.title = "F"
        win.task_manager.add_task(fresh, auto_start=False)
        bid = win.task_manager.create_batch(
            ["z1", "f1"], title="B", kind="txt", platform="YT",
            entries=[{"title": "Z", "url": VIDS[0]},
                     {"title": "F", "url": VIDS[1]}],
            expanded={}, selected=[])
        seed_batch_card(win.console, win.task_manager.get_batch(bid),
                        [zombie, fresh])
        qapp.processEvents()
        monkeypatch.setattr(win.ctrl, "spawn_worker", lambda *a, **k: None)
        call_view(win.download_coord, '_start_download', [VIDS[1]], 'auto', 'auto')
        qapp.processEvents()
        assert zombie.state == TaskState.ABORTED
        assert fresh.state == TaskState.DOWNLOADING

    def test_paused_untouched(self, win, qapp, monkeypatch) -> None:
        paused = DownloadTask(url=VIDS[0], task_id="p1",
                              state=TaskState.PAUSED)
        win.task_manager.add_task(paused, auto_start=False)
        fresh = DownloadTask(url=VIDS[1], task_id="f1",
                             state=TaskState.QUEUED)
        win.task_manager.add_task(fresh, auto_start=False)
        monkeypatch.setattr(win.ctrl, "spawn_worker", lambda *a, **k: None)
        call_view(win.download_coord, '_start_download', [VIDS[1]], 'auto', 'auto')
        qapp.processEvents()
        assert paused.state == TaskState.PAUSED
