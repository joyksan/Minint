"""워커 참조 레이스 — finished 슬롯이 새 워커를 지우지 않는다."""
from types import SimpleNamespace

import pytest
from PySide6.QtWidgets import QApplication

from minint.control.controller import MediaController


@pytest.fixture
def qapp():
    return QApplication.instance() or QApplication([])


def _ctrl(qapp):
    from minint.control.state import AppState

    return MediaController(view=None, state=AppState())


def test_finished_slot_keeps_newer_worker(qapp, monkeypatch) -> None:
    """늦은 finished가 현행 참조를 덮지 않는다 (compare-and-clear)."""
    ctrl = _ctrl(qapp)
    old = SimpleNamespace()
    new = SimpleNamespace()
    ctrl.worker_analyze = new
    monkeypatch.setattr(ctrl, "sender", lambda: old)
    ctrl._on_analyzer_finished()
    assert ctrl.worker_analyze is new


def test_finished_slot_clears_matching_worker(qapp, monkeypatch) -> None:
    cur = SimpleNamespace()
    ctrl = _ctrl(qapp)
    ctrl.worker_analyze = cur
    monkeypatch.setattr(ctrl, "sender", lambda: cur)
    ctrl._on_analyzer_finished()
    assert ctrl.worker_analyze is None


def test_terminate_clears_current_worker(qapp) -> None:
    """유기 대상이 현행이면 참조를 비운다."""
    ctrl = _ctrl(qapp)
    w = SimpleNamespace(isRunning=lambda: False)
    ctrl.worker_analyze = w
    ctrl._terminate_analyzer()
    assert ctrl.worker_analyze is None
    assert w in ctrl._zombie_analyzers
