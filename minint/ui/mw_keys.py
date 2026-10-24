"""키 입력 라우팅 — ESC·F12·pick 내비게이션 가로채기.

    [분할 근거] main_window.py 2,324줄 → 1,000줄 미만. 순수 이동이며
    동작 변경은 없다. MainWindow가 이 믹신을 상속해 메서드 해석 순서만
    바뀐다 — 호출부는 여전히 `win.<method>()`다.
"""
from __future__ import annotations

from PySide6.QtCore import (
    QEvent,
    Qt,
)

from minint.control.gate_state import AppState
from minint.infra.os_platform import reveal_in_file_manager as _open_windows_explorer

try:
    import winsound
except ImportError:
    winsound = None



# [pick 전역 가로채기] 표 표시 중 내비게이션 키 집합 — 포커스 위치 무관.
_PICK_NAV_KEYS = frozenset({
    Qt.Key.Key_Left, Qt.Key.Key_Right,
    Qt.Key.Key_Up, Qt.Key.Key_Down,
    Qt.Key.Key_Return, Qt.Key.Key_Enter,
    Qt.Key.Key_Tab, Qt.Key.Key_Backtab,
})

class MainWindowKeysMixin:
    def abort_download(self):
        self.download_coord.abort_download()

    def pause_download(self):
        self.download_coord.pause_download()

    def _esc_action(self):
        self.download_coord._esc_action()

    def eventFilter(self, obj, event):
        if (
            obj is self.action_bar.url_input
            and event.type() == QEvent.Type.KeyPress
            and event.key() == Qt.Key.Key_Escape
        ):
            self._esc_action()
            return True
        # [pick 전역 가로채기] pick 표가 떠 있는 동안 포커스 위치와 무관하게
        # 내비게이션 키를 컨트롤러로 보낸다. url_input·버튼·콘솔 어디에 포커스가
        # 있어도 (QLineEdit 커서 이동, 버튼 포커스 이동이 선점하므로) 도달한다.
        # 모달 다이얼로그가 떠 있으면 양보한다.
        # [ENTRY Space] 전체토글은 ENTRY 전용 — 포맷 표에선 Space를 삼키지
        # 않는다 (버튼 키보드 확정이 죽는다). 컨트롤러 종류로 분기.
        # (delegate 경유 — fake override와 prod 동일 경로)
        if event.type() == QEvent.Type.KeyPress and self._pick_active():
            from PySide6.QtWidgets import QApplication

            from minint.ui.components.format_picker_overlay import (
                EntryPickerController,
            )

            if QApplication.activeModalWidget() is None:
                is_entry = isinstance(
                    getattr(self, "_format_picker_controller", None),
                    EntryPickerController)
                # ENTRY는 전용 핸들러 (Space 전체토글 포함), 포맷은 기존 핸들러.
                handler = self._on_entry_key if is_entry else self._on_pick_key
                if event.key() == Qt.Key.Key_Space:
                    if is_entry:
                        handler(event.key(), event.modifiers())
                        return True
                elif event.key() in _PICK_NAV_KEYS:
                    handler(event.key(), event.modifiers())
                    return True
        # QObject 기본값 False — 대역(SimpleNamespace) 테스트 호환을 위해
        # super() 호출 대신 직접 반환한다 (기본 구현도 False다).
        return False

    def _pick_active(self):
        return self._pick_ctrl._pick_active()

    def keyPressEvent(self, event):
        key = event.key()
        if key == Qt.Key.Key_F12:
            self.toggle_verbose_log()
            event.accept()
            return
        if key == Qt.Key.Key_F1:
            if getattr(self, "btn_change", None) and self.btn_change.isEnabled():
                self.change_folder()
            event.accept()
            return
        if key == Qt.Key.Key_F2:
            if getattr(self, "btn_open", None) and self.btn_open.isEnabled():
                _open_windows_explorer(self.cfg["download_path"])
            event.accept()
            return
        if key == Qt.Key.Key_F3:
            if getattr(self, "btn_settings", None) and self.btn_settings.isEnabled():
                self.open_settings()
            event.accept()
            return
        if key == Qt.Key.Key_F4:
            _txt = getattr(getattr(self, "action_bar", None), "btn_txt", None)
            if _txt is not None and _txt.isEnabled():
                self.pick_txt()
            event.accept()
            return
        # PICKING 상태에서 포맷 선택 컨트롤러로 키 라우팅
        state = self.get_current_app_state()
        if state == AppState.PICKING:
            ctrl = getattr(self, "_format_picker_controller", None)
            if ctrl is not None:
                if key == Qt.Key.Key_Tab:
                    # Shift+Tab은 Backtab으로 처리
                    if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                        ctrl.on_backtab()
                    else:
                        ctrl.on_tab()
                    event.accept()
                    self._refresh_pick_spec()
                    return
                if key == Qt.Key.Key_Up:
                    ctrl.on_up()
                    event.accept()
                    self._refresh_pick_spec()
                    return
                if key == Qt.Key.Key_Down:
                    ctrl.on_down()
                    event.accept()
                    self._refresh_pick_spec()
                    return
                if key == Qt.Key.Key_Left:
                    ctrl.on_left()
                    event.accept()
                    self._refresh_pick_spec()
                    return
                if key == Qt.Key.Key_Right:
                    ctrl.on_right()
                    event.accept()
                    self._refresh_pick_spec()
                    return
                if key == Qt.Key.Key_Return or key == Qt.Key.Key_Enter:
                    ctrl.on_enter()
                    event.accept()
                    return
                if key == Qt.Key.Key_Escape:
                    ctrl.on_escape()
                    event.accept()
                    return

        if key == Qt.Key.Key_Escape:
            self._esc_action()
            event.accept()
            return
        if key == Qt.Key.Key_Return or key == Qt.Key.Key_Enter:
            # [v3.8.1 · T-C13] deps 실패 상태에서 ENTER = 재시도(수급).
            # 기동 중이든 런타임이든 같다 — 실패 문구가 "press ENTER to retry"를
            # 말하므로 그 ENTER가 실제로 수급을 다시 돌려야 한다.
            if self._startup_coord._state.deps_error_msg:
                self._retry_deps()
                event.accept()
                return
            # [v3.8.1] Setup 완료 후 ENTER로 다운로드 시작.
            # [명시 기동] URL 입력 포커스일 때만 — 다른 조작 중 오타 방지.
            if self._startup_completed:
                try:
                    from PySide6.QtWidgets import QApplication

                    _fw = QApplication.focusWidget()
                    _inp = getattr(getattr(self, "action_bar", None), "url_input", None)
                    _focused = (_fw is not None and _inp is not None
                                and _fw is _inp)
                except Exception:  # noqa: BLE001 — 판정 실패 시 진행
                    _focused = True
                if _focused:
                    self.toggle_download()
                    event.accept()
                    return
        super().keyPressEvent(event)
