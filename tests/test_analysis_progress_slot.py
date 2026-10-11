"""S5 — analyzing enrich (n/N) 단일 슬롯 + 종료 시 제거."""
from types import SimpleNamespace


def _worker():
    from minint.workers import analyzer as mod

    w = mod.AnalyzeWorker.__new__(mod.AnalyzeWorker)
    w._canceled = False
    w.isInterruptionRequested = lambda: False
    w.activity = SimpleNamespace(emit=lambda: None)
    w._probe_one_duration = lambda ref: ref.update({"duration": 60})
    w._expand_one_playlist = lambda ref: []
    return w, mod


def test_enrich_ticks_share_single_slot():
    """(0/N)~(N/N) 전 틱이 같은 component + is_progress."""
    from unittest.mock import patch

    w, _mod = _worker()
    entries = [
        {"title": "V1", "url": "https://youtu.be/aaa111BBB22"},
        {"title": "V2", "url": "https://youtu.be/bbb222CCC33"},
        {"title": "V3", "url": "https://youtu.be/ccc333DDD44"},
    ]
    seen: list = []
    import minint.core.diagnostics.raw_log_handler as raw_mod

    with patch.object(
        raw_mod, "raw", lambda tag, ev, **k: seen.append((ev.msg, k))
    ):
        w._enrich_entries(entries)
    assert len(seen) == 4, seen
    assert {m for m, _ in seen} == {
        "analyzing... (0/3)",
        "analyzing... (1/3)",
        "analyzing... (2/3)",
        "analyzing... (3/3)",
    }
    assert all(
        k.get("component_id") == "analysis-progress"
        and k.get("is_progress") is True
        for _, k in seen
    )


def test_clear_removes_progress_slot():
    """종료 정리는 analysis-progress 컴포넌트를 제거한다."""
    from minint.ui.main_window import MainWindow

    removed: list = []
    fake = SimpleNamespace(
        console=SimpleNamespace(
            remove_component=lambda cid: removed.append(cid)
        )
    )
    MainWindow._clear_analysis_progress_slot(fake)
    assert removed == ["analysis-progress"]
