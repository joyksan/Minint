"""URL 입력 및 동작 제어 위젯 (ActionBarWidget).

MainWindow Layer 2(URL 입력, 프롬프트, 디바운스 타이머, TXT 로드, ENTER/ESC 액션)를
단일 책임 위젯으로 캡슐화한다.
"""
import os
import re

from PySide6.QtCore import QEvent, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QWidget,
)

from minint.control.gate_state import AppState
from minint.ui import theme

_ANALYZE_DEBOUNCE_MS = 300
_BULK_INPUT_DELAY_MS = 600


def _create_tui_tag(
    text: str, tooltip: str, slot=None, name: str | None = None
) -> QPushButton:
    """TUI 스타일 태그 버튼 생성 헬퍼.

    [name — 왜 붙이는가]
    헤더 버튼(btn_change/btn_open/...)은 전부 objectName을 갖는데
    ActionBar 태그 버튼만 빠져 있었다. 결과:
      - qt-pilot 트리에 떠오르지 않아 GUI 검증이 불가능했다
      - Enter로만 시작 가능 → QTest::asciiToKey가 \\n에서 qt_assert로 죽는다
    접근성(스크린리더) 쪽도 같은 이유로 이름이 필요하다.
    """
    b = QPushButton(text)
    if name:
        b.setObjectName(name)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    if slot:
        b.clicked.connect(slot)
    b.setToolTip(tooltip)
    b.setProperty("class", "tui-tag")
    b.style().unpolish(b)
    b.style().polish(b)
    return b


def _create_tui_sep() -> QLabel:
    """힌트 버튼 사이 딤 '│' 구분자."""
    sep = QLabel("│")
    sep.setStyleSheet(
        f"color: {theme.FG_DIM}; border: none; background: transparent; padding: 0px;"
    )
    return sep


class ActionBarWidget(QGroupBox):
    """URL 입력, 디바운스 분석 트리거, 다운로드 및 취소 제어 바."""

    url_changed = Signal(str)
    analyze_triggered = Signal(str, bool)  # (url, is_bulk)
    download_requested = Signal()
    esc_requested = Signal()
    load_txt_requested = Signal(str)
    format_requested = Signal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__("", parent)
        self.setObjectName("input_group")
        self.setProperty("class", "tui-panel")
        self.style().unpolish(self)
        self.style().polish(self)

        self._last_input_len = 0
        self._analyze_timer = QTimer(self)
        self._analyze_timer.setSingleShot(True)
        self._analyze_timer.timeout.connect(self._on_debounce_timeout)
        # pick 표 표시 중 url_input 키 가로채기 콜백 — MainWindow가 설정/해제.
        # None이면 가로채지 않는다. (key, modifiers) -> None.
        self.pick_key_handler = None

        self._setup_ui()
        self.setFont(theme.get_tui_font(10))

    def _setup_ui(self) -> None:
        ilay = QHBoxLayout(self)
        ilay.setContentsMargins(0, 0, 0, 0)
        ilay.setSpacing(6)

        # 프롬프트 `>` 기호
        self.prompt_label = QLabel(">")
        self.prompt_label.setFont(theme.get_tui_font(10))
        self.prompt_label.setStyleSheet(
            f"color: {theme.ACCENT}; font-weight: bold; border: none;"
            " background: transparent; padding: 0px;"
        )
        ilay.addWidget(self.prompt_label)

        # URL 입력창
        self.url_input = QLineEdit()
        self.url_input.setFont(theme.get_tui_font(10))
        self.url_input.setObjectName("url_input")
        self.url_input.setPlaceholderText("URL, playlist, or channel URL...")
        self.url_input.setClearButtonEnabled(False)
        self.url_input.installEventFilter(self)
        self.url_input.textChanged.connect(self._on_text_changed)
        self.url_input.setDragEnabled(True)
        self.url_input.acceptDrops()
        self.url_input.dropEvent = lambda e: self._on_url_drop(e.mimeData())
        self.url_input.returnPressed.connect(self.download_requested.emit)
        ilay.addWidget(self.url_input, 1)

        # 버튼들
        self.btn_txt = _create_tui_tag(
            "F4 .txt",
            "Load URL list from TXT (F4)",
            self._on_pick_txt,
            "btn_txt",
        )
        ilay.addWidget(self.btn_txt)
        ilay.addWidget(_create_tui_sep())

        # [E3] Format 버튼 — 현 분석에 pick flow. Enter는 다운로드만.
        self.btn_format = _create_tui_tag(
            "Format",
            "Pick format for current analysis",
            self.format_requested.emit,
            "btn_format",
        )
        ilay.addWidget(self.btn_format)
        ilay.addWidget(_create_tui_sep())

        self.btn_esc = _create_tui_tag(
            "[ ESC: Clear ]",
            "Clear input (Esc) — abort when running",
            self.esc_requested.emit,
            "btn_esc",
        )
        ilay.addWidget(self.btn_esc)
        ilay.addWidget(_create_tui_sep())

        self.btn_enter = _create_tui_tag(
            "[ ENTER: Start ]",
            "Start download (Enter)",
            self.download_requested.emit,
            "btn_enter",
        )
        ilay.addWidget(self.btn_enter)

    def eventFilter(self, obj, event):
        if (
            obj is self.url_input
            and event.type() == QEvent.Type.KeyPress
            and event.key() == Qt.Key.Key_Escape
        ):
            self.esc_requested.emit()
            return True
        # [pick 키 가로채기] pick 표가 떠 있는 동안 url_input 포커스가
        # 화살표·Tab·Enter를 삼켜 컨트롤러에 닿지 않는다. 핸들러가 있으면
        # 내비게이션 키를 그리로 보내고 소비한다 (Escape는 기존 경로 유지).
        if (
            obj is self.url_input
            and event.type() == QEvent.Type.KeyPress
            and self.pick_key_handler is not None
            and event.key() in (
                Qt.Key.Key_Left, Qt.Key.Key_Right,
                Qt.Key.Key_Up, Qt.Key.Key_Down,
                Qt.Key.Key_Return, Qt.Key.Key_Enter,
                Qt.Key.Key_Tab, Qt.Key.Key_Backtab,
            )
        ):
            try:
                self.pick_key_handler(event.key(), event.modifiers())
            except Exception:  # noqa: BLE001, S110 — 키 처리가 입력을 막지 않음
                pass
            return True
        return super().eventFilter(obj, event)

    def text(self) -> str:
        return self.url_input.text()

    def setText(self, text: str) -> None:
        self.url_input.setText(text)

    def clear(self) -> None:
        self.url_input.clear()

    def _set_validation_style(self, status: str | None) -> None:
        """입력값 유효성에 따른 시각적 피드백 (Soft Warning / Normal).

        [v3.12.8 BUG-4] Qt 프로퍼티를 써야 한다.
        `setStyleSheet("")`은 위젯에 적용된 QSS를 **통째로 제거**해
        theme.py의 `:focus` 규칙(포커스 박스)까지 사라진다. 그래서
        '상태 없음'으로 돌아갈 때 포커스 색이 비포커스(#333333)로 남고,
        Enter/Select 버튼에 박스 잔상이 생겼다.

        프로퍼티(`validationState`)로 유효성 색만 덮어쓰고,
        포커스 같은 나머지 스타일은 theme QSS가 계속 소유한다.
        """
        if status not in ("valid", "partial", "invalid"):
            # 상태 없음 → 테마 QSS가 전부 담당(포커스 규칙 포함)
            self.url_input.setStyleSheet("")
            return

        color = {
            "valid": theme.ACCENT,
            "partial": theme.ACCENT,
            "invalid": theme.WARN,
        }[status]
        width = 2 if status == "invalid" else 1
        # [!중요] 테마 QSS를 먼저 복원한 뒤 색만 덮어써야 :focus가 살아 있다.
        self.url_input.setStyleSheet(theme.INPUT_QSS)
        self.url_input.setProperty("validationState", status)
        self.url_input.setProperty("validationColor", color)
        self.url_input.setProperty("validationWidth", width)
        self.url_input.style().unpolish(self.url_input)
        self.url_input.style().polish(self.url_input)

    def _on_text_changed(self, text: str) -> None:
        clean = text.strip()
        self.url_changed.emit(clean)
        self._analyze_timer.stop()

        if not clean:
            self._last_input_len = 0
            self._set_validation_style(None)
            return

        prev_len = self._last_input_len
        self._last_input_len = len(clean)
        is_bulk = (len(clean) - prev_len) > 1

        is_url = bool(re.match(r"^(https?://|www\.)\S+", clean)) or clean.lower().endswith(".txt")
        is_partial = "://" in clean or bool(re.search(r"\S\.\S", clean))

        if is_url:
            self._set_validation_style("valid")
            delay = _BULK_INPUT_DELAY_MS if is_bulk else _ANALYZE_DEBOUNCE_MS
            self._analyze_timer.start(delay)
        elif is_partial:
            self._set_validation_style("partial")
            self._analyze_timer.start(_ANALYZE_DEBOUNCE_MS * 2)
        else:
            self._set_validation_style("invalid")
            self._analyze_timer.stop()

    def _on_debounce_timeout(self) -> None:
        text = self.url_input.text().strip()
        if text:
            self.analyze_triggered.emit(text, False)

    def _on_pick_txt(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Select TXT File",
            "",
            "Text Files (*.txt);;All Files (*.*)",
        )
        if path:
            norm_path = os.path.normpath(path)
            self.url_input.setText(norm_path)
            self.load_txt_requested.emit(norm_path)

    def _on_url_drop(self, mime_data) -> None:
        """드래그앤드롭 이벤트 처리 (.txt 파일 또는 URL)."""
        if not mime_data.hasUrls():
            return
        for url in mime_data.urls():
            path = url.toLocalFile()
            if path.lower().endswith(".txt"):
                self.url_input.setText(os.path.normpath(path))
                self.load_txt_requested.emit(os.path.normpath(path))
                return
            remote = url.toString()
            if remote.startswith(("http://", "https://")):
                self.url_input.setText(remote)
                return

    def update_state(self, state: str, has_deps_error: bool = False,
                       has_pick: bool = True) -> None:
        """상태 전이에 따라 버튼 라벨 및 활성화 상태 갱신.

        [실측 수정] Format 잠금: 분석 데이터가 없으면 버튼을 잠근다.
        켜진 버튼이 무반응이면 사용자는 고장으로 본다. 빨간 힌트보다 잠금이
        예의다. `has_pick` 기본값 True — 기존 호출부 동작 불변.
        """
        is_idle_or_picking = state in (AppState.IDLE, AppState.PICKING, "IDLE", "PICKING")
        self.url_input.setEnabled(is_idle_or_picking)
        self.btn_txt.setEnabled(state in (AppState.IDLE, "IDLE"))
        # [E3] Format 버튼 — 분석 결과 있을 때만 (IDLE + extracted).
        # [실측 수정] PICKING 중에도 켠다 — "Select" 클릭이 마우스 확정이다.
        # 꺼진 버튼의 클릭 배선은 도달 불가 코드가 된다.
        self.btn_format.setEnabled(
            (state in (AppState.IDLE, "IDLE") and has_pick)
            or state in (AppState.PICKING, "PICKING")
        )
        # [실측 수정 2] Format 버튼이 상태머신이다: 평시 "Format" → 선택기
        # 오픈 중 "Select" → 확정/취소 후 "Format". 전부 6자라 Start 버튼을
        # 흔들지 않는다 (Start 개명 방식 폐기).
        if state in (AppState.PICKING, "PICKING"):
            self.btn_format.setText("Select")
        else:
            self.btn_format.setText("Format")

        # ESC 버튼 상태 — 문구 전부 10폭 고정 ("Clear "/"Abort " 패딩).
        # 9자·10자 혼재가 액션바를 흔든다 (실측 수정).
        if state in (AppState.STARTUP, "STARTUP"):
            self.btn_esc.setEnabled(False)
            self.btn_esc.setText("ESC Clear ")
        elif state in (AppState.RUNNING, "RUNNING"):
            self.btn_esc.setEnabled(True)
            self.btn_esc.setText("ESC Abort ")
        elif state in (AppState.ANALYZING, AppState.PICKING, "ANALYZING", "PICKING"):
            self.btn_esc.setEnabled(True)
            self.btn_esc.setText("ESC Cancel")
        else:
            self.btn_esc.setEnabled(True)
            self.btn_esc.setText("ESC Clear ")

        # ENTER 버튼 상태
        if state in (AppState.IDLE, "IDLE"):
            self.btn_enter.setEnabled(True)
            self.btn_enter.setText("↵ Start")
        elif state in (AppState.ANALYZING, "ANALYZING"):
            # [분석 중 Start 잠금 — 2026-10-05]
            # 분석 중 Start/Enter는 무반응으로 잠긴다. 큐잉 로그
            # (`start queued — downloading after analysis`)가 is_status라
            # `analyzing...` 상태 줄을 덮어써 진행 표시가 사라졌다 (사용자 보고).
            # 분석 완료 후 Start를 다시 누르면 의도대로 동작한다.
            self.btn_enter.setEnabled(False)
            self.btn_enter.setText("↵ Start")
        elif state in (AppState.PICKING, "PICKING"):
            # [실측 수정 2] Start 고정 + 선택 중 잠금 — "↵ Select" 개명이
            # 액션바를 흔든다. 확정은 Format 버튼("Select")과 Enter
            # (_submit_pick 경유)가 맡고, Start 버튼 클릭은 막는다.
            self.btn_enter.setEnabled(False)
            self.btn_enter.setText("↵ Start")
        elif state in (AppState.STARTUP, "STARTUP") and has_deps_error:
            self.btn_enter.setEnabled(True)
            self.btn_enter.setText("↵ Retry Setup")
        else:
            self.btn_enter.setEnabled(False)
            self.btn_enter.setText("↵ Start")
