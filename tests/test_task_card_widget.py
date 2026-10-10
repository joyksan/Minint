### test_task_card_widget.py - TaskCardWidget 단위 테스트
from __future__ import annotations

import pytest
from PySide6.QtWidgets import QApplication

from minint.core.task_model import DownloadTask, TaskState
from minint.ui.components.task_card import TaskCardWidget, render_gauge_bar
from minint.ui.theme import TASK_CARD_H


@pytest.fixture
def qapp():
    return QApplication.instance() or QApplication([])


class TestRenderGaugeBar:
    """게이지 바 렌더링 순수 함수 단위 테스트."""

    def test_empty_gauge(self) -> None:
        bar = render_gauge_bar(0.0, width=16)
        assert bar == "┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈"

    def test_full_gauge(self) -> None:
        bar = render_gauge_bar(100.0, width=16)
        assert bar == "━━━━━━━━━━━━━━━━"

    def test_partial_gauge(self) -> None:
        bar = render_gauge_bar(50.0, width=16)
        assert "━" in bar
        assert "╸" in bar
        assert "┈" in bar
        assert len(bar) == 16


class TestTaskCardWidgetGeometry:
    """4줄 고정 높이 72px 불변식 검증."""

    def test_fixed_height_across_all_states(self, qapp) -> None:
        task = DownloadTask(url="https://youtu.be/sample", task_id="t1", platform="YOUTUBE")
        card = TaskCardWidget(task)

        assert card.height() == TASK_CARD_H
        assert card.height() == 72

        # 상태를 하나씩 바꾸어도 72px 고정 높이가 보존되어야 함
        for st in TaskState:
            card.update_state(st)
            assert card.height() == 72


class TestTaskCardWidgetButtonVisibility:
    """5대 상태별 버튼 노출 및 숨김 검증."""

    def test_ready_state_buttons(self, qapp) -> None:
        task = DownloadTask(url="https://youtu.be/sample", task_id="t1", state=TaskState.READY)
        card = TaskCardWidget(task)

        assert not card.btn_start.isHidden()
        assert not card.btn_options.isHidden()
        assert not card.btn_folder.isHidden()
        assert not card.btn_abort.isHidden()

        assert card.btn_pause.isHidden()
        assert card.btn_play.isHidden()
        assert card.btn_retry.isHidden()

    def test_downloading_state_buttons(self, qapp) -> None:
        task = DownloadTask(url="https://youtu.be/sample", task_id="t1", state=TaskState.DOWNLOADING)
        card = TaskCardWidget(task)

        assert not card.btn_pause.isHidden()
        assert not card.btn_folder.isHidden()
        assert not card.btn_abort.isHidden()

        assert card.btn_start.isHidden()
        assert card.btn_options.isHidden()
        assert card.btn_play.isHidden()
        assert card.btn_retry.isHidden()

    def test_finished_state_buttons(self, qapp) -> None:
        task = DownloadTask(url="https://youtu.be/sample", task_id="t1", state=TaskState.FINISHED)
        card = TaskCardWidget(task)

        assert not card.btn_play.isHidden()
        assert not card.btn_folder.isHidden()
        assert not card.btn_retry.isHidden()
        assert not card.btn_abort.isHidden()

        assert card.btn_start.isHidden()
        assert card.btn_options.isHidden()
        assert card.btn_pause.isHidden()

    def test_paused_state_buttons(self, qapp) -> None:
        task = DownloadTask(url="https://youtu.be/sample", task_id="t1", state=TaskState.PAUSED)
        card = TaskCardWidget(task)

        assert not card.btn_start.isHidden()
        assert not card.btn_folder.isHidden()
        assert not card.btn_retry.isHidden()
        assert not card.btn_abort.isHidden()

        assert card.btn_options.isHidden()
        assert card.btn_pause.isHidden()
        assert card.btn_play.isHidden()

    def test_failed_and_aborted_state_buttons(self, qapp) -> None:
        for st in (TaskState.FAILED, TaskState.ABORTED):
            task = DownloadTask(url="https://youtu.be/sample", task_id="t1", state=st)
            card = TaskCardWidget(task)

            assert not card.btn_folder.isHidden()
            assert not card.btn_retry.isHidden()
            assert not card.btn_abort.isHidden()

            assert card.btn_start.isHidden()
            assert card.btn_options.isHidden()
            assert card.btn_pause.isHidden()
            assert card.btn_play.isHidden()


class TestTaskCardWidgetActionsAndSignals:
    """버튼 클릭 시 action_requested 시그널 방출 검증."""

    def test_button_clicks_emit_action_signals(self, qapp) -> None:
        task = DownloadTask(url="https://youtu.be/sample", task_id="t99", state=TaskState.READY)
        card = TaskCardWidget(task)

        actions: list[tuple[str, str]] = []
        card.action_requested.connect(lambda act, tid: actions.append((act, tid)))

        card.btn_start.click()
        assert len(actions) == 1
        assert actions[-1] == ("start", "t99")

        card.btn_folder.click()
        assert len(actions) == 2
        assert actions[-1] == ("folder", "t99")

        card.btn_abort.click()
        assert len(actions) == 3
        assert actions[-1] == ("abort", "t99")


class TestTaskCardWidgetProgressUpdate:
    """진행률 및 레이블 갱신 검증."""

    def test_progress_update_reflects_in_labels(self, qapp) -> None:
        task = DownloadTask(
            url="https://youtu.be/sample",
            task_id="t42",
            state=TaskState.DOWNLOADING,
            platform="YOUTUBE",
            author="SampleAuthor",
            title="SampleTitle",
        )
        card = TaskCardWidget(task)

        assert "SampleAuthor" in card.lbl_title.text()
        assert "YOUTUBE" in card.lbl_gutter.text()

        card.update_progress(45.5, speed="12.4 MB/s", eta="00:18")

        assert card.lbl_pct.text() == "45%"
        assert "12.4 MB/s" in card.lbl_status.text()
        assert "00:18" in card.lbl_status.text()
        assert "[t42]" in card.lbl_id.text()

