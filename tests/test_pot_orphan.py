"""gate 외부 점유 회수 — 이전 세션 고아가 포트를 잡으면 probe 속임."""
from types import SimpleNamespace

from minint.control.pot_coordinator import POTCoordinator


def _coord(monkeypatch, calls):
    monkeypatch.setattr(
        POTCoordinator, "_start_worker_locked",
        lambda self, mode: calls.append(("start", mode)),
    )
    monkeypatch.setattr(
        "minint.infra.pot_server_service.probe_server",
        lambda: SimpleNamespace(reachable=calls_probe[0]),
    )
    monkeypatch.setattr(
        "minint.infra.pot_server_service.kill_process_on_port",
        lambda *a, **k: calls.append(("kill",)) or True,
    )
    return POTCoordinator()


calls_probe = [False]


def test_tracked_alive_skips_probe_and_kill(monkeypatch, qapp):
    calls = []
    calls_probe[0] = True
    c = _coord(monkeypatch, calls)
    c._server_proc = SimpleNamespace(poll=lambda: None)
    c.ensure_ready("gate")
    assert ("start", "gate") in calls
    assert ("kill",) not in calls


def test_foreign_occupant_reaped(monkeypatch, qapp):
    calls = []
    calls_probe[0] = True
    c = _coord(monkeypatch, calls)
    c.ensure_ready("gate")
    assert ("kill",) in calls
    assert ("start", "gate") in calls


def test_dead_tracked_cleared_and_reaped(monkeypatch, qapp):
    calls = []
    calls_probe[0] = True
    c = _coord(monkeypatch, calls)
    c._server_proc = SimpleNamespace(poll=lambda: 1)
    c.ensure_ready("gate")
    assert c._server_proc is None
    assert ("kill",) in calls


def test_free_port_no_kill(monkeypatch, qapp):
    calls = []
    calls_probe[0] = False
    c = _coord(monkeypatch, calls)
    c.ensure_ready("gate")
    assert ("kill",) not in calls
    assert ("start", "gate") in calls
