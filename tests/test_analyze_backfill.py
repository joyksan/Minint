"""backfill duration 채움 — P1 (진척 n/N · 취소 · 실패-계속)."""
import minint.workers.analyzer as aw


def _worker():
    return aw.AnalyzeWorker(
        "https://www.youtube.com/playlist?list=abc", {}, deep=False
    )


def _entries():
    return [
        {"title": "a", "duration": 100, "url": "https://u/1"},
        {"title": "b", "url": "https://u/2"},
        {"title": "c", "url": "https://u/3"},
    ]


def _patch_raw(monkeypatch, seen):
    import minint.core.diagnostics.raw_log_handler as raw_mod
    monkeypatch.setattr(
        raw_mod, "raw", lambda *a, **k: seen.append((a, k)))


def test_backfill_fills_missing_and_reports_progress(monkeypatch, qapp):
    w = _worker()
    monkeypatch.setattr(
        aw.ytdlp_runner, "extract_info", lambda url, opts: {"duration": 50})
    seen = []
    _patch_raw(monkeypatch, seen)
    out = w._backfill_entry_durations(_entries())
    assert [e.get("duration") for e in out] == [100, 50, 50]
    assert len(seen) == 2, f"진척 2건이어야: {len(seen)}"


def test_backfill_failure_keeps_unknown_and_continues(monkeypatch, qapp):
    w = _worker()

    def fake_extract(url, opts):
        if url.endswith("/2"):
            raise RuntimeError("probe down")
        return {"duration": 70}

    monkeypatch.setattr(aw.ytdlp_runner, "extract_info", fake_extract)
    _patch_raw(monkeypatch, [])
    out = w._backfill_entry_durations(_entries())
    assert [e.get("duration") for e in out] == [100, None, 70]


def test_backfill_interruption_returns_partial(monkeypatch, qapp):
    w = _worker()
    monkeypatch.setattr(
        aw.ytdlp_runner, "extract_info", lambda url, opts: {"duration": 50})
    _patch_raw(monkeypatch, [])
    w._canceled = True
    out = w._backfill_entry_durations(_entries())
    assert out[1].get("duration") is None


def test_backfill_skips_when_all_known(monkeypatch, qapp):
    w = _worker()
    calls = []
    monkeypatch.setattr(
        aw.ytdlp_runner, "extract_info",
        lambda url, opts: calls.append(url) or {"duration": 1})
    entries = [{"title": "a", "duration": 10, "url": "https://u/1"}]
    assert w._backfill_entry_durations(entries) == entries
    assert calls == []


def test_expand_nested_playlists_map_and_progress(monkeypatch, qapp):
    """P2 — YoutubeTab 전개 + expanding 진척 + total과 무관."""
    w = _worker()

    def fake_extract(url, opts):
        if "list=a" in url:
            return {"entries": [
                {"title": "v1", "duration": 10, "url": "https://u/v1"},
                {"title": "v2", "duration": 20, "url": "https://u/v2"},
            ]}
        return {"entries": [
            {"title": "w1", "duration": 30, "url": "https://u/w1"},
        ]}

    monkeypatch.setattr(aw.ytdlp_runner, "extract_info", fake_extract)
    seen = []
    import minint.core.diagnostics.raw_log_handler as raw_mod
    monkeypatch.setattr(
        raw_mod, "raw", lambda *a, **k: seen.append((a, k)))
    entries = [
        {"title": "vid", "ie_key": "Youtube", "url": "https://u/0"},
        {"title": "pl-a", "ie_key": "YoutubeTab",
         "url": "https://www.youtube.com/playlist?list=a"},
        {"title": "pl-b", "ie_key": "YoutubeTab",
         "url": "https://www.youtube.com/playlist?list=b"},
    ]
    out = w._expand_nested_playlists(entries)
    assert sorted(out) == [
        "https://www.youtube.com/playlist?list=a",
        "https://www.youtube.com/playlist?list=b",
    ]
    assert len(out["https://www.youtube.com/playlist?list=a"]) == 2
    assert len(seen) == 2, f"expanding 2건이어야: {len(seen)}"


def test_expand_failure_yields_empty_and_continues(monkeypatch, qapp):
    """P2 — 실패 플리는 빈 목록, 나머지는 전개."""
    w = _worker()

    def fake_extract(url, opts):
        if "list=a" in url:
            raise RuntimeError("flat down")
        return {"entries": [{"title": "w", "url": "https://u/w"}]}

    monkeypatch.setattr(aw.ytdlp_runner, "extract_info", fake_extract)
    entries = [
        {"title": "pl-a", "ie_key": "YoutubeTab",
         "url": "https://www.youtube.com/playlist?list=a"},
        {"title": "pl-b", "ie_key": "YoutubeTab",
         "url": "https://www.youtube.com/playlist?list=b"},
    ]
    out = w._expand_nested_playlists(entries)
    assert out["https://www.youtube.com/playlist?list=a"] == []
    assert len(out["https://www.youtube.com/playlist?list=b"]) == 1


def test_expand_interruption_breaks(monkeypatch, qapp):
    """P2 — 취소 시 즉시 중단."""
    w = _worker()
    calls = []
    monkeypatch.setattr(
        aw.ytdlp_runner, "extract_info",
        lambda url, opts: calls.append(url) or {"entries": []})
    entries = [
        {"title": f"pl-{i}", "ie_key": "YoutubeTab",
         "url": f"https://www.youtube.com/playlist?list={i}"}
        for i in range(5)
    ]
    w._canceled = True
    assert w._expand_nested_playlists(entries) == {}
    assert calls == []


def test_expand_skips_without_tabs(qapp):
    """P2 — 탭 없으면 probe 0건."""
    w = _worker()
    entries = [{"title": "v", "ie_key": "Youtube", "url": "https://u/0"}]
    assert w._expand_nested_playlists(entries) == {}


def test_backfill_emits_heartbeat_per_item(monkeypatch, qapp):
    """워치독 오탐 방지 — probe마다 activity 1회."""
    w = _worker()
    beats = []
    w.activity.connect(lambda: beats.append(1))
    monkeypatch.setattr(
        aw.ytdlp_runner, "extract_info", lambda url, opts: {"duration": 50})
    import minint.core.diagnostics.raw_log_handler as raw_mod
    monkeypatch.setattr(raw_mod, "raw", lambda *a, **k: None)
    w._backfill_entry_durations(_entries())
    assert len(beats) == 2, f"미상 2건 → heartbeat 2회여야: {len(beats)}"


def test_backfill_probe_opts_bounded(monkeypatch, qapp):
    """단일 probe 폭주 방지 — 재시도 1회."""
    w = _worker()
    seen_opts = []
    def fake_extract(url, opts):
        seen_opts.append(dict(opts))
        return {"duration": 50}
    monkeypatch.setattr(aw.ytdlp_runner, "extract_info", fake_extract)
    import minint.core.diagnostics.raw_log_handler as raw_mod
    monkeypatch.setattr(raw_mod, "raw", lambda *a, **k: None)
    w._backfill_entry_durations(_entries())
    assert seen_opts and all(
        o.get("retries") == 1 and o.get("extractor_retries") == 1
        for o in seen_opts), seen_opts


def test_probe_timeout_returns_none(monkeypatch, qapp):
    """hang probe는 벽시계로 끊고 미상 처리."""
    import threading
    import time

    w = _worker()
    started = time.perf_counter()
    monkeypatch.setattr(
        aw.ytdlp_runner, "extract_info",
        lambda url, opts: threading.Event().wait(30))
    assert w._probe_one("https://u/1", {}, secs=1) is None
    assert time.perf_counter() - started < 10, "벽시계 미동작"


def test_backfill_skips_playlist_tabs(monkeypatch, qapp):
    """P9 — YoutubeTab은 통째 probe 금지 (full 추출 폭포 방지)."""
    w = _worker()
    calls = []
    monkeypatch.setattr(
        aw.ytdlp_runner, "extract_info",
        lambda url, opts: calls.append(url) or {"duration": 50})
    import minint.core.diagnostics.raw_log_handler as raw_mod
    monkeypatch.setattr(raw_mod, "raw", lambda *a, **k: None)
    entries = [
        {"title": "pl", "ie_key": "YoutubeTab",
         "url": "https://www.youtube.com/playlist?list=x"},
        {"title": "v", "ie_key": "Youtube", "url": "https://youtu.be/v"},
    ]
    out = w._backfill_entry_durations(entries)
    assert calls == ["https://youtu.be/v"]
    assert out[0].get("duration") is None
    assert out[1].get("duration") == 50
