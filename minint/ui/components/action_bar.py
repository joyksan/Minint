"""URL 입력 및 동작 제어 위젯 (ActionBarWidget).

MainWindow Layer 2(URL 입력, 프롬프트, 디바운스 타이머, TXT 로드, ENTER/ESC 액션)를
단일 책임 위젯으로 캡슐화한다.
"""
import os
import re

from PySide6.QtCore import QEvent, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QWidget,
)

from minint.control.gate_state import AppState
from minint.ui import theme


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
    download_requested = Signal()
    esc_requested = Signal()
    txt_requested = Signal()
    load_txt_requested = Signal(str)

    def __init__(self, parent: QWidget | None = None):
        super().__init__("", parent)
        self.setObjectName("input_group")
        self.setProperty("class", "tui-panel")
        self.style().unpolish(self)
        self.style().polish(self)

        # [명시 기동] 디바운스 타이머 폐지 — stop() 호출부 호환용으로만 유지.
        self._analyze_timer = QTimer(self)
        self._analyze_timer.setSingleShot(True)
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
        self.btn_esc = _create_tui_tag(
            "Esc Clear",
            "Clear input (Esc) — cancel/abort by state",
            self.esc_requested.emit,
            "btn_esc",
        )
        self.btn_enter = _create_tui_tag(
            "Enter Start",
            "Start analysis (Enter) — downloads need card",
            self.download_requested.emit,
            "btn_enter",
        )
        self.btn_txt = _create_tui_tag(
            "Txt",
            "Load URL list from TXT (F4)",
            self.txt_requested.emit,
            "btn_txt",
        )
        ilay.addWidget(self.url_input, 1)
        ilay.addWidget(self.btn_esc)
        ilay.addWidget(_create_tui_sep())
        ilay.addWidget(self.btn_enter)
        ilay.addWidget(_create_tui_sep())
        ilay.addWidget(self.btn_txt)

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
            # 상태 없음 → 테마 QSS가 전부 담당(포커스 규칙 포함).
            # 프로퍼티도 지워야 한다 — 남으면 validationState="invalid"
            # 규칙이 계속 매칭돼 주황 밑줄이 잔류한다 (실측).
            self.url_input.setStyleSheet(theme.INPUT_QSS)
            for _prop in ("validationState", "validationColor",
                          "validationWidth"):
                self.url_input.setProperty(_prop, "")
            self.url_input.style().unpolish(self.url_input)
            self.url_input.style().polish(self.url_input)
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
            self._set_validation_style(None)
            return

        is_url = bool(re.match(r"^(https?://|www\.)\S+", clean)) or clean.lower().endswith(".txt")
        is_partial = "://" in clean or bool(re.search(r"\S\.\S", clean))

        # [명시 기동] 타이핑 자동 분석 폐지 — 분석은 Enter 명시 입력으로만.
        # 유효성 밑줄 표시는 실시간 유지 (입력 피드백).
        if is_url:
            self._set_validation_style("valid")
        elif is_partial:
            self._set_validation_style("partial")
        else:
            self._set_validation_style("invalid")
            self._analyze_timer.stop()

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
                       has_pick: bool = True, has_entry: bool = False) -> None:
        """상태 전이에 따라 버튼 활성화 상태 갱신."""
        is_idle_or_picking = state in (AppState.IDLE, AppState.PICKING)
        self.url_input.setEnabled(is_idle_or_picking)

        # X 상태 — 문구 고정 "X", 활성만 전환 (툴팁이 역할 설명).
        # STARTUP에서만 잠금, 나머지는 상시 (Clear/Cancel/Abort는 _esc_action이 분기).
        self.btn_esc.setEnabled(state not in AppState.STARTUP)
        # [T-C13] 실패 상태의 ENTER는 재시도다 — 라벨을 바꾸고 **살린다**.
        # STARTUP은 입력 잠금 상태라 이 버튼이 유일한 재시도 표면이다(비활성이면
        # 물리 ENTER만 남아 클릭 표면이 죽는다). 라벨은 글자 수를 유지한다
        # ("Enter Start" ↔ "Retry Start", 모노스페이스 11자) — 폭이 변하면
        # 바 전체가 흔들린다.
        retry = bool(has_deps_error)
        self.btn_enter.setText("Retry Start" if retry else "Enter Start")
        self.btn_enter.setToolTip(
            "Retry dependency provisioning (Enter)" if retry
            else "Start analysis (Enter) — downloads need card"
        )
        self.btn_enter.setEnabled(retry or state in AppState.IDLE)
        self.btn_txt.setEnabled(state in AppState.IDLE)
