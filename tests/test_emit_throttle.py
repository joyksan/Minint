"""E-2 발행 스로틀 — VOD 틱 1Hz + 동내용 억제 (ingestion은 매 콜백).

DoD: 10초 분석 틱 ≤12줄 + 5동시 DL 10초 스팸 상한 실측 (아래 계측 테스트).
"""
from types import SimpleNamespace


def _ctx(**kw):
    base = {
        "state": {"canceled": False, "skip": False},
        "cfg": {"download_path": "/tmp"},
        "current_url": "https://youtu.be/abcDEFghijk",
        "current_item": None,
        "current_file": None,
        "total_count": 1,
        "current_idx": 1,
        "_meta_logged": False,
        "_last_tick_t": 0.0,
        "_last_tick_sig": None,
        "_last_pct": 0.0,
        "_prev_bytes": (0.0, 0.0),
        "_prev_file": None,
        "speed_win": SimpleNamespace(
            add=lambda n: None, speed=lambda: 0.0, reset=lambda: None),
    }
    base.update(kw)
    return SimpleNamespace(**base)


def _capture(monkeypatch, pe):
    seen = []
    monkeypatch.setattr(
        pe.raw_log, "raw", lambda tag, ev, **kw: seen.append((ev, kw)))
    return seen


def test_emit_cadence_1hz(monkeypatch):
    """10Hz hook → 게이지 발행 ≈1Hz (슬롯당 3초에 3~4회)."""
    import minint.pipeline.progress_emitter_service as pe

    clock = iter([100.0 + i * 0.1 for i in range(40)])
    monkeypatch.setattr(pe.time, "monotonic", lambda: next(clock))
    seen = _capture(monkeypatch, pe)
    ctx = _ctx()
    for i in range(30):
        pe.emit_progress_tick(ctx, {
            "filename": "/tmp/v.mp4",
            "downloaded_bytes": float(i * 10), "total_bytes": 1000.0,
        })
    gauges = [ev for ev, _k in seen if getattr(ev, "pct", None) is not None]
    assert 2 <= len(gauges) <= 5, f"cadence 붕괴: {len(gauges)}"


def test_same_content_coalesces(monkeypatch):
    """표시 동일 연속 틱은 1회로 — 하트비트도 함께 억제."""
    import minint.pipeline.progress_emitter_service as pe

    clock = iter([200.0 + i for i in range(6)])
    monkeypatch.setattr(pe.time, "monotonic", lambda: next(clock))
    seen = _capture(monkeypatch, pe)
    ctx = _ctx()
    d = {"filename": "/tmp/v.mp4",
         "downloaded_bytes": 50.0, "total_bytes": 100.0}
    for _ in range(3):
        pe.emit_progress_tick(ctx, dict(d))
    gauges = [ev for ev, _k in seen if getattr(ev, "pct", None) is not None]
    beats = [ev for ev, _k in seen
             if ev == "progress_tick" or str(getattr(ev, "msg", "")) == "progress_tick"]
    assert len(gauges) == 1, f"중복 발행: {len(gauges)}"
    assert len(beats) == 1, "하트비트가 게이트를 우회했다"


def test_ingestion_survives_gate(monkeypatch):
    """억제된 틱도 속도창·최종pct는 갱신 — 다음 발행이 신선하다."""
    import minint.pipeline.progress_emitter_service as pe

    monkeypatch.setattr(pe.time, "monotonic", lambda: 300.0)
    _capture(monkeypatch, pe)
    ctx = _ctx()
    added = []
    ctx.speed_win = SimpleNamespace(
        add=lambda n: added.append(n), speed=lambda: 0.0,
        reset=lambda: None)
    pe.emit_progress_tick(ctx, {"downloaded_bytes": 10.0, "total_bytes": 100.0})
    # 0초 경과 + 동내용이면 억제되지만 ingestion은 돈다.
    assert added == [10.0]
    assert ctx._last_pct == 10.0


def test_five_parallel_ten_second_cap(monkeypatch):
    """개정 DoD 실측: 5동시 DL × 10Hz × 10s = 500 hook → 게이지 ≤60."""
    import minint.pipeline.progress_emitter_service as pe

    ticks = [i * 0.1 for i in range(101)]
    it = iter(ticks)
    monkeypatch.setattr(pe.time, "monotonic", lambda: next(it, ticks[-1]))
    seen = _capture(monkeypatch, pe)
    ctxs = [_ctx() for _ in range(5)]
    for step in range(101):
        for c, ctx in enumerate(ctxs):
            pe.emit_progress_tick(ctx, {
                "filename": f"/tmp/v{c}.mp4",
                "downloaded_bytes": float(step * 10), "total_bytes": 10000.0,
            })
    gauges = [ev for ev, _k in seen if getattr(ev, "pct", None) is not None]
    beats = [ev for ev, _k in seen
             if ev == "progress_tick" or str(getattr(ev, "msg", "")) == "progress_tick"]
    # 슬롯당 10s에 11회(0s~10s) → 55 + 여유 5. 구 10Hz면 500+500.
    assert len(gauges) <= 60, f"스팸 상한 초과: {len(gauges)}"
    assert len(beats) == len(gauges), "하트비트/게이지 1:1 붕괴"
