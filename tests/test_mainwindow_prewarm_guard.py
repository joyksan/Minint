"""Task 5·6 — prewarm 가드 통일 + heal 경로 report_upgrade 차단.

MainWindow 인스턴스 없이 스텁 self로 메서드를 직접 구동한다
(`inspect.getsource` 문자열 매칭 금지 — 가드레일 §37/Task 15).
Qt가 필요 없다: 두 메서드 모두 스텁 가능한 속성만 쓴다.
"""
from types import SimpleNamespace

from minint.control.state import ProvisioningState
from minint.ui.main_window import MainWindow


def _pot_recorder():
    calls = []
    return SimpleNamespace(
        calls=calls, ensure_ready=lambda mode: calls.append(mode),
    )


def _stub_self(**over):
    from minint.control.state import ProvisioningState

    base = {
        "_deps_failed": [],
        "_pot_prewarm_started": False,
        "_dependency_orchestrator": SimpleNamespace(
            state="IDLE", complete_repair=lambda ok: None,
        ),
        "_startup_coord": SimpleNamespace(
            _state=ProvisioningState(),
            report_upgrade=lambda ok, summary, kind=None, changed=0, failed=0: None,
            report_deps=lambda *a, **k: None,
        ),
        "_pot_manager": _pot_recorder(),
        "update_ui_state": lambda: None,
        "_retire_qthread": lambda worker: None,
        "update_worker": None,
    }
    base.update(over)
    self_ = SimpleNamespace(**base)
    # [Seam G-4] 핸들러 본체는 coordinator — report 계열은 이 stub 그대로 두고
    # 핸들러만 진짜 로직을 바인딩한다.
    import types

    from minint.control.startup_coordinator import StartupCoordinator

    for _name in ("on_update_check_done", "on_upgrade_done"):
        setattr(self_._startup_coord, _name, types.MethodType(
            getattr(StartupCoordinator, _name), self_._startup_coord))
    return self_


def test_upgrade_done_does_not_restart_prewarm():
    """deps-ok에서 이미 시작했으면 upgrade_done이 prewarm을 재호출하지 않음 (T5)."""
    pot = _pot_recorder()
    self_ = _stub_self(_pot_prewarm_started=True, _pot_manager=pot)
    MainWindow._on_upgrade_done(self_, True, "4 provisioned")
    assert pot.calls == [], f"prewarm 이중 기동: {pot.calls}"


def test_upgrade_done_starts_prewarm_once():
    """미시작이면 1회만 시작하고 flag를 세운다 (T5)."""
    pot = _pot_recorder()
    self_ = _stub_self(_pot_prewarm_started=False, _pot_manager=pot)
    MainWindow._on_upgrade_done(self_, True, "4 provisioned")
    assert pot.calls == ["prewarm"]
    assert self_._pot_prewarm_started is True


def test_heal_path_does_not_report_upgrade():
    """heal 경로(deps 실패)는 upgrade 완료(True)를 보고하지 않음 (T6).

    현 계약: 페이즈는 정직하게 마감한다 — `report_upgrade(False, "")`.
    수리 중이면 이후 `_on_upgrade_done`이 정정하고, 수리 거절이면
    이 보고가 페이즈 유일 종료다 (미보고 hang 방지). 초기화 파괴 없음은
    repair 상태 미변경으로 보장 (report_upgrade는 upgrade/deps 플래그만).
    """
    import minint.infra.updater as updater_mod

    calls = []
    orig_first_run = updater_mod.is_first_run
    updater_mod.is_first_run = lambda: False
    try:
        self_ = _stub_self(
            _deps_failed=["node"],
            _startup_coord=SimpleNamespace(
                _state=ProvisioningState(),
                report_upgrade=lambda ok, summary, kind=None, changed=0, failed=0: calls.append((ok, summary)),
                report_deps=lambda *a, **k: None,
            ),
            _dependency_orchestrator=SimpleNamespace(
                begin_repair=lambda state: False,
            ),
        )
        MainWindow._on_update_check_done(self_)
    finally:
        updater_mod.is_first_run = orig_first_run
    assert calls == [(False, "")], f"heal 보고가 정직하지 않다: {calls}"


def test_upgrade_done_reports_state_machine_kind():
    """완료 보고의 동사는 orchestrator 상태 기계가 정한다 (fetch/heal/update).

    첫실행 수급을 "update"라 부르면 거짓말이다. complete_repair()가
    상태를 되돌리기 전에 읽는다 — 문자열을 읽지 않는다(§48).
    """
    from minint.infra.provisioning.orchestrator import LifecycleState

    kinds = []
    for state, _want in (
        (LifecycleState.PROVISIONING, "fetch"),
        (LifecycleState.REPAIRING, "heal"),
        (LifecycleState.IDLE, "update"),
    ):
        self_ = _stub_self(
            _pot_prewarm_started=True,
            _dependency_orchestrator=SimpleNamespace(
                state=state, complete_repair=lambda ok: None,
            ),
            _startup_coord=SimpleNamespace(
                report_upgrade=lambda ok, summary, kind=None, changed=0, failed=0: kinds.append(kind),
                report_deps=lambda *a, **k: None,
            ),
        )
        MainWindow._on_upgrade_done(self_, True, "4 components provisioned")
    assert kinds == ["fetch", "heal", "update"], f"동사가 상태를 말하지 않는다: {kinds}"
