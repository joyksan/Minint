"""버스 구독 누수 차단 — 창 소멸 시 해제·디스패처 리셋.

[실측] MainWindow는 전역 버스에 6종, StartupCoordinator는 6종을 구독하고
브릿지를 전역 디스패처로 꽂지만 해제 경로가 없었다. 바인딩 메서드는
소유자를 강 참조하므로 죽은 창의 핸들러가 버스에 영원히 남아 이후 발행이
소멸된 C++ 객체를 밟아 fail-fast한다 (풀 스위트 87% 지점 native abort).
"""

from minint.core import event_bus as bus_mod


def test_main_window_unsubscribes_on_destroy(qapp):
    from unittest.mock import patch

    import minint.ui.main_window as main_module

    bus = bus_mod.get_bus()
    before = dict(bus.subscriber_counts)
    before_disp = bus._dispatcher
    from minint.foundation.diagnostics import raw_log_handler as raw_mod

    def _raw_counts():
        d = raw_mod._dispatcher
        return (len(d._concise_subs), len(d._full_subs))

    before_raw = _raw_counts()
    with patch.object(main_module.MainWindow, "_start_update_check",
                       lambda self: None):
        win = main_module.MainWindow()
        mid = dict(bus.subscriber_counts)
        assert sum(mid.values()) > sum(before.values()), (before, mid)
        assert _raw_counts() == (before_raw[0] + 1, before_raw[1] + 1)
        # [실측] self.destroyed 자기 슬롯은 소멸 중 발화하지 않는다 —
        # 소유자(reaper)가 명시 호출한다. 여기서 같은 경로를 검증한다.
        win._on_destroyed_unsubscribe()
        win.deleteLater()
    from PySide6.QtTest import QTest

    QTest.qWait(100)
    after = dict(bus.subscriber_counts)
    assert after == before, (before, mid, after)
    assert _raw_counts() == before_raw, (_raw_counts(), before_raw)
    if before_disp is None:
        assert bus._dispatcher is None, "죽은 브릿지가 디스패처에 잔류"


def test_coordinator_unsubscribe_is_idempotent():
    from minint.control.pot_coordinator import POTCoordinator
    from minint.control.startup_coordinator import StartupCoordinator

    bus = bus_mod.get_bus()
    before = dict(bus.subscriber_counts)
    coord = StartupCoordinator(POTCoordinator(), None)
    coord.subscribe_bus()
    assert sum(dict(bus.subscriber_counts).values()) > sum(before.values())
    coord.unsubscribe_bus()
    coord.unsubscribe_bus()  # 중복 해제 내성
    assert dict(bus.subscriber_counts) == before
