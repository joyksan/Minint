"""배치 기동 실행 제외 — live·unreachable는 목록 유지, 실행만 제외."""
from unittest.mock import patch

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


def _batch(win, entries):
    tm = win.task_manager
    bid = tm.create_batch(
        [], title="mix", source_url="https://www.youtube.com/playlist?list=x",
        kind="playlist", platform="YOUTUBE", entries=entries,
        expanded={}, selected=[])
    return tm.get_batch(bid)


def test_start_drops_flagged_members(qapp, monkeypatch):
    win = _win(qapp)
    try:
        batch = _batch(win, [
            {"title": "a", "url": "https://youtu.be/aaa111BBB22"},
            {"title": "b", "url": "https://youtu.be/bbb222CCC33"},
            {"title": "L", "url": "https://youtu.be/lll111BBB22",
             "live_state": "live"},
            {"title": "D", "url": "https://youtu.be/ddd111BBB22",
             "unreachable": True},
            {"title": "U", "url": "https://youtu.be/uuu111BBB22",
             "live_state": "upcoming"},
        ])
        started = []
        toggled = []
        monkeypatch.setattr(
            MainWindow, "_start_download",
            lambda self, t, v, a: started.append(list(t)))
        monkeypatch.setattr(
            MainWindow, "toggle_download", lambda self: toggled.append(1))
        win._on_batch_action("start", batch.batch_id)
        raw_mod.flush(timeout=2.0)
        qapp.processEvents()
        assert len(started) == 1
        assert sorted(started[0]) == [
            "https://youtu.be/aaa111BBB22", "https://youtu.be/bbb222CCC33"]
        assert toggled == []
        text = "\n".join(win.console.text_lines())
        assert "live 1 excluded" in text
        assert "1 unreachable" in text
        assert "upcoming 1 excluded" in text
    finally:
        _close_win(qapp, win)


def test_start_all_excluded_never_toggles(qapp, monkeypatch):
    win = _win(qapp)
    try:
        batch = _batch(win, [
            {"title": "L", "url": "https://youtu.be/lll111BBB22",
             "live_state": "live"},
        ])
        started = []
        toggled = []
        monkeypatch.setattr(
            MainWindow, "_start_download",
            lambda self, t, v, a: started.append(list(t)))
        monkeypatch.setattr(
            MainWindow, "toggle_download", lambda self: toggled.append(1))
        win._on_batch_action("start", batch.batch_id)
        raw_mod.flush(timeout=2.0)
        qapp.processEvents()
        assert started == []
        assert toggled == []
        assert "live 1 excluded" in "\n".join(win.console.text_lines())
    finally:
        _close_win(qapp, win)


def test_start_unflagged_batch_unchanged(qapp, monkeypatch):
    win = _win(qapp)
    try:
        batch = _batch(win, [
            {"title": "a", "url": "https://youtu.be/aaa111BBB22"},
        ])
        started = []
        monkeypatch.setattr(
            MainWindow, "_start_download",
            lambda self, t, v, a: started.append(list(t)))
        win._on_batch_action("start", batch.batch_id)
        raw_mod.flush(timeout=2.0)
        qapp.processEvents()
        assert started == [["https://youtu.be/aaa111BBB22"]]
        assert "excluded" not in "\n".join(win.console.text_lines())
    finally:
        _close_win(qapp, win)


def test_start_drops_ended(qapp, monkeypatch):
    from minint.ui.main_window import MainWindow

    win = _win(qapp)
    try:
        batch = _batch(win, [
            {"title": "a", "url": "https://youtu.be/aaa111BBB22"},
            {"title": "E", "url": "https://chzzk.naver.com/live/closed1",
             "live_state": "ended", "unreachable": True},
        ])
        started = []
        monkeypatch.setattr(
            MainWindow, "_start_download",
            lambda self, t, v, a: started.append(list(t)))
        win._on_batch_action("start", batch.batch_id)
        raw_mod.flush(timeout=2.0)
        qapp.processEvents()
        assert started == [["https://youtu.be/aaa111BBB22"]]
        assert "ended 1 excluded" in "\n".join(win.console.text_lines())
    finally:
        _close_win(qapp, win)
