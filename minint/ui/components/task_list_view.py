### task_list_view.py - TaskCard 위젯들의 동적 스크롤 컨테이너
"""QScrollArea 기반으로 다중 TaskCardWidget을 세로 스택으로 배치하는 컨테이너.

- TaskManager의 task_added, task_removed, task_state_changed, task_progress 시그널을
  수신하여 카드를 동적으로 마운트/언마운트 및 상태 갱신.
- 카드 내부 기호 버튼 액션을 수집하여 TaskManager 또는 상위 MainWindow로 라우팅.
- QSS 스타일: theme.py의 QScrollArea#task_list_scroll 연동 (인라인 QSS 0건).
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from minint.core.task_model import DownloadTask, TaskState
from minint.ui.components.task_card import TaskCardWidget

if TYPE_CHECKING:
    from minint.control.task_manager import TaskManager


class TaskListView(QScrollArea):
    """다중 다운로드 태스크 카드 스크롤 뷰 컨테이너."""

    card_action_requested = Signal(str, str)  # (action_name, task_id)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("task_list_scroll")
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)

        self._cards: dict[str, TaskCardWidget] = {}
        self._task_manager: TaskManager | None = None

        self._container = QWidget(self)
        self._layout = QVBoxLayout(self._container)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(8)
        self._layout.addStretch(1)

        self.setWidget(self._container)

    @property
    def card_count(self) -> int:
        return len(self._cards)

    def get_card(self, task_id: str) -> TaskCardWidget | None:
        return self._cards.get(task_id)

    def add_card(self, task: DownloadTask) -> TaskCardWidget:
        """새 태스크 카드를 생성하여 목록에 추가한다."""
        if task.task_id in self._cards:
            existing = self._cards[task.task_id]
            existing.bind_task(task)
            return existing

        card = TaskCardWidget(task, parent=self._container)
        card.action_requested.connect(self._on_card_action)
        self._cards[task.task_id] = card

        # 하단 stretch 바로 앞에 위젯 삽입
        self._layout.insertWidget(self._layout.count() - 1, card)
        self._adjust_height()
        return card

    def remove_card(self, task_id: str) -> bool:
        """지정된 ID의 카드를 컨테이너에서 제거한다."""
        card = self._cards.pop(task_id, None)
        if card is None:
            return False

        self._layout.removeWidget(card)
        card.deleteLater()
        self._adjust_height()
        return True

    def _adjust_height(self) -> None:
        count = len(self._cards)
        if count == 0:
            self.setFixedHeight(0)
        else:
            self.setFixedHeight(min(304, count * 76))

    def clear_cards(self) -> None:
        """모든 카드를 제거한다."""
        for tid in list(self._cards.keys()):
            self.remove_card(tid)

    def bind_task_manager(self, tm: TaskManager) -> None:
        """TaskManager 인스턴스를 바인딩하여 태스크 수명주기 시그널을 자동 연결한다."""
        self._task_manager = tm

        tm.task_added.connect(self.add_card)
        tm.task_removed.connect(self.remove_card)
        tm.task_state_changed.connect(self._on_task_state_changed)
        tm.task_progress.connect(self._on_task_progress)

    def _on_task_state_changed(self, task_id: str, state: TaskState) -> None:
        card = self._cards.get(task_id)
        if card is not None:
            card.update_state(state)

    def _on_task_progress(self, task_id: str, payload: dict) -> None:
        card = self._cards.get(task_id)
        if card is not None:
            pct = float(payload.get("percent", 0.0) or 0.0)
            speed = str(payload.get("speed", "") or "")
            eta = str(payload.get("eta", "") or "")
            card.update_progress(pct, speed, eta)

    def _on_card_action(self, action: str, task_id: str) -> None:
        """카드 액션을 수집하여 TaskManager 조작 또는 상위 시그널로 중계."""
        if self._task_manager is not None:
            if action == "start":
                self._task_manager.start_task(task_id)
            elif action == "pause":
                self._task_manager.pause_task(task_id)
            elif action == "abort":
                task = self._task_manager.get_task(task_id)
                if task and task.state in (
                    TaskState.FINISHED,
                    TaskState.FAILED,
                    TaskState.ABORTED,
                    TaskState.QUEUED,
                ):
                    self._task_manager.remove_task(task_id)
                else:
                    self._task_manager.abort_task(task_id)
            elif action == "retry":
                self._task_manager.retry_task(task_id)

        # 상위 뷰/창으로도 항상 브로드캐스트 (folder, play, options 등 처리용)
        self.card_action_requested.emit(action, task_id)

