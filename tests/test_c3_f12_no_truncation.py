"""C3: F12 무절단 감사 회귀 계약.

55자 절단은 TUI 렌더 한정 — msg/detail이 F12·파일에 절단 없이 들어가야 한다.
- finalizer 개별 실패: TUI=summary, F12 detail=원문 (원문 증발 회귀 방지).
- emit_error_standard 긴 원인: msg 55자 절단 시 detail에 원문 보존.
"""

from types import SimpleNamespace

from minint.foundation.diagnostics import raw_log_handler as raw_log_mod
from minint.foundation.diagnostics.error_log_handler import AnalysisError, ErrorCode
from minint.foundation.diagnostics.log_emitter_service import emit_error_standard
from minint.pipeline import finalizer_handler


def _ctx():
    return SimpleNamespace(
        state={"canceled": False, "skip": False},
        live_partially_saved=False,
        cfg={"download_path": "/tmp"},
        current_url="https://youtu.be/abcDEFghijk",
        finished_all=SimpleNamespace(emit=lambda *a: None),
        _errors=[],
    )


def test_finalizer_preserves_detail_in_single_emit(monkeypatch):
    """finalizer 개별 실패 1건 — TUI summary + F12 detail 원문."""
    calls = []
    monkeypatch.setattr(
        raw_log_mod, "raw", lambda tag, ev, **kw: calls.append((tag, ev, kw))
    )
    raw_detail = "ERROR: [youtube] abc123: HTTP Error 404: Not Found (60자 초과 원문)"
    reason = AnalysisError(ErrorCode.NOT_FOUND, raw_detail)
    ctx = _ctx()
    finalizer_handler.finalize(
        ctx, 1, [("https://youtu.be/abcDEFghijk", reason)], 0, notify=False
    )
    fails = [c for c in calls if getattr(c[1], "status", "") == "FAIL"
             and getattr(c[1], "msg", "") == reason.code.value
             and c[2].get("to_tui") is False]
    assert len(fails) == 1
    evt = fails[0][1]
    assert evt.msg == reason.code.value
    assert evt.detail == raw_detail
    assert raw_detail not in evt.msg or len(raw_detail) <= 55


def test_emit_error_standard_long_cause_preserved_in_detail():
    """긴 원인 200자 — TUI msg 55자 내, F12 detail에 원문 전체."""
    long_cause = "E" * 200
    evt = emit_error_standard("DL", "YT", long_cause, "")
    assert len(evt.msg) <= 55
    assert evt.detail == long_cause
    assert (evt.msg + evt.detail).find(long_cause) >= 0
