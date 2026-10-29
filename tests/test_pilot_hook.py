"""QtPilotHook 좌표 클릭 계약 — 선언형 액션만으로 페인트 영역을 누른다."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QWidget

ROOT = Path(__file__).resolve().parents[1]


def _load_hook():
    spec = importlib.util.spec_from_file_location(
        "app_pilot_hook_test", ROOT / "scripts" / "app_pilot_hook.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _FakeData:
    def __init__(self, raw: bytes) -> None:
        self._raw = raw

    def data(self) -> bytes:
        return self._raw


class _FakeSocket:
    def __init__(self, command: dict) -> None:
        self._raw = json.dumps(command).encode("utf-8")
        self.written = b""
        self.disconnected = False

    def readAll(self) -> _FakeData:
        return _FakeData(self._raw)

    def write(self, data: bytes) -> None:
        self.written += bytes(data)

    def flush(self) -> None:
        pass

    def disconnectFromHost(self) -> None:
        self.disconnected = True


class _ClickTarget(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.presses: list[QPoint] = []

    def mousePressEvent(self, event) -> None:
        self.presses.append(event.position().toPoint())
        super().mousePressEvent(event)


def _make_hook(qapp):
    hook_module = _load_hook()
    win = QWidget()
    target = _ClickTarget()
    target.setObjectName("click_target")
    target.setParent(win)
    target.setGeometry(10, 10, 80, 40)
    win.resize(200, 200)
    win.show()
    target.show()
    qapp.processEvents()
    return hook_module.QtPilotHook(win, port=0), win, target


def test_click_at_uses_widget_local_coordinates(qapp):
    hook, win, target = _make_hook(qapp)
    try:
        sock = _FakeSocket({
            "action": "click_at",
            "target": "click_target",
            "x": 12,
            "y": 34,
        })
        hook._process_command(sock)
        qapp.processEvents()
        assert json.loads(sock.written.decode("utf-8")) == {
            "status": "ok",
            "clicked_at": [12, 34],
        }
        assert target.presses == [QPoint(12, 34)]
    finally:
        hook.server.close()
        win.close()


def test_click_at_rejects_non_integer_coordinates(qapp):
    hook, win, _target = _make_hook(qapp)
    try:
        sock = _FakeSocket({
            "action": "click_at",
            "target": "click_target",
            "x": "bad",
            "y": 34,
        })
        hook._process_command(sock)
        assert json.loads(sock.written.decode("utf-8")) == {
            "status": "error",
            "message": "x and y must be integers",
        }
    finally:
        hook.server.close()
        win.close()
