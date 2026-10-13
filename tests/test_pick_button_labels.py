"""선택기 버튼 라벨 — Start 고정, Format↔Select 6자 순환 (실측 수정 2).

[계약]
- Start(Enter) 버튼 문구는 상태와 무관하게 "↵ Start"로 고정한다.
  "↵ Select"(6자) 개명은 액션바를 흔든다.
- Format 버튼이 상태머신이다: 평시 "Format" → 선택기 오픈 중 "Select" →
  확정/취소 후 "Format". 전부 6자라 고정폭이 필요 없다.
- 선택기 오픈 중 Format 버튼 클릭도 확정(Select)과 같다.
"""
from minint.media.variant import variants_from_lists


def _bar(qapp):
    from minint.ui.components.action_bar import ActionBarWidget

    return ActionBarWidget()


def test_enter_label_fixed_in_picking(qapp):
    bar = _bar(qapp)
    bar.update_state("PICKING")
    assert bar.btn_enter.text() == "↵ Start", bar.btn_enter.text()
    assert not bar.btn_enter.isEnabled(), "선택 중 Start 클릭은 막는다"


def test_format_locked_without_analysis(qapp):
    bar = _bar(qapp)
    bar.update_state("IDLE", has_pick=False)
    assert not bar.btn_format.isEnabled(), "데이터 없이 켜진 버튼은 고장으로 보인다"
    bar.update_state("IDLE", has_pick=True)
    assert bar.btn_format.isEnabled()


def test_format_enabled_while_picking(qapp):
    """PICKING 중 Format("Select") 클릭이 마우스 확정이다 — 꺼져 있으면 배선 사망."""
    bar = _bar(qapp)
    bar.update_state("PICKING")
    assert bar.btn_format.isEnabled()
    assert bar.btn_format.text() == "Select"


def test_esc_labels_fixed_width(qapp):
    bar = _bar(qapp)
    for state in ("STARTUP", "RUNNING", "ANALYZING", "PICKING", "IDLE"):
        bar.update_state(state)
        assert len(bar.btn_esc.text()) == 10, (state, bar.btn_esc.text())


def test_enter_label_fixed_in_idle(qapp):
    bar = _bar(qapp)
    bar.update_state("IDLE")
    assert bar.btn_enter.text() == "↵ Start", bar.btn_enter.text()


def test_format_button_cycles_to_select_while_picking(qapp):
    bar = _bar(qapp)
    bar.update_state("IDLE")
    assert bar.btn_format.text() == "Format", bar.btn_format.text()
    bar.update_state("PICKING")
    assert bar.btn_format.text() == "Select", bar.btn_format.text()
    bar.update_state("IDLE")
    assert bar.btn_format.text() == "Format", bar.btn_format.text()


def test_format_button_click_confirms_while_picking(qapp):
    """선택기 오픈 중 Format 버튼 클릭 = 확정."""
    from minint.ui.main_window import MainWindow

    win = MainWindow()
    win._startup_completed = True
    url = "https://youtu.be/abcDEFghijk"
    win.base_anim_url = url
    win.extracted_data = {
        "info": {},
        "variants": variants_from_lists([{"id": "399", "format_id": "399", "height": 1080}], [{"id": "251", "format_id": "251"}]),
    }
    win._extracted_seq = 1
    win._on_format_button()
    assert win.get_current_app_state() == "PICKING"
    confirmed = []
    win._submit_pick = lambda: confirmed.append(True)
    win._on_format_button()
    assert confirmed == [True], "PICKING 중 Format 클릭이 확정이 아니다"
    assert win.get_current_app_state() == "PICKING", "클릭이 상태를 깨면 안 된다"
