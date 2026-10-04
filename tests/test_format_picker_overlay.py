# tests/test_format_picker_overlay.py
"""FormatPickerOverlay 및 수동 포맷 선택 라이프사이클 단위 테스트."""

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication

from minint.core.diagnostics.log_emitter_service import format_pick_menu
from minint.ui.components.format_picker_overlay import FormatPickerOverlay


def _ensure_qapp():
    return QApplication.instance() or QApplication([])


def _sample_formats():
    v_list = [
        {
            "format_id": "616",
            "id": "616",
            "height": 1080,
            "fps": 60,
            "tbr": 13000,
            "vcodec": "av01.0.08M.08",
            "ext": "mp4",
        },
        {
            "format_id": "303",
            "id": "303",
            "height": 1080,
            "fps": 60,
            "tbr": 9500,
            "vcodec": "vp09.00.41.08",
            "ext": "webm",
        },
        {
            "format_id": "137",
            "id": "137",
            "height": 1080,
            "fps": 30,
            "tbr": 4200,
            "vcodec": "avc1.640028",
            "ext": "mp4",
        },
    ]
    a_list = [
        {
            "format_id": "251",
            "id": "251",
            "abr": 160,
            "acodec": "opus",
            "ext": "webm",
        },
        {
            "format_id": "140",
            "id": "140",
            "abr": 128,
            "acodec": "mp4a.40.2",
            "ext": "m4a",
        },
    ]
    return v_list, a_list


def test_format_picker_overlay_init_and_populate():
    """오버레이 위젯 초기화 및 비디오/오디오 목록 조판 검증."""
    _ensure_qapp()
    v_list, a_list = _sample_formats()
    dlg = FormatPickerOverlay(v_list, a_list)

    assert dlg.list_video.count() == 3
    assert dlg.list_audio.count() == 2

    # 첫 번째 비디오 (BEST)
    item_v0 = dlg.list_video.item(0)
    assert item_v0.data(Qt.ItemDataRole.UserRole) == "616"
    assert "1080p" in item_v0.text()
    assert "AV1" in item_v0.text()
    assert "[BEST]" in item_v0.text()

    # 두 번째 비디오 (VP9)
    item_v1 = dlg.list_video.item(1)
    assert item_v1.data(Qt.ItemDataRole.UserRole) == "303"
    assert "VP9" in item_v1.text()

    # 세 번째 비디오 (H264 COMPAT)
    item_v2 = dlg.list_video.item(2)
    assert item_v2.data(Qt.ItemDataRole.UserRole) == "137"
    assert "H264" in item_v2.text()
    assert "[COMPAT]" in item_v2.text()

    # 첫 번째 오디오 (OPUS BEST)
    item_a0 = dlg.list_audio.item(0)
    assert item_a0.data(Qt.ItemDataRole.UserRole) == "251"
    assert "OPUS" in item_a0.text()
    assert "[BEST]" in item_a0.text()

    # 두 번째 오디오 (AAC COMPAT)
    item_a1 = dlg.list_audio.item(1)
    assert item_a1.data(Qt.ItemDataRole.UserRole) == "140"
    assert "AAC" in item_a1.text()
    assert "[COMPAT]" in item_a1.text()

    # 선택 프리뷰 확인
    assert "ACTIVE:" not in dlg.lbl_active.text()
    assert "#616" in dlg.lbl_active.text()
    assert "#251" in dlg.lbl_active.text()


def test_format_picker_overlay_empty_fallbacks():
    """빈 목록 입력 시 fallback (none/auto) 조판 검증."""
    _ensure_qapp()
    dlg = FormatPickerOverlay([], [])

    assert dlg.list_video.count() == 1
    assert dlg.list_video.item(0).data(Qt.ItemDataRole.UserRole) == "none"

    assert dlg.list_audio.count() == 1
    assert dlg.list_audio.item(0).data(Qt.ItemDataRole.UserRole) == "auto"

    assert "ACTIVE:" not in dlg.lbl_active.text()


def test_format_picker_overlay_selection_and_signals():
    """선택 변경 시 ACTIVE 갱신 및 confirm/cancel 시그널 방출 검증."""
    _ensure_qapp()
    v_list, a_list = _sample_formats()
    dlg = FormatPickerOverlay(v_list, a_list)

    confirmed = []
    cancelled = []
    dlg.format_confirmed.connect(lambda v, a: confirmed.append((v, a)))
    dlg.format_cancelled.connect(lambda: cancelled.append(True))

    # 비디오 2번째 행(303), 오디오 2번째 행(140) 선택
    dlg.list_video.setCurrentRow(1)
    dlg.list_audio.setCurrentRow(1)

    assert "#303" in dlg.lbl_active.text()
    assert "#140" in dlg.lbl_active.text()

    # 확정 호출
    dlg._confirm_selection()
    assert confirmed == [("303", "140")]

    # 취소 호출
    dlg._cancel_selection()
    assert cancelled == [True]


def test_format_picker_overlay_keyboard_navigation():
    """키보드 Tab 포커스 전환 및 Return/Esc 키 이벤트 처리 검증."""
    _ensure_qapp()
    v_list, a_list = _sample_formats()
    dlg = FormatPickerOverlay(v_list, a_list)

    confirmed = []
    cancelled = []
    dlg.format_confirmed.connect(lambda v, a: confirmed.append((v, a)))
    dlg.format_cancelled.connect(lambda: cancelled.append(True))

    # 초기 상태: video 포커스
    assert dlg._current_focus == "video"
    assert "Focus" in dlg.lbl_v_header.text()

    # Tab 입력 -> audio 포커스로 전환
    tab_event = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Tab, Qt.KeyboardModifier.NoModifier)
    dlg.keyPressEvent(tab_event)
    assert dlg._current_focus == "audio"
    assert "Focus" in dlg.lbl_a_header.text()

    # Tab 다시 입력 -> video 포커스로 복귀
    dlg.keyPressEvent(tab_event)
    assert dlg._current_focus == "video"
    assert "Focus" in dlg.lbl_v_header.text()

    # Return 키 -> confirm 시그널 방출
    enter_event = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Return, Qt.KeyboardModifier.NoModifier)
    dlg.keyPressEvent(enter_event)
    assert confirmed == [("616", "251")]

    # Escape 키 -> cancel 시그널 방출
    esc_event = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier)
    dlg.keyPressEvent(esc_event)
    assert cancelled == [True]


def test_format_pick_menu_legacy_shim():
    """레거시 format_pick_menu 함수의 하위 호환 동작 검증."""
    v_list, a_list = _sample_formats()
    lines = format_pick_menu(v_list, a_list)

    assert "video formats" in lines
    assert "audio formats" in lines
    assert any("616" in line for line in lines)
    assert any("251" in line for line in lines)


def test_format_picker_is_embedded_widget_not_modal_dialog():
    _ensure_qapp()
    picker = FormatPickerOverlay(*_sample_formats())

    assert picker.windowModality() == Qt.WindowModality.NonModal
    assert picker.parent() is None
