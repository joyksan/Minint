"""POT 종료 킬체인 — 추적분 cancel + bgutil 잔재 회수."""
import subprocess

from minint.control.pot_coordinator import POTCoordinator


def _lsof(monkeypatch, out):
    monkeypatch.setattr(
        subprocess, "check_output",
        lambda *a, **k: out if "lsof" in a[0] else _ps_side(a),
    )


_PS = {}


def _ps_side(a):
    return _PS.get(a[0][-1], "")


def test_reap_kills_only_bgutil_match(monkeypatch):
    from minint.infra import pot_server_service as srv

    _PS.clear()
    _PS["111"] = "node /app/bgutil/server/build/main.js\n"
    _PS["222"] = "node /other/app.js\n"
    killed = []
    monkeypatch.setattr("os.kill", lambda pid, sig: killed.append(pid))
    _lsof(monkeypatch, "111\n222\n")
    assert srv.reap_bgutil_orphans() is True
    assert killed == [111]


def test_reap_spares_stranger(monkeypatch):
    from minint.infra import pot_server_service as srv

    _PS.clear()
    _PS["222"] = "node /other/app.js\n"
    killed = []
    monkeypatch.setattr("os.kill", lambda pid, sig: killed.append(pid))
    _lsof(monkeypatch, "222\n")
    assert srv.reap_bgutil_orphans() is False
    assert killed == []


def test_reap_empty_port_is_noop(monkeypatch):
    from minint.infra import pot_server_service as srv

    killed = []
    monkeypatch.setattr("os.kill", lambda pid, sig: killed.append(pid))
    _lsof(monkeypatch, "")
    assert srv.reap_bgutil_orphans() is False
    assert killed == []


def test_cancel_idle_kills_tracked_proc(qapp):
    # kill_tree_platform은 killpg — 같은 그룹이면 자살한다.
    # 실전 spawn(start_new_session)과 같이 분리 기동한다.
    proc = subprocess.Popen(["sleep", "30"], start_new_session=True)
    try:
        c = POTCoordinator()
        c._server_proc = proc
        c.cancel()
        assert proc.wait(timeout=10) is not None
    finally:
        try:
            proc.kill()
        except OSError:
            logger.debug("silent OSError", exc_info=True)
            pass


def test_terminate_calls_cancel_and_reap(monkeypatch):
    from types import SimpleNamespace

    import minint.ui.main_window as main_module

    seen = {}

    class _PM:
        def cancel(self):
            seen["cancel"] = True

    monkeypatch.setattr(
        "minint.infra.pot_server_service.reap_bgutil_orphans",
        lambda **k: seen.setdefault("reap", True) or False,
    )
    main_module.MainWindow._terminate_pot_server(SimpleNamespace(_pot_manager=_PM()))
    assert seen.get("cancel") is True
    assert seen.get("reap") is True
