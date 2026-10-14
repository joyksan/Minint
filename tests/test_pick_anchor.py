### test_pick_anchor.py - 포맷 표 카드 앵커 배치 + 카드 목록 우선 + 중복 제거
"""사진 제보 3종 수정 회귀 테스트.

- 카드 O 표는 해당 카드 3행 바로 아래에 끼운다 (끝 append 금지).
  아래 카드들은 밀려나고 덮어쓰지 않는다.
- 태스크가 포맷 목록을 들고 있으면 전역 세대와 무관하게 재분석 없이 연다.
- youtu.be/xxx와 watch?v=xxx는 같은 영상이라 1장으로 합친다.
- 매칭 없는 분석 실패도 'analyzing...' 상태줄을 남기지 않는다.
"""
from __future__ import annotations

from unittest.mock import patch

import pytest
from PySide6.QtWidgets import QApplication

from minint.core.task_model import DownloadTask, TaskState
from minint.media.variant import variants_from_lists
from minint.ui.log_console import ConciseLogConsole, GridTextEdit, _MediaRef
from minint.ui.main_window import MainWindow
from minint.ui.task_card_console import card_line_id, seed_task_card


@pytest.fixture
def qapp():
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


def _close_te(te: GridTextEdit) -> None:
    app = QApplication.instance()
    try:
        te.hide()
        te.deleteLater()
    except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
        pass
    try:
        if app is not None:
            app.processEvents()
            app.processEvents()
    except Exception:  # noqa: BLE001, S110 — 펌프 실패 무시
        pass


def _task(url, tid, title="제목"):
    t = DownloadTask(url=url, task_id=tid, state=TaskState.READY)
    t.title = title
    t.variants = variants_from_lists([{"format_id": "401", "height": 1080, "fps": 60}], [{"format_id": "251", "acodec": "opus"}])
    return t


class TestInsertAfterComponent:
    def test_places_block_between_cards(self, qapp) -> None:
        te = GridTextEdit()
        te.resize(1600, 900)
        te.show()
        qapp.processEvents()
        try:
            console = ConciseLogConsole(te)
            ta, tb = _task("https://youtu.be/aaa111BBB22", "t_a", "A"), _task(
                "https://youtu.be/bbb222CCC33", "t_b", "B"
            )
            seed_task_card(console, ta)
            seed_task_card(console, tb)
            qapp.processEvents()

            assert console.insert_after_component(
                card_line_id("t_a", 3),
                "PICK MARKER",
                component_id="pick-test",
            ) is True
            doc = te.toPlainText()
            ia = doc.index("O | X", doc.index("A"))
            im = doc.index("PICK MARKER")
            ib = doc.index("B", im)
            assert ia < im < ib

            assert console.replace_component("pick-test", "PICK MARKER2") is True
            assert "PICK MARKER2" in te.toPlainText()
            assert console.remove_component("pick-test") is True
            assert "PICK MARKER2" not in te.toPlainText()
        finally:
            _close_te(te)

    def test_missing_anchor_returns_false(self, qapp) -> None:
        te = GridTextEdit()
        try:
            console = ConciseLogConsole(te)
            assert console.insert_after_component("nope", "x") is False
            assert console.insert_after_component("", "x") is False
        finally:
            _close_te(te)


class TestPickOpensUnderCard:
    def test_table_between_cards(self, win, qapp) -> None:
        ta = _task("https://youtu.be/aaa111BBB22", "t_a", "A")
        tb = _task("https://youtu.be/bbb222CCC33", "t_b", "B")
        win.task_manager.add_task(ta, auto_start=False)
        win.task_manager.add_task(tb, auto_start=False)
        seed_task_card(win.console, ta)
        seed_task_card(win.console, tb)
        qapp.processEvents()
        try:
            win.action_bar.url_input.setText(ta.url)
            win._pick_targets = [ta.url]
            win._show_pick_menu({"variants": ta.variants})
            qapp.processEvents()
            doc = win.console.te.toPlainText()
            ia = doc.index("S | X")
            im = doc.index("PICK FORMATS")
            ib = doc.index("B", im)
            assert ia < im < ib
        finally:
            win._close_pick()


class TestTaskListsOpenWithoutSpawn:
    def test_no_reanalysis_when_task_has_lists(self, win, qapp, monkeypatch) -> None:
        from minint.ui.components.format_picker_overlay import (
            FormatPickerController,
        )

        other = "https://youtu.be/zzz999YYY00"
        win.action_bar.url_input.setText(other)
        win.action_bar._analyze_timer.stop()
        win.base_anim_url = other
        win.extracted_data = {
            "info": {"title": "Other"},
            "variants": variants_from_lists([{"format_id": "999"}], []),
        }
        t = _task("https://youtu.be/aaa111BBB22", "t_a", "A")
        win.task_manager.add_task(t, auto_start=False)
        spawned: list = []
        monkeypatch.setattr(
            win.ctrl, "spawn_analyzer", lambda *a, **k: spawned.append(a)
        )
        try:
            win._start_pick_flow(t.url)
            qapp.processEvents()
            assert spawned == []
            assert isinstance(
                win._format_picker_controller, FormatPickerController
            )
        finally:
            win._close_pick()


class TestCanonicalDedup:
    def test_youtube_forms_merge_to_one(self, win, qapp) -> None:
        tasks = win.enqueue_urls_to_task_manager(
            ["https://youtu.be/aaa111BBB22", "https://www.youtube.com/watch?v=aaa111BBB22"]
        )
        qapp.processEvents()
        # 같은 영상은 1장 — 입력줄마다 기존 카드를 돌려준다.
        assert {t.task_id for t in tasks} == {tasks[0].task_id}
        assert len(win.task_manager.list_tasks()) == 1
        assert tasks[0].url == "https://youtu.be/aaa111BBB22"

    def test_archived_url_skipped(self, win, qapp, tmp_path, monkeypatch) -> None:
        import minint.core.download_archive as mod
        from minint.core.download_archive import DownloadArchive

        arch = DownloadArchive(tmp_path / "a.db")
        arch.record("https://youtu.be/aaa111BBB22")
        monkeypatch.setattr(mod, "_default", arch)
        try:
            tasks = win.enqueue_urls_to_task_manager(
                ["https://www.youtube.com/watch?v=aaa111BBB22"])
            qapp.processEvents()
            # 과거 완료분 — 카드 없이 스킵.
            assert tasks == []
            assert win.task_manager.list_tasks() == []
        finally:
            arch.close()


class TestUnmatchedErrorClearsStatus:
    def test_no_orphan_analyzing(self, win, qapp) -> None:
        from PySide6.QtTest import QTest

        from minint.foundation.diagnostics import log_emitter_service as log_emitter
        from minint.foundation.diagnostics import raw_log_handler as raw_mod
        from minint.foundation.diagnostics.error_log_handler import (
            AnalysisError,
            ErrorCode,
        )

        url = "https://youtu.be/nostatus123"
        win.action_bar.url_input.setText(url)
        win.action_bar._analyze_timer.stop()
        win.ctrl._set_analyzing(True)
        win.base_anim_url = url
        win.append_concise_log(
            log_emitter.emit_event("ANAL", "RUN", "YT", "analyzing..."),
            True,
            False,
        )
        raw_mod.flush(timeout=2.0)
        QTest.qWait(200)
        assert "analyzing" in win.console.te.toPlainText()

        win.on_analyze_error(AnalysisError(code=ErrorCode.UNAVAILABLE, detail="x"))
        raw_mod.flush(timeout=2.0)
        QTest.qWait(200)
        raw_mod.flush(timeout=2.0)
        qapp.processEvents()

        text = win.console.te.toPlainText()
        assert "analyzing" not in text
        assert "unavailable (check logs (F12))" in text


class TestPlaylistCard:
    def _pl_data(self):
        return {
            "is_playlist": True,
            "title": "PL",
            "entries": [
                {"title": "V1", "url": "https://youtu.be/aaa111BBB22", "duration": 100},
                {"title": "V2", "url": "https://youtu.be/bbb222CCC33", "duration": 200},
            ],
            "info": {"title": "PL Title", "uploader": "PLC"},
        }

    def _analyze(self, win, url):
        win._startup_completed = True
        win.action_bar.url_input.setText(url)
        win.action_bar._analyze_timer.stop()
        win.ctrl._set_analyzing(True)
        win.base_anim_url = url

    def test_success_creates_batch_head_no_table(self, win, qapp) -> None:
        from PySide6.QtTest import QTest

        from minint.foundation.diagnostics import log_emitter_service as log_emitter
        from minint.foundation.diagnostics import raw_log_handler as raw_mod

        url = "https://www.youtube.com/playlist?list=PLGPghxyurUFI"
        win.enqueue_urls_to_task_manager([url])
        qapp.processEvents()
        self._analyze(win, url)
        win.append_concise_log(
            log_emitter.emit_event("ANAL", "RUN", "YT", "analyzing..."),
            True,
            False,
        )
        raw_mod.flush(timeout=2.0)
        QTest.qWait(200)
        assert "analyzing" in win.console.te.toPlainText()
        win.on_analyze_success(self._pl_data())
        raw_mod.flush(timeout=2.0)
        QTest.qWait(200)
        raw_mod.flush(timeout=2.0)
        qapp.processEvents()
        assert not [t for t in win.task_manager.list_tasks() if t.url == url]
        batches = [
            b for b in win.task_manager._batches.values() if b.source_url == url
        ]
        assert len(batches) == 1
        batch = batches[0]
        assert batch.kind == "playlist"
        assert len(batch.entries) == 2
        assert getattr(win, "_format_picker_controller", None) is None
        text = win.console.te.toPlainText()
        assert "PL Title" in text
        assert "analyzing" not in text
        assert "PLAYLIST" in text
        assert " | E | X" in text

    def test_page_creates_batch_with_tab(self, win, qapp) -> None:
        url = "https://www.youtube.com/@nbuna/videos"
        win.enqueue_urls_to_task_manager([url])
        qapp.processEvents()
        self._analyze(win, url)
        win.on_analyze_success(self._pl_data())
        qapp.processEvents()
        batches = [
            b for b in win.task_manager._batches.values() if b.source_url == url
        ]
        assert len(batches) == 1
        assert batches[0].kind == "page"
        assert batches[0].page_tab == "videos"
        assert "VIDEOS" in win.console.te.toPlainText()

    def test_busy_picker_kept(self, win, qapp) -> None:
        from minint.ui.components.format_picker_overlay import (
            EntryPickerController,
            FormatPickerController,
        )

        url = "https://www.youtube.com/playlist?list=PLGPghxyurUFI"
        self._analyze(win, url)
        win._show_pick_menu(
            {
                "variants": variants_from_lists([{"format_id": "401"}], [{"format_id": "251"}]),
            }
        )
        qapp.processEvents()
        first = win._format_picker_controller
        assert isinstance(first, FormatPickerController)
        try:
            win.on_analyze_success(self._pl_data())
            qapp.processEvents()
            assert win._format_picker_controller is first
            assert not isinstance(
                win._format_picker_controller, EntryPickerController
            )
        finally:
            win._close_pick()

    def test_running_stays_silent(self, win, qapp) -> None:
        url = "https://www.youtube.com/playlist?list=PLGPghxyurUFI"
        self._analyze(win, url)
        win.ctrl.begin_download()
        try:
            win.on_analyze_success(self._pl_data())
            qapp.processEvents()
            assert getattr(win, "_format_picker_controller", None) is None
        finally:
            win.ctrl.end_download()

    def test_batch_sel_opens_entry_from_batch(self, win, qapp) -> None:
        from minint.ui.components.format_picker_overlay import (
            EntryPickerController,
        )

        url = "https://www.youtube.com/playlist?list=PLGPghxyurUFI"
        win.enqueue_urls_to_task_manager([url])
        qapp.processEvents()
        self._analyze(win, url)
        win.on_analyze_success(self._pl_data())
        qapp.processEvents()
        batch = next(
            b for b in win.task_manager._batches.values() if b.source_url == url
        )
        try:
            win._on_batch_action("select", batch.batch_id)
            qapp.processEvents()
            assert isinstance(
                win._format_picker_controller, EntryPickerController
            )
            assert "V1" in win.console.te.toPlainText()
        finally:
            win._close_pick()


class TestPickerHruleOverlay:
    def _rendered(self, qapp):
        from minint.ui.components.format_picker_overlay import (
            FormatPickerController,
        )

        te = GridTextEdit()
        te.resize(1600, 900)
        te.show()
        qapp.processEvents()
        te.attach_grid()
        console = ConciseLogConsole(te)
        ctrl = FormatPickerController(
            variants=variants_from_lists(
                [{"format_id": "401", "height": 1080, "fps": 60, "vcodec": "av01"}],
                [{"format_id": "251", "acodec": "opus", "abr": "128k"}],
            )
        )
        ctrl.set_console(console)
        ctrl.render_to_console()
        qapp.processEvents()
        return te, console, ctrl

    def test_hrule_under_first_block(self, qapp) -> None:
        te, _console, ctrl = self._rendered(qapp)
        try:
            overlay = te._grid_overlay
            geo = ctrl.picker_rule_geometry()
            assert geo is not None and "row_ids" in geo
            overlay.picker_geometry = geo
            segs = overlay._picker_hrule_segments()
            assert len(segs) == 1
            x0, y, x1, _y2 = segs[0]
            assert x1 > x0
            # y는 표 첫 블록 아래 (타이틀 위) — 문서 좌표로 대조한다.
            layout = te.document().documentLayout()
            first_top = layout.blockBoundingRect(te.document().begin()).bottom()
            assert abs(y + te.verticalScrollBar().value() - first_top) < 3
            # 너비는 표 텍스트폭을 따른다.
            char_w = te.fontMetrics().horizontalAdvance(" ")
            blk = te.document().begin()
            widths = []
            while blk.isValid():
                ud = blk.userData()
                if ud is not None and getattr(ud, "verbatim", False) is True:
                    widths.append(len(blk.text()))
                blk = blk.next()
            assert widths
            assert abs((x1 - x0) - max(widths) * char_w) < char_w + 1
        finally:
            _close_te(te)

    def test_hrule_survives_selection_move(self, qapp) -> None:
        te, _console, ctrl = self._rendered(qapp)
        try:
            overlay = te._grid_overlay
            overlay.picker_geometry = ctrl.picker_rule_geometry()
            before = overlay._picker_hrule_segments()
            assert len(before) == 1
            ctrl.on_down()
            qapp.processEvents()
            after = overlay._picker_hrule_segments()
            assert len(after) == 1
            assert after[0] == before[0]
        finally:
            _close_te(te)

    def test_no_geometry_without_render(self, qapp) -> None:
        from minint.ui.components.format_picker_overlay import (
            FormatPickerController,
        )

        ctrl = FormatPickerController(
            variants=variants_from_lists(
                [{"format_id": "401"}], [{"format_id": "251"}])
        )
        assert ctrl.picker_rule_geometry() is None

    def test_entry_hrule_segments(self, qapp) -> None:
        from minint.ui.components.format_picker_overlay import (
            EntryPickerController,
        )

        te = GridTextEdit()
        te.resize(1600, 900)
        te.show()
        qapp.processEvents()
        te.attach_grid()
        try:
            console = ConciseLogConsole(te)
            entry = EntryPickerController(
                [
                    {"title": "e1", "url": "https://youtu.be/aaa111BBB22",
                     "kind": "video", "duration": 60},
                    {"title": "e2", "url": "https://youtu.be/bbb222CCC33",
                     "kind": "video", "duration": 120},
                ]
            )
            entry.set_console(console)
            entry.render_to_console()
            qapp.processEvents()
            overlay = te._grid_overlay
            geo = entry.picker_rule_geometry()
            assert geo is not None
            overlay.picker_geometry = geo
            segs = overlay._picker_hrule_segments()
            assert len(segs) == 1
            x0, _y, x1, _y2 = segs[0]
            assert x1 > x0
        finally:
            _close_te(te)

    def test_wiring_set_and_cleared(self, win, qapp) -> None:
        t = _task("https://youtu.be/aaa111BBB22", "t_a", "A")
        win.task_manager.add_task(t, auto_start=False)
        seed_task_card(win.console, t)
        qapp.processEvents()
        try:
            win.action_bar.url_input.setText(t.url)
            win._pick_targets = [t.url]
            win._show_pick_menu({"variants": t.variants})
            qapp.processEvents()
            geo = win.te_concise._grid_overlay.picker_geometry
            assert geo is not None and "row_ids" in geo
            win._close_pick()
            assert win.te_concise._grid_overlay.picker_geometry is None
        finally:
            win._close_pick()


class TestPickTargetsSurviveOpen:
    """_open_pick이 _pick_targets를 날리면 앵커·동기·확정이 막카드로 간다."""

    def _two_cards(self, win, qapp):
        from minint.ui.task_card_console import seed_task_card

        ta = _task("https://youtu.be/aaa111BBB22", "t_a", "A")
        ta.variants = variants_from_lists([
            {"format_id": "401", "height": 2160, "fps": 60, "vcodec": "av01"},
            {"format_id": "303", "height": 1080, "fps": 60, "vcodec": "avc1"},
        ], [{"format_id": "251", "acodec": "opus"}])
        tb = _task("https://youtu.be/bbb222CCC33", "t_b", "B")
        win.task_manager.add_task(ta, auto_start=False)
        win.task_manager.add_task(tb, auto_start=False)
        seed_task_card(win.console, ta)
        seed_task_card(win.console, tb)
        qapp.processEvents()
        # 전역 분석 세대는 B (막 추가) — A는 옛 카드다.
        win.action_bar.url_input.setText(tb.url)
        win.action_bar._analyze_timer.stop()
        win.base_anim_url = tb.url
        win.extracted_data = {"info": {}, "v_list": [], "a_list": []}
        return ta, tb

    def test_targets_anchor_and_position(self, win, qapp) -> None:
        from minint.ui.task_card_console import card_line_id

        ta, _tb = self._two_cards(win, qapp)
        try:
            win._start_pick_flow(ta.url)
            qapp.processEvents()
            assert win._pick_targets == [ta.url]
            ctrl = win._format_picker_controller
            assert ctrl._anchor_component_id == card_line_id(ta.task_id, 3)
            doc = win.console.te.toPlainText()
            ia = doc.index("S | X")
            im = doc.index("PICK FORMATS")
            ib = doc.index("B", im)
            assert ia < im < ib
        finally:
            win._close_pick()

    def test_live_sync_hits_own_card(self, win, qapp) -> None:
        ta, tb = self._two_cards(win, qapp)
        try:
            win._start_pick_flow(ta.url)
            qapp.processEvents()
            ctrl = win._format_picker_controller
            ctrl.video_index = 1
            ctrl.sync_selection()
            win._refresh_pick_spec()
            qapp.processEvents()
            assert (ta.selected_v_id, ta.selected_a_id) == ("303", "251")
            assert tb.selected_v_id is None and tb.selected_a_id is None
            doc = win.console.te.toPlainText()
            assert "(303+251)" in doc
        finally:
            win._close_pick()


class TestConfirmRefreshesSelection:
    def test_confirm_sets_selected_and_card(self, win, qapp) -> None:
        from minint.ui.task_card_console import seed_batch_card

        url = "https://www.youtube.com/playlist?list=PLGPghxyurUFI"
        bid = win.task_manager.create_batch(
            [],
            title="PL",
            source_url=url,
            kind="playlist",
            platform="YOUTUBE",
            entries=[
                {"title": "V1", "url": "https://youtu.be/aaa111BBB22", "duration": 3600},
                {"title": "V2", "url": "https://youtu.be/bbb222CCC33", "duration": 3600},
            ],
            expanded={},
            selected=[],
        )
        batch = win.task_manager.get_batch(bid)
        seed_batch_card(win.console, batch, [])
        qapp.processEvents()
        win.base_anim_url = url
        win._on_entry_confirmed(
            [{"title": "V1", "url": "https://youtu.be/aaa111BBB22",
              "kind": "video", "duration": 3600}]
        )
        qapp.processEvents()
        assert batch.selected == ["https://youtu.be/aaa111BBB22"]
        assert "1 selected" in win.console.te.toPlainText()


class TestXRemovesCard:
    def test_single_finished_x_removes_lines(self, win, qapp) -> None:
        gone = _task("https://youtu.be/aaa111BBB22", "t_gone", "GONE")
        gone.state = TaskState.FINISHED
        stay = _task("https://youtu.be/bbb222CCC33", "t_stay", "STAY")
        win.task_manager.add_task(gone, auto_start=False)
        win.task_manager.add_task(stay, auto_start=False)
        seed_task_card(win.console, gone)
        seed_task_card(win.console, stay)
        qapp.processEvents()
        assert "GONE" in win.console.te.toPlainText()
        win._on_card_action_requested("abort", "t_gone")
        qapp.processEvents()
        assert win.task_manager.get_task("t_gone") is None
        text = win.console.te.toPlainText()
        assert "GONE" not in text
        assert "STAY" in text

    def test_batch_x_discards_and_removes_lines(self, win, qapp) -> None:
        from minint.ui.task_card_console import seed_batch_card

        m1 = _task("https://youtu.be/aaa111BBB22", "m1", "M1")
        m1.state = TaskState.FINISHED
        win.task_manager.add_task(m1, auto_start=False)
        bid = win.task_manager.create_batch(
            ["m1"], title="BATCHGONE",
            source_url="https://www.youtube.com/playlist?list=PLGPghxyurUFI",
            kind="playlist", platform="YOUTUBE",
            entries=[{"title": "M1", "url": m1.url, "duration": 60}],
            expanded={}, selected=[],
        )
        batch = win.task_manager.get_batch(bid)
        seed_batch_card(win.console, batch, [m1])
        qapp.processEvents()
        assert "BATCHGONE" in win.console.te.toPlainText()
        win._on_batch_action("abort", bid)
        qapp.processEvents()
        assert win.task_manager.get_batch(bid) is None
        assert win.task_manager.get_task("m1") is None
        assert "BATCHGONE" not in win.console.te.toPlainText()

    def test_x_closes_anchored_picker(self, win, qapp) -> None:
        from minint.ui.task_card_console import seed_batch_card

        bid = win.task_manager.create_batch(
            [], title="PL",
            source_url="https://www.youtube.com/playlist?list=PLGPghxyurUFI",
            kind="playlist", platform="YOUTUBE",
            entries=[
                {"title": "V1", "url": "https://youtu.be/aaa111BBB22",
                 "duration": 60},
            ],
            expanded={}, selected=[],
        )
        batch = win.task_manager.get_batch(bid)
        seed_batch_card(win.console, batch, [])
        qapp.processEvents()
        try:
            win._on_batch_action("select", bid)
            qapp.processEvents()
            assert win._format_picker_controller is not None
            win._on_batch_action("abort", bid)
            qapp.processEvents()
            assert win._format_picker_controller is None
            assert win.task_manager.get_batch(bid) is None
        finally:
            win._close_pick()


class TestSkipAbsorb:
    def test_skip_event_marks_member_finished(self, win, qapp) -> None:
        from minint.foundation.diagnostics.log_event import LogEvent
        from minint.ui.task_card_console import seed_batch_card

        url1 = "https://youtu.be/aaa111BBB22"
        url2 = "https://youtu.be/bbb222CCC33"
        m1 = DownloadTask(url=url1, task_id="m1", state=TaskState.DOWNLOADING)
        m1.title = "V1"
        win.task_manager.add_task(m1, auto_start=False)
        bid = win.task_manager.create_batch(
            ["m1"], title="PL",
            source_url="https://www.youtube.com/playlist?list=PLGPghxyurUFI",
            kind="playlist", platform="YOUTUBE",
            entries=[
                {"title": "V1", "url": url1, "duration": 60},
                {"title": "V2", "url": url2, "duration": 60},
            ],
            expanded={}, selected=[],
        )
        batch = win.task_manager.get_batch(bid)
        seed_batch_card(win.console, batch, [m1])
        qapp.processEvents()
        ev = LogEvent(
            stage="DL", status="SKIP", scope="YT", msg="skip (member-only)",
            component_id="dl_task_m1",
        )
        win._render_concise(ev, False, False)
        qapp.processEvents()
        t = win.task_manager.get_task("m1")
        assert t.state == TaskState.FINISHED
        assert t.skipped is True
        assert "skip: 1" in win.console.te.toPlainText()


class TestNestedConfirm:
    def _nested_batch(self, win):
        pl1 = "https://www.youtube.com/playlist?list=PL111111111111111"
        pl2 = "https://www.youtube.com/playlist?list=PL222222222222222"
        vids1 = [
            {"title": f"A{i}", "url": f"https://youtu.be/a{i:08d}",
             "duration": 60}
            for i in range(2)
        ]
        vids2 = [
            {"title": f"B{i}", "url": f"https://youtu.be/b{i:08d}",
             "duration": 60}
            for i in range(3)
        ]
        bid = win.task_manager.create_batch(
            [], title="PAGE",
            source_url="https://www.youtube.com/@nbuna/releases",
            kind="page", platform="YOUTUBE", page_tab="releases",
            entries=[
                {"title": "P1", "url": pl1, "kind": "Playlist",
                 "ie_key": "YoutubeTab"},
                {"title": "P2", "url": pl2, "kind": "Playlist",
                 "ie_key": "YoutubeTab"},
            ],
            expanded={pl1: vids1, pl2: vids2},
            selected=[],
        )
        return bid, pl1, pl2, vids1, vids2

    def test_confirm_partial_playlist(self, win, qapp) -> None:
        from minint.ui.task_card_console import seed_batch_card

        bid, _pl1, _pl2, vids1, _vids2 = self._nested_batch(win)
        batch = win.task_manager.get_batch(bid)
        seed_batch_card(win.console, batch, [])
        qapp.processEvents()
        win.base_anim_url = batch.source_url
        win.extracted_data = {
            "info": {}, "expanded": dict(batch.expanded),
        }
        try:
            win._on_batch_action("select", bid)
            qapp.processEvents()
            ctrl = win._format_picker_controller
            assert len(ctrl._entries) == 2
            # P2 해제 후 Enter.
            ctrl.toggle_index(1)
            ctrl.on_enter()
            qapp.processEvents()
            assert batch.selected == [v["url"] for v in vids1]
            text = win.console.te.toPlainText()
            assert "1 selected" in text
        finally:
            win._close_pick()

    def test_reopen_reflects_confirmed(self, win, qapp) -> None:
        from minint.ui.task_card_console import seed_batch_card

        bid, _pl1, _pl2, vids1, _vids2 = self._nested_batch(win)
        batch = win.task_manager.get_batch(bid)
        batch.selected = [v["url"] for v in vids1]
        seed_batch_card(win.console, batch, [])
        qapp.processEvents()
        win.base_anim_url = batch.source_url
        win.extracted_data = {
            "info": {}, "expanded": dict(batch.expanded),
        }
        try:
            win._on_batch_action("select", bid)
            qapp.processEvents()
            ctrl = win._format_picker_controller
            assert ctrl.checked == {0}
        finally:
            win._close_pick()

    def test_confirm_survives_stale_expanded(self, win, qapp) -> None:
        from minint.ui.task_card_console import seed_batch_card

        bid, _pl1, _pl2, vids1, _vids2 = self._nested_batch(win)
        batch = win.task_manager.get_batch(bid)
        seed_batch_card(win.console, batch, [])
        qapp.processEvents()
        win.base_anim_url = batch.source_url
        win.extracted_data = {
            "info": {}, "expanded": dict(batch.expanded),
        }
        try:
            win._on_batch_action("select", bid)
            qapp.processEvents()
            # 확정 사이 재분석이 전개표를 비워도 표 출처로 펼친다.
            win.extracted_data = {"info": {}, "expanded": {}}
            ctrl = win._format_picker_controller
            ctrl.toggle_index(1)
            ctrl.on_enter()
            qapp.processEvents()
            assert batch.selected == [v["url"] for v in vids1]
        finally:
            win._close_pick()


class TestSavToggle:
    def test_open_shows_sav_and_save_confirms(self, win, qapp) -> None:
        from minint.ui.task_card_console import seed_batch_card

        url1 = "https://youtu.be/aaa111BBB22"
        url2 = "https://youtu.be/bbb222CCC33"
        bid = win.task_manager.create_batch(
            [], title="PL",
            source_url="https://www.youtube.com/playlist?list=PLGPghxyurUFI",
            kind="playlist", platform="YOUTUBE",
            entries=[
                {"title": "V1", "url": url1, "duration": 60},
                {"title": "V2", "url": url2, "duration": 60},
            ],
            expanded={}, selected=[],
        )
        batch = win.task_manager.get_batch(bid)
        seed_batch_card(win.console, batch, [])
        qapp.processEvents()
        win.base_anim_url = batch.source_url
        win.extracted_data = {"info": {}, "expanded": {}}
        try:
            assert "E | X" in win.console.te.toPlainText()
            win._on_batch_action("select", bid)
            qapp.processEvents()
            assert "S | X" in win.console.te.toPlainText()
            ctrl = win._format_picker_controller
            ctrl.toggle_index(1)
            # S 클릭 = 저장 확정.
            win._on_batch_action("save", bid)
            qapp.processEvents()
            assert win._format_picker_controller is None
            assert batch.selected == [url1]
            text = win.console.te.toPlainText()
            assert "E | X" in text
            assert "S | X" not in text
            assert "1 selected" in text
        finally:
            win._close_pick()

    def test_close_detaches_console_no_reveal(self, win, qapp) -> None:
        from minint.ui.components.format_picker_overlay import (
            EntryPickerController,
        )

        ctrl = EntryPickerController(
            [{"title": "V", "url": "https://youtu.be/aaa111BBB22"}]
        )
        ctrl.set_console(win.console)
        ctrl.remove_from_console()
        assert ctrl._console is None


class TestBatchPlaylistFolder:
    def _page_batch(self, win):
        pl1 = "https://www.youtube.com/playlist?list=PL111111111111111"
        v1 = "https://youtu.be/a00000001"
        v2 = "https://youtu.be/a00000002"
        bid = win.task_manager.create_batch(
            [], title="PAGE",
            source_url="https://www.youtube.com/@nbuna/releases",
            kind="page", platform="YOUTUBE", page_tab="releases",
            entries=[{"title": "Bubble", "url": pl1, "kind": "Playlist"}],
            expanded={pl1: [
                {"title": "s1", "url": v1, "duration": 60},
                {"title": "s2", "url": v2, "duration": 60},
            ]},
            selected=[],
        )
        return win.task_manager.get_batch(bid), pl1, v1, v2

    def test_map_nested_two_levels(self, win) -> None:
        from minint.core.batch_query import batch_playlist_map

        batch, _pl1, v1, v2 = self._page_batch(win)
        m = batch_playlist_map(batch)
        assert m[v1] == {"title": "Bubble", "url": _pl1,
                         "page": {"title": "PAGE"}}
        assert m[v2]["page"] == {"title": "PAGE"}

    def test_expand_applies_map(self, win, tmp_path) -> None:
        from minint.pipeline.dl_context import DownloadContext
        from minint.pipeline.target_downloader.flatten import expand_targets

        batch, _pl1, v1, v2 = self._page_batch(win)
        from minint.core.batch_query import batch_playlist_map

        ctx = DownloadContext(
            cfg={"download_path": str(tmp_path),
                 "playlist_map": batch_playlist_map(batch)},
            targets=[v1, v2],
        )
        items = expand_targets(ctx)
        assert len(items) == 2
        assert items[0].metadata["playlist"]["title"] == "Bubble"
        assert items[0].metadata["playlist"]["page"] == {"title": "PAGE"}

    def test_subdir_two_levels(self, tmp_path) -> None:
        import os
        from types import SimpleNamespace

        from minint.pipeline.target_downloader.options import _download_subdir

        ctx = SimpleNamespace(
            current_item=SimpleNamespace(metadata={"playlist": {
                "title": "Bubble",
                "url": "https://www.youtube.com/playlist?list=PL1",
                "page": {"title": "PAGE"},
            }}),
            cfg={"download_path": str(tmp_path)},
            folder_cache={},
        )
        assert _download_subdir(ctx) == os.path.join("PAGE", "Bubble")

    def test_subdir_single_level(self, tmp_path) -> None:
        from types import SimpleNamespace

        from minint.pipeline.target_downloader.options import _download_subdir

        ctx = SimpleNamespace(
            current_item=SimpleNamespace(metadata={"playlist": {
                "title": "My Playlist", "url": "https://youtu.be/x"}}),
            cfg={"download_path": str(tmp_path)},
            folder_cache={},
        )
        assert _download_subdir(ctx) == "My Playlist"


class TestOrphanSweep:
    def _batch_with_entries(self, win, qapp):
        from minint.ui.task_card_console import seed_batch_card

        url1 = "https://youtu.be/aaa111BBB22"
        url2 = "https://youtu.be/bbb222CCC33"
        bid = win.task_manager.create_batch(
            [], title="PL",
            source_url="https://www.youtube.com/playlist?list=PLGPghxyurUFI",
            kind="playlist", platform="YOUTUBE",
            entries=[
                {"title": "V1", "url": url1, "duration": 60},
                {"title": "V2", "url": url2, "duration": 60},
            ],
            expanded={}, selected=[],
        )
        batch = win.task_manager.get_batch(bid)
        seed_batch_card(win.console, batch, [])
        qapp.processEvents()
        win.base_anim_url = batch.source_url
        win.extracted_data = {"info": {}, "expanded": {}}
        return batch, bid, url1, url2

    def test_confirm_writes_no_spec_line(self, win, qapp) -> None:
        from minint.ui.task_card_console import seed_batch_card

        pl1 = "https://www.youtube.com/playlist?list=PL111111111111111"
        vids = [
            {"title": "A", "url": "https://youtu.be/a00000001", "duration": 60},
        ]
        bid = win.task_manager.create_batch(
            [], title="PLGONE",
            source_url="https://www.youtube.com/playlist?list=PLGPghxyurUFI",
            kind="page", platform="YOUTUBE", page_tab="playlists",
            entries=[{"title": "P1", "url": pl1, "kind": "Playlist",
                      "ie_key": "YoutubeTab"}],
            expanded={pl1: vids},
            selected=[],
        )
        batch = win.task_manager.get_batch(bid)
        seed_batch_card(win.console, batch, [])
        qapp.processEvents()
        win.base_anim_url = batch.source_url
        win.extracted_data = {"info": {}, "expanded": dict(batch.expanded)}
        try:
            win._on_batch_action("select", bid)
            qapp.processEvents()
            win._format_picker_controller.on_enter()
            qapp.processEvents()
            # 레거시 확정 피드백줄 삭제 — 카드 L2만 말한다.
            text = win.console.te.toPlainText()
            assert "playlists selected (" not in text
            assert "1 selected" in text
            win._on_batch_action("abort", bid)
            qapp.processEvents()
            text = win.console.te.toPlainText()
            assert "PLGONE" not in text
            assert "playlists selected (" not in text
        finally:
            win._close_pick()

    def test_x_with_format_picker_open(self, win, qapp) -> None:
        t = _task("https://youtu.be/aaa111BBB22", "t_fmt", "FMTGONE")
        win.task_manager.add_task(t, auto_start=False)
        seed_task_card(win.console, t)
        qapp.processEvents()
        try:
            win._pick_targets = [t.url]
            win.base_anim_url = t.url
            win._on_card_action_requested("options", t.task_id)
            qapp.processEvents()
            assert win._format_picker_controller is not None
            assert "401" in win.console.te.toPlainText()
            t.state = TaskState.READY
            win._on_card_action_requested("abort", t.task_id)
            qapp.processEvents()
            assert win._format_picker_controller is None
            text = win.console.te.toPlainText()
            assert "FMTGONE" not in text
            assert "401" not in text
        finally:
            win._close_pick()

    def test_x_analyzing_clears_slot(self, win, qapp) -> None:
        from PySide6.QtTest import QTest

        from minint.foundation.diagnostics import raw_log_handler as raw_mod

        url = "https://youtu.be/aaa111BBB22"
        t = _task(url, "t_an", "ANGONE")
        t.state = TaskState.ANALYZING
        win.task_manager.add_task(t, auto_start=False)
        seed_task_card(win.console, t)
        win.base_anim_url = url
        win.ctrl._set_analyzing(True)
        qapp.processEvents()
        try:
            win._render_concise(self._tick("(3/9)"), True, False)
            raw_mod.flush(timeout=2.0)
            QTest.qWait(100)
            qapp.processEvents()
            assert "3/9" in win.console.te.toPlainText()
            win.ctrl._set_analyzing(False)
            win._on_card_action_requested("abort", t.task_id)
            raw_mod.flush(timeout=2.0)
            QTest.qWait(100)
            qapp.processEvents()
            assert "3/9" not in win.console.te.toPlainText()
        finally:
            win._close_pick()

    def _tick(self, msg="(9/9)"):
        from minint.foundation.diagnostics.log_event import LogEvent

        return LogEvent(
            stage="ANAL", status="RUN", scope="YT",
            msg=f"analyzing... {msg}",
            is_status=True, is_progress=True,
            component_id="analysis-progress",
        )


class TestDedup:
    def _pl_data(self):
        return {
            "is_playlist": True,
            "title": "PL",
            "entries": [
                {"title": "V1", "url": "https://youtu.be/aaa111BBB22", "duration": 100},
                {"title": "V2", "url": "https://youtu.be/bbb222CCC33", "duration": 200},
            ],
            "info": {"title": "PL Title", "uploader": "PLC"},
        }

    def _analyze(self, win, url):
        win._startup_completed = True
        win.action_bar.url_input.setText(url)
        win.action_bar._analyze_timer.stop()
        win.ctrl._set_analyzing(True)
        win.base_anim_url = url

    def test_finished_single_reused(self, win, qapp) -> None:
        t = _task("https://youtu.be/aaa111BBB22", "t_fin", "DONE")
        t.state = TaskState.FINISHED
        win.task_manager.add_task(t, auto_start=False)
        n_before = len(win.task_manager.list_tasks())
        created = win.enqueue_urls_to_task_manager(
            ["https://www.youtube.com/watch?v=aaa111BBB22&list=PLX"])
        qapp.processEvents()
        assert len(win.task_manager.list_tasks()) == n_before
        assert created and created[0].task_id == "t_fin"

    def test_playlist_batch_not_duplicated(self, win, qapp) -> None:
        url = "https://www.youtube.com/playlist?list=PLGPghxyurUFI"
        win.enqueue_urls_to_task_manager([url])
        self._analyze(win, url)
        win.on_analyze_success(self._pl_data())
        qapp.processEvents()
        win.enqueue_urls_to_task_manager([url])
        self._analyze(win, url)
        win.on_analyze_success(self._pl_data())
        qapp.processEvents()
        batches = [
            b for b in win.task_manager._batches.values()
            if b.source_url == url
        ]
        assert len(batches) == 1
        assert win.console.te.toPlainText().count("PL Title") == 1

    def test_page_batch_not_duplicated(self, win, qapp) -> None:
        url = "https://www.youtube.com/@nbuna/videos"
        win.enqueue_urls_to_task_manager([url])
        self._analyze(win, url)
        win.on_analyze_success(self._pl_data())
        qapp.processEvents()
        win.enqueue_urls_to_task_manager([url])
        self._analyze(win, url)
        win.on_analyze_success(self._pl_data())
        qapp.processEvents()
        batches = [
            b for b in win.task_manager._batches.values()
            if b.source_url == url
        ]
        assert len(batches) == 1

    def test_txt_batch_not_duplicated(self, win, qapp, tmp_path) -> None:
        p = tmp_path / "dup.txt"
        p.write_text("https://youtu.be/aaa111BBB22\n", encoding="utf-8")
        win.pick_txt_from_path(str(p))
        qapp.processEvents()
        win.pick_txt_from_path(str(p))
        qapp.processEvents()
        txt_batches = [
            b for b in win.task_manager._batches.values() if b.kind == "txt"
        ]
        assert len(txt_batches) == 1


class TestEntryAllRow:
    def _entries(self):
        return [
            {"title": "V1", "url": "https://youtu.be/aaa111BBB22"},
            {"title": "V2", "url": "https://youtu.be/bbb222CCC33"},
        ]

    def _ctrl(self):
        from minint.ui.components.format_picker_overlay import (
            EntryPickerController,
        )

        return EntryPickerController(self._entries())

    def test_up_reaches_all_row(self, qapp) -> None:
        ctrl = self._ctrl()
        assert ctrl.focus_index == 0
        ctrl.on_up()
        assert ctrl.focus_index == -1
        ctrl.on_up()
        assert ctrl.focus_index == -1
        ctrl.on_down()
        assert ctrl.focus_index == 0

    def test_enter_on_all_toggles(self, qapp) -> None:
        ctrl = self._ctrl()
        fired: list = []
        ctrl.entry_confirmed.connect(lambda entries: fired.append(entries))
        ctrl.on_up()
        ctrl.on_enter()
        assert fired == []
        assert ctrl.checked == set()
        ctrl.on_enter()
        assert ctrl.checked == {0, 1}

    def test_left_right_on_all(self, qapp) -> None:
        ctrl = self._ctrl()
        ctrl.on_up()
        ctrl.on_left()
        assert ctrl.checked == set()
        ctrl.on_right()
        assert ctrl.checked == {0, 1}

    def test_all_marker_purple(self) -> None:
        from minint.core.media import format_entry_table

        _lines, _, spans = format_entry_table(self._entries(), focus=-1)
        head, *_ = spans[3]
        assert head == ("> ", "pick_sel")
        assert not any(
            text.startswith("> ") for seg in spans[4:6] for text, _ in seg
        )

    def test_all_line_colors_resolve(self) -> None:
        from minint.core.media import format_entry_table
        from minint.ui.log_console import _role_color
        from minint.ui.theme import LOG_COLOR_FORMAT_ID

        entries = self._entries()
        _, _, spans = format_entry_table(entries, focus=-1)
        resolved = {r: _role_color(r) for _, r in spans[3]}
        assert resolved["pick_sel"].lower() != "#e8eaed"
        assert resolved["format_id"] == LOG_COLOR_FORMAT_ID
        # 설명 본문은 subtle 유지 — 줄 전체 흰색 금지.
        assert resolved["subtle"].lower() != "#e8eaed"
        assert "value" not in [r for _, r in spans[3]][1:]

    def test_win_keyboard_up_to_all(self, win, qapp) -> None:
        from PySide6.QtCore import Qt

        bid = win.task_manager.create_batch(
            [], title="PL",
            source_url="https://www.youtube.com/playlist?list=PLGPghxyurUFI",
            kind="playlist", platform="YOUTUBE",
            entries=[
                {"title": "V1", "url": "https://youtu.be/aaa111BBB22",
                 "duration": 60},
            ],
            expanded={}, selected=[],
        )
        try:
            win._on_batch_action("select", bid)
            qapp.processEvents()
            ctrl = win._format_picker_controller
            win._on_entry_key(Qt.Key.Key_Up, Qt.KeyboardModifier.NoModifier)
            qapp.processEvents()
            assert ctrl.focus_index == -1
        finally:
            win._close_pick()


class TestGridRunSpan:
    def _blocks(self, win):
        doc = win.console.te.document()
        out = []
        blk = doc.begin()
        while blk.isValid():
            ud = blk.userData()
            out.append((blk.text(), getattr(ud, "verbatim", False)))
            blk = blk.next()
        return out

    def test_picker_region_has_no_grid_line(self, win, qapp) -> None:
        from minint.ui.task_card_console import seed_batch_card

        win.resize(1200, 900)
        win.show()
        qapp.processEvents()
        bid = win.task_manager.create_batch(
            [], title="PL",
            source_url="https://www.youtube.com/playlist?list=PLGPghxyurUFI",
            kind="playlist", platform="YOUTUBE",
            entries=[
                {"title": "V1", "url": "https://youtu.be/aaa111BBB22",
                 "duration": 60},
                {"title": "V2", "url": "https://youtu.be/bbb222CCC33",
                 "duration": 60},
            ],
            expanded={}, selected=[],
        )
        batch = win.task_manager.get_batch(bid)
        seed_batch_card(win.console, batch, [])
        qapp.processEvents()
        win.base_anim_url = batch.source_url
        win.extracted_data = {"info": {}, "expanded": {}}
        try:
            win._on_batch_action("select", bid)
            qapp.processEvents()
            win.console.append("")
            win.console.append("")
            win.console.append("filler after table")
            qapp.processEvents()
            te = win.console.te
            sb = te.verticalScrollBar()
            sb.setValue(sb.maximum())
            qapp.processEvents()

            blocks = self._blocks(win)
            # 표 run = 연속 verbatim 블록 (본문+상하단 공기 전체).
            run_idx = [i for i, (_, v) in enumerate(blocks) if v]
            assert run_idx
            # [꼬리 공기 보장 없음] 후속 append의 tail-strip이 표 끝 빈 줄을
            # 먹을 수 있다 — run 끝이 힌트줄이어도 정상. grid 부재가 본질.

            grid = te._grid_overlay
            assert grid is not None
            ranges = grid.content_row_ranges()
            assert ranges

            layout = te.document().documentLayout()
            value = sb.value()

            def covered(doc_block_index):
                blk = te.document().begin()
                for _ in range(doc_block_index):
                    blk = blk.next()
                r = layout.blockBoundingRect(blk)
                top, bottom = r.top() - value, r.bottom() - value
                return any(lo <= top and bottom <= hi for lo, hi in ranges)

            # 표 영역(verbatim run 전체)에는 세로줄 없음.
            for i in run_idx:
                assert not covered(i)
            # 표 밖 일반 줄은 그대로 선이 있다.
            rest = blocks[run_idx[-1] + 1:]
            k = next(
                i for i, (text, v) in enumerate(rest) if text.strip() and not v
            )
            assert covered(run_idx[-1] + 1 + k)
        finally:
            win._close_pick()


class TestBatchStartAdopts:
    def _batch(self, win):
        return win.task_manager.create_batch(
            [],
            title="PL",
            source_url="https://www.youtube.com/playlist?list=PLGPghxyurUFI",
            kind="playlist",
            platform="YOUTUBE",
            entries=[
                {"title": "V1", "url": "https://youtu.be/aaa111BBB22", "duration": 60},
                {"title": "V2", "url": "https://youtu.be/bbb222CCC33", "duration": 60},
            ],
            expanded={},
            selected=[],
        )

    def test_start_downloads_members_no_new_batch(self, win, qapp, monkeypatch) -> None:
        from minint.ui.task_card_console import seed_batch_card

        bid = self._batch(win)
        batch = win.task_manager.get_batch(bid)
        seed_batch_card(win.console, batch, [])
        qapp.processEvents()
        win.extracted_data = {"info": {}}
        monkeypatch.setattr(win, "_attach_live_info", lambda targets: targets)
        spawned: list = []
        monkeypatch.setattr(
            win.ctrl, "spawn_worker", lambda *a, **k: spawned.append((a, k))
        )
        n_before = len(win.task_manager._batches)
        win._on_batch_action("start", bid)
        qapp.processEvents()
        assert spawned
        assert len(win.task_manager._batches) == n_before
        cfg = spawned[0][0][1]
        assert cfg.get("batch_id") == bid
        first_tid = next(
            t.task_id for t in win.task_manager.list_tasks()
            if t.url == "https://youtu.be/aaa111BBB22"
        )
        assert cfg.get("task_id") == first_tid
        assert sorted(cfg.get("member_map") or {}) == [
            "https://youtu.be/aaa111BBB22",
            "https://youtu.be/bbb222CCC33",
        ]
        states = {
            t.url: t.state
            for t in win.task_manager.list_tasks()
        }
        from minint.core.task_model import TaskState

        assert states["https://youtu.be/aaa111BBB22"] == TaskState.DOWNLOADING
        assert states["https://youtu.be/bbb222CCC33"] == TaskState.DOWNLOADING

    def test_confirm_via_link_needs_no_base(self, win, qapp) -> None:
        from minint.ui.task_card_console import seed_batch_card

        bid = self._batch(win)
        batch = win.task_manager.get_batch(bid)
        seed_batch_card(win.console, batch, [])
        qapp.processEvents()
        win.base_anim_url = ""
        win._on_batch_action("select", bid)
        qapp.processEvents()
        try:
            win._on_entry_confirmed(
                [{"title": "V2", "url": "https://youtu.be/bbb222CCC33",
                  "kind": "video", "duration": 60}]
            )
            qapp.processEvents()
            assert batch.selected == ["https://youtu.be/bbb222CCC33"]
            assert "1 selected" in win.console.te.toPlainText()
        finally:
            win._close_pick()

    def test_txt_load_creates_head_card(self, win, qapp, tmp_path) -> None:
        p = tmp_path / "list.txt"
        p.write_text(
            "https://youtu.be/aaa111BBB22\nhttps://youtu.be/bbb222CCC33\n",
            encoding="utf-8",
        )
        win.pick_txt_from_path(str(p))
        qapp.processEvents()
        txt_batches = [
            b for b in win.task_manager._batches.values() if b.kind == "txt"
        ]
        assert len(txt_batches) == 1
        assert len(txt_batches[0].entries) == 2
        text = win.console.te.toPlainText()
        assert "TXT" in text
        assert "list.txt" in text


class TestPickerRevealFromTop:
    def _block_rel(self, win, component_id=None, row_index=None):
        te = win.console.te
        doc = te.document()
        target = None
        blk = doc.begin()
        while blk.isValid():
            ud = blk.userData()
            if component_id is not None:
                if (isinstance(ud, _MediaRef)
                        and ud.component_id == component_id):
                    target = blk
            elif (getattr(ud, "verbatim", False)
                    and getattr(ud, "row_index", None) == row_index):
                target = blk
            blk = blk.next()
        assert target is not None
        rect = doc.documentLayout().blockBoundingRect(target)
        sb = te.verticalScrollBar()
        return rect.top() - sb.value(), sb.value(), sb.maximum()

    def test_entry_open_pins_card_top(self, win, qapp) -> None:
        from PySide6.QtTest import QTest

        from minint.ui.task_card_console import batch_line_id, seed_batch_card

        win.resize(1200, 700)
        win.show()
        qapp.processEvents()
        bid = win.task_manager.create_batch(
            [],
            title="PL",
            source_url="https://www.youtube.com/playlist?list=PLGPghxyurUFI",
            kind="playlist",
            platform="YOUTUBE",
            entries=[
                {"title": f"V{i:03d}", "url": f"https://youtu.be/v{i:08d}",
                 "duration": 60}
                for i in range(60)
            ],
            expanded={},
            selected=[],
        )
        batch = win.task_manager.get_batch(bid)
        seed_batch_card(win.console, batch, [])
        for i in range(60):
            win.console.append(f"filler log line {i:03d}")
        qapp.processEvents()
        try:
            win._on_batch_action("select", bid)
            QTest.qWait(80)
            qapp.processEvents()
            # 표는 카드 바로 아래에 끼운다 (끝 append 금지).
            buf = list(win.console._buffer)
            ids = [e.get("component_id") for e in buf]
            assert ids.index("entry-picker-table") == ids.index(
                batch_line_id(bid, 3)) + 1
            # 카드 L1이 뷰포트 맨 위, #1 행은 그 아래 화면 안에.
            rel_l1, _v, maximum = self._block_rel(
                win, component_id=batch_line_id(bid, 1))
            rel_r0, value, _m = self._block_rel(win, row_index=0)
            vh = win.console.te.viewport().height()
            assert maximum > 0
            assert value < maximum  # 하단 고착 금지
            assert -1 <= rel_l1 <= 12
            assert rel_l1 < rel_r0 < vh
        finally:
            win._close_pick()

    def test_format_open_pins_card_top(self, win, qapp) -> None:
        from PySide6.QtTest import QTest

        from minint.ui.task_card_console import card_line_id

        win.resize(1200, 700)
        win.show()
        qapp.processEvents()
        t = _task("https://youtu.be/aaa111BBB22", "t_fmt", "FMT")
        t.variants = variants_from_lists([
            {"format_id": f"{401 + i}", "height": 1080 - i * 20, "fps": 60}
            for i in range(30)
        ], [])
        win.task_manager.add_task(t, auto_start=False)
        seed_task_card(win.console, t)
        for i in range(60):
            win.console.append(f"filler log line {i:03d}")
        qapp.processEvents()
        try:
            win._pick_targets = [t]
            win.base_anim_url = t.url
            win._on_card_action_requested("options", t.task_id)
            QTest.qWait(80)
            qapp.processEvents()
            rel_l1, _v, maximum = self._block_rel(
                win, component_id=card_line_id(t.task_id, 1))
            rel_r0, value, _m = self._block_rel(win, row_index=0)
            vh = win.console.te.viewport().height()
            assert maximum > 0
            assert value < maximum  # 하단 고착 금지
            assert -1 <= rel_l1 <= 12
            assert rel_l1 < rel_r0 < vh
        finally:
            win._close_pick()

    def test_unanchored_entry_falls_back_to_table_top(self, win, qapp) -> None:
        from PySide6.QtTest import QTest

        win.resize(1200, 700)
        win.show()
        qapp.processEvents()
        try:
            win._open_batch_entry([f"https://youtu.be/u{i:08d}" for i in range(60)])
            QTest.qWait(80)
            qapp.processEvents()
            rel, value, maximum = self._block_rel(win, row_index=0)
            vh = win.console.te.viewport().height()
            assert maximum > 0
            assert value < maximum
            assert 0 <= rel <= vh / 2
        finally:
            win._close_pick()
