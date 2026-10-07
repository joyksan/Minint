"""A4: excepthook 버스 병행 — 미처리 예외를 raw() is_error로도 발행."""


def _hook():
    from minint.ui import main_window as mw
    return mw._excepthook_with_bus


def test_hook_emits_fail_with_traceback(monkeypatch):
    """고의 예외 → F12용 traceback + TUI 1줄, 파일 기록 유지."""
    import minint.ui.main_window as mw

    hist_calls, raw_calls = [], []
    monkeypatch.setattr(
        mw.log_history, "exception",
        lambda *a: hist_calls.append(a),
    )
    monkeypatch.setattr(
        mw.raw_log, "raw",
        lambda tag, ev, **kw: raw_calls.append((tag, ev, kw)),
    )
    try:
        raise ValueError("boom-a4")
    except ValueError:
        import sys as _sys
        _hook()(*_sys.exc_info())

    assert len(hist_calls) == 1, "파일 기록(기존 동작) 유지"
    assert len(raw_calls) == 1, f"버스 단일 발행: {len(raw_calls)}건"
    _tag, evt, kw = raw_calls[0]
    assert getattr(evt, "status", "") == "FAIL"
    assert getattr(evt, "is_error", False) is True
    assert "ValueError" in getattr(evt, "msg", "")
    assert "boom-a4" in getattr(evt, "detail", "") or "ValueError" in getattr(evt, "detail", ""), (
        "F12용 traceback 누락"
    )
    assert kw.get("to_tui", None) is True, "에러는 TUI 명시 (A9 원칙)"


def test_hook_survives_bus_failure(monkeypatch):
    """버스 장애해도 훅이 예외를 전파하지 않는다 (안전성)."""
    import minint.ui.main_window as mw

    monkeypatch.setattr(
        mw.log_history, "exception", lambda *a: None,
    )

    def _boom(*a, **k):
        raise RuntimeError("bus down")

    monkeypatch.setattr(mw.raw_log, "raw", _boom)
    monkeypatch.setattr(
        mw.sys, "__excepthook__", lambda *a: None,
    )
    try:
        raise KeyError("x")
    except KeyError:
        import sys as _sys
        _hook()(*_sys.exc_info())  # raise하면 실패


def test_hook_survives_history_failure(monkeypatch):
    """파일 기록 실패해도 버스 병행은 계속된다."""
    import minint.ui.main_window as mw

    raw_calls = []

    def _hist_boom(*a):
        raise OSError("disk gone")

    monkeypatch.setattr(mw.log_history, "exception", _hist_boom)
    monkeypatch.setattr(
        mw.raw_log, "raw",
        lambda tag, ev, **kw: raw_calls.append((tag, ev, kw)),
    )
    monkeypatch.setattr(
        mw.sys, "__excepthook__", lambda *a: None,
    )
    try:
        raise IndexError("y")
    except IndexError:
        import sys as _sys
        _hook()(*_sys.exc_info())
    assert len(raw_calls) == 1
