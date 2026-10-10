"""UI 버튼 및 단축키 시그널 배선 상태 전수 검증 테스트.

MainWindow, ActionBarWidget, SettingsDialog, VerboseLogWindow, CookieSelectDialog,
ExitConfirmDialog, TuiNoticeDialog, DepsProvisioningDialog 내 모든 버튼의 클릭 시그널
바인딩 및 핸들러 연결 상태를 검증합니다.
"""
from unittest.mock import MagicMock, patch

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QPushButton

from minint.control.startup_coordinator import StartupCoordinator
from minint.ui.components import ActionBarWidget
from minint.ui.dialogs import (
    CookieSelectDialog,
    CookieViewerDialog,
    DepsProvisioningDialog,
    ExitConfirmDialog,
    SettingsDialog,
    TuiNoticeDialog,
    VerboseLogWindow,
)
from minint.ui.main_window import MainWindow


def test_action_bar_signals_emission(qapp):
    """ActionBarWidget의 버튼들이 각자의 시그널을 올바르게 방출하는지 독립 검증."""
    bar = ActionBarWidget()
    try:
        spy_txt = MagicMock()
        spy_esc = MagicMock()
        spy_dl = MagicMock()

        bar.load_txt_requested.connect(spy_txt)
        bar.esc_requested.connect(spy_esc)
        bar.download_requested.connect(spy_dl)

        # 1. btn_esc 클릭 -> esc_requested
        bar.btn_esc.click()
        assert spy_esc.called, "btn_esc 클릭 시 esc_requested 시그널 방출"

        # 2. btn_enter 클릭 -> download_requested
        bar.btn_enter.click()
        assert spy_dl.called, "btn_enter 클릭 시 download_requested 시그널 방출"

        # 3. url_input 엔터 -> download_requested
        spy_dl.reset_mock()
        bar.url_input.returnPressed.emit()
        assert spy_dl.called, "url_input 엔터 시 download_requested 시그널 방출"
    finally:
        bar.deleteLater()
        qapp.processEvents()


def test_main_window_button_and_shortcut_wiring(qapp):
    """MainWindow 헤더/액션바 버튼 및 단축키 배선 검증."""
    with patch.object(MainWindow, "_start_update_check", lambda self: None), \
         patch.object(StartupCoordinator, "begin_startup", lambda self: None):
        win = MainWindow()
        try:
            # 1. 헤더 버튼 배선 검증
            with patch.object(win, "change_folder") as m_change:
                win.btn_change.clicked.emit()
                assert m_change.called, "btn_change 클릭 시 change_folder 호출"

            with patch("minint.ui.main_window._open_windows_explorer") as m_open:
                win.btn_open.clicked.emit()
                assert m_open.called, "btn_open 클릭 시 _open_windows_explorer 호출"

            with patch.object(win, "toggle_verbose_log") as m_log:
                win.btn_full_log.clicked.emit()
                assert m_log.called, "btn_full_log 클릭 시 toggle_verbose_log 호출"

            with patch.object(win, "open_settings") as m_settings:
                win.btn_settings.clicked.emit()
                assert m_settings.called, "btn_settings 클릭 시 open_settings 호출"

            # 2. 액션바 시그널 -> MainWindow 슬롯 연결 검증
            with patch.object(win, "pick_txt") as m_pick:
                win.action_bar.load_txt_requested.emit("test.txt")
                assert m_pick.called, "load_txt_requested 시그널이 pick_txt에 연결됨"

            with patch.object(win, "_esc_action") as m_esc:
                win.action_bar.esc_requested.emit()
                assert m_esc.called, "esc_requested 시그널이 _esc_action에 연결됨"

            with patch.object(win, "toggle_download") as m_toggle:
                win.action_bar.download_requested.emit()
                assert m_toggle.called, "download_requested 시그널이 toggle_download에 연결됨"

            # 3. 단축키 키보드 입력 핸들러 배선 검증 (IDLE 활성화 상태)
            win._startup_completed = True
            win.update_ui_state()  # IDLE 상태로 UI 위젯 활성화
            shortcuts = [
                (Qt.Key.Key_F1, "change_folder"),
                (Qt.Key.Key_F3, "open_settings"),
                (Qt.Key.Key_F4, "pick_txt"),
                (Qt.Key.Key_F12, "toggle_verbose_log"),
                (Qt.Key.Key_Escape, "_esc_action"),
                (Qt.Key.Key_Return, "toggle_download"),
            ]
            for key, target_method in shortcuts:
                with patch.object(win, target_method) as mock:
                    event = QKeyEvent(QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier)
                    win.keyPressEvent(event)
                    assert mock.called, f"단축키 {key} 입력 시 {target_method} 호출"

            # 4. 버튼 비활성화 시 단축키 차단 가드 검증
            win.btn_change.setEnabled(False)
            with patch.object(win, "change_folder") as m_change:
                event = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_F1, Qt.KeyboardModifier.NoModifier)
                win.keyPressEvent(event)
                assert not m_change.called, "btn_change 비활성화 시 F1 단축키 차단"

            win.action_bar.btn_txt.setEnabled(False)
            with patch.object(win, "pick_txt") as m_pick:
                event = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_F4, Qt.KeyboardModifier.NoModifier)
                win.keyPressEvent(event)
                assert not m_pick.called, "btn_txt 비활성화 시 F4 단축키 차단"
        finally:
            if hasattr(win, "_pot_manager") and win._pot_manager:
                win._pot_manager.cancel()
            win.deleteLater()
            qapp.processEvents()


def test_dialogs_button_wiring(qapp):
    """각 대화상자의 버튼 배선 검증."""
    # 1. VerboseLogWindow
    v_win = VerboseLogWindow()
    try:
        btns = v_win.findChildren(QPushButton)
        btn_close = next(b for b in btns if "Close" in b.text())
        assert btn_close is not None
        v_win.show()
        btn_close.click()
        assert not v_win.isVisible(), "VerboseLogWindow Close 버튼 클릭 시 창이 닫혀야 함"
    finally:
        v_win.deleteLater()
        qapp.processEvents()

    # 2. CookieSelectDialog
    c_dlg = CookieSelectDialog()
    try:
        btns = c_dlg.findChildren(QPushButton)
        assert len(btns) == 9, "9개 브라우저/파일 선택 버튼이 존재해야 함"
        # 각 버튼이 QPushButton이고 활성화되어 있는지 확인
        for b in btns:
            assert b.isEnabled()
    finally:
        c_dlg.deleteLater()
        qapp.processEvents()

    # 3. CookieViewerDialog
    cv_dlg = CookieViewerDialog("Cookies", "content")
    try:
        btn = cv_dlg.findChild(QPushButton)
        assert btn is not None
        cv_dlg.show()
        btn.click()
        assert not cv_dlg.isVisible(), "CookieViewerDialog Close 버튼 클릭 시 창이 닫혀야 함"
    finally:
        cv_dlg.deleteLater()
        qapp.processEvents()

    # 4. ExitConfirmDialog
    e_dlg = ExitConfirmDialog()
    try:
        done_results = []
        e_dlg.finished.connect(done_results.append)
        btns = e_dlg.findChildren(QPushButton)
        btn_exit = next(b for b in btns if b.text() == "Exit")

        btn_exit.click()
        assert done_results == [1], "Exit 버튼 클릭 시 finished(1)"

        e_dlg2 = ExitConfirmDialog()
        done_results2 = []
        e_dlg2.finished.connect(done_results2.append)
        btn_cancel2 = next(b for b in e_dlg2.findChildren(QPushButton) if b.text() == "Cancel")
        btn_cancel2.click()
        assert done_results2 == [0], "Cancel 버튼 클릭 시 finished(0)"
        e_dlg2.deleteLater()
    finally:
        e_dlg.deleteLater()
        qapp.processEvents()

    # 5. TuiNoticeDialog
    n_dlg = TuiNoticeDialog(text="notice", alt_label="AltAction")
    try:
        done_results = []
        n_dlg.finished.connect(done_results.append)
        btns = n_dlg.findChildren(QPushButton)
        btn_alt = next(b for b in btns if b.text() == "AltAction")
        btn_alt.click()
        assert done_results == [TuiNoticeDialog.RESULT_ALT], "Alt 버튼 클릭 시 RESULT_ALT 방출"

        n_dlg2 = TuiNoticeDialog(text="notice")
        done_results2 = []
        n_dlg2.finished.connect(done_results2.append)
        btn_ok = next(b for b in n_dlg2.findChildren(QPushButton) if b.text() == "OK")
        btn_ok.click()
        assert done_results2 == [1], "OK 버튼 클릭 시 accept(1) 방출"
        n_dlg2.deleteLater()
    finally:
        n_dlg.deleteLater()
        qapp.processEvents()

    # 6. DepsProvisioningDialog
    dp_dlg = DepsProvisioningDialog()
    try:
        done_results = []
        dp_dlg.finished.connect(done_results.append)
        btns = dp_dlg.findChildren(QPushButton)
        btn_stop = next(b for b in dp_dlg.findChildren(QPushButton) if "Stop" in b.text())
        btn_stop.click()
        assert done_results == [1], "Stop 버튼 클릭 시 finished(1)"

        dp_dlg2 = DepsProvisioningDialog()
        done_results2 = []
        dp_dlg2.finished.connect(done_results2.append)
        btn_cont = next(b for b in dp_dlg2.findChildren(QPushButton) if "Continue" in b.text())
        btn_cont.click()
        assert done_results2 == [0], "Continue 버튼 클릭 시 finished(0)"
        dp_dlg2.deleteLater()
    finally:
        dp_dlg.deleteLater()
        qapp.processEvents()


def test_settings_dialog_button_wiring(qapp):
    """SettingsDialog 버튼 배선 검증 (Qt C++ 라이프사이클 준수)."""
    dlg = SettingsDialog()
    try:
        btns = dlg.findChildren(QPushButton)
        btn_close = next(b for b in btns if "Close" in b.text())
        assert btn_close is not None

        dlg.show()
        btn_close.click()
        assert not dlg.isVisible(), "SettingsDialog Close 버튼 클릭 시 창이 닫혀야 함"

        # 쿠키 버튼들 (View, Load, Reset)
        btn_v = next(b for b in btns if "[ View ]" in b.text())
        btn_l = next(b for b in btns if "[ Load ]" in b.text())
        btn_r = next(b for b in btns if "[ Reset ]" in b.text())

        assert btn_v.isEnabled()
        assert btn_l.isEnabled()
        assert btn_r.isEnabled()

        # Reset 버튼 클릭 배선 검증 (모달 블로킹 방지를 위해 show_info_message 패치)
        dlg.cfg["browser_cookie"] = "chrome"
        dlg.cfg["cookie_file_path"] = "some_path"
        with patch.object(dlg, "save_cfg"), patch("minint.ui.dialogs.settings.show_info_message"):
            btn_r.click()
            assert dlg.cfg["browser_cookie"] == "none", "Reset 클릭 시 browser_cookie가 none으로 리셋됨"
            assert dlg.cfg["cookie_file_path"] == "", "Reset 클릭 시 cookie_file_path가 비워짐"
    finally:
        dlg.deleteLater()
        qapp.processEvents()


def test_container_options_swap_with_audio(qapp):
    """6번 — audio on이면 mp3/m4a/webm, off면 복귀 + 기존 비디오값 복원."""
    from unittest.mock import patch

    dlg = SettingsDialog()
    try:
        dlg.cfg = {"container": "mkv", "audio_only": False,
                   "filename_prefix": "none", "filename_suffix": "id"}

        def vals():
            return [dlg.cb_container.itemData(i)
                    for i in range(dlg.cb_container.count())]

        with patch.object(dlg, "save_cfg"):
            dlg.chk_audio.setChecked(False)
            dlg._populate_container(False)
            assert vals() == ["mkv", "mp4", "webm"]
            assert dlg.cb_container.currentData() == "mkv"
            # [A-5] mkv는 이제 오디오 정식 선택지 — 그대로 유지된다.
            dlg.chk_audio.setChecked(True)
            assert vals() == ["mkv", "mp3", "m4a", "webm"]
            assert dlg.cb_container.currentData() == "mkv"
            assert dlg.cfg["container"] == "mkv"
            # 비디오 전용값(mp4)이면 기본값 mkv 폴백 (기존 규칙 유지).
            dlg.cfg["container"] = "mp4"
            dlg._populate_container(True)
            assert dlg.cb_container.currentData() == "mkv"
            assert dlg.cfg["container"] == "mkv"
            dlg.chk_audio.setChecked(False)
            assert vals() == ["mkv", "mp4", "webm"]
            # [mkv 양쪽 유효] 비디오에도 있으므로 복원할 게 없이 유지된다.
            assert dlg.cb_container.currentData() == "mkv"
            assert dlg.cfg["container"] == "mkv"
    finally:
        dlg.deleteLater()
        qapp.processEvents()


def _stub_parent(state):
    """상태 스텁 부모 — 게이트 판정용 최소 인터페이스."""
    from types import SimpleNamespace

    return SimpleNamespace(get_current_app_state=lambda: state)


def test_batch_settings_locked_while_running(qapp):
    """[A-2/A-3] 비-IDLE이면 audio_only·container 잠금 + 토글 무효."""
    from unittest.mock import patch

    from minint.ui.main_window import AppState

    dlg = SettingsDialog()
    try:
        dlg.cfg = {"container": "mp4", "audio_only": False}
        dlg.parent_win = _stub_parent(AppState.RUNNING)
        with patch.object(dlg, "save_cfg"):
            dlg.refresh_state_gate()
            assert not dlg.chk_audio.isEnabled()
            assert not dlg.cb_container.isEnabled()
            # 잠긴 채 토글해도 cfg 불변.
            dlg.chk_audio.setChecked(True)
            assert dlg.cfg["audio_only"] is False
    finally:
        dlg.deleteLater()
        qapp.processEvents()


def test_batch_settings_enabled_when_idle(qapp):
    """[A-2/A-3] IDLE이면 잠금 해제 + 토글 적용."""
    from unittest.mock import patch

    from minint.ui.main_window import AppState

    dlg = SettingsDialog()
    try:
        dlg.cfg = {"container": "mp4", "audio_only": False}
        dlg.parent_win = _stub_parent(AppState.IDLE)
        with patch.object(dlg, "save_cfg"):
            dlg.refresh_state_gate()
            assert dlg.chk_audio.isEnabled()
            assert dlg.cb_container.isEnabled()
            # [환경 독립] 실사용자 cfg가 audio_only면 체크 상태로 시작한다 —
            # 먼저 끄고 켜야 toggled가 발화한다.
            dlg.chk_audio.setChecked(False)
            qapp.processEvents()
            dlg.chk_audio.setChecked(True)
            assert dlg.cfg["audio_only"] is True
    finally:
        dlg.deleteLater()
        qapp.processEvents()
