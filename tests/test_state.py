"""P2-1 상태 도메인 계약 — READY 진리표와 phase 우선순위."""
from minint.control.state import (
    AppPhase,
    AppState,
    Freshness,
    ProvisioningState,
)
from minint.core.event_bus import PotState


def _ready_state() -> ProvisioningState:
    state = ProvisioningState()
    state.set_deps(True)
    state.set_upgrade(True)
    state.set_pot(PotState.READY, ready=True)
    return state


def test_ready_requires_all_flags_and_emits_once():
    state = ProvisioningState()
    assert not state.can_emit_ready()

    state.set_deps(True)
    assert not state.can_emit_ready()

    state.set_upgrade(True)
    assert not state.can_emit_ready()

    state.set_pot(PotState.READY, ready=True)
    assert state.can_emit_ready()

    state.mark_ready_emitted()
    assert not state.can_emit_ready()
    assert state.is_ready()


def test_deps_error_blocks_ready():
    state = _ready_state()
    state.set_deps_error("provision failed")
    assert not state.can_emit_ready()


def test_unknown_freshness_is_degraded_but_ready():
    state = _ready_state()
    state.set_freshness("unknown")
    assert state.freshness is Freshness.UNKNOWN
    assert state.can_emit_ready()


def test_ready_contract_matrix_is_independent_of_freshness():
    """[P4-3] deps×upgrade×pot 행렬은 오프라인(UNKNOWN)에서도 동일하다."""
    rows = [
        (False, False, False, False),
        (False, False, True, False),
        (False, True, False, False),
        (False, True, True, False),
        (True, False, False, False),
        (True, False, True, False),
        (True, True, False, False),
        (True, True, True, True),
    ]
    for freshness in ("fresh", "unknown"):
        for deps_ok, pot_ready, upgrade_done, expected in rows:
            state = ProvisioningState()
            state.set_deps(deps_ok)
            state.set_upgrade(upgrade_done)
            state.set_pot("ready" if pot_ready else "standby", ready=pot_ready)
            state.set_freshness(freshness)
            assert state.can_emit_ready() is expected, (
                freshness,
                deps_ok,
                pot_ready,
                upgrade_done,
            )


def test_set_pot_preserves_known_status():
    state = ProvisioningState()
    state.set_pot("standby")
    assert state.pot_status is PotState.STANDBY


def test_startup_coordinator_uses_injected_state(qapp):
    from minint.control.startup_coordinator import StartupCoordinator

    state = ProvisioningState()
    coord = StartupCoordinator(pot_coordinator=object(), state=state)
    assert coord.state is state


def test_pot_retry_is_once_per_url():
    state = ProvisioningState()
    assert state.schedule_retry("https://a")
    assert not state.schedule_retry("https://b")
    assert state.consume_retry() == "https://a"
    assert not state.schedule_retry("https://a")
    assert state.schedule_retry("https://b")


def test_phase_precedence_matches_window():
    app = AppState()
    assert app.phase() is AppPhase.STARTUP

    app.provisioning.mark_ready_emitted()
    assert app.phase() is AppPhase.IDLE

    app.download.running = True
    app.analysis.analyzing = True
    assert app.phase() is AppPhase.RUNNING

    app.download.running = False
    assert app.phase() is AppPhase.ANALYZING

    app.analysis.pick_active = True
    assert app.phase() is AppPhase.ANALYZING

    app.analysis.analyzing = False
    assert app.phase() is AppPhase.PICKING

    app.analysis.pick_active = False
    assert app.phase() is AppPhase.IDLE


def test_arm_analysis_resets_watchdog():
    class Watchdog:
        reset_count = 0

        def reset(self):
            self.reset_count += 1

    watchdog = Watchdog()
    state = ProvisioningState(analysis_watchdog=watchdog)
    state.arm_analysis()
    assert state.analysis_active
    assert watchdog.reset_count == 1

    state.disarm_analysis()
    assert not state.analysis_active


def test_window_has_no_legacy_state_aliases(qapp):
    """P6-1 — 창은 상태 필드의 별칭을 다시 만들지 않는다."""
    from tests.harness import make_window

    win = make_window()
    try:
        for name in (
            "extracted_data",
            "_analysis_seq",
            "_extracted_seq",
            "_analysis_failed",
            "_pick_pending",
            "_pick_targets",
            "_last_dl_key",
            "_dl_epoch",
            "_pending_download",
            "_live_session_stats",
        ):
            assert not hasattr(win, name), name
    finally:
        win._on_destroyed_unsubscribe()
        win.hide()
        win.deleteLater()
        qapp.processEvents()
