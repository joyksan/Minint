"""선택기 생명주기 상태머신 — 단일 진입·단일 종료 (실측 수정 3).

[계약]
- 열기·닫기는 `_open_pick`/`_close_pick` 두 전이점으로만 일어난다.
- 종료는 멱등이다: 확정·취소·에러·새 분석 어디서 와도 참조·핸들러·
  플래그가 전부 정리된다.
- 재진입은 안전하다: 열린 채 열면 옛 표를 먼저 치운다.
"""
from minint.control.state import AnalysisState, AppState
from minint.media.variant import variants_from_lists
from minint.ui.pick_controller import PickController
from tests.support import call_view


def _with_ctrl(fake):
    """fake win에 PickController 부착 (unbound MainWindow pick 호출용)."""
    if not hasattr(fake, "state"):
        fake.state = AppState()
    fake._pick_ctrl = PickController(fake)
    return fake


def _window(qapp):
    from minint.ui.main_window import MainWindow

    win = MainWindow()
    win._startup_completed = True
    win.base_anim_url = "https://youtu.be/abcDEFghijk"
    win.state.analysis.extracted = {
        "info": {},
        "variants": variants_from_lists([{"id": "399", "format_id": "399", "height": 1080}], [{"id": "251", "format_id": "251"}]),
    }
    win.state.analysis.extracted_seq = 1
    return win


def _open(win):
    call_view(win, '_start_pick_flow', 'https://youtu.be/abcDEFghijk')
    assert getattr(win, "_format_picker_controller", None) is not None


def test_error_while_open_closes_table(qapp):
    """분석 에러가 열려 있는 표를 덮지 않고 치운다."""
    from minint.foundation.diagnostics import error_log_handler as log_error

    win = _window(qapp)
    _open(win)
    win.ctrl._set_analyzing(True)
    win.action_bar.url_input.setText("https://youtu.be/abcDEFghijk")
    win.on_analyze_error(log_error.AnalysisError(
        log_error.ErrorCode.NOT_FOUND, "HTTP Error 404"))
    assert getattr(win, "_format_picker_controller", None) is None
    assert win.get_current_app_state() == "IDLE"


def test_reentrant_open_replaces_single_table(qapp):
    """열린 채 열기 — 옛 표를 치우고 하나만 남긴다."""
    win = _window(qapp)
    _open(win)
    first = win._format_picker_controller
    removed = []
    orig_remove = first.remove_from_console
    first.remove_from_console = lambda: (removed.append(True), orig_remove())
    call_view(win, '_open_pick', win.state.analysis.extracted)
    assert removed == [True], "옛 표가 콘솔에 잔류했다"
    assert win._format_picker_controller is not first
    assert win.get_current_app_state() == "PICKING"


def test_new_analysis_closes_table(qapp, monkeypatch):
    """새 분석 시작은 낡은 표를 치운다."""
    win = _window(qapp)
    _open(win)
    win.action_bar.url_input.setText("https://youtu.be/xyzXYZxyzx1")
    monkeypatch.setattr(win, "_preflight_deps_check", lambda: True)
    monkeypatch.setattr(win.ctrl, "spawn_analyzer", lambda *a, **k: None)
    monkeypatch.setattr(win._pot_manager, "ensure_ready", lambda *a, **k: None)
    win.run_analysis()
    assert getattr(win, "_format_picker_controller", None) is None


def test_close_is_idempotent(qapp):
    """닫기는 몇 번 불러도 안전하다."""
    win = _window(qapp)
    _open(win)
    call_view(win, '_close_pick')
    call_view(win, '_close_pick')
    assert getattr(win, "_format_picker_controller", None) is None
    assert win.get_current_app_state() == "IDLE"


def test_confirm_stores_pick_without_downloading():
    """Select 확정은 저장만 — 다운로드는 Start가 한다 (U21)."""
    from types import SimpleNamespace
    from unittest.mock import Mock


    fake = SimpleNamespace(
        state=AppState(analysis=AnalysisState(
            pick_targets=["https://chzzk.naver.com/video/1"])),
        _platform_of_url=lambda: "CHZ",
        _replace_analysis_stream_spec=Mock(),
        update_ui_state=Mock(),
        _start_download=Mock(),
    )
    _with_ctrl(fake)
    fake._pick_ctrl._close_pick = Mock()
    call_view(fake, '_on_format_confirmed', 'PD_720P', 'auto')
    fake._pick_ctrl._close_pick.assert_called_once()
    fake._start_download.assert_not_called()
    assert fake._picked_format == {
        "url": "https://chzzk.naver.com/video/1", "v": "PD_720P", "a": "auto"}


def test_start_ids_prefers_stored_pick_for_same_url():
    """같은 URL이면 저장 선택, 바뀌면 auto."""
    from types import SimpleNamespace


    fake = SimpleNamespace(_picked_format={
        "url": "https://chzzk.naver.com/video/1",
        "v": "PD_720P", "a": "auto"})
    _with_ctrl(fake)
    assert call_view(fake, '_start_ids_for', ['https://chzzk.naver.com/video/1']) == ("PD_720P", "auto")
    assert call_view(fake, '_start_ids_for', ['https://youtu.be/other']) == ("auto", "auto")
    assert call_view(_with_ctrl(SimpleNamespace()), '_start_ids_for', ['https://youtu.be/x']) == ("auto", "auto")
