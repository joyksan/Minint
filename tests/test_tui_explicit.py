"""A9: to_tui 명시 최소화 — 브리지는 evt 속성대로 자동 판정에 맡긴다."""

from minint.foundation.diagnostics.log_event import LogEvent


def test_provision_bridge_does_not_force_to_tui(monkeypatch):
    """heal 브리지가 to_tui를 강제하지 않는다 (V2 과노출 해소)."""
    from minint.pipeline.target_downloader import youtube_vod as vod_mod

    calls = []
    monkeypatch.setattr(
        vod_mod.raw_log, "raw",
        lambda tag, ev, **kw: calls.append((tag, ev, kw)),
    )
    emit = vod_mod._provision_log_func()
    evt = LogEvent(stage="DEPS", status="FAIL", scope="HEAL",
                   msg="x heal failed", is_error=True)
    emit(evt)
    assert len(calls) == 1
    assert calls[0][2].get("to_tui", None) is None, (
        f"to_tui 강제 잔류: {calls[0][2]}"
    )


def test_provision_bridge_preserves_progress_flags(monkeypatch):
    """자동 판정에 맡겨도 진행 플래그는 보존된다."""
    from minint.pipeline.target_downloader import youtube_vod as vod_mod

    calls = []
    monkeypatch.setattr(
        vod_mod.raw_log, "raw",
        lambda tag, ev, **kw: calls.append((tag, ev, kw)),
    )
    emit = vod_mod._provision_log_func()
    evt = LogEvent(stage="DEPS", status="FETCH", scope="FFMP", msg="",
                   is_progress=True, component_id="deps_ffmpeg")
    emit(evt, is_progress=True, component_id="deps_ffmpeg")
    assert calls[0][1].is_progress is True
    assert calls[0][1].component_id == "deps_ffmpeg"


class _FakeConsole:
    def __init__(self):
        self.lines = []

    def append(self, line, *a, **k):
        self.lines.append(line)


class _FakeMirrorTarget:
    def __init__(self):
        from collections import deque
        self.console = _FakeConsole()
        self._full_log_buf = deque(maxlen=4096)
        self.verbose_win = None
        self._full_log_win_n = 0
        self._last_full_was_status = False


def _error_event():
    from minint.foundation.diagnostics.log_emitter_service import emit_error_standard
    return emit_error_standard("SYS", "MAIN", "update failed", "check logs (F12)")


def test_a10_action_absent_from_f12():
    """F12/파일(msg+detail)에는 자기지시문이 없다."""
    from minint.ui import log_mirror as lm

    t = _FakeMirrorTarget()
    lm.mirror_event_full(t, _error_event())
    assert len(t._full_log_buf) == 1
    assert "check logs (F12)" not in str(t._full_log_buf[0]), (
        f"F12 자기지시문 잔류: {t._full_log_buf[0]}"
    )


def test_a10_action_present_in_tui():
    """TUI에는 액션이 그대로 보인다 (표시 동일)."""
    from minint.ui import log_mirror as lm

    t = _FakeMirrorTarget()
    lm.render_concise(t, _error_event())
    assert len(t.console.lines) == 1
    assert "check logs (F12)" in t.console.lines[0], (
        f"TUI 액션 소실: {t.console.lines[0]}"
    )
    assert "update failed" in t.console.lines[0]
