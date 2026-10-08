"""폴백 제거 후 동작 검증.

[v3.8.1] 폴백(15초 강제 언락) 완전 제거 → deps 수급 실패 시 영구 잠금.
"""
from unittest.mock import Mock

from minint.control.pot_coordinator import POTCoordinator
from minint.control.startup_coordinator import StartupCoordinator
from minint.ui.main_window import MainWindow


def test_deps_error_keeps_input_locked():
    """[v3.8.1] deps 에러 시 입력 잠금 유지 — 폴백 제거로 영구 잠금.

    [X-BUS-2 #8/#9] 잠금 해제 신호는 버스 `StartupUnlocked` 단독 경로다.
    종전 테스트는 Qt 릴레이에 spy를 걸었으므로, 버스가 잠금을 풀었는지
    직접 관찰해야 한다.
    """
    from minint.core import event_bus

    pot_mock = Mock(spec=POTCoordinator)
    coord = StartupCoordinator(pot_mock)

    unlocked = []
    real_emit = event_bus.get_bus().emit
    try:
        event_bus.get_bus().emit = lambda e: (
            unlocked.append(e) if isinstance(e, event_bus.StartupUnlocked) else real_emit(e)
        )
        # 의존성 실패 보고
        coord.report_deps(False, "ffmpeg: dyld symbol not found")
    finally:
        event_bus.get_bus().emit = real_emit

    assert coord._state.deps_error_msg == "ffmpeg: dyld symbol not found"
    assert coord._state.deps_ok is False
    assert coord._state.ready_emitted is False
    assert unlocked == [], "deps 실패 시 입력 잠금이 풀렸다"


def test_ready_unlocks_input_via_bus():
    """[X-BUS-2 #8/#9 양의 계약] READY는 버스로만 잠금을 푼다.

    Qt `ui_unlocked` 삭제로 버스가 유일 경로가 됐다. 위 테스트는 '안 빠지는 것'
    만 보므로, 실제로 빠지는지도 한쪽에서 고정한다 (잔여 배선 회귀 방지).
    """
    from minint.core import event_bus

    pot_mock = Mock(spec=POTCoordinator)
    coord = StartupCoordinator(pot_mock)

    unlocked = []
    real_emit = event_bus.get_bus().emit
    try:
        event_bus.get_bus().emit = lambda e: (
            unlocked.append(e) if isinstance(e, event_bus.StartupUnlocked) else real_emit(e)
        )
        coord.report_deps(True, "ffmpeg ok")
        coord.report_ready(True, "ready")
    finally:
        event_bus.get_bus().emit = real_emit

    assert len(unlocked) == 1, "READY가 버스로 잠금 해제를 알리지 않았다"
    assert coord._state.ready_emitted is True


def test_no_fallback_timer_in_main_window():
    """[v3.8.1] MainWindow에 폴백 타이머가 없으므로 _fallback_timer 속성 없음."""
    assert not hasattr(MainWindow, "_fallback_timer")
    assert not hasattr(MainWindow, "_force_unlock_input")
