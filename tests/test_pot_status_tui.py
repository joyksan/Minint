"""POT 상태 TUI 계약 — probe 내막 F12 전용 + ready 마감 구독."""
from types import SimpleNamespace

import pytest

from minint.control.pot_coordinator import _POTWorker
from minint.control.startup_coordinator import StartupCoordinator
from minint.media.variant import variants_from_lists
from tests.support import call_view


def _run_gate_success(monkeypatch):
    """gate 모드 probe-ok 경로만 — heal·ffmpeg·프로브 경계를 목으로 끊는다."""
    from minint.infra import components_registry as components

    worker = _POTWorker(mode="gate")
    worker.missing = []
    monkeypatch.setattr(
        "minint.control.pot_coordinator._provision_ffmpeg_sync",
        lambda log_func: components.FfmpegErr.OK,
    )
    monkeypatch.setattr(
        "minint.infra.pot_server_service.probe_server",
        lambda: SimpleNamespace(reachable=True,
                               state=SimpleNamespace(value="ok")),
    )
    monkeypatch.setattr(
        "minint.infra.pot_server_service.built_server_js",
        lambda: True,
    )
    return worker


def test_probing_line_stays_f12_only(monkeypatch, qapp):
    """worker probing/starting은 F12 감사줄 전용 — TUI 게이트 진실은 카드 L3."""
    calls = []
    monkeypatch.setattr(
        "minint.foundation.diagnostics.raw_log_handler.raw",
        lambda *a, **k: calls.append((a, k)),
    )
    worker = _run_gate_success(monkeypatch)
    worker._run()
    assert worker.outcome[0] is True
    probing = [(a, k) for a, k in calls
               if getattr(a[1], "msg", "") == "probing server..."]
    assert probing, "probe 이벤트 자체가 없음"
    assert all(c.get("to_tui") is False for _, c in probing)


def _pot_status_calls(monkeypatch, status):
    calls = []
    monkeypatch.setattr(
        "minint.foundation.diagnostics.raw_log_handler.raw",
        lambda *a, **k: calls.append((a, k)),
    )
    StartupCoordinator._on_pot_status(SimpleNamespace(), status)
    assert len(calls) == 1
    return calls[0]


def test_ready_stays_f12_only(monkeypatch, qapp):
    """ready 마감은 F12 감사줄 전용 — TUI 구독은 카드 L3 리프레시가 맡는다."""
    (a, k) = _pot_status_calls(monkeypatch, "ready")
    assert a[1].msg == "server running - ready"
    assert k.get("to_tui") is False


def test_staged_stays_f12_only(monkeypatch, qapp):
    (a, k) = _pot_status_calls(monkeypatch, "staged")
    assert a[1].msg == "server staged — lazy standby"
    assert k.get("to_tui") is False


def test_failed_still_reaches_tui(monkeypatch, qapp):
    (_a, k) = _pot_status_calls(monkeypatch, "failed")
    assert k.get("to_tui") is True


def _toggle_fake(url):
    from types import SimpleNamespace

    from minint.control.state import AnalysisState, AppPhase, AppState
    from minint.control.task_manager import TaskManager
    from minint.core.task_model import DownloadTask, TaskState

    tm = TaskManager()
    tm.add_task(DownloadTask(url=url, task_id="t1", state=TaskState.READY),
                auto_start=False)
    return SimpleNamespace(
        state=AppState(analysis=AnalysisState(
            failed=False, extracted={"info": {"age_limit": 18}})),
        get_current_app_state=lambda: AppPhase.IDLE,
        _preflight_deps_check=lambda: True,
        analyze_coord=SimpleNamespace(
            _confirmed_entry_targets=lambda: None,
            _wrap_confirmed_targets=lambda t: t,
        ),
        action_bar=SimpleNamespace(url_input=SimpleNamespace(text=lambda: url)),
        _pick_ctrl=SimpleNamespace(
            _batch_for_source_url=lambda u: None,
            _split_batch_lines=lambda raw: [line.strip() for line in raw.splitlines()
                                            if line.strip()],
            _start_ids_for=lambda targets: ("auto", "auto"),
        ),
        _platform_of_url=lambda *a: "YT",
        enqueue_urls_to_task_manager=lambda urls: [],
        _is_url_analyzed=lambda u: True,
        append_concise_log=lambda *a, **k: None,
        update_ui_state=lambda: None,
        task_manager=tm,
        cfg={},
        _pot_manager=SimpleNamespace(is_busy=lambda: True, is_ready=lambda: False),
        download_coord=SimpleNamespace(),
    )


def test_toggle_pending_marks_pot_wait_and_gated(qapp):
    from types import SimpleNamespace

    from minint.control.download_coordinator import DownloadCoordinator

    url = "https://www.youtube.com/watch?v=Rd78fHWs1j8"
    fake = _toggle_fake(url)
    call_view(DownloadCoordinator, 'toggle_download', SimpleNamespace(win=fake))
    assert fake.state.download.pending is not None
    t = fake.task_manager.get_task("t1")
    assert t.pot_wait is True
    assert t.gated is True


def test_pot_fail_clears_pot_wait(qapp):
    from types import SimpleNamespace

    import minint.ui.main_window as main_module
    from minint.control.task_manager import TaskManager
    from minint.core.task_model import DownloadTask, TaskState

    url = "https://www.youtube.com/watch?v=Rd78fHWs1j8"
    tm = TaskManager()
    tm.add_task(DownloadTask(url=url, task_id="t1", state=TaskState.READY),
                auto_start=False)
    tm.get_task("t1").pot_wait = True
    from minint.control.state import AppState

    fake = SimpleNamespace(
        state=AppState(),
        task_manager=tm,
        _pot_manager=SimpleNamespace(is_ready=lambda: False),
    )
    fake.state.download.pending = ([SimpleNamespace(url=url)], "auto", "auto")
    import types

    from minint.control.startup_coordinator import StartupCoordinator

    # [Seam G-4] pot_finished 본체는 coordinator — 이 fake는 뷰 표면만 둔다.
    fake._startup_coord = SimpleNamespace()
    fake._startup_coord.on_pot_finished = types.MethodType(
        StartupCoordinator.on_pot_finished, fake._startup_coord)
    main_module.MainWindow._on_pot_finished(fake, False, "boom")
    assert tm.get_task("t1").pot_wait is False


class TestAnalyzeMarksGated:
    @pytest.fixture
    def win(self, qapp):
        from unittest.mock import patch

        from minint.ui.main_window import MainWindow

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

    def _task(self, win, url, tid):
        from minint.core.task_model import DownloadTask, TaskState

        t = DownloadTask(url=url, task_id=tid, state=TaskState.READY)
        win.task_manager.add_task(t, auto_start=False)
        return t

    def _analyze(self, win, url):
        win._startup_completed = True
        win.action_bar.url_input.setText(url)
        win.ctrl._set_analyzing(True)
        win.base_anim_url = url

    def test_gated_video_marks_task(self, win, qapp):
        url = "https://www.youtube.com/watch?v=Rd78fHWs1j8"
        self._task(win, url, "t_gate")
        self._analyze(win, url)
        win.on_analyze_success({
            "info": {"title": "T", "age_limit": 18},
            "variants": variants_from_lists([{"format_id": "399"}], [{"format_id": "251"}]),
        })
        qapp.processEvents()
        assert win.task_manager.get_task("t_gate").gated is True
        # 게이트 미완료 상태라 카드 L3는 probing 쪽으로 기운다.
        assert win.task_manager.get_task("t_gate").pot_wait is True

    def test_plain_video_leaves_ungated(self, win, qapp):
        url = "https://www.youtube.com/watch?v=aaa111BBB22"
        self._task(win, url, "t_plain")
        self._analyze(win, url)
        win.on_analyze_success({
            "info": {"title": "P"},
            "variants": variants_from_lists([{"format_id": "401"}], [{"format_id": "251"}]),
        })
        qapp.processEvents()
        assert win.task_manager.get_task("t_plain").gated is False
        assert win.task_manager.get_task("t_plain").pot_wait is False

    def test_ready_flips_card_to_plain_ready(self, win, qapp):
        """게이트 종료 구독 — probing 카드가 plain ready로 뒤집힌다."""
        from minint.ui.task_card_console import seed_task_card

        url = "https://www.youtube.com/watch?v=Rd78fHWs1j8"
        t = self._task(win, url, "t_flip")
        t.gated = True
        t.pot_wait = True
        seed_task_card(win.console, t)
        qapp.processEvents()
        doc = "\n".join(win.console.text_lines())
        assert "probing server..." in doc
        win._on_pot_finished(True, "ok")
        qapp.processEvents()
        assert t.pot_wait is False
        doc = "\n".join(win.console.text_lines())
        assert "probing server..." not in doc
        assert "· ready · [Rd78fHWs1j8]" in doc
