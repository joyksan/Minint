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


def test_cancel_never_terminates_live_worker():
    """[§62] `QThread.terminate()`는 GIL을 쥔 스레드를 즉시 소멸시킨다.

    그러면 GIL이 영원히 반환되지 않아 **모든** 스레드가 take_gil에서 멈춘다.
    실측(2026-10-24): pytest 배치가 89%에서 간헐적으로 멈췄고, 샘플러 스택은
    메인 스레드가 `QThread.wait()` → `take_gil`에서 대기 중임을 보였다.
    증상이 "느려짐"이 아니라 "영구 정지"라 재시도로만 넘어갔다.

    대체 경로도 함께 단언한다 — 죽이지 않는 것만으로는 부족하고, 살아있는
    워커를 finished까지 **보관**해야 나중에 정리된다.
    """
    coord = POTCoordinator()
    calls = []

    class _Sig:
        def __init__(self):
            self.slots = []

        def connect(self, slot):
            self.slots.append(slot)

    class _W:
        def __init__(self):
            self.finished = _Sig()
            self.deleted = False

        def isRunning(self):
            return True

        def request_interruption(self):
            calls.append("interrupt")

        def wait(self, ms):
            calls.append(("wait", ms))
            return False  # 시간 안에 안 끝남 → 종전엔 terminate로 갔다

        def terminate(self):
            calls.append("TERMINATE")

        def isFinished(self):
            return False

        def deleteLater(self):
            self.deleted = True

    worker = _W()
    coord._worker = worker
    coord._mode = "busy"
    coord.cancel()

    assert "interrupt" in calls
    assert ("wait", 2000) in calls
    assert "TERMINATE" not in calls, (
        "cancel이 terminate로 스레드를 죽였다 — GIL 교착 위험"
    )
    assert coord._retiring == [worker], (
        "살아있는 워커를 붙들지 않았다 — finished 전에 GC되면 재교착"
    )
    assert worker.deleteLater in worker.finished.slots
    assert not worker.deleted, "끝나기 전에 deleteLater를 불렀다"
