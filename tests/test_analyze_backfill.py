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


def _mixed_entries():
    return [
        {"title": "a", "duration": 100, "url": "https://u/1"},
        {"title": "b", "url": "https://u/2"},
        {"title": "pl", "ie_key": "YoutubeTab",
         "url": "https://www.youtube.com/playlist?list=x"},
    ]


def test_enrich_unified_progress_and_results(monkeypatch, qapp):
    """통합 enrich — 탐침+전개 한 카운터, 결과 양쪽 반영."""
    w = _worker()

    def fake_extract(url, opts):
        if "list=" in url:
            return {"entries": [
                {"title": "v1", "duration": 10, "url": "https://u/v1"}]}
        return {"duration": 50}

    monkeypatch.setattr(aw.ytdlp_runner, "extract_info", fake_extract)
    seen = []
    _patch_raw(monkeypatch, seen)
    entries = _mixed_entries()
    out = w._enrich_entries(entries)
    assert entries[1].get("duration") == 50
    # probe 응답 자막 유무도 같이 기록 (추가 요청 없음).
    assert entries[1].get("has_subs") is False
    assert entries[1].get("has_live_chat") is False
    assert out == {"https://www.youtube.com/playlist?list=x": [
        {"title": "v1", "duration": 10, "uploader": None, "channel": None,
         "url": "https://u/v1"}]}
    msgs = [a[1].msg for a, k in seen]
    assert msgs[0] == "analyzing... (0/2)", msgs
    assert sorted(msgs[1:]) == ["analyzing... (1/2)", "analyzing... (2/2)"], msgs
    assert not any("expanding" in m for m in msgs)


def test_enrich_failure_isolated(monkeypatch, qapp):
    """한 항목 실패가 나머지를 막지 않는다."""
    w = _worker()

    def fake_extract(url, opts):
        if url.endswith("/2"):
            raise RuntimeError("probe down")
        return {"duration": 70}

    monkeypatch.setattr(aw.ytdlp_runner, "extract_info", fake_extract)
    _patch_raw(monkeypatch, [])
    entries = _entries()
    w._enrich_entries(entries)
    assert [e.get("duration") for e in entries] == [100, None, 70]


def test_enrich_cancel_stops(monkeypatch, qapp):
    """취소 시 작업 중단."""
    w = _worker()
    calls = []
    monkeypatch.setattr(
        aw.ytdlp_runner, "extract_info",
        lambda url, opts: calls.append(url) or {"duration": 50})
    _patch_raw(monkeypatch, [])
    w._canceled = True
    out = w._enrich_entries(_mixed_entries())
    assert out == {}
    assert calls == []


def test_enrich_skips_complete_entries(monkeypatch, qapp):
    """작업 없으면 probe 0건."""
    w = _worker()
    calls = []
    monkeypatch.setattr(
        aw.ytdlp_runner, "extract_info",
        lambda url, opts: calls.append(url) or {"duration": 1})
    entries = [{"title": "a", "duration": 10, "url": "https://u/1"}]
    assert w._enrich_entries(entries) == {}
    assert calls == []


def test_enrich_skips_playlist_tabs(monkeypatch, qapp):
    """P9 — 플리는 전개만, 통째 probe 금지."""
    w = _worker()
    calls = []
    monkeypatch.setattr(
        aw.ytdlp_runner, "extract_info",
        lambda url, opts: calls.append(url) or {"duration": 50})
    _patch_raw(monkeypatch, [])
    entries = [
        {"title": "pl", "ie_key": "YoutubeTab",
         "url": "https://www.youtube.com/playlist?list=x"},
    ]
    w._enrich_entries(entries)
    assert calls == ["https://www.youtube.com/playlist?list=x"]


def test_enrich_emits_heartbeat_per_item(monkeypatch, qapp):
    """워치독 오탐 방지 — 작업마다 activity 1회."""
    w = _worker()
    beats = []
    w.activity.connect(lambda: beats.append(1))
    monkeypatch.setattr(
        aw.ytdlp_runner, "extract_info", lambda url, opts: {"duration": 50})
    _patch_raw(monkeypatch, [])
    w._enrich_entries(_mixed_entries())
    # 풀 스레드 발신은 queued 전달 — 루프를 돌려 수신한다.
    qapp.processEvents()
    assert len(beats) == 2, f"작업 2건 → heartbeat 2회여야: {len(beats)}"


def test_backfill_probe_opts_bounded(monkeypatch, qapp):
    """단일 probe 폭주 방지 — 재시도 1회."""
    w = _worker()
    seen_opts = []

    def fake_extract(url, opts):
        seen_opts.append(dict(opts))
        return {"duration": 50}

    monkeypatch.setattr(aw.ytdlp_runner, "extract_info", fake_extract)
    _patch_raw(monkeypatch, [])
    w._enrich_entries(_entries())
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


def test_summarize_includes_expanded_members():
    """플리 카드는 멤버 합이 총시간."""
    from minint.workers.analyzer import _summarize_playlist_entries

    entries = [
        {"title": "pl", "ie_key": "YoutubeTab", "url": "u"},
    ]
    expanded = {"u": [
        {"title": "v1", "duration": 60, "url": "u1"},
        {"title": "v2", "duration": 120, "url": "u2"},
        {"title": "v3", "url": "u3"},
    ]}
    out = _summarize_playlist_entries(entries, expanded)
    assert out["total_duration"] == 180
    assert out["durations_known"] == 2
    assert out["durations_total"] == 3
    assert _summarize_playlist_entries(entries)["total_duration"] is None


def test_enrich_canceled_before_start_emits_nothing(monkeypatch, qapp):
    """좀비 침묵 — 시작 전 취소면 (0/N)도 없다."""
    w = _worker()
    monkeypatch.setattr(
        aw.ytdlp_runner, "extract_info",
        lambda url, opts: {"duration": 50})
    seen = []
    _patch_raw(monkeypatch, seen)
    w._canceled = True
    assert w._enrich_entries(_mixed_entries()) == {}
    assert seen == [], [a for a, _k in seen]


def test_enrich_midflight_cancel_stays_silent(monkeypatch, qapp):
    """좀비 침묵 — 연타 취소 후 완료되는 비행 중 작업은 틱을 내지 않는다.

    재현: 1번 job이 끝나는 순간 취소가 들어오면, 옛 워커의 늦은 틱이
    새 세션 줄에 끼어 상태 블록을 옛 위치에 고착시켰다.
    """
    w = _worker()

    def fake_extract(url, opts):
        w._canceled = True  # job 수행 중 ESC 연타
        return {"duration": 50}

    monkeypatch.setattr(aw.ytdlp_runner, "extract_info", fake_extract)
    seen = []
    _patch_raw(monkeypatch, seen)
    w._enrich_entries(_mixed_entries())
    ticks = [a[1].msg for a, _k in seen
             if isinstance(a[1].msg, str) and a[1].msg.startswith("analyzing")]
    assert ticks == ["analyzing... (0/2)"], ticks
