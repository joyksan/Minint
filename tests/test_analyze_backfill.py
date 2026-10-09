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
