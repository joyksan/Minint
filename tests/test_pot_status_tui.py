"""POT 상태 TUI 계약 — probe 내막 F12 전용 + ready 마감 구독."""
from types import SimpleNamespace

from minint.control.pot_coordinator import _POTWorker
from minint.control.startup_coordinator import StartupCoordinator


def _run_gate_success(monkeypatch):
    """gate 모드 probe-ok 경로만 — heal·ffmpeg·프로브 경계를 목으로 끊는다."""
    from minint.infra import components_registry as components

    worker = _POTWorker(mode="gate")
    worker.missing = []
    monkeypatch.setattr(
        "minint.control.pot_coordinator._provision_ffmpeg_sync",
        lambda log_func: components.FfmpegErr.OK,
    )
    monkeypatch.setattr(
        "minint.infra.pot_server_service.probe_server",
        lambda: SimpleNamespace(reachable=True,
                               state=SimpleNamespace(value="ok")),
    )
    monkeypatch.setattr(
        "minint.infra.pot_server_service.built_server_js",
        lambda: True,
    )
    return worker


def test_probing_line_never_reaches_tui(monkeypatch, qapp):
    """`probing server...`는 F12 전용 — TUI 고착(레거시) 회귀."""
    calls = []
    monkeypatch.setattr(
        "minint.core.diagnostics.raw_log_handler.raw",
        lambda *a, **k: calls.append((a, k)),
    )
    worker = _run_gate_success(monkeypatch)
    worker._run()
    assert worker.outcome[0] is True
    probing = [k for a, k in calls
               if getattr(a[1], "msg", "") == "probing server..."]
    assert probing, "probe 이벤트 자체가 없음"
    assert all(c.get("to_tui") is False for c in probing)


def _pot_status_calls(monkeypatch, status):
    calls = []
    monkeypatch.setattr(
        "minint.core.diagnostics.raw_log_handler.raw",
        lambda *a, **k: calls.append((a, k)),
    )
    StartupCoordinator._on_pot_status(SimpleNamespace(), status)
    assert len(calls) == 1
    return calls[0]


def test_ready_closes_with_running_ready_on_tui(monkeypatch, qapp):
    (a, k) = _pot_status_calls(monkeypatch, "ready")
    assert a[1].msg == "server running, ready"
    assert k.get("to_tui") is True
    assert a[1].is_status is True


def test_staged_stays_f12_only(monkeypatch, qapp):
    (a, k) = _pot_status_calls(monkeypatch, "staged")
    assert a[1].msg == "server staged — lazy standby"
    assert k.get("to_tui") is False


def test_failed_still_reaches_tui(monkeypatch, qapp):
    (_a, k) = _pot_status_calls(monkeypatch, "failed")
    assert k.get("to_tui") is True
