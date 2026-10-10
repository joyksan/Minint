### test_task_manager_integration.py - TaskManager와 MainWindow / UI 배선 통합 테스트
from __future__ import annotations

import os
import tempfile
from unittest.mock import patch

import pytest
from PySide6.QtWidgets import QApplication

from minint.core.task_model import TaskState
from minint.ui.main_window import MainWindow


@pytest.fixture
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def win(qapp):
    with patch.object(MainWindow, "_start_update_check", lambda self: None):
        w = MainWindow()
        # POT prewarm 및 네트워크 작업 비활성화
        if hasattr(w, "_pot_manager") and w._pot_manager:
            w._pot_manager.ensure_ready = lambda *a, **k: None
        try:
            yield w
        finally:
            if hasattr(w, "_pot_manager") and w._pot_manager:
                w._pot_manager.cancel()
            w._on_destroyed_unsubscribe()
            w.hide()
            w.deleteLater()
            qapp.processEvents()


class TestActionBarToTaskManagerWiring:
    """액션바 입력 및 TXT 로드와 TaskManager / TaskListView 연동 검증."""

    def test_main_window_has_task_manager_and_list_view(self, win) -> None:
        assert hasattr(win, "task_manager")
        assert hasattr(win, "task_list_view")
        assert win.task_manager is not None
        assert win.task_list_view is not None
        assert win.task_list_view.card_count == 0

    def test_enqueue_multiple_urls_creates_cards_in_queued_state(self, win, qapp) -> None:
        urls = [
            "https://youtu.be/test_url_1",
            "https://youtu.be/test_url_2",
            "https://chzzk.naver.com/video/9999",
        ]

        created = win.enqueue_urls_to_task_manager(urls)
        qapp.processEvents()

        assert len(created) == 3
        assert win.task_manager.total_count == 3
        assert win.task_list_view.card_count == 3

        # 모든 태스크가 대기(QUEUED) 상태로 안착
        for t in created:
            assert t.state == TaskState.QUEUED
            card = win.task_list_view.get_card(t.task_id)
            assert card is not None
            assert card.lbl_status.text() == "ready"

    def test_pick_txt_from_path_enqueues_tasks(self, win, qapp) -> None:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".txt", delete=False) as f:
            f.write("# comment\nhttps://youtu.be/from_txt_1\nhttps://youtu.be/from_txt_2\n")
            txt_path = f.name

        try:
            win.pick_txt_from_path(txt_path)
            qapp.processEvents()
            assert win.task_manager.total_count >= 2
            urls_in_manager = [t.url for t in win.task_manager.list_tasks()]
            assert "https://youtu.be/from_txt_1" in urls_in_manager
            assert "https://youtu.be/from_txt_2" in urls_in_manager
            assert win.task_list_view.card_count >= 2
        finally:
            try:
                os.remove(txt_path)
            except OSError:
                pass

    def test_analyze_success_syncs_metadata_and_transitions_to_ready(self, win, qapp) -> None:
        target_url = "https://youtu.be/analyzed_vid"
        win.enqueue_urls_to_task_manager([target_url])
        qapp.processEvents()

        task = next(t for t in win.task_manager.list_tasks() if t.url == target_url)
        assert task.state == TaskState.QUEUED

        # 분석 성공 시뮬레이션
        mock_data = {
            "info": {
                "title": "테스트 비디오 제목",
                "uploader": "테스트 채널",
                "resolution": "1080p60",
                "kind": "vod",
                "format_id": "399+251",
            },
            "v_list": [],
            "a_list": [],
        }
        win.action_bar.url_input.setText(target_url)
        win.ctrl._set_analyzing(True)
        win.base_anim_url = target_url
        win.on_analyze_success(mock_data)
        qapp.processEvents()

        # 태스크가 READY 상태로 전이되고 메타데이터가 채워졌는지 검증
        assert task.state == TaskState.READY
        assert task.title == "테스트 비디오 제목"
        assert task.author == "테스트 채널"
        assert task.resolution == "1080p60"

        # 카드에도 UI가 반영되었는지 확인
        card = win.task_list_view.get_card(task.task_id)
        assert card is not None
        assert "테스트 비디오 제목" in card.lbl_title.text()
        assert "1080p60" in card.lbl_lead.text()
        assert not card.btn_start.isHidden()

    def test_single_url_run_analysis_creates_and_shows_task_card(self, win, qapp) -> None:
        target_url = "https://youtu.be/single_vid"
        win.action_bar.url_input.setText(target_url)

        with patch.object(win.ctrl, "spawn_analyzer", return_value=None):
            win.run_analysis()
            qapp.processEvents()

        # 1) TaskCard가 생성되고 TaskListView가 노출되었는지 검증
        assert win.task_list_view.card_count == 1
        assert not win.task_list_view.isHidden()

        task = next(t for t in win.task_manager.list_tasks() if t.url == target_url)
        assert task.state == TaskState.ANALYZING

        card = win.task_list_view.get_card(task.task_id)
        assert card is not None
        assert card.lbl_badge.text() == "ANALYZING"

        # 2) 분석 완료 시 메타데이터와 READY 배지 전환
        mock_data = {
            "info": {"title": "싱글 비디오", "uploader": "유튜버", "resolution": "720p", "kind": "vod"},
            "v_list": [],
            "a_list": [],
        }
        win.ctrl._set_analyzing(True)
        win.on_analyze_success(mock_data)
        qapp.processEvents()

        assert task.state == TaskState.READY
        assert card.lbl_badge.text() == "READY"
        assert "싱글 비디오" in card.lbl_title.text()

        # 3) 다운로드 시작 시 DOWNLOADING 전이
        with patch.object(win.ctrl, "spawn_worker", return_value=None):
            win.download_coord._start_download([target_url], "auto", "auto")
            qapp.processEvents()
        assert task.state == TaskState.DOWNLOADING
        assert card.lbl_badge.text() == "DOWNLOADING"

        # 4) 진행률 틱 반영 검증
        from minint.core.diagnostics.log_event import LogEvent

        tick_ev = LogEvent(msg="downloading...", pct=55.0, speed="12 MB/s", is_progress=True)
        win._render_concise(tick_ev)
        qapp.processEvents()

        assert card.lbl_pct.text() == "55%"
        assert "12 MB/s" in card.lbl_status.text()

        # 5) 완료 시 FINISHED / DONE 배지 전환
        win.download_coord.on_download_finished(1, 0)
        qapp.processEvents()
        assert task.state == TaskState.FINISHED
        assert card.lbl_badge.text() == "DONE"
