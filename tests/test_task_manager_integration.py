### test_task_manager_integration.py - TaskManager와 MainWindow / UI 배선 통합 테스트
from __future__ import annotations

import os
import tempfile
from unittest.mock import patch

import pytest
from PySide6.QtWidgets import QApplication

from minint.core.task_model import TaskState
from minint.media.variant import variants_from_lists
from minint.ui.main_window import MainWindow
from tests.support import call_view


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
    """액션바 입력 및 TXT 로드와 TaskManager 백엔드 연동 검증 (순수 콘솔 뷰포트)."""

    def test_main_window_has_task_manager_and_console(self, win) -> None:
        assert hasattr(win, "task_manager")
        assert hasattr(win, "console")
        assert win.task_manager is not None
        assert win.console is not None

    def test_enqueue_multiple_urls_creates_tasks_in_queued_state(self, win, qapp) -> None:
        urls = [
            "https://youtu.be/test_url_1",
            "https://youtu.be/test_url_2",
            "https://chzzk.naver.com/video/9999",
        ]

        created = win.enqueue_urls_to_task_manager(urls)
        qapp.processEvents()

        assert len(created) == 3
        assert win.task_manager.total_count == 3

        # 모든 태스크가 대기(QUEUED) 상태로 안착
        for t in created:
            assert t.state == TaskState.QUEUED
            task_in_mgr = win.task_manager.get_task(t.task_id)
            assert task_in_mgr is not None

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
        finally:
            try:
                os.remove(txt_path)
            except OSError:
                pass

    def test_txt_drop_signal_loads_file_without_dialog(self, win, qapp) -> None:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".txt", delete=False) as f:
            f.write("https://youtu.be/dropped_txt\n")
            txt_path = f.name

        try:
            with patch(
                "minint.ui.input_surface.QFileDialog.getOpenFileName",
                return_value=("", ""),
            ) as dialog:
                win.action_bar.load_txt_requested.emit(txt_path)
                qapp.processEvents()
                dialog.assert_not_called()

            urls = [t.url for t in win.task_manager.list_tasks()]
            assert "https://youtu.be/dropped_txt" in urls
        finally:
            try:
                os.remove(txt_path)
            except OSError:
                pass

    def test_txt_button_signal_opens_dialog(self, win, qapp) -> None:
        picked = os.path.join(tempfile.gettempdir(), "picked.txt")
        with patch(
            "minint.ui.input_surface.QFileDialog.getOpenFileName",
            return_value=(picked, ""),
        ) as dialog:
            win.action_bar.txt_requested.emit()
            qapp.processEvents()
            dialog.assert_called_once()

        assert win.action_bar.url_input.text() == os.path.normpath(picked)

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
            "variants": variants_from_lists([], []),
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

    def test_single_url_run_analysis_updates_task_manager_and_progress(self, win, qapp) -> None:
        target_url = "https://youtu.be/single_vid"
        win.action_bar.url_input.setText(target_url)

        with patch.object(win.ctrl, "spawn_analyzer", return_value=None):
            win.run_analysis()
            qapp.processEvents()

        task = next(t for t in win.task_manager.list_tasks() if t.url == target_url)
        assert task.state == TaskState.ANALYZING

        # 2) 분석 완료 시 메타데이터와 READY 배지 전환
        mock_data = {
            "info": {"title": "싱글 비디오", "uploader": "유튜버", "resolution": "720p", "kind": "vod"},
            "variants": variants_from_lists([], []),
        }
        win.ctrl._set_analyzing(True)
        win.on_analyze_success(mock_data)
        qapp.processEvents()

        assert task.state == TaskState.READY
        assert task.title == "싱글 비디오"

        # 2b) READY 카드 시드 — 빈 트랙 + 7버튼 3줄
        # [X-1] 시드가 버스로 와서 비동기 — 한 번 더 펌프한다.
        qapp.processEvents()
        card_ids = {
            r.component_id
            for r in win.console.rows()
            if (r.component_id or "").startswith("card_")
        }
        assert card_ids >= {
            f"card_{task.task_id}#l1",
            f"card_{task.task_id}#l2",
            f"card_{task.task_id}#l3",
        }

        # 3) 다운로드 시작 시 DOWNLOADING 전이 (+ worker_cfg 태스크 스탬프)
        spawned: dict = {}

        def _capture(*args, **kwargs):
            spawned["cfg"] = args[1] if len(args) > 1 else kwargs.get("worker_cfg")

        with patch.object(win.ctrl, "spawn_worker", _capture):
            call_view(win.download_coord, '_start_download', [target_url], 'auto', 'auto')
            qapp.processEvents()
        assert spawned["cfg"]["task_id"] == task.task_id
        assert task.state == TaskState.DOWNLOADING

        # 4) 진행률 틱 반영 검증 (실 파이프라인처럼 component_id 귀속)
        from minint.foundation.diagnostics.log_event import LogEvent

        tick_ev = LogEvent(msg="downloading...", pct=55.0, speed="12 MB/s", is_progress=True)
        tick_ev.component_id = f"dl_task_{task.task_id}"
        ret = win._render_concise(tick_ev)
        qapp.processEvents()

        assert ret is None
        assert task.progress_pct == 55.0
        assert task.speed == "12 MB/s"

        # 4b) 카드 3행도 같은 틱으로 제자리 갱신 (시드는 기동 시점에 완료)
        l3 = next(
            r
            for r in win.console.rows()
            if r.component_id == f"card_{task.task_id}#l3"
        )
        assert "55%" in l3.text

        # 5) 완료 시 FINISHED 전환
        win.download_coord.on_download_finished(1, 0)
        qapp.processEvents()
        assert task.state == TaskState.FINISHED


class TestCardActionDispatch:
    """카드 액션 실배송 — abort(제거)·copy(클립보드)·핸들러 장착 검증."""

    def test_abort_on_queued_removes_task(self, win, qapp) -> None:
        target_url = "https://youtu.be/dispatch_abort"
        win.enqueue_urls_to_task_manager([target_url])
        qapp.processEvents()
        task = next(t for t in win.task_manager.list_tasks() if t.url == target_url)

        win._on_card_action_requested("abort", task.task_id)
        qapp.processEvents()

        assert win.task_manager.get_task(task.task_id) is None

    def test_copy_puts_url_on_clipboard(self, win, qapp) -> None:
        from PySide6.QtWidgets import QApplication

        target_url = "https://youtu.be/dispatch_copy"
        win.enqueue_urls_to_task_manager([target_url])
        qapp.processEvents()
        task = next(t for t in win.task_manager.list_tasks() if t.url == target_url)

        win._on_card_action_requested("copy", task.task_id)
        qapp.processEvents()

        assert QApplication.clipboard().text() == target_url

    def test_fmt_confirm_updates_task_card(self, win, qapp) -> None:
        from minint.core.task_model import DownloadTask, TaskState
        from minint.ui.task_card_console import seed_task_card

        url = "https://youtu.be/fmt_sync"
        t = DownloadTask(url=url, task_id="t_fmt", state=TaskState.READY)
        t.variants = variants_from_lists([
            {"format_id": "312", "height": 1080, "fps": 60, "vcodec": "avc1"},
            {"format_id": "399", "height": 720, "fps": 30, "vcodec": "av01"},
        ], [{"format_id": "251", "acodec": "opus"}])
        win.task_manager.add_task(t, auto_start=False)
        seed_task_card(win.console, t)
        qapp.processEvents()
        assert "1080p60" in "\n".join(win.console.text_lines())

        win.action_bar.url_input.setText(url)
        call_view(win, '_on_format_confirmed', '399', '251')
        qapp.processEvents()

        assert (t.selected_v_id, t.selected_a_id) == ("399", "251")
        doc = "\n".join(win.console.text_lines())
        assert "720p30" in doc
        assert "(399+251)" in doc

    def test_fmt_confirm_combined_id_resolves(self, win, qapp) -> None:
        from minint.core.task_model import DownloadTask, TaskState
        from minint.ui.task_card_console import seed_task_card

        url = "https://youtu.be/fmt_combo"
        t = DownloadTask(url=url, task_id="t_combo", state=TaskState.READY)
        t.variants = variants_from_lists([
            {"format_id": "303", "height": 1080, "fps": 60, "vcodec": "avc1"},
            {"format_id": "399", "height": 720, "fps": 30, "vcodec": "av01"},
        ], [{"format_id": "249-drc", "acodec": "opus"}])
        win.task_manager.add_task(t, auto_start=False)
        seed_task_card(win.console, t)
        qapp.processEvents()

        win.action_bar.url_input.setText(url)
        call_view(win, '_on_format_confirmed', '303+249-drc', '249-drc')
        qapp.processEvents()

        assert (t.selected_v_id, t.selected_a_id) == ("303", "249-drc")
        assert "(303+249-drc)" in "\n".join(win.console.text_lines())

    def test_pick_move_updates_task_card_live(self, win, qapp) -> None:
        """피커 이동(_refresh_pick_spec)이 Enter 없이 1번 카드 L2를 갱신한다."""
        from types import SimpleNamespace

        from minint.core.task_model import DownloadTask, TaskState
        from minint.ui.task_card_console import seed_task_card

        url = "https://youtu.be/fmt_live"
        t = DownloadTask(url=url, task_id="t_live", state=TaskState.READY)
        t.variants = variants_from_lists([
            {"format_id": "401", "height": 2160, "fps": 60, "vcodec": "av01"},
            {"format_id": "303", "height": 1080, "fps": 60, "vcodec": "avc1"},
        ], [
            {"format_id": "251", "acodec": "opus"},
            {"format_id": "249-drc", "acodec": "opus"},
        ])
        win.task_manager.add_task(t, auto_start=False)
        seed_task_card(win.console, t)
        qapp.processEvents()
        assert "(401+251)" in "\n".join(win.console.text_lines())

        win.action_bar.url_input.setText(url)
        win.base_anim_url = url
        win.state.analysis.pick_targets = [url]
        win.state.analysis.extracted_seq = 7
        win._format_picker_controller = SimpleNamespace(
            selected_video_id="303",
            selected_audio_id="249-drc",
            _data_seq=7,
        )
        call_view(win, '_refresh_pick_spec')
        qapp.processEvents()

        assert (t.selected_v_id, t.selected_a_id) == ("303", "249-drc")
        assert "(303+249-drc)" in "\n".join(win.console.text_lines())

    def test_task_click_handler_installed(self, win) -> None:
        assert win.te_concise.task_click_handler == win._on_task_card_click

    def test_analyze_success_infers_shorts_kind(self, win, qapp) -> None:
        target_url = "https://www.youtube.com/shorts/abc123XYZ78"
        win.enqueue_urls_to_task_manager([target_url])
        qapp.processEvents()
        task = next(t for t in win.task_manager.list_tasks() if t.url == target_url)

        win.action_bar.url_input.setText(target_url)
        win.ctrl._set_analyzing(True)
        win.base_anim_url = target_url
        win.on_analyze_success(
            {
                "info": {
                    "title": "숏츠",
                    "uploader": "채널",
                    "media_type": "short",
                },
                "variants": variants_from_lists([], []),
            }
        )
        qapp.processEvents()

        assert task.kind == "shorts"

    def test_analyze_success_infers_live_kind(self, win, qapp) -> None:
        target_url = "https://chzzk.naver.com/live/abc"
        win.enqueue_urls_to_task_manager([target_url])
        qapp.processEvents()
        task = next(t for t in win.task_manager.list_tasks() if t.url == target_url)

        win.action_bar.url_input.setText(target_url)
        win.ctrl._set_analyzing(True)
        win.base_anim_url = target_url
        win.on_analyze_success(
            {
                "info": {"title": "라이브", "uploader": "스트리머", "is_live": True},
                "variants": variants_from_lists([], []),
            }
        )
        qapp.processEvents()

        assert task.kind == "live"

    def test_live_tick_advances_step_and_suppressed(self, win, qapp) -> None:
        from minint.core.task_model import DownloadTask, TaskState
        from minint.foundation.diagnostics.log_event import LogEvent

        task = DownloadTask(
            url="https://chzzk.naver.com/live/abc",
            task_id="t_live",
            state=TaskState.QUEUED,
            kind="live",
        )
        win.task_manager.add_task(task, auto_start=False)
        task.transition_to(TaskState.DOWNLOADING)
        cid = "dl_task_t_live"
        ev = LogEvent(msg="pulse", is_progress=True)
        ev.component_id = cid

        ret = win._render_concise(ev)
        qapp.processEvents()

        assert ret is None
        assert task.live_step == 1
        assert not [
            r for r in win.console.rows() if (r.component_id or "") == cid
        ]


class TestConclusionIntake:
    """결론 흡수 + TUI 억제 — 카드는 상태에서, 증거는 F12에."""

    def _downloading_task(self, win, url: str, task_id: str):
        from minint.core.task_model import DownloadTask, TaskState

        task = DownloadTask(url=url, task_id=task_id, state=TaskState.QUEUED)
        win.task_manager.add_task(task, auto_start=False)
        task.transition_to(TaskState.READY)
        task.transition_to(TaskState.DOWNLOADING)
        return task

    def test_success_conclusion_absorbed_and_suppressed(
        self, win, qapp, tmp_path
    ) -> None:
        from minint.foundation.diagnostics.log_event import LogEvent

        task = self._downloading_task(win, "https://youtu.be/conc_intake", "t_conc")
        target = tmp_path / "vid.mp4"
        target.write_bytes(b"x" * 1500)
        cid = f"batch_task_{task.task_id}"
        ev = LogEvent(msg="finished", is_progress=True, media_ref=str(target))
        ev.component_id = cid

        ret = win._render_concise(ev)
        qapp.processEvents()

        assert ret is None
        assert task.file_path == str(target)
        assert task.file_size == 1500
        assert not [
            r for r in win.console.rows() if r.component_id == cid
        ]

    def test_error_conclusion_sets_error_msg(self, win, qapp) -> None:
        from minint.foundation.diagnostics.log_event import LogEvent

        task = self._downloading_task(win, "https://youtu.be/conc_err", "t_err")
        cid = f"dl_task_{task.task_id}"
        ev = LogEvent(
            msg="download failed (Error 403 · check F12)",
            is_progress=True,
            is_error=True,
        )
        ev.component_id = cid

        ret = win._render_concise(ev)
        qapp.processEvents()

        assert ret is None
        assert task.error_msg == "download failed (Error 403 · check F12)"
        assert not [
            r for r in win.console.rows() if r.component_id == cid
        ]


class TestEntryConfirmFanout:
    """ENTRY 확정 → 확정 URL 전량 태스크 등록 (제목 동반)."""

    def test_confirmed_entries_become_tasks(self, win, qapp) -> None:
        entries = [
            {"url": "https://youtu.be/fanout_1", "title": "첫째", "kind": "video"},
            {"title": "둘째", "kind": "video", "url": "https://youtu.be/fanout_2"},
        ]
        call_view(win, '_on_entry_confirmed', entries)
        qapp.processEvents()

        by_url = {t.url: t for t in win.task_manager.list_tasks()}
        assert by_url["https://youtu.be/fanout_1"].title == "첫째"
        assert by_url["https://youtu.be/fanout_2"].title == "둘째"
        assert by_url["https://youtu.be/fanout_1"].state == TaskState.QUEUED


class TestBatchStartAndFinish:
    """배치 기동(멤버 매핑·부모 카드) + 실패 URL 귀속 마감."""

    def _two_tasks(self, win, qapp):
        urls = ["https://youtu.be/batch_a", "https://youtu.be/batch_b"]
        win.enqueue_urls_to_task_manager(urls)
        qapp.processEvents()
        tasks = [t for t in win.task_manager.list_tasks() if t.url in urls]
        for t in tasks:
            t.title = f"제목-{t.url[-7:]}"
        return tasks

    def test_multi_start_creates_batch_card(self, win, qapp) -> None:
        from unittest.mock import patch

        tasks = self._two_tasks(win, qapp)
        spawned: dict = {}

        def _capture(*args, **kwargs):
            spawned["cfg"] = args[1] if len(args) > 1 else kwargs.get("worker_cfg")

        with patch.object(win.ctrl, "spawn_worker", _capture):
            call_view(win.download_coord, '_start_download', [t.url for t in tasks], 'auto', 'auto')
            qapp.processEvents()

        cfg = spawned["cfg"]
        assert cfg["member_map"] == {t.url: t.task_id for t in tasks}
        batch = win.task_manager.get_batch(cfg["batch_id"])
        assert batch is not None
        assert [t.task_id for t in win.task_manager.batch_members(batch.batch_id)] == [
            t.task_id for t in tasks
        ]
        cids = {
            r.component_id or ""
            for r in win.console.rows()
            if (r.component_id or "").startswith("card_batch_")
        }
        assert len(cids) == 4  # L4: 4줄 카드
        # 단일 카드는 첫 태스크에도 안 생긴다 (부모 카드만)
        assert not [
            r
            for r in win.console.rows()
            if (r.component_id or "").startswith(f"card_{tasks[0].task_id}")
        ]
        assert all(t.state == TaskState.DOWNLOADING for t in tasks)

    def test_finish_maps_failed_urls(self, win, qapp, monkeypatch) -> None:
        from types import SimpleNamespace

        from minint.core.task_model import TaskState

        tasks = self._two_tasks(win, qapp)
        with patch.object(win.ctrl, "spawn_worker", lambda *a, **k: None):
            call_view(win.download_coord, '_start_download', [t.url for t in tasks], 'auto', 'auto')
            qapp.processEvents()
        by_url = {t.url: t for t in tasks}
        monkeypatch.setattr(
            win.ctrl,
            "worker_dl",
            SimpleNamespace(_ctx=SimpleNamespace(failed_urls=[tasks[0].url])),
            raising=False,
        )
        win.download_coord.on_download_finished(1, 1)
        qapp.processEvents()

        assert by_url[tasks[0].url].state == TaskState.FAILED
        assert by_url[tasks[1].url].state == TaskState.FINISHED
        assert not [
            r
            for r in win.console.rows()
            if r.live
            and (r.component_id or "").startswith("card_batch_")
        ]

    def test_member_tick_promotes_and_refreshes_batch(self, win, qapp) -> None:
        from minint.core.task_model import DownloadTask
        from minint.foundation.diagnostics.log_event import LogEvent
        from minint.ui.task_card_console import seed_batch_card

        tm = win.task_manager
        tasks = [
            DownloadTask(
                url=f"https://youtu.be/mtick_{i}", task_id=f"mt{i}", title=f"멤버{i}"
            )
            for i in range(2)
        ]
        for t in tasks:
            tm.add_task(t, auto_start=False)
        bid = tm.create_batch([t.task_id for t in tasks], title="묶음")
        batch = tm.get_batch(bid)
        seed_batch_card(win.console, batch, tasks)
        qapp.processEvents()

        ev = LogEvent(msg="downloading...", pct=32.0, speed="5 MB/s", is_progress=True)
        ev.component_id = "dl_task_mt1"
        ret = win._render_concise(ev)
        qapp.processEvents()

        assert ret is None
        assert tasks[1].state == TaskState.DOWNLOADING
        assert tasks[1].progress_pct == 32.0
        # [A6] 배치 L3는 pct·speed를 낸다 — 단 멤버 pct가 아니라 **배치 집계**다.
        # 멤버(32%)가 아니라 전체(1/2 → 16%)가 보여야 멤버 교체 시 바가 후퇴하지
        # 않는다(bar-only는 entry picker 미니바의 규칙이지 배치 L3가 아니다).
        _doc = "\n".join(win.console.text_lines())
        assert "╸" in _doc, _doc
        assert "16%" in _doc, _doc
        assert "32%" not in _doc, _doc


class TestBatchActionDispatch:
    """배치 액션 실배송 — R 리스폰·sel·x·위임 검증."""

    def _failed_batch(self, win, qapp):
        from minint.core.task_model import DownloadTask, TaskState

        tasks = [
            DownloadTask(
                url=f"https://youtu.be/bact_{i}",
                task_id=f"ba{i}",
                title=f"멤버{i}",
                state=TaskState.FAILED,
            )
            for i in range(2)
        ]
        for t in tasks:
            win.task_manager.add_task(t, auto_start=False)
        bid = win.task_manager.create_batch(
            [t.task_id for t in tasks], title="묶음", source_url="https://youtu.be/pl"
        )
        return win.task_manager.get_batch(bid), tasks

    def test_retry_multi_restarts_all(self, win, qapp) -> None:
        batch, _members = self._failed_batch(win, qapp)
        with (
            patch.object(win.download_coord, "_start_download") as m_start,
            patch.object(win._pick_ctrl, "_open_batch_entry") as m_entry,
        ):
            win._on_batch_action("retry", batch.batch_id)
            qapp.processEvents()
        assert m_entry.call_count == 0
        assert m_start.call_count == 1
        assert sorted(m_start.call_args[0][0]) == [
            "https://youtu.be/bact_0",
            "https://youtu.be/bact_1",
        ]

    def test_retry_single_restarts_directly(self, win, qapp) -> None:
        from minint.core.task_model import DownloadTask, TaskState

        t = DownloadTask(
            url="https://youtu.be/bact_only", task_id="ba9", state=TaskState.FAILED
        )
        win.task_manager.add_task(t, auto_start=False)
        bid = win.task_manager.create_batch([t.task_id], title="단건")
        with (
            patch.object(win.download_coord, "toggle_download") as m_toggle,
            patch.object(win._pick_ctrl, "_open_batch_entry") as m_entry,
            patch.object(win.download_coord, "_start_download") as m_start,
        ):
            win._on_batch_action("retry", bid)
            qapp.processEvents()
        assert m_start.call_count == 1
        assert m_start.call_args[0][0] == ["https://youtu.be/bact_only"]
        assert m_toggle.call_count == 0
        assert m_entry.call_count == 0

    def test_retry_finished_restarts_all(self, win, qapp) -> None:
        from minint.core.task_model import DownloadTask, TaskState

        t = DownloadTask(
            url="https://youtu.be/bact_ok", task_id="ba8", state=TaskState.FINISHED
        )
        win.task_manager.add_task(t, auto_start=False)
        bid = win.task_manager.create_batch([t.task_id], title="완료묶음")
        with patch.object(win.download_coord, "_start_download") as m_start:
            win._on_batch_action("retry", bid)
            qapp.processEvents()
        # 완주 후 재시작 = 전체 재기동 (수신済み는 시작부 프리필터가 스킵).
        assert m_start.call_count == 1
        assert m_start.call_args[0][0] == ["https://youtu.be/bact_ok"]

    def test_sel_opens_batch_entry(self, win, qapp) -> None:
        batch, _members = self._failed_batch(win, qapp)
        with patch.object(win._pick_ctrl, "_open_batch_entry") as m:
            win._on_batch_action("select", batch.batch_id)
            qapp.processEvents()
        assert m.call_count == 1
        assert len(m.call_args[0][0]) == 2

    def test_abort_terminal_removes_members(self, win, qapp) -> None:
        from minint.ui.task_card_console import seed_batch_card

        batch, members = self._failed_batch(win, qapp)
        seed_batch_card(win.console, batch, members)
        qapp.processEvents()
        win._on_batch_action("abort", batch.batch_id)
        qapp.processEvents()
        assert win.task_manager.get_task("ba0") is None
        assert win.task_manager.get_task("ba1") is None

    def test_pause_delegates_to_coordinator(self, win, qapp) -> None:
        batch, _members = self._failed_batch(win, qapp)
        with patch.object(win.download_coord, "pause_download") as m:
            win._on_batch_action("pause", batch.batch_id)
            qapp.processEvents()
        assert m.call_count == 1

    def test_copy_uses_source_url(self, win, qapp) -> None:
        from PySide6.QtWidgets import QApplication

        batch, _members = self._failed_batch(win, qapp)
        win._on_batch_action("copy", batch.batch_id)
        qapp.processEvents()
        assert QApplication.clipboard().text() == "https://youtu.be/pl"


class TestSingleRerouteAndFmtToggle:
    """단일 카드 재배선 — go는 입력+토글, fmt는 토글."""

    def test_start_routes_to_input_and_toggle(self, win, qapp) -> None:
        from minint.core.task_model import DownloadTask, TaskState

        t = DownloadTask(
            url="https://youtu.be/reroute_1", task_id="rr1", state=TaskState.READY
        )
        win.task_manager.add_task(t, auto_start=False)
        with patch.object(win.download_coord, "toggle_download") as m:
            win._on_card_action_requested("start", "rr1")
            qapp.processEvents()
        assert win.action_bar.url_input.text() == "https://youtu.be/reroute_1"
        assert m.call_count == 1
        assert win.task_manager._workers == {}

    def test_pause_routes_to_coordinator(self, win, qapp) -> None:
        from minint.core.task_model import DownloadTask, TaskState

        t = DownloadTask(
            url="https://youtu.be/reroute_2", task_id="rr2", state=TaskState.DOWNLOADING
        )
        win.task_manager.add_task(t, auto_start=False)
        with patch.object(win.download_coord, "pause_download") as m:
            win._on_card_action_requested("pause", "rr2")
            qapp.processEvents()
        assert m.call_count == 1
        assert t.state == TaskState.DOWNLOADING

    def test_fmt_closes_when_picking(self, win, qapp) -> None:
        from minint.core.task_model import DownloadTask, TaskState

        t = DownloadTask(
            url="https://youtu.be/reroute_3", task_id="rr3", state=TaskState.READY
        )
        win.task_manager.add_task(t, auto_start=False)
        win._startup_completed = True
        win.ctrl._set_picking(True)
        try:
            with (
                patch.object(win._pick_ctrl, "_cancel_pick") as m_cancel,
                patch.object(win._pick_ctrl, "_start_pick_flow") as m_open,
            ):
                win._on_card_action_requested("options", "rr3")
                qapp.processEvents()
            assert m_cancel.call_count == 1
            assert m_open.call_count == 0
        finally:
            win.ctrl._set_picking(False)

    def test_fmt_opens_when_idle(self, win, qapp) -> None:
        from minint.core.task_model import DownloadTask, TaskState

        t = DownloadTask(
            url="https://youtu.be/reroute_4", task_id="rr4", state=TaskState.READY
        )
        win.task_manager.add_task(t, auto_start=False)
        with (
            patch.object(win._pick_ctrl, "_cancel_pick") as m_cancel,
            patch.object(win._pick_ctrl, "_start_pick_flow") as m_open,
        ):
            win._on_card_action_requested("options", "rr4")
            qapp.processEvents()
        assert m_open.call_count == 1
        assert m_open.call_args[0][0] == "https://youtu.be/reroute_4"
        assert m_cancel.call_count == 0


class TestAnalyzeErrorCard:
    """분석 실패 카드 — 정규 요약 + analyzing 소비 + 배치 포맷 전파."""

    def test_error_msg_is_normalized_summary(self, win, qapp) -> None:
        """안내 전용 실패(UNAVAILABLE)는 태스크 회수 + 정규 요약 bare 1줄.

        (a) 처분 — FAILED 전이 대신 제거가 현행. 정규화 의도는 TUI bare줄로
        이식한다: 저수준 원문(AnalysisError(/ErrorCode/detail) 노출 금지.
        """
        from minint.foundation.diagnostics.error_log_handler import (
            AnalysisError,
            ErrorCode,
        )

        # AGE_RESTRICTED는 쿠키 모달을 띄워 headless에서 대기한다 —
        # 터미널 코드(UNAVAILABLE)로 같은 정규화 경로를 검증한다.
        target_url = "https://youtu.be/private_vid"
        win.enqueue_urls_to_task_manager([target_url])
        qapp.processEvents()

        win.action_bar.url_input.setText(target_url)
        win.ctrl._set_analyzing(True)
        win.base_anim_url = target_url
        err = AnalysisError(code=ErrorCode.UNAVAILABLE, detail="raw low-level text")
        win.on_analyze_error(err)
        qapp.processEvents()
        from minint.foundation.diagnostics import raw_log_handler as raw_log

        raw_log.flush()
        qapp.processEvents()

        assert not [t for t in win.task_manager.list_tasks() if t.url == target_url]
        text = "\n".join(win.console.text_lines())
        assert err.summary() in text
        assert "AnalysisError(" not in text
        assert "ErrorCode" not in text
        assert "raw low-level text" not in text

    def test_format_confirm_reaches_batch_members(self, win, qapp) -> None:
        from minint.core.task_model import DownloadTask
        from minint.ui.task_card_console import seed_batch_card

        tm = win.task_manager
        tasks = [
            DownloadTask(url=f"https://youtu.be/bfmt_{i}", task_id=f"bf{i}")
            for i in range(2)
        ]
        for t in tasks:
            tm.add_task(t, auto_start=False)
        bid = tm.create_batch(
            [t.task_id for t in tasks],
            title="묶음",
            source_url="https://youtu.be/playlist_src",
        )
        batch = tm.get_batch(bid)
        seed_batch_card(win.console, batch, tasks)
        qapp.processEvents()

        win.action_bar.url_input.setText("https://youtu.be/playlist_src")
        call_view(win, '_on_format_confirmed', '399', '251')
        qapp.processEvents()

        assert all(
            (t.selected_v_id, t.selected_a_id) == ("399", "251") for t in tasks
        )
        # 배치 L2는 카운트+제목 고정 — 포맷은 다운로드 시 _picked_format으로 탄다
        assert "▪ 1/2 · fin 0 fail 0" in "\n".join(win.console.text_lines())

    def test_empty_url_task_never_matches(self, win, qapp) -> None:
        from minint.core.task_model import DownloadTask, TaskState
        from minint.foundation.diagnostics.error_log_handler import (
            AnalysisError,
            ErrorCode,
        )

        ghost = DownloadTask(url="", task_id="ghost", state=TaskState.QUEUED)
        win.task_manager.add_task(ghost, auto_start=False)
        target_url = "https://youtu.be/real_vid"
        win.enqueue_urls_to_task_manager([target_url])
        qapp.processEvents()

        win.action_bar.url_input.setText(target_url)
        win.ctrl._set_analyzing(True)
        win.base_anim_url = target_url
        win.on_analyze_error(
            AnalysisError(code=ErrorCode.UNAVAILABLE, detail="x")
        )
        qapp.processEvents()

        assert ghost.state == TaskState.QUEUED
        assert ghost.error_msg == ""
        assert not [
            r
            for r in win.console.rows()
            if (r.component_id or "").startswith("card_ghost")
        ]

    def test_botcheck_retry_note_is_f12_only(self, win, qapp, monkeypatch) -> None:
        import minint.foundation.diagnostics.raw_log_handler as raw_mod
        from minint.foundation.diagnostics.error_log_handler import (
            AnalysisError,
            ErrorCode,
        )

        seen = []
        monkeypatch.setattr(
            raw_mod, "raw", lambda tag, ev, **k: seen.append((ev, k)))
        monkeypatch.setattr(win._pot_manager, "is_ready", lambda: True)
        monkeypatch.setattr(win.ctrl, "spawn_analyzer", lambda *a, **k: None)
        win.action_bar.url_input.setText("https://youtu.be/bot_vid")
        win._maybe_retry_analysis(AnalysisError(code=ErrorCode.BOT_CHECK, detail="x"))
        pot_notes = [
            (ev, k)
            for ev, k in seen
            if getattr(ev, "msg", "")
            == "bot-check detected — starting pot server, retrying once"
        ]
        assert pot_notes, "재시도 안내가 발행되지 않았다"
        assert all(k.get("to_tui") is False for _, k in pot_notes)

    def test_tick_title_fills_empty_task_title(self, win, qapp) -> None:
        from minint.core.task_model import DownloadTask, TaskState
        from minint.foundation.diagnostics.log_event import LogEvent
        from minint.ui.task_card_console import seed_task_card

        t = DownloadTask(url="https://youtu.be/notitle_vid", task_id="t_notitle")
        win.task_manager.add_task(t, auto_start=False)
        t.transition_to(TaskState.DOWNLOADING)
        seed_task_card(win.console, t)
        qapp.processEvents()

        ev = LogEvent(msg="downloading...", pct=10.0, is_progress=True)
        ev.component_id = "dl_task_t_notitle"
        ev.title = "뒤늦은제목"
        assert win._render_concise(ev) is None
        qapp.processEvents()

        assert t.title == "뒤늦은제목"
        assert "뒤늦은제목" in "\n".join(win.console.text_lines())

    def test_repeated_failure_shows_card_once_no_tui_line(self, win, qapp) -> None:
        """반복 실패는 bare 1줄로 — 카드 시드 없음, TUI 중복줄 없음."""
        from minint.foundation.diagnostics.error_log_handler import (
            AnalysisError,
            ErrorCode,
        )

        target_url = "https://youtu.be/retry_fail_vid"
        win.enqueue_urls_to_task_manager([target_url])
        qapp.processEvents()

        for _ in range(2):
            win.action_bar.url_input.setText(target_url)
            win.ctrl._set_analyzing(True)
            win.base_anim_url = target_url
            win.on_analyze_error(
                AnalysisError(code=ErrorCode.UNAVAILABLE, detail="x")
            )
            qapp.processEvents()
        from minint.foundation.diagnostics import raw_log_handler as raw_log

        raw_log.flush()
        qapp.processEvents()

        task = [t for t in win.task_manager.list_tasks() if t.url == target_url]
        assert not task  # (a) 처분 — 반복 실패도 회수, FAILED 잔류 없음
        assert not [r for r in win.console.rows()
                    if str(r.component_id or "").startswith("analfail_")]
        text = "\n".join(win.console.text_lines())
        assert "unavailable (check logs (F12))" in text
        assert text.count("unavailable (check logs (F12))") == 1

    def test_success_revives_failed_task_and_clears_slot(self, win, qapp) -> None:
        from minint.core.task_model import DownloadTask, TaskState

        target_url = "https://youtu.be/revived_vid"
        t = DownloadTask(url=target_url, task_id="t_rev", state=TaskState.FAILED)
        win.task_manager.add_task(t, auto_start=False)
        win.console.append(
            "old failure", is_status=False, component_id="analfail_t_rev",
            is_progress=True,
        )
        qapp.processEvents()

        win.action_bar.url_input.setText(target_url)
        win.ctrl._set_analyzing(True)
        win.base_anim_url = target_url
        win.on_analyze_success(
            {"info": {"title": "부활", "uploader": "채널"}, "v_list": [], "a_list": []}
        )
        qapp.processEvents()

        assert t.state == TaskState.READY
        assert t.title == "부활"
        assert not [
            r for r in win.console.rows() if r.component_id == "analfail_t_rev"
        ]
