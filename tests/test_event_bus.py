"""EventBus 계약 테스트 — v4.0.0 Phase 1 Task 1.1.

발행자가 구독자를 모르고, 구독자가 버스만 봐도 신호가 전달되는지 검증한다.
Qt 스레드 경계(QueuedConnection) 전달은 운영 경로 검증으로 미루고,
여기서는 계약(API·타입 강제·동기 전달)만 고정한다.
"""
import pytest
from PySide6.QtCore import QCoreApplication

from chzzktube.core import event_bus
from chzzktube.core.event_bus import (
    DepsChecked,
    EventBus,
    PotFinished,
    StartupUnlocked,
)


@pytest.fixture(scope="module")
def _qt():
    app = QCoreApplication.instance() or QCoreApplication([])
    yield app


def test_emit_reaches_subscriber_without_direct_reference(_qt):
    bus = EventBus()
    received = []
    bus.on(DepsChecked, received.append)
    bus.emit_sync(DepsChecked(stale=("ffmpeg",), env_summary="v1"))
    assert len(received) == 1
    assert received[0].stale == ("ffmpeg",)
    assert received[0].env_summary == "v1"


def test_publisher_does_not_know_subscriber(_qt):
    """발행 코드는 핸들러를 import하지 않는다 — 버스만 쓴다."""
    bus = EventBus()
    calls = []
    bus.on(PotFinished, lambda e: calls.append(e.ok))
    bus.emit_sync(PotFinished(ok=True, msg="ready", env_summary=""))
    assert calls == [True]


def test_unknown_event_type_is_rejected(_qt):
    bus = EventBus()

    class NotRegistered:
        pass

    with pytest.raises(ValueError):
        bus.emit_sync(NotRegistered())
    with pytest.raises(ValueError):
        bus.on(NotRegistered, lambda e: None)


def test_off_removes_subscription(_qt):
    bus = EventBus()
    calls = []
    handler = bus.on(StartupUnlocked, lambda e: calls.append(1))
    bus.off(StartupUnlocked, handler)
    bus.emit_sync(StartupUnlocked())
    assert calls == []


def test_events_are_immutable(_qt):
    import dataclasses

    with pytest.raises(dataclasses.FrozenInstanceError):
        evt = DepsChecked(stale=())
        evt.stale = ("x",)  # type: ignore[misc]


def test_coordinator_receives_bus_reports_without_mainwindow(_qt):
    """Task 1.2 계약: MainWindow를 거치지 않고 워커 보고가 Coordinator에 닿는다."""
    from chzzktube.control.pot_manager import POTManager
    from chzzktube.control.startup_coordinator import StartupCoordinator

    bus = EventBus()
    coord = StartupCoordinator(POTManager(), None)
    coord.subscribe_bus(bus)

    # UpdateWorker 경로 — stale 있으면 업그레이드 대기 상태로 deps 통과
    bus.emit_sync(DepsChecked(stale=("ffmpeg",), env_summary=""))
    assert coord._state.deps_ok is True

    # POT 경로 — prewarm 완료 보고
    bus.emit_sync(PotFinished(ok=True, msg="staged", env_summary=""))
    assert coord._state.pot_ready is True

    # 누락 WARN 경로 — 이름만 오면 Coordinator가 문구를 만든다
    bus.emit_sync(event_bus.DepsMissing(names=("ffmpeg",)))


def test_coordinator_bus_upgrade_done_opens_gate(_qt):
    """Task 1.2 계약: UpgradeDone 보고가 upgrade_done 플래그를 연다."""
    from chzzktube.control.pot_manager import POTManager
    from chzzktube.control.startup_coordinator import StartupCoordinator

    bus = EventBus()
    coord = StartupCoordinator(POTManager(), None)
    coord.subscribe_bus(bus)
    bus.emit_sync(event_bus.UpgradeDone(ok=True, summary="1 ok"))
    assert coord._state.upgrade_done is True


def test_download_finished_bus_carries_counts(_qt):
    """Task 1.3 계약: 다운로드 완료 카운트가 버스에 실린다."""
    from chzzktube.control.controller import MediaController

    captured = []
    real_emit = event_bus.get_bus().emit
    try:
        event_bus.get_bus().emit = captured.append
        MediaController._emit_bus_download_finished(3, 1)
    finally:
        event_bus.get_bus().emit = real_emit
    assert len(captured) == 1
    assert captured[0].success_count == 3
    assert captured[0].fail_count == 1

