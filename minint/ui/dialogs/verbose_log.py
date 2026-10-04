from PySide6.QtCore import Qt
from PySide6.QtGui import QPainter, QTextCursor
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
)

from minint.ui import theme
from minint.ui.tui_grid import VerboseGridOverlay


class _VerboseLogView(QTextEdit):
    """[v4.0.0 Plan 11] VerboseGridOverlay 2선 픽셀 오버레이를 렌더링하는 전용 텍스트 뷰."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._grid_overlay: VerboseGridOverlay | None = None
        self.setLineWrapMode(QTextEdit.LineWrapMode.NoWrap)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.horizontalScrollBar().valueChanged.connect(self.viewport().update)

    def attach_grid(self, color=None) -> VerboseGridOverlay:
        self._grid_overlay = VerboseGridOverlay(self, color=color)
        return self._grid_overlay

    def paintEvent(self, event):
        super().paintEvent(event)
        if self._grid_overlay is not None:
            p = QPainter(self.viewport())
            try:
                self._grid_overlay.paint(p)
            finally:
                p.end()


class VerboseLogWindow(QDialog):
    """상세(Full Detailed) 로그 전용 서브 윈도우 — 메인 뷰에서 상세 로그 탭을
    분리해 접근한다(F12). MainWindow가 외부로 유출하는 상세 로그를 그대로
    미러링하며, 항상 하단(최신)을 팔로우한다."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Full Log (F12)")
        self.resize(760, 480)
        self.setStyleSheet(theme.DIALOG_BG_QSS)
        self.setFont(theme.get_tui_font(10))

        self.te = _VerboseLogView(self)
        self.te.setReadOnly(True)
        self.te.setStyleSheet(theme.TE_CONTENT_QSS)
        self.te.setFont(theme.get_tui_font(10))
        self.te.attach_grid()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)
        layout.addWidget(self.te)

        btn_row = QHBoxLayout()
        self.lbl_info = QLabel("")
        self.lbl_info.setStyleSheet("color: #888888; font-size: 11px;")
        self.lbl_info.setFont(theme.get_tui_font(10))
        btn_close = QPushButton("[ Close: Esc ]")
        btn_close.setProperty("class", "tui-tag")
        btn_close.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_close.setStyleSheet(theme.TUI_STYLE)
        btn_close.setFont(theme.get_tui_font(10))
        btn_close.clicked.connect(self.close)

        btn_row.addWidget(self.lbl_info)
        btn_row.addStretch(1)
        btn_row.addWidget(btn_close)
        layout.addLayout(btn_row)

        # 갱신형 라인 추적: component_id -> block number
        self._status_lines: dict[str, int] = {}

    def append(self, msg, is_status=False, component_id: str | None = None):
        if not msg:
            return
        if is_status and component_id:
            # 갱신형: component_id로 기존 라인 찾기/생성
            doc = self.te.document()
            cursor = self.te.textCursor()

            if component_id in self._status_lines:
                # 기존 블록 찾아서 내용 교체
                block_num = self._status_lines[component_id]
                block = doc.findBlockByNumber(block_num)
                if block.isValid():
                    cursor.setPosition(block.position())
                    cursor.movePosition(
                        QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor
                    )
                    cursor.removeSelectedText()
                    cursor.insertText(str(msg))
                else:
                    # 블록이 없으면 새로 추가
                    cursor.movePosition(QTextCursor.MoveOperation.End)
                    cursor.insertBlock()
                    cursor.insertText(str(msg))
                    self._status_lines[component_id] = doc.blockCount() - 1
            else:
                # 새로 추가
                cursor.movePosition(QTextCursor.MoveOperation.End)
                cursor.insertBlock()
                cursor.insertText(str(msg))
                self._status_lines[component_id] = doc.blockCount() - 1
        elif is_status and not component_id:
            # 기존 방식: 마지막 줄만 갱신 (하위 호환)
            cursor = self.te.textCursor()
            cursor.movePosition(QTextCursor.MoveOperation.End)
            cursor.movePosition(
                QTextCursor.MoveOperation.StartOfBlock, QTextCursor.MoveMode.KeepAnchor
            )
            cursor.removeSelectedText()
            cursor.insertText(str(msg))
        else:
            self.te.append(msg)
        sb = self.te.verticalScrollBar()
        sb.setValue(sb.maximum())
        self.lbl_info.setText(f"mirroring — {self.te.document().blockCount()} lines")

    def set_content(self, text):
        self.te.setPlainText(text)
        self._status_lines.clear()
        self.lbl_info.setText(f"buffer — {self.te.document().blockCount()} lines")
