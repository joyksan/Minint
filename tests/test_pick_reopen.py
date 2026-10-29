"""선택기 재오픈 — 무음 무시 금지 + 보류 누수 금지 (실측 수정 1).

[계약]
- 데이터 없이 Format을 누르면 힌트 1줄이 나간다. 버튼은 켜져 있는데
  아무 일도 없는 무음은 결함이다.
- 열기→닫기→열기가 성립한다 (확정·취소 모두).
- 분석 분기에서 preflight 실패 시 보류(_pick_pending)가 남지 않는다.
"""
from minint.media.variant import variants_from_lists
from tests.support import call_view


def _window(qapp):
    from minint.ui.main_window import MainWindow

    win = MainWindow()
    win._startup_completed = True
    win.base_anim_url = "https://youtu.be/abcDEFghijk"
    win.state.analysis.extracted = {"info": None, "variants": []}
    win.state.analysis.extracted_seq = 1
    return win


def _with_analysis(win):
    win.state.analysis.extracted = {
        "info": {},
        "variants": variants_from_lists([{"id": "399", "format_id": "399", "height": 1080}], [{"id": "251", "format_id": "251"}]),
    }


def test_reopen_after_cancel(qapp):
    win = _window(qapp)
    _with_analysis(win)
    call_view(win, '_start_pick_flow', 'https://youtu.be/abcDEFghijk')
    assert getattr(win, "_format_picker_controller", None) is not None
    call_view(win, '_on_format_cancelled')
    assert getattr(win, "_format_picker_controller", None) is None
    call_view(win, '_start_pick_flow', 'https://youtu.be/abcDEFghijk')
    assert getattr(win, "_format_picker_controller", None) is not None


def test_reopen_after_confirm(qapp, monkeypatch):
    win = _window(qapp)
    _with_analysis(win)
    monkeypatch.setattr(win.download_coord, "_start_download", lambda *a, **k: None)
    call_view(win, '_start_pick_flow', 'https://youtu.be/abcDEFghijk')
    ctrl = getattr(win, "_format_picker_controller", None)
    assert ctrl is not None
    ctrl.on_enter()
    assert getattr(win, "_format_picker_controller", None) is None
    call_view(win, '_start_pick_flow', 'https://youtu.be/abcDEFghijk')
    assert getattr(win, "_format_picker_controller", None) is not None


def test_preflight_failure_leaves_no_pending(qapp, monkeypatch):
    win = _window(qapp)
    monkeypatch.setattr(win, "_preflight_deps_check", lambda: False)
    monkeypatch.setattr(win, "_arm_analysis_watchdog", lambda: None)
    call_view(win, '_start_pick_flow', 'https://youtu.be/abcDEFghijk')
    assert win.state.analysis.pick_requested is False, "preflight 실패에 보류가 남았다"
