from PySide6.QtCore import Qt
from PySide6.QtGui import QTextBlockFormat, QTextCursor
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
)

from minint.ui import theme


class _VerboseLogView(QTextEdit):
    """[C2 개정] 타임스탬프 + 메시지 전용 텍스트 뷰 — 격자 없음.

    layer/module 열이 삭제돼 나눌 열이 없으므로 오버레이를 붙이지 않는다.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

    def get_hanging_format(self) -> QTextBlockFormat:
        """행잉 인덴트 블록 포맷 단일 — 첫 줄 0px 시작, 소프트 랩된 줄은 34자(3 tag 이후)에서 시작.

        F12는 타임스탬프(11자) + 3 tag(STAGE 5 + STATUS 5 + SCOPE 8, 20자) + 간격(3자) = 34자 헤더를
        가진다. 소프트 랩된 줄은 3 tag 이후(메시지 본문 시작 열인 34자)에서 시작한다.

        [들여쓰기는 텍스트가 소유한다] 스탬프済 줄(`[HH:MM:SS] …`)과 서브줄
        (34공백 접두)은 문자열 자체에 들여쓰기를 들고 오므로, 블록 포맷이
        따로 마진을 더하면 강제 들여쓰기가 된다 (F12 2행부터 우측 밀림 실측).
        그래서 서브용 bf_sub(마진 px + indent 0)은 폐지 — 전 줄 동일 포맷.
        """
        fm = self.fontMetrics()
        char_w = fm.horizontalAdvance(" ")
        indent_px = 34 * char_w

        bf = QTextBlockFormat()
        bf.setLeftMargin(indent_px)
        bf.setTextIndent(-indent_px)
        return bf

    def insert_log_entry(self, cursor: QTextCursor, text: str, is_new_block: bool = True):
        """텍스트의 각 행을 행잉 인덴트 포맷으로 안전하게 삽입한다.

        [B2] continuation은 호출자가 플래그로 선언한다 — 35공백 판정·`line[35:]`
        절삭 폐지. 선행 공백 35개인 실내용이 35자 손실되던 결함 해소.
        """
        bf = self.get_hanging_format()
        lines = str(text).split("\n")
        first_line = True
        for line in lines:
            if not first_line or is_new_block:
                cursor.insertBlock(bf)
            else:
                cursor.setBlockFormat(bf)
            cursor.insertText(line)
            first_line = False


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
        # [v4.0.0][13] F12_CONTENT_QSS — TUI와 같은 값색으로 맞춘 전용 스타일.
        # 종전 TE_CONTENT_QSS는 QSS 기본색(#cccccc)에 기대 F12 텍스트가 TUI
        # 값색(#e8eaed)과 달랐고, 격자 선도 TUI보다 어두워 "얇다"고 보였다.
        self.te.setStyleSheet(theme.F12_CONTENT_QSS)
        self.te.setFont(theme.get_tui_font(10))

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
        doc = self.te.document()
        cursor = self.te.textCursor()

        if is_status and component_id:
            # 갱신형: component_id로 기존 라인 찾기/생성
            if component_id in self._status_lines:
                block_num = self._status_lines[component_id]
                block = doc.findBlockByNumber(block_num)
                if block.isValid():
                    cursor.setPosition(block.position())
                    cursor.movePosition(
                        QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor
                    )
                    cursor.removeSelectedText()
                    self.te.insert_log_entry(cursor, str(msg), is_new_block=False)
                else:
                    cursor.movePosition(QTextCursor.MoveOperation.End)
                    self.te.insert_log_entry(cursor, str(msg), is_new_block=True)
                    self._status_lines[component_id] = doc.blockCount() - 1
            else:
                cursor.movePosition(QTextCursor.MoveOperation.End)
                self.te.insert_log_entry(cursor, str(msg), is_new_block=True)
                self._status_lines[component_id] = doc.blockCount() - 1
        elif is_status and not component_id:
            # 기존 방식: 마지막 줄만 갱신 (하위 호환)
            cursor.movePosition(QTextCursor.MoveOperation.End)
            cursor.movePosition(
                QTextCursor.MoveOperation.StartOfBlock, QTextCursor.MoveMode.KeepAnchor
            )
            cursor.removeSelectedText()
            self.te.insert_log_entry(cursor, str(msg), is_new_block=False)
        else:
            cursor.movePosition(QTextCursor.MoveOperation.End)
            self.te.insert_log_entry(cursor, str(msg), is_new_block=True)

        sb = self.te.verticalScrollBar()
        sb.setValue(sb.maximum())
        self.lbl_info.setText(f"mirroring — {self.te.document().blockCount()} lines")

    def set_content(self, text):
        self.te.clear()
        self._status_lines.clear()
        cursor = self.te.textCursor()
        for idx, line in enumerate(str(text).split("\n")):
            # [B2] 각 버퍼 줄은 독립 항목 — continuation 강제 금지.
            # 종전엔 2행부터 블록 마진 11px이 강제돼 F12 전체가 우측으로 밀렸다.
            self.te.insert_log_entry(cursor, line, is_new_block=(idx > 0))
        self.lbl_info.setText(f"buffer — {self.te.document().blockCount()} lines")
