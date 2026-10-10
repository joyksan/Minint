### test_ui_button_wiring.py - TaskCard 기호 버튼 배선 단위/통합 테스트
from __future__ import annotations

import pytest
from PySide6.QtWidgets import QApplication

from minint.control.task_manager import TaskManager
from minint.core.task_model import DownloadTask, TaskState
from minint.ui.components.task_list_view import TaskListView
from tests.test_task_manager import MockWorker


@pytest.fixture
def qapp():
    return QApplication.instance() or QApplication([])


class TestTaskCardButtonWiring:
    """TaskCard의 5대 기호 버튼(▷, ❙❙, ↗, ▶, ✕) 배선 검증."""

    def test_start_and_pause_buttons_wire_to_task_manager(self, qapp) -> None:
        created_workers: list[MockWorker] = []

        def worker_factory(*args, **kwargs) -> MockWorker:
            w = MockWorker(*args, **kwargs)
            created_workers.append(w)
            return w

        tm = TaskManager(max_concurrent=1, worker_factory=worker_factory)
        view = TaskListView()
        view.bind_task_manager(tm)

        task = DownloadTask(url="https://youtu.be/btn_test_1", task_id="t1", state=TaskState.READY)
        tm.add_task(task, auto_start=False)

        card = view.get_card("t1")
        assert card is not None
        assert not card.btn_start.isHidden()

        # 1) ▷ (Start) 클릭 -> TaskManager start_task 호출되어 DOWNLOADING 전이
        card.btn_start.click()
        qapp.processEvents()
        assert task.state == TaskState.DOWNLOADING
        assert tm.running_count == 1
        assert not card.btn_pause.isHidden()

        # 2) ❙❙ (Pause) 클릭 -> TaskManager pause_task 호출되어 PAUSED 전이
        card.btn_pause.click()
        qapp.processEvents()
        assert task.state == TaskState.PAUSED
        assert tm.running_count == 0
        assert not card.btn_start.isHidden()

    def test_abort_and_remove_button_wires_correctly(self, qapp) -> None:
        created_workers: list[MockWorker] = []

        def worker_factory(*args, **kwargs) -> MockWorker:
            w = MockWorker(*args, **kwargs)
            created_workers.append(w)
            return w

        tm = TaskManager(max_concurrent=1, worker_factory=worker_factory)
        view = TaskListView()
        view.bind_task_manager(tm)

        t1 = DownloadTask(url="https://youtu.be/btn_abort_1", task_id="t1")
        tm.add_task(t1, auto_start=True)
        qapp.processEvents()

        card = view.get_card("t1")
        assert card is not None
        assert t1.state == TaskState.DOWNLOADING

        # 1) 실행 중 ✕ (Abort) 클릭 -> 워커 중단 및 ABORTED 전이
        card.btn_abort.click()
        qapp.processEvents()
        assert t1.state == TaskState.ABORTED

        # 2) 중단/종료 상태에서 ✕ (Remove) 클릭 -> 리스트에서 카드 제거
        card.btn_abort.click()
        qapp.processEvents()
        assert view.get_card("t1") is None
        assert tm.get_task("t1") is None

    def test_play_and_folder_actions_propagation(self, qapp) -> None:
        tm = TaskManager(max_concurrent=1)
        view = TaskListView()
        view.bind_task_manager(tm)

        task = DownloadTask(
            url="https://youtu.be/btn_play_1",
            task_id="t2",
            state=TaskState.FINISHED,
            file_path="C:/Downloads/video.mp4",
        )
        tm.add_task(task, auto_start=False)
        qapp.processEvents()

        card = view.get_card("t2")
        assert card is not None
        assert not card.btn_play.isHidden()
        assert not card.btn_folder.isHidden()

        received_actions: list[tuple[str, str]] = []
        view.card_action_requested.connect(lambda act, tid: received_actions.append((act, tid)))

        # 1) ▶ (Play) 클릭 -> "play" 액션 방출
        card.btn_play.click()
        assert ("play", "t2") in received_actions

        # 2) ↗ (Folder) 클릭 -> "folder" 액션 방출
        card.btn_folder.click()
        assert ("folder", "t2") in received_actions
