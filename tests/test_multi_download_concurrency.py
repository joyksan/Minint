### test_multi_download_concurrency.py - 다중 다운로드 동시성 및 E2E 파이프라인 검증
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


class TestMultiDownloadConcurrencyE2E:
    """다중 다운로드 동시성 제어 및 독립 상태 머신 E2E 시나리오."""

    def test_multi_concurrency_pipeline_execution(self, qapp) -> None:
        created_workers: dict[str, MockWorker] = {}

        def worker_factory(*args, **kwargs) -> MockWorker:
            w = MockWorker(*args, **kwargs)
            targets = kwargs.get("targets") or (args[0] if args else [])
            created_workers[targets[0]] = w
            return w

        # 최대 2개 동시 실행
        tm = TaskManager(max_concurrent=2, worker_factory=worker_factory)
        view = TaskListView()
        view.bind_task_manager(tm)

        tasks = [
            DownloadTask(url=f"https://youtu.be/vod_{i}", task_id=f"t{i}", platform="YOUTUBE")
            for i in range(4)
        ]

        # 4개 태스크 순차 큐잉
        for t in tasks:
            tm.add_task(t, auto_start=True)
        qapp.processEvents()

        assert view.card_count == 4
        assert tm.running_count == 2
        assert tm.queued_count == 2

        # t0, t1 실행 중 / t2, t3 대기 중
        assert tasks[0].state == TaskState.DOWNLOADING
        assert tasks[1].state == TaskState.DOWNLOADING
        assert tasks[2].state == TaskState.QUEUED
        assert tasks[3].state == TaskState.QUEUED

        # 개별 진행률 갱신 검증 (독립 격리)
        tm.update_task_progress("t0", pct=35.0, speed="10 MB/s", eta="00:20")
        tm.update_task_progress("t1", pct=85.0, speed="20 MB/s", eta="00:03")
        qapp.processEvents()

        c0 = view.get_card("t0")
        c1 = view.get_card("t1")
        assert c0.lbl_pct.text() == "35%"
        assert c1.lbl_pct.text() == "85%"

        # t0 완료 -> t2가 자동으로 즉시 기동되어야 함
        w0 = created_workers["https://youtu.be/vod_0"]
        w0.simulate_finish(success_count=1, fail_count=0)
        qapp.processEvents()

        assert tasks[0].state == TaskState.FINISHED
        assert tasks[2].state == TaskState.DOWNLOADING
        assert tm.running_count == 2
        assert tm.queued_count == 1

        # t1 중단 (Abort) -> 격리 킬체인 및 t3 자동 기동
        w1 = created_workers["https://youtu.be/vod_1"]
        tm.abort_task("t1")
        qapp.processEvents()

        assert w1._live_state["canceled"] is True
        assert tasks[1].state == TaskState.ABORTED
        assert tasks[3].state == TaskState.DOWNLOADING
        assert tm.running_count == 2
        assert tm.queued_count == 0

        # 남은 t2, t3 완료
        all_finished = False

        def _on_all_finished():
            nonlocal all_finished
            all_finished = True

        tm.all_tasks_finished.connect(_on_all_finished)

        w2 = created_workers["https://youtu.be/vod_2"]
        w3 = created_workers["https://youtu.be/vod_3"]
        w2.simulate_finish(1, 0)
        w3.simulate_finish(1, 0)
        qapp.processEvents()

        assert tasks[2].state == TaskState.FINISHED
        assert tasks[3].state == TaskState.FINISHED
        assert tm.running_count == 0
        assert all_finished is True

        # Plan [18] HistoryStore 연계 직렬화 스키마 검증
        for t in tasks:
            record = t.to_history_record()
            assert "task_id" in record
            assert "url" in record
            assert "status" in record
            assert record["status"] in ("FINISHED", "ABORTED")

