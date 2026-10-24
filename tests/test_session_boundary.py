"""A5: 세션 경계·종료 정리 — 파일 + 버스(audit_only) 병행."""

import types


def test_session_begin_marks_both_channels(monkeypatch):
    """기동 시작이 파일 경계 + F12 추적에 남는다."""
    import minint.ui.window_lifecycle as mw

    hist, raw = [], []
    monkeypatch.setattr(
        mw.log_history, "session_begin", lambda *a: hist.append(a),
    )
    monkeypatch.setattr(
        mw.raw_log, "raw", lambda tag, ev, **kw: raw.append((tag, ev, kw)),
    )
    mw._mark_session_begin()
    assert len(hist) == 1, "파일 세션 경계 유지"
    assert len(raw) == 1, "F12 병행 누락"
    _tag, evt, kw = raw[0]
    assert getattr(evt, "audit_only", False) is True, "TUI 오염 금지"
    assert kw.get("to_tui", None) is False
    assert "session begin" in getattr(evt, "msg", "")


def test_shutdown_cleanup_failure_reaches_f12(monkeypatch):
    """종료 정리 실패가 파일 + F12에 남는다."""
    import minint.ui.main_window as main_mod
    import minint.ui.window_lifecycle as mw

    hist, raw = [], []
    monkeypatch.setattr(
        mw.log_history, "log", lambda *a, **k: hist.append((a, k)),
    )
    monkeypatch.setattr(
        mw.raw_log, "raw", lambda tag, ev, **kw: raw.append((tag, ev, kw)),
    )
    monkeypatch.setattr(
        "minint.infra.pot_server_service.reap_bgutil_orphans",
        lambda **kw: (_ for _ in ()).throw(OSError("port busy")),
    )
    main_mod.MainWindow._terminate_pot_server(types.SimpleNamespace())
    assert len(raw) == 1, "F12 병행 누락"
    _tag, evt, kw = raw[0]
    assert getattr(evt, "is_error", False) is True
    assert getattr(evt, "audit_only", False) is True
    assert kw.get("to_tui", None) is False
