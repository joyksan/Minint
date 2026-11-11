"""다운로드 경쟁상태 — 좀비 교차·이중 기동·stale 보류.

[실측] 새 배치 Start 때 옛 바가 재사용되고 신규 바가 안 뜨는 혼잡의
근본 원인들. 단일 슬롯 ID 문제가 아니라 생명주기 경합이다:
1. 교체되는旧 워커를 무력화하지 않아 취소 flag가 되살아나고(부활)
   옛 틱이 화면을 어지럽힌다.
2. POT 보류 발화와 수동 Start가 겹치면 워커가 2개 뜬다.
3. 입력이 바뀌거나 비면 POT 보류분이 stale이 되어 엉뚱한 URL을 발화한다.
"""
from unittest.mock import Mock, patch

from tests.support import call_view


class _FakeWorker:
    """spawn 교체용 대역 — 실제 스레드 없이 생명주기만."""

    def __init__(self, *a, **k):
        self._live_state = {"canceled": False, "skip": False}
        self._live_proc = None
        self._ctx = None
        self._on_canceled = Mock()
        self._on_skip = Mock()
        self.finished_all = Mock()
        self.started = False
        self._gen = None
        # 실제 DownloadWorker처럼 생성자 인자 신호를 구독한다.
        for _sig_key, _slot in (("canceled_signal", self._on_canceled),
                                ("skip_signal", self._on_skip)):
            _sig = k.get(_sig_key)
            if _sig is not None:
                _sig.connect(_slot)

    @property
    def state(self):
        return self._live_state

    def isRunning(self):
        return True

    def start(self):
        self.started = True


def _ctrl(monkeypatch):
    from minint.control import controller as ctrl_mod
    from minint.control.controller import MediaController

    monkeypatch.setattr(ctrl_mod, "DownloadWorker", _FakeWorker)
    from minint.control.state import AppState

    return MediaController(Mock(), AppState())


def test_spawn_neutralizes_previous_worker(monkeypatch):
    """교체 시旧 워커 취소+해제 — 부활·교차 수신 차단."""
    from minint.control import controller as ctrl_mod  # noqa: F401 — 패치용

    ctrl = _ctrl(monkeypatch)
    ctrl.spawn_worker(["https://youtu.be/aaa"], {}, "auto", "auto")
    old = ctrl.worker_dl
    assert old.started is True
    ctrl.spawn_worker(["https://youtu.be/bbb"], {}, "auto", "auto")
    assert ctrl.worker_dl is not old
    assert old.state["canceled"] is True, "旧 워커 미취소 — 부활 가능"
    # 해제됐으므로 이후 취소 송신이旧 슬롯에 닿지 않는다.
    ctrl.canceled_changed.emit(True)
    assert old._on_canceled.call_count == 0
    assert ctrl.worker_dl._on_canceled.call_count == 1


def test_stale_finish_dropped_not_applied(monkeypatch):
    """좀비 종료 통지는 UI 상태를 오염시키지 않는다 (F12 기록만)."""
    from minint.control.controller import MediaController

    ctrl = _ctrl(monkeypatch)
    ctrl.spawn_worker(["https://youtu.be/aaa"], {}, "auto", "auto")
    old = ctrl.worker_dl
    ctrl.spawn_worker(["https://youtu.be/bbb"], {}, "auto", "auto")
    with patch.object(MediaController, "_emit_bus_download_finished") as emit:
        ctrl._forward_finished(old, 1, 0)
        assert emit.call_count == 0, "좀비 통지가 버스로 나감"
        ctrl._forward_finished(ctrl.worker_dl, 1, 0)
        assert emit.call_count == 1


def _win(main_module):
    with patch.object(main_module.MainWindow, "_start_update_check",
                       lambda self: None):
        win = main_module.MainWindow()
    win._startup_completed = True
    return win


def test_pot_pending_dropped_while_running(qapp):
    """POT 보류 발화 + 실행 중 Start 겹침 — 이중 기동 금지."""
    import minint.ui.main_window as main_module

    win = _win(main_module)
    try:
        win.ctrl.begin_download()
        win.state.download.pending = (["https://youtu.be/aaa"], "auto", "auto")
        win._pot_manager.is_ready = lambda: True
        with patch.object(win.download_coord, "_start_download") as start:
            win._on_pot_finished(True, "ready")
            assert start.call_count == 0, "실행 중 보류 발화 — 이중 워커"
        assert win.state.download.pending is None
    finally:
        win.hide()
        win.deleteLater()


def test_pot_pending_fires_when_idle(qapp):
    """IDLE이면 보류 발화 정상 (기존 동작 유지)."""
    import minint.ui.main_window as main_module

    win = _win(main_module)
    try:
        win.state.download.pending = (["https://youtu.be/aaa"], "auto", "auto")
        win._pot_manager.is_ready = lambda: True
        with patch.object(win.download_coord, "_start_download") as start:
            win._on_pot_finished(True, "ready")
            assert start.call_count == 1
            assert start.call_args[0][0] == ["https://youtu.be/aaa"]
    finally:
        win.hide()
        win.deleteLater()


def test_toggle_clears_stale_pending(qapp):
    """직접 기동이면 stale 보류 폐기 — 발화 겹침 원천 차단."""
    import minint.ui.main_window as main_module

    win = _win(main_module)
    try:
        url = "https://youtu.be/abcDEFghijk"
        win.action_bar.url_input.setText(url)
        win.state.analysis.extracted = {"info": {"id": "abcDEFghijk", "title": "t"},
                              "v_list": [{"id": "1"}], "a_list": []}
        win.base_anim_url = url
        win.state.download.pending = (["https://youtu.be/old"], "auto", "auto")
        with patch.object(win.download_coord, "_start_download") as start:
            call_view(win, 'toggle_download')
            assert start.call_count == 1
        assert win.state.download.pending is None, "stale 보류 잔류 — 이중 발화 가능"
    finally:
        win.hide()
        win.deleteLater()


def test_url_clear_drops_pending(qapp):
    """입력 비우면 보류 폐기 — 엉뚱한 URL 발화 방지."""
    import minint.ui.main_window as main_module

    win = _win(main_module)
    try:
        win.action_bar.url_input.setText("https://youtu.be/aaa")
        win.state.download.pending = (["https://youtu.be/aaa"], "auto", "auto")
        win.action_bar.url_input.setText("")
        win.on_url_changed()
        assert win.state.download.pending is None
    finally:
        win.hide()
        win.deleteLater()
