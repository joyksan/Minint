"""event_bridge — EventBus와 Qt 이벤트 루프 간 스레드 안전 디스패처 어댑터.

워커 스레드 등 임의의 백그라운드 스레드에서 발생한 EventBus 이벤트를
Qt의 QueuedConnection 시그널을 경유하여 UI 메인 스레드 이벤트 루프에서
안전하게 실행하도록 중계합니다.
"""
from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QObject, Qt, Signal


class QtEventBridge(QObject):
    """EventBus 디스패처 어댑터 (Qt QueuedConnection 기반)."""

    _dispatch_signal = Signal(object, object)  # (deliver_fn: Callable, event: object)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._dispatch_signal.connect(
            self._handle_dispatch, Qt.ConnectionType.QueuedConnection
        )

    def dispatch(self, deliver_fn: Callable[[object], None], event: object) -> None:
        """EventBus.emit()에서 호출되는 디스패처 콜백 엔트리포인트."""
        self._dispatch_signal.emit(deliver_fn, event)

    def _handle_dispatch(
        self, deliver_fn: Callable[[object], None], event: object
    ) -> None:
        """수신 스레드(메인 UI 스레드)의 이벤트 루프에서 실행되는 핸들러."""
        deliver_fn(event)
