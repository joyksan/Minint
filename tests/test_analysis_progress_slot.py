"""S5 — analyzing enrich (n/N) 단일 슬롯 + 종료 시 제거."""
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from PySide6.QtWidgets import QApplication

from minint.ui.main_window import MainWindow
from tests.support import call_view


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


def _worker():
    from minint.workers import analyzer as mod

    w = mod.AnalyzeWorker.__new__(mod.AnalyzeWorker)
    w._canceled = False
    w.isInterruptionRequested = lambda: False
    w.activity = SimpleNamespace(emit=lambda: None)
    w._probe_one_duration = lambda ref: ref.update({"duration": 60})
    w._expand_one_playlist = lambda ref: []
    return w, mod


def test_enrich_ticks_share_single_slot():
    """(0/N)~(N/N) 전 틱이 같은 component + is_progress."""
    from unittest.mock import patch

    w, _mod = _worker()
    entries = [
        {"title": "V1", "url": "https://youtu.be/aaa111BBB22"},
        {"title": "V2", "url": "https://youtu.be/bbb222CCC33"},
        {"title": "V3", "url": "https://youtu.be/ccc333DDD44"},
    ]
    seen: list = []
    import minint.foundation.diagnostics.raw_log_handler as raw_mod

    with patch.object(
        raw_mod, "raw", lambda tag, ev, **k: seen.append((ev.msg, k))
    ):
        w._enrich_entries(entries)
    assert len(seen) == 4, seen
    assert {m for m, _ in seen} == {
        "analyzing... · (0/3)",
        "analyzing... · (1/3)",
        "analyzing... · (2/3)",
        "analyzing... · (3/3)",
    }
    assert all(
        k.get("component_id") == "analysis-progress"
        and k.get("is_progress") is True
        for _, k in seen
    )


def test_enrich_counts_all_rows():
    """길이 확정행도 분모 포함·즉시 완료 — 다중은 전행 n/m."""
    from unittest.mock import patch

    w, _mod = _worker()
    entries = [
        {"title": "V1", "url": "https://youtu.be/aaa111BBB22", "duration": 60},
        {"title": "V2", "url": "https://youtu.be/bbb222CCC33"},
        {"title": "V3", "url": "https://youtu.be/ccc333DDD44", "duration": 120},
    ]
    seen: list = []
    import minint.foundation.diagnostics.raw_log_handler as raw_mod

    with patch.object(
        raw_mod, "raw", lambda tag, ev, **k: seen.append((ev.msg, k))
    ):
        w._enrich_entries(entries)
    assert len(seen) == 4, seen
    assert {m for m, _ in seen} == {
        "analyzing... · (0/3)",
        "analyzing... · (1/3)",
        "analyzing... · (2/3)",
        "analyzing... · (3/3)",
    }


def test_clear_removes_progress_slot():
    """종료 정리는 analysis-progress 컴포넌트를 제거한다."""
    from minint.control.analyze_coordinator import AnalyzeCoordinator
    from minint.ui.main_window import MainWindow

    removed: list = []
    fake = SimpleNamespace(
        console=SimpleNamespace(
            remove_component=lambda cid: removed.append(cid)
        )
    )
    fake.analyze_coord = AnalyzeCoordinator(fake)
    MainWindow._clear_analysis_progress_slot(fake)
    assert removed == ["analysis-progress"]


class TestZombieTick:
    """결과보다 늦게 도착한 enrich 틱은 슬롯을 되살리지 않는다."""

    def _tick(self, msg="(9/9)"):
        from minint.foundation.diagnostics.log_event import LogEvent

        return LogEvent(
            stage="ANAL", status="RUN", scope="YT",
            msg=f"analyzing... {msg}",
            is_status=True, is_progress=True,
            component_id="analysis-progress",
        )

    def test_late_tick_after_success_is_dropped(self, win, qapp) -> None:
        from PySide6.QtTest import QTest

        from minint.foundation.diagnostics import raw_log_handler as raw_mod

        win.show()
        qapp.processEvents()
        try:
            win.ctrl._set_analyzing(True)
            win._render_concise(self._tick("(8/9)"), True, False)
            raw_mod.flush(timeout=2.0)
            QTest.qWait(100)
            qapp.processEvents()
            assert "8/9" in "\n".join(win.console.text_lines())
            # 성공 — 슬롯 제거 (on_analyze_success 경로와 동일 순서).
            win.ctrl._set_analyzing(False)
            win._clear_analysis_progress_slot()
            qapp.processEvents()
            assert "8/9" not in "\n".join(win.console.text_lines())
            # 결과보다 늦게 도착한 좀비 틱 — 부활 금지.
            win._render_concise(self._tick("(9/9)"), True, False)
            raw_mod.flush(timeout=2.0)
            QTest.qWait(100)
            qapp.processEvents()
            assert "9/9" not in "\n".join(win.console.text_lines())
        finally:
            call_view(win, '_close_pick')

    def test_tick_while_analyzing_applies(self, win, qapp) -> None:
        from PySide6.QtTest import QTest

        from minint.foundation.diagnostics import raw_log_handler as raw_mod

        win.show()
        qapp.processEvents()
        try:
            win.ctrl._set_analyzing(True)
            win._render_concise(self._tick("(3/9)"), True, False)
            raw_mod.flush(timeout=2.0)
            QTest.qWait(100)
            qapp.processEvents()
            assert "3/9" in "\n".join(win.console.text_lines())
        finally:
            call_view(win, '_close_pick')

class TestPickStatusCleanup:
    def _pick_status(self, win):
        from minint.foundation.diagnostics.log_event import LogEvent

        win.append_concise_log(
            LogEvent(stage="ANAL", status="RUN", scope="YT",
                     msg="analyzing formats...", is_status=True),
            True, False,
        )

    def _tick(self, msg="(9/9)"):
        from minint.foundation.diagnostics.log_event import LogEvent

        return LogEvent(
            stage="ANAL", status="RUN", scope="YT",
            msg=f"analyzing... {msg}",
            is_status=True, is_progress=True,
            component_id="analysis-progress",
        )

    def test_seed_and_slot_share_one_line(self, win, qapp, monkeypatch) -> None:
        """씨드와 enrich 틱은 한 줄 — 이중 analyzing 금지 (실측)."""
        from PySide6.QtTest import QTest

        from minint.foundation.diagnostics import raw_log_handler as raw_mod

        win.show()
        win._startup_completed = True
        win.action_bar.url_input.setText("https://youtu.be/aaa111BBB22")
        monkeypatch.setattr(win, "_preflight_deps_check", lambda: True)
        monkeypatch.setattr(
            win.ctrl, "spawn_analyzer",
            lambda *a, **k: win.ctrl._set_analyzing(True),
        )
        try:
            win.run_analysis()
            raw_mod.flush(timeout=2.0)
            QTest.qWait(100)
            qapp.processEvents()
            win._render_concise(self._tick("(3/9)"), True, False)
            raw_mod.flush(timeout=2.0)
            QTest.qWait(100)
            qapp.processEvents()
            text = "\n".join(win.console.text_lines())
            assert "analyzing" in text
            assert text.count("analyzing") == 1
        finally:
            win.ctrl._set_analyzing(False)
            win._clear_analysis_progress_slot()
            call_view(win, '_close_pick')

    def test_error_clears_pick_status(self, win, qapp) -> None:
        from PySide6.QtTest import QTest

        from minint.foundation.diagnostics import error_log_handler as log_error
        from minint.foundation.diagnostics import raw_log_handler as raw_mod

        win.show()
        win.action_bar.url_input.setText("https://youtu.be/aaa111BBB22")
        win.ctrl._set_analyzing(True)
        self._pick_status(win)
        raw_mod.flush(timeout=2.0)
        QTest.qWait(100)
        qapp.processEvents()
        assert "analyzing formats" in "\n".join(win.console.text_lines())
        try:
            win.on_analyze_error(log_error.AnalysisError(
                log_error.ErrorCode.UNAVAILABLE, "gone"))
            raw_mod.flush(timeout=2.0)
            QTest.qWait(100)
            qapp.processEvents()
            assert "analyzing formats" not in "\n".join(win.console.text_lines())
        finally:
            call_view(win, '_close_pick')

    def test_rerun_clears_superseded_status(self, win, qapp, monkeypatch) -> None:
        from PySide6.QtTest import QTest

        from minint.foundation.diagnostics import raw_log_handler as raw_mod

        win.show()
        win._startup_completed = True
        self._pick_status(win)
        raw_mod.flush(timeout=2.0)
        QTest.qWait(100)
        qapp.processEvents()
        assert "analyzing formats" in "\n".join(win.console.text_lines())
        win.action_bar.url_input.setText("https://youtu.be/aaa111BBB22")
        monkeypatch.setattr(win, "_preflight_deps_check", lambda: True)
        monkeypatch.setattr(
            win.ctrl, "spawn_analyzer",
            lambda *a, **k: win.ctrl._set_analyzing(True),
        )
        try:
            win.run_analysis()
            raw_mod.flush(timeout=2.0)
            QTest.qWait(100)
            qapp.processEvents()
            text = "\n".join(win.console.text_lines())
            assert text.count("analyzing") == 1
        finally:
            win.ctrl._set_analyzing(False)
            win._clear_analysis_progress_slot()
            call_view(win, '_close_pick')
