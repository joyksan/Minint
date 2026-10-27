"""notice — TUI 규격 통합 알림 및 종료 확인 다이얼로그 모듈."""
from __future__ import annotations

import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from minint.ui import theme


def show_info_message(parent, title, text, detail=None, is_error=False):
    """[교정] 기본 경로는 TUI 규격 TuiNoticeDialog로 위임 — 텍스트 중앙 정렬·
    플랫 버튼으로 앱 안내창 규격을 통일한다. setDetailedText가 필요한
    (detail 지정) 예외 케이스만 기존 QMessageBox 경로를 유지한다."""
    if detail:
        msg_box = QMessageBox(parent)
        msg_box.setIcon(QMessageBox.Icon.NoIcon)
        msg_box.setWindowTitle(title)
        prefix = "▲  " if is_error else "✓  "
        msg_box.setText(prefix + text)
        msg_box.setDetailedText(detail)
        msg_box.setStyleSheet(theme.MSGBOX_QSS)
        msg_box.addButton(
            "OK" if not is_error else "Close", QMessageBox.ButtonRole.AcceptRole
        )
        msg_box.exec()
        return
    prefix = "▲  " if is_error else "✓  "
    cls = getattr(sys.modules.get("minint.ui.dialogs"), "TuiNoticeDialog", TuiNoticeDialog)
    cls(
        parent,
        title=title,
        text=prefix + text,
        ok_label="Close" if is_error else "OK",
    ).exec()


class ExitConfirmDialog(QDialog):
    """[교정] 컴팩트 280x125 규격, 칠흑 배경, 텍스트 완전 중앙 정렬"""

    def __init__(self, parent=None, is_running=False, save_exit=False, *,
                 message=None, exit_label=None, cancel_label="Cancel"):
        super().__init__(parent)
        self.is_running = is_running
        self.save_exit = save_exit
        self.setWindowTitle("Minint")
        self.setFixedSize(280, 125)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowContextHelpButtonHint)
        self.setStyleSheet(theme.DIALOG_BG_QSS)
        self.setFont(theme.get_tui_font(10))

        vbox = QVBoxLayout(self)
        vbox.setSpacing(14)
        vbox.setContentsMargins(16, 16, 16, 16)

        if message is not None:
            msg = message
        elif save_exit:
            msg = "🔴 Recording in progress.\nSave recording and exit Minint?"
        else:
            msg = "⚠️ A download is in progress.\nStop and exit Minint?" if self.is_running else "Exit Minint?"

        lbl = QLabel(msg)
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl.setWordWrap(True)
        lbl.setStyleSheet(f"font-size: 11px; color: {theme.LOG_COLOR_VALUE}; line-height: 1.4;")
        vbox.addWidget(lbl)

        btn_box = QHBoxLayout()
        btn_box.setSpacing(8)

        btn_exit = QPushButton(exit_label or ("Save & Exit" if save_exit else "Exit"))
        btn_exit.setStyleSheet(theme.BTN_EXIT_DANGER_QSS)
        btn_exit.clicked.connect(lambda: self.done(1))

        btn_cancel = QPushButton(cancel_label)
        btn_cancel.setStyleSheet(theme.BTN_NEUTRAL_QSS)
        btn_cancel.clicked.connect(lambda: self.done(0))

        btn_box.addWidget(btn_exit)
        btn_box.addWidget(btn_cancel)
        vbox.addLayout(btn_box)


class TuiNoticeDialog(QDialog):
    """[신규] TUI 규격 통합 안내창 — ExitConfirmDialog와 동일 규격(280x125,
    칠흑 배경, 텍스트 중앙 정렬). show_info_message의 QMessageBox를 대체하며,
    alt_label 지정 시 부가 버튼(View 등)이 추가된다. done 코드로 구분:
    RESULT_OK(0, 기본) / RESULT_ALT(2, 부가 — View 누르면 확인창이 닫히고
    호출자가 부가 동작을 이어간다)."""

    RESULT_OK = 0
    RESULT_ALT = 2

    def __init__(self, parent=None, title="", text="", ok_label="OK", alt_label=None):
        super().__init__(parent)
        self.setWindowTitle(title or "Minint")
        self.setFixedSize(280, 125)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowContextHelpButtonHint)
        self.setStyleSheet(theme.DIALOG_BG_QSS)
        self.setFont(theme.get_tui_font(10))

        vbox = QVBoxLayout(self)
        vbox.setSpacing(14)
        vbox.setContentsMargins(16, 16, 16, 16)

        lbl = QLabel(text)
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl.setWordWrap(True)
        lbl.setStyleSheet(f"font-size: 11px; color: {theme.LOG_COLOR_VALUE}; line-height: 1.4;")
        vbox.addWidget(lbl)

        btn_box = QHBoxLayout()
        btn_box.setSpacing(8)

        if alt_label:
            btn_alt = QPushButton(alt_label)
            btn_alt.setStyleSheet(theme.BTN_NEUTRAL_QSS)
            btn_alt.clicked.connect(lambda: self.done(self.RESULT_ALT))
            btn_box.addWidget(btn_alt)

        btn_ok = QPushButton(ok_label)
        btn_ok.setStyleSheet(theme.BTN_NEUTRAL_QSS)
        btn_ok.clicked.connect(self.accept)
        btn_box.addWidget(btn_ok)

        vbox.addLayout(btn_box)
