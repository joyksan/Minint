"""T-3 TXT enrich 드라이버 — 조립·파라미터·인도·가드·취소."""
from unittest.mock import patch

from minint.ui.input_surface import _txt_pseudo_entries
from minint.ui.main_window import MainWindow


def test_pseudo_entries_mark_kinds():
    entries = _txt_pseudo_entries([
        "https://www.youtube.com/watch?v=abc12345678",
        "https://www.youtube.com/playlist?list=PLxyz",
        "  ",
        "https://youtu.be/short9876543",
    ])
    assert len(entries) == 3
    by_url = {e["url"]: e for e in entries}
    assert by_url["https://www.youtube.com/watch?v=abc12345678"]["ie_key"] == "Youtube"
    assert by_url["https://www.youtube.com/watch?v=abc12345678"]["kind"] == "video"
    pl = by_url["https://www.youtube.com/playlist?list=PLxyz"]
    assert pl["ie_key"] == "YoutubeTab"
    assert pl["kind"] == "Playlist"
    # 제목 공란 유지 — tick_title 백필이 실측 제목을 채운다.
    assert all(e["title"] == "" for e in entries)
    assert all(e["duration"] is None for e in entries)


def test_enrich_slot_and_verb_params():
    """슬롯·동사 파라미터 — 기본값은 분석 경로와 동일."""
    from minint.workers import analyzer as mod

    w = mod.AnalyzeWorker.__new__(mod.AnalyzeWorker)
    w._canceled = False
    w.isInterruptionRequested = lambda: False
    w.activity = None
    w._probe_one_duration = lambda ref: ref.update(
        {"duration": 60, "live_state": "over"})
    w._expand_one_playlist = lambda ref: []
    entries = [{"title": "", "url": "https://youtu.be/aaa111BBB22"}]
    seen = []
    import minint.foundation.diagnostics.raw_log_handler as raw_mod

    with patch.object(
        raw_mod, "raw", lambda *a, **k: seen.append((a, k))
    ):
        out = w._enrich_entries(
            entries, slot_id="txt-progress#bid1", verb="loading...")
    assert out == {}
    assert [a[1].msg for a, _k in seen] == [
        "loading... · (0/1)", "loading... · (1/1)"]
    assert all(k.get("component_id") == "txt-progress#bid1"
               for _, k in seen)


def _fake_enrich(monkeypatch):
    import minint.workers.analyzer as aw

    def fake_extract(url, opts):
        if "list=" in url:
            return {"entries": [
                {"title": "m1", "duration": 30, "url": "https://youtu.be/m1111111111"}]}
        if "live" in url:
            return {"duration": None, "live_status": "is_live"}
        return {"duration": 60}

    monkeypatch.setattr(aw.ytdlp_runner, "extract_info", fake_extract)


def test_driver_run_emits_finished(monkeypatch):
    """드라이버 run() 동기 실행 — 인도 페이로드에 채워진 entries."""
    from minint.workers.txt_enrich import TxtEnrichWorker, txt_slot_id

    _fake_enrich(monkeypatch)
    entries = _txt_pseudo_entries([
        "https://www.youtube.com/watch?v=abc12345678",
        "https://www.youtube.com/playlist?list=PLxyz",
    ])
    got = []
    w = TxtEnrichWorker("bid9", entries, {})
    w.finished_enrich.connect(lambda b, e, x: got.append((b, e, x)))
    assert txt_slot_id("bid9") == "txt-progress#bid9"
    w.run()
    assert len(got) == 1
    bid, out_entries, expanded = got[0]
    assert bid == "bid9"
    by_url = {e["url"]: e for e in out_entries}
    assert by_url["https://www.youtube.com/watch?v=abc12345678"]["duration"] == 60
    assert "https://www.youtube.com/playlist?list=PLxyz" in expanded
    w.deleteLater()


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
        w._stop_all_txt_enrich()
        w._on_destroyed_unsubscribe()
        w.hide()
        w.deleteLater()
    finally:
        qapp.processEvents()


def _txt_batch(win, urls):
    tm = win.task_manager
    bid = tm.create_batch(
        [], title="f.txt", source_url="/tmp/f.txt", kind="txt",
        platform="YOUTUBE", entries=_txt_pseudo_entries(urls),
        expanded={}, selected=[])
    return tm.get_batch(bid)


def test_start_enrich_applies_and_refreshes(qapp, monkeypatch):
    """기동→완료: entries 교체 + 카드 refresh + 슬롯 정리."""
    import time as _time

    from minint.foundation.diagnostics import raw_log_handler as raw_mod

    _fake_enrich(monkeypatch)
    win = _win(qapp)
    try:
        from minint.ui.task_card_console import seed_batch_card

        batch = _txt_batch(win, ["https://www.youtube.com/watch?v=abc12345678"])
        seed_batch_card(win.console, batch, [])
        qapp.processEvents()
        win._start_txt_enrich(batch.batch_id)
        deadline = _time.monotonic() + 10.0
        while (not batch.entries[0].get("duration")
               and _time.monotonic() < deadline):
            qapp.processEvents()
            _time.sleep(0.05)
        raw_mod.flush(timeout=2.0)
        qapp.processEvents()
        assert batch.entries[0].get("duration") == 60
        assert batch.batch_id not in win._txt_enrich_active
        text = "\n".join(win.console.text_lines())
        assert "1m" in text or "60" in text or "f.txt" in text
    finally:
        _close_win(qapp, win)


def test_guard_drops_inactive_txt_slot(qapp):
    from minint.foundation.diagnostics import raw_log_handler as raw_mod
    from minint.foundation.diagnostics.log_event import LogEvent

    win = _win(qapp)
    try:
        raw_mod.flush(timeout=2.0)
        qapp.processEvents()
        before = win.console.view.model().rowCount()
        win._render_concise(
            LogEvent(stage="ANAL", status="RUN", scope="YT",
                     msg="loading... · (1/2)",
                     component_id="txt-progress#gone", is_progress=True),
            False, False)
        qapp.processEvents()
        assert win.console.view.model().rowCount() == before
    finally:
        _close_win(qapp, win)


def test_abort_stops_driver(qapp, monkeypatch):
    """[x] 파기 시 드라이버 중단 + 배치 제거."""
    win = _win(qapp)
    try:
        batch = _txt_batch(win, ["https://www.youtube.com/watch?v=abc12345678"])
        stopped = []

        class _W:
            def stop(self):
                stopped.append(1)

        win._txt_enrichers[batch.batch_id] = _W()
        win._txt_enrich_active.add(batch.batch_id)
        win._on_batch_action("abort", batch.batch_id)
        qapp.processEvents()
        assert stopped == [1]
        assert win.task_manager.get_batch(batch.batch_id) is None
        assert batch.batch_id not in win._txt_enrich_active
    finally:
        _close_win(qapp, win)


def test_pseudo_marks_chzzk_clip():
    from minint.ui.input_surface import _txt_pseudo_entries

    entries = _txt_pseudo_entries([
        "https://chzzk.naver.com/clips/abc123",
        "https://chzzk.naver.com/video/12345678",
        "https://www.youtube.com/watch?v=abc12345678",
    ])
    by_url = {e["url"]: e for e in entries}
    assert by_url["https://chzzk.naver.com/clips/abc123"]["kind"] == "clip"
    assert by_url["https://chzzk.naver.com/video/12345678"]["kind"] == "video"
    assert by_url["https://www.youtube.com/watch?v=abc12345678"]["kind"] == "video"


def test_driver_skips_chzzk_rows(monkeypatch):
    """chzzk행은 enrich 우회 — 껍데기 유지·probe 0회."""
    import minint.workers.analyzer as aw

    calls = []
    monkeypatch.setattr(
        aw.ytdlp_runner, "extract_info",
        lambda url, opts: calls.append(url) or {"duration": 60})
    from minint.ui.input_surface import _txt_pseudo_entries
    from minint.workers.txt_enrich import TxtEnrichWorker, is_chzzk_row

    assert is_chzzk_row("https://chzzk.naver.com/video/12345678") is True
    assert is_chzzk_row("https://www.youtube.com/watch?v=abc12345678") is False
    entries = _txt_pseudo_entries([
        "https://chzzk.naver.com/video/12345678",
        "https://www.youtube.com/watch?v=abc12345678",
    ])
    driven = [e for e in entries if not is_chzzk_row(e["url"])]
    got = []
    w = TxtEnrichWorker("b", driven, {})
    w.finished_enrich.connect(lambda b, e, x: got.append((b, e, x)))
    w.run()
    assert calls == ["https://www.youtube.com/watch?v=abc12345678"]
    assert entries[0].get("duration") is None
    assert entries[1].get("duration") == 60
    w.deleteLater()


def test_entry_clip_role():
    from minint.core.media import format_entry_table

    _, _, spans = format_entry_table(
        [{"title": "c", "kind": "clip",
          "url": "https://chzzk.naver.com/clips/abc123"}],
        checked={0}, focus=0)
    flat = [(t, r) for line in spans for (t, r) in (line or [])]
    assert any(r == "kind_shorts" for _, r in flat)


def test_driver_resolves_chzzk_lives(monkeypatch):
    """T-18: live-detail 분기 — OPEN은 live, CLOSE는 제목+ended+unreachable."""
    import minint.sites.chzzk_api as chz
    from minint.workers.txt_enrich import TxtEnrichWorker

    def fake_live_api(url):
        if "open" in url:
            return {"title": "생방중", "live_status": "PROGRESS",
                    "formats": [{"id": "x"}]}
        if "closed" in url:
            return {"title": "엘든링 포기 안합니다.", "live_status": "CLOSE",
                    "formats": []}
        raise RuntimeError("api down")

    monkeypatch.setattr(chz, "analyze_chzzk_live_api", fake_live_api)
    entries = [
        {"title": "", "url": "https://chzzk.naver.com/live/open1234567890abcdef12",
         "kind": "video", "duration": None},
        {"title": "", "url": "https://chzzk.naver.com/live/closed4567890123456789012",
         "kind": "video", "duration": None},
        {"title": "", "url": "https://chzzk.naver.com/live/apifail7890123456789012",
         "kind": "video", "duration": None},
    ]
    got = []
    w = TxtEnrichWorker("b", entries, {})
    w.finished_enrich.connect(lambda b, e, x: got.append((b, e, x)))
    w.run()
    assert len(got) == 1
    by_url = {e["url"]: e for e in got[0][1]}
    assert by_url["https://chzzk.naver.com/live/open1234567890abcdef12"]["live_state"] == "live"
    closed = by_url["https://chzzk.naver.com/live/closed4567890123456789012"]
    assert closed["title"] == "엘든링 포기 안합니다."
    assert closed["live_state"] == "ended"
    assert closed["unreachable"] is True
    failed = by_url["https://chzzk.naver.com/live/apifail7890123456789012"]
    assert "live_state" not in failed
    assert failed["title"] == ""
    w.deleteLater()


def test_stale_rows_selection():
    """재검사 대상행 선정 — 미검증·실패·상태변화행만."""
    from types import SimpleNamespace

    from minint.ui.enrich_controller import _stale_enrich_rows

    batch = SimpleNamespace(
        entries=[
            {"url": "https://youtu.be/done0000001", "duration": 60},
            {"url": "https://youtu.be/new000000001"},
            {"url": "https://youtu.be/dead00000001", "unreachable": True},
            {"url": "https://youtu.be/live00000001", "live_state": "live"},
            {"url": "https://youtu.be/end000000001", "live_state": "ended"},
            {"url": "https://www.youtube.com/playlist?list=PLx",
             "kind": "Playlist"},
            {"url": "https://chzzk.naver.com/video/12345678"},
            {"url": "https://chzzk.naver.com/live/abcdef1234567890abcdef12"},
        ],
        expanded={},
    )
    got = [e["url"] for e in _stale_enrich_rows(batch)]
    assert "https://youtu.be/done0000001" not in got
    assert "https://youtu.be/new000000001" in got
    assert "https://youtu.be/dead00000001" in got
    assert "https://youtu.be/live00000001" in got
    assert "https://youtu.be/end000000001" not in got
    assert "https://www.youtube.com/playlist?list=PLx" in got
    assert "https://chzzk.naver.com/video/12345678" not in got
    assert "https://chzzk.naver.com/live/abcdef1234567890abcdef12" in got


def test_retry_chains_refresh_then_restart(qapp, monkeypatch):
    """[R] = stale enrich 후 전체 재기동 (연쇄)."""
    import time as _time

    from minint.core.task_model import DownloadTask, TaskState
    from minint.ui.main_window import MainWindow

    _fake_enrich(monkeypatch)
    win = _win(qapp)
    try:
        tm = win.task_manager
        t = DownloadTask(url="https://www.youtube.com/watch?v=abc12345678",
                         state=TaskState.FINISHED)
        tm.add_task(t, auto_start=False)
        bid = tm.create_batch(
            [t.task_id], title="r", source_url="s", kind="playlist",
            platform="YOUTUBE",
            entries=[{"title": "", "url": t.url, "kind": "video",
                      "duration": None}],
            expanded={}, selected=[])
        started = []
        monkeypatch.setattr(
            MainWindow, "_start_download",
            lambda self, targets, v, a: started.append(list(targets)))
        win._on_batch_action("retry", bid)
        # stale행 있으니 즉시 기동 없이 드라이버 등록.
        assert started == []
        assert bid in win._txt_enrichers
        # 드라이버 동기 실행 → 완료 인도 → 연쇄 기동.
        worker = win._txt_enrichers[bid]
        worker.run()
        deadline = _time.monotonic() + 10.0
        while not started and _time.monotonic() < deadline:
            qapp.processEvents()
            _time.sleep(0.05)
        assert started == [["https://www.youtube.com/watch?v=abc12345678"]]
        assert bid not in win._txt_after
    finally:
        _close_win(qapp, win)


def test_retry_direct_when_nothing_stale(qapp, monkeypatch):
    """stale 없으면 즉시 전체 재기동."""
    from minint.core.task_model import DownloadTask, TaskState
    from minint.ui.main_window import MainWindow

    win = _win(qapp)
    try:
        tm = win.task_manager
        t = DownloadTask(url="https://www.youtube.com/watch?v=abc12345678",
                         state=TaskState.FINISHED)
        tm.add_task(t, auto_start=False)
        bid = tm.create_batch(
            [t.task_id], title="r", source_url="s", kind="playlist",
            platform="YOUTUBE",
            entries=[{"title": "T", "url": t.url, "kind": "video",
                      "duration": 60}],
            expanded={}, selected=[])
        started = []
        monkeypatch.setattr(
            MainWindow, "_start_download",
            lambda self, targets, v, a: started.append(list(targets)))
        win._on_batch_action("retry", bid)
        qapp.processEvents()
        assert started == [["https://www.youtube.com/watch?v=abc12345678"]]
        assert bid not in win._txt_enrichers
    finally:
        _close_win(qapp, win)
