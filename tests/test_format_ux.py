"""E3: UX 개편 — F4 .txt + Format 버튼, pick_format 폐지."""


def test_format_button_and_txt_rename(qapp):
    """액션바에 Format 버튼 + F4 .txt (대괄호 제거)."""
    from minint.ui.components.action_bar import ActionBarWidget

    bar = ActionBarWidget()
    assert bar.btn_txt.text() == "F4 .txt", bar.btn_txt.text()
    assert bar.btn_txt.objectName() == "btn_txt"
    assert bar.btn_format.text() == "Format"
    assert bar.btn_format.objectName() == "btn_format"


def test_format_button_emits(qapp):
    """Format 클릭이 format_requested를 낸다."""
    from minint.ui.components.action_bar import ActionBarWidget

    bar = ActionBarWidget()
    got = []
    bar.format_requested.connect(lambda: got.append(True))
    bar.btn_format.click()
    assert got == [True]


def test_pick_format_key_removed():
    """기본 설정에 pick_format 없음."""
    from minint.foundation.config import default_config

    assert "pick_format" not in default_config()
