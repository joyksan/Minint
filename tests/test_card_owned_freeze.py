### test_card_owned_freeze.py - 태스크 소유 다운로드의 epoch 동결줄 억제
"""재생 큐에 섞여나오던 레거시 잔재 회귀 테스트.

- 일시정지/중단의 즉시 동결줄(`paused`/`user canceled`)은 태스크 소유
  다운로드에서 epoch 슬롯으로 찍히면 카드 밖에 고아 바로 남는다.
  카드가 동결을 그리므로 epoch 방출은 생략해야 한다 (기동부 seed와
  같은 `_task_owned` 규칙).
- 미매칭(구 경로) 다운로드는 epoch 줄을 그대로 낸다.
- 분석済み URL의 재분석은 스킵한다 — 카드 Start의 setText·Enter가
  디바운스를 다시 쏴도 analyzing 유령 + 실행 중 절단이 없어야 한다.

판정은 버퍼 엔트리의 component_id로만 한다 (문자열 파싱 금지).
"""
from __future__ import annotations

from unittest.mock import patch

import pytest
from PySide6.QtTest import QTest

from minint.core.task_model import DownloadTask, TaskState
from minint.media.variant import variants_from_lists
from minint.pipeline.progress_emitter_service import dl_slot_for_epoch
from minint.ui.main_window import MainWindow


@pytest.fixture
def qapp():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


@pytest.fixture
def win(qapp):
    with patch.object(MainWindow, "_start_update_check", lambda self: None):
        w = MainWindow()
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


def _epoch_freeze_entries(win) -> list:
    """epoch 진행 슬롯(`dl_progress[#N]`) 버퍼 엔트리 — 고아 바 후보."""
    prefix = str(dl_slot_for_epoch(0))
    return [
        e for e in win.console._buffer
        if str(e.get("component_id") or "").startswith(prefix)
    ]


def _settle(qapp) -> None:
    from minint.foundation.diagnostics import raw_log_handler as raw_mod

    raw_mod.flush(timeout=2.0)
    QTest.qWait(200)
    raw_mod.flush(timeout=2.0)
    qapp.processEvents()


class TestOwnedFreezeSuppressed:
    def test_pause_owned_emits_no_epoch_line(self, win, qapp) -> None:
        t = DownloadTask(
            url="https://youtu.be/pause_owned",
            task_id="t_pz_own",
            state=TaskState.DOWNLOADING,
        )
        win.task_manager.add_task(t, auto_start=False)
        win.ctrl.begin_download()
        _settle(qapp)
        before = len(_epoch_freeze_entries(win))

        win.download_coord.pause_download()
        _settle(qapp)

        assert t.state == TaskState.PAUSED
        assert len(_epoch_freeze_entries(win)) == before

    def test_pause_legacy_still_emits_epoch_line(self, win, qapp) -> None:
        win.ctrl.begin_download()
        _settle(qapp)
        before = len(_epoch_freeze_entries(win))

        win.download_coord.pause_download()
        _settle(qapp)

        assert len(_epoch_freeze_entries(win)) == before + 1

    def test_abort_owned_emits_no_epoch_line(self, win, qapp) -> None:
        t = DownloadTask(
            url="https://youtu.be/abort_owned",
            task_id="t_ab_own",
            state=TaskState.DOWNLOADING,
        )
        win.task_manager.add_task(t, auto_start=False)
        win.ctrl.begin_download()
        _settle(qapp)
        before = len(_epoch_freeze_entries(win))

        win.download_coord.abort_download()
        _settle(qapp)

        assert t.state == TaskState.ABORTED
        assert len(_epoch_freeze_entries(win)) == before

    def test_abort_legacy_still_emits_epoch_line(self, win, qapp) -> None:
        win.ctrl.begin_download()
        _settle(qapp)
        before = len(_epoch_freeze_entries(win))

        win.download_coord.abort_download()
        _settle(qapp)

        assert len(_epoch_freeze_entries(win)) == before + 1


class TestRedundantAnalysisSkipped:
    def test_run_analysis_skips_analyzed_url(self, win, qapp, monkeypatch) -> None:
        url = "https://youtu.be/abcDEFghijk"
        win.action_bar.url_input.setText(url)
        win.action_bar._analyze_timer.stop()
        win.base_anim_url = url
        win.extracted_data = {"info": {"title": "T"}, "variants": []}
        monkeypatch.setattr(win, "_preflight_deps_check", lambda: True)
        called: list = []
        monkeypatch.setattr(
            win.ctrl, "spawn_analyzer", lambda *a, **k: called.append(a)
        )

        win.run_analysis()
        _settle(qapp)

        assert called == []
        assert win.ctrl.state.analyzing is False


class TestRetryStaysOnCard:
    """FAILED/ABORTED 재시작은 카드 경로 — epoch 종자 없이 카드만 그린다.

    기동 명단에서 빠지면 미매칭→epoch 종자 2줄 + 태스크 없는 워커로
    빠져 카드 밖에 고아 줄을 낳았다 (재시도 실측).
    """

    @pytest.mark.parametrize("state", [TaskState.FAILED, TaskState.ABORTED])
    def test_retry_owned_emits_no_epoch_seed(self, win, qapp, monkeypatch, state) -> None:
        url = "https://youtu.be/retry_owned"
        t = DownloadTask(url=url, task_id="t_retry", state=state)
        t.title = "retry title"
        win.task_manager.add_task(t, auto_start=False)
        win.extracted_data = {"info": {}}
        monkeypatch.setattr(win, "_attach_live_info", lambda targets: targets)
        spawned: list = []
        monkeypatch.setattr(
            win.ctrl, "spawn_worker", lambda *a, **k: spawned.append((a, k))
        )
        _settle(qapp)
        before = len(_epoch_freeze_entries(win))

        win.download_coord._start_download([url], "auto", "auto")
        _settle(qapp)

        assert t.state == TaskState.DOWNLOADING
        assert spawned and spawned[0][0][1].get("task_id") == "t_retry"
        assert len(_epoch_freeze_entries(win)) == before


class TestPickMenuClearsStatus:
    def test_formats_status_cleared_on_table_open(self, win, qapp) -> None:
        from minint.foundation.diagnostics import log_emitter_service as log_emitter

        url = "https://www.youtube.com/watch?v=fmtstatus1"
        win.action_bar.url_input.setText(url)
        win.action_bar._analyze_timer.stop()
        win.append_concise_log(
            log_emitter.emit_event("ANAL", "RUN", "YT", "analyzing formats..."),
            True,
            False,
        )
        _settle(qapp)
        assert "analyzing formats" in "\n".join(win.console.text_lines())
        try:
            win._show_pick_menu(
                {
                    "variants": variants_from_lists([{"format_id": "401", "height": 1080, "fps": 60}], [{"format_id": "251", "acodec": "opus"}]),
                }
            )
            _settle(qapp)
            text = "\n".join(win.console.text_lines())
            assert "analyzing formats" not in text
            assert "PICK FORMATS" in text
        finally:
            win._close_pick()


class TestBatchPlayOpensFolder:
    def test_finished_batch_play_opens_folder(self, win, qapp, monkeypatch) -> None:
        from minint.ui.task_card_batch import batch_noop

        members = [
            DownloadTask(
                url=f"https://youtu.be/batchplay{i}",
                task_id=f"t_bplay{i}",
                state=TaskState.FINISHED,
            )
            for i in range(2)
        ]
        for m in members:
            win.task_manager.add_task(m, auto_start=False)
        bid = win.task_manager.create_batch(
            [m.task_id for m in members],
            title="bplay",
            source_url=members[0].url,
            v_id="auto",
            a_id="auto",
        )
        assert "play" not in batch_noop(TaskState.FINISHED, False)
        calls: list = []
        # [W-13] 폴더 열기 seam이 card_action_coordinator로 이동.
        import minint.ui.card_action_coordinator as _cac

        monkeypatch.setattr(
            _cac, "_open", lambda p: calls.append(p)
        )
        win._on_batch_action("play", bid)
        assert calls == [win.cfg.get("download_path", "")]


class TestAbortUnstuck:
    def test_ready_abort_removes(self, win, qapp) -> None:
        t = DownloadTask(
            url="https://youtu.be/abort_ready",
            task_id="t_abr",
            state=TaskState.READY,
        )
        win.task_manager.add_task(t, auto_start=False)
        win._on_card_action_requested("abort", t.task_id)
        qapp.processEvents()
        assert win.task_manager.get_task(t.task_id) is None

    def test_analyzing_abort_removes_and_abandons(self, win, qapp) -> None:
        url = "https://youtu.be/abort_analyzing"
        t = DownloadTask(url=url, task_id="t_aba", state=TaskState.ANALYZING)
        win.task_manager.add_task(t, auto_start=False)
        win.action_bar.url_input.setText(url)
        win.action_bar._analyze_timer.stop()
        win.base_anim_url = url
        win.ctrl._set_analyzing(True)
        win._on_card_action_requested("abort", t.task_id)
        qapp.processEvents()
        assert win.task_manager.get_task(t.task_id) is None
        assert win.ctrl.state.analyzing is False

    def test_paused_abort_finalizes(self, win, qapp) -> None:
        t = DownloadTask(
            url="https://youtu.be/abort_paused",
            task_id="t_abp",
            state=TaskState.PAUSED,
        )
        win.task_manager.add_task(t, auto_start=False)
        win._on_card_action_requested("abort", t.task_id)
        qapp.processEvents()
        assert win.task_manager.get_task(t.task_id).state == TaskState.ABORTED


class TestTimeoutSeedsNoCard:
    def test_timeout_fails_task_with_bare_line_no_card(self, win, qapp) -> None:
        """타임아웃은 카드 없이 — FAILED 전이 + bare 1줄. 비정상 분석 무스폰."""
        url = "https://youtu.be/timeout_card"
        win.enqueue_urls_to_task_manager([url])
        qapp.processEvents()
        win.action_bar.url_input.setText(url)
        win.action_bar._analyze_timer.stop()
        win.base_anim_url = url
        win.ctrl._set_analyzing(True)
        win._on_analysis_timeout()
        _settle(qapp)
        task = next(t for t in win.task_manager.list_tasks() if t.url == url)
        assert task.state == TaskState.FAILED
        assert task.error_msg == "analysis timeout (retry)"
        text = "\n".join(win.console.text_lines())
        assert text.count("analysis timeout (retry)") == 1
        assert not [
            e for e in win.console._buffer
            if str(e.get("component_id") or "").startswith(f"card_{task.task_id}")
        ]

    def test_timeout_with_title_still_seeds_no_card(self, win, qapp) -> None:
        """제목이 있어도 타임아웃은 무스폰 — 제목 게이트가 아니라 경로 제거."""
        url = "https://youtu.be/timeout_titled"
        win.enqueue_urls_to_task_manager([url])
        qapp.processEvents()
        win.action_bar.url_input.setText(url)
        win.action_bar._analyze_timer.stop()
        win.base_anim_url = url
        win.ctrl._set_analyzing(True)
        task = next(t for t in win.task_manager.list_tasks() if t.url == url)
        task.title = "Timeout Title"
        win._on_analysis_timeout()
        _settle(qapp)
        assert task.state == TaskState.FAILED
        text = "\n".join(win.console.text_lines())
        assert text.count("analysis timeout (retry)") == 1
        assert not [
            e for e in win.console._buffer
            if str(e.get("component_id") or "").startswith(f"card_{task.task_id}")
        ]


class TestStartFlowLeavesNoStatus:
    def test_analyzed_start_flow_card_only(self, win, qapp) -> None:
        from minint.foundation.diagnostics import log_emitter_service as log_emitter

        url = "https://youtu.be/startflow12"
        win.enqueue_urls_to_task_manager([url])
        qapp.processEvents()
        win.action_bar.url_input.setText(url)
        win.action_bar._analyze_timer.stop()
        win.ctrl._set_analyzing(True)
        win.base_anim_url = url
        win.append_concise_log(
            log_emitter.emit_event("ANAL", "RUN", "YT", "analyzing..."),
            True,
            False,
        )
        # bus 전달이 singleShot 정리보다 먼저 끝나야 한다 (prod는 분석
        # 수초 간격으로 보장, 테스트는 폴링으로 맞춘다).
        import time

        deadline = time.monotonic() + 5.0
        while "analyzing" not in "\n".join(win.console.text_lines()) and time.monotonic() < deadline:
            _settle(qapp)
        assert "analyzing" in "\n".join(win.console.text_lines())
        win.on_analyze_success(
            {
                "info": {"title": "VideoTitleX", "uploader": "ChanX"},
                "variants": variants_from_lists([{"format_id": "401", "height": 1080, "fps": 60}], [{"format_id": "251", "acodec": "opus"}]),
            }
        )
        _settle(qapp)
        text = "\n".join(win.console.text_lines())
        assert "analyzing" not in text
        assert "VideoTitleX" in text
