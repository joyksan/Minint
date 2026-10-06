"""A9: to_tui 명시 최소화 — 브리지는 evt 속성대로 자동 판정에 맡긴다."""

from minint.core.diagnostics.log_event import LogEvent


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
