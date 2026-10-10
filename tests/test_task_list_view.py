### test_task_list_view.py - TaskListView 단위 테스트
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


class TestTaskListViewBasics:
    """TaskListView 카드 추가/제거/조회 기본 동작 검증."""

    def test_add_and_remove_card(self, qapp) -> None:
        view = TaskListView()
        assert view.card_count == 0

        t0 = DownloadTask(url="https://youtu.be/test0", task_id="t0")
        t1 = DownloadTask(url="https://youtu.be/test1", task_id="t1")

        c0 = view.add_card(t0)
        c1 = view.add_card(t1)

        assert view.card_count == 2
        assert view.get_card("t0") is c0
        assert view.get_card("t1") is c1

        # 동일 태스크 중복 추가 시 기존 카드 반환
        assert view.add_card(t0) is c0
        assert view.card_count == 2

        # 개별 제거
        assert view.remove_card("t0") is True
        assert view.card_count == 1
        assert view.get_card("t0") is None

        # 존재하지 않는 카드 제거
        assert view.remove_card("nonexistent") is False

        # 전체 비우기
        view.clear_cards()
        assert view.card_count == 0

    def test_card_action_propagation(self, qapp) -> None:
        view = TaskListView()
        t0 = DownloadTask(url="https://youtu.be/test0", task_id="t0", state=TaskState.READY)
        card = view.add_card(t0)

        received_actions: list[tuple[str, str]] = []
        view.card_action_requested.connect(lambda act, tid: received_actions.append((act, tid)))

        card.btn_start.click()
        assert len(received_actions) == 1
        assert received_actions[0] == ("start", "t0")

        card.btn_folder.click()
        assert len(received_actions) == 2
        assert received_actions[1] == ("folder", "t0")


class TestTaskListViewManagerBinding:
    """TaskManager와의 시그널 자동 바인딩 검증."""

    def test_manager_lifecycle_sync(self, qapp) -> None:
        tm = TaskManager(max_concurrent=1, worker_factory=lambda *a, **kw: MockWorker(*a, **kw))
        view = TaskListView()
        view.bind_task_manager(tm)

        t0 = DownloadTask(url="https://youtu.be/test0", task_id="t0")
        t1 = DownloadTask(url="https://youtu.be/test1", task_id="t1")

        # 1) Manager에 태스크 추가 -> View에 카드 자동 마운트
        tm.add_task(t0)
        tm.add_task(t1)

        assert view.card_count == 2
        c0 = view.get_card("t0")
        c1 = view.get_card("t1")
        assert c0 is not None
        assert c1 is not None

        # 2) 상태 동기화 확인 (t0는 DOWNLOADING, t1은 QUEUED)
        assert c0.task.state == TaskState.DOWNLOADING
        assert c1.task.state == TaskState.QUEUED

        # 3) 진행률 업데이트 동기화
        tm.update_task_progress("t0", pct=77.0, speed="25 MB/s", eta="00:05")
        assert c0.lbl_pct.text() == "77%"
        assert "25 MB/s" in c0.lbl_status.text()

        # 4) 태스크 제거 시 카드 자동 언마운트
        tm.remove_task("t0")
        assert view.card_count == 1
        assert view.get_card("t0") is None
        assert view.get_card("t1") is not None

