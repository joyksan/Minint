### log_console.py - 간결 로그 콘솔 렌더러
"""간결 로그 QTextEdit의 렌더링 책임을 MainWindow로부터 분리한 모듈.
상태 줄 덮어쓰기(진행률 갱신), 색상 출력, 작업 구분 여백을 담당하며, MainWindow는 이 모듈에 로그 출력만 위임한다. """
from collections import deque

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QTextBlockUserData,
    QTextCharFormat,
    QTextCursor,
)
from PySide6.QtWidgets import QTextEdit

from minint.core.diagnostics.log_emitter_service import (
    _flow_lines,
)

# TUI 헤더 폭은 core/log_event.py가 소유 — 여기는 재export다(이중 정의 금지).
from minint.core.diagnostics.log_event import (
    TUI_COLUMN_GAP,
    TUI_HEADER_CHARS,
)
from minint.ui.theme import (
    LOG_COLOR_ACCENT,
    LOG_COLOR_BAR_EMPTY,
    LOG_COLOR_BAR_FILLED,
    LOG_COLOR_BAR_HEAD,
    LOG_COLOR_CARD_ACCENT,
    LOG_COLOR_CARD_DIM,
    LOG_COLOR_CARD_LEAD,
    LOG_COLOR_CARD_RES,
    LOG_COLOR_CARD_SUBTLE,
    LOG_COLOR_CHECK,
    LOG_COLOR_ERROR,
    LOG_COLOR_FORMAT_ID,
    LOG_COLOR_INFO,
    LOG_COLOR_KIND_AUDIOONLY,
    LOG_COLOR_KIND_LIST,
    LOG_COLOR_KIND_LIVE,
    LOG_COLOR_KIND_PLAYLIST,
    LOG_COLOR_KIND_SHORTS,
    LOG_COLOR_KIND_STREAMED,
    LOG_COLOR_STRUCT,
    LOG_COLOR_TAG_BILI,
    LOG_COLOR_TAG_CHZZK,
    LOG_COLOR_TAG_NAVER,
    LOG_COLOR_TAG_SOOP,
    LOG_COLOR_TAG_TIKTOK,
    LOG_COLOR_TAG_TWITCH,
    LOG_COLOR_TAG_YOUTUBE,
    LOG_COLOR_VALUE,
    LOG_COLOR_WARN,
    TUI_ROW_H,
    get_tui_font,
)
from minint.ui.tui_doc_layout import TuiTextDocumentLayout


class _VerbatimMark(QTextBlockUserData):
    """완성 조판 블록 표시 — 그리드 오버레이가 덕타이핑으로 읽는다.

    log_console → tui_grid 직접 import를 만들지 않기 위해 속성 규약만 공유한다:
    `getattr(block.userData(), "verbatim", False)`.
    `row_index`는 pick 표 같은 선택 블록의 행 번호 (None이면 비데이터행).
    """

    verbatim = True

    def __init__(self, row_index: int | None = None,
                 component_id: str | None = None) -> None:
        super().__init__()
        self.row_index = row_index
        # [W-9] 표 블록 귀속 — surgical 치환이 런을 찾는 키.
        # 오버레이는 verbatim/row_index만 읽으므로 무해하다.
        self.component_id = component_id


class _MediaRef(QTextBlockUserData):
    """완료 줄의 클릭 원자 참조 — 파일 경로를 직접 든다 (B2).

    종전엔 렌더 텍스트 부분일치로 경로를 역추출해 동명 파일을 오매칭했다.
    발행자가 아는 경로를 블록에 저장하면 클릭은 조회만 한다.

    [S1] component_id도 함께 든다 — 진행줄 surgical 갱신이 블록을 찾는 키.
    클릭 판독(`_extract_target_path`)은 path 유무만 보므로 무해하다.
    """

    def __init__(self, path: str | None, component_id: str | None = None) -> None:
        super().__init__()
        self.path = path
        self.component_id = component_id



def pick_hover_pointer(ri, pos_in_block, entry_mode) -> bool:
    """호버 포인터 판정 — 클릭 가능한 곳에만 손가락 커서.

    ENTRY: 체크박스 범위([•] 3칸, 블록 문자 2~4)만. 줄 통째 히트박스 금지.
    포맷 표: 데이터행 전체가 히트박스라 행이면 전부.
    ri None/bool, 범위 밖은 False (기본 I빔 유지 — 텍스트 선택 방해 금지).
    """
    if ri is None or isinstance(ri, bool):
        return False
    if entry_mode:
        return 2 <= pos_in_block < 5
    return True


class GridTextEdit(QTextEdit):
    """TUI 격자(세로줄)를 QPainter로 덧그리는 콘솔 위젯.

    [왜 상속하는가] paintEvent는 C++ 가상 함수라 Python에서
    `widget.paintEvent = fn` 형태로 후킹하면 **호출되지 않는다**(실측:
    paint calls=0). 반드시 서브클래스에서 오버라이드해야 한다.

    [왜 오프스크린 버퍼인가] 위젯에 직접 그리면 Qt가 프레임 제시 전에
    버퍼를 flush해 사라진다. 오프스크린 QImage에 그린 뒤 drawImage로
    덮으면 픽셀이 유지된다(실측: 버퍼 내부는 (255,0,0)로 정확).

    [확장] _paint_grid()에 분기를 추가하면 가로줄·박스·프로그레스 트랙도
    같은 계층에서 그릴 수 있다. 글리프로는 표현할 수 없는 것들이다.
    """

    log_clicked = Signal(str, object)  # (line_text: str, target_path: str | None)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._grid_overlay = None
        # pick 표 클릭 콜백 — MainWindow가 설정/해제. (pos) -> bool, 소비 시 True.
        self.pick_click_handler = None
        # press 위치 — release가 같은 pick 행이면 클릭(토글), 벗어나면 드래그(선택).
        # press에서 토글하면 드래그 시작이 오토글이 되고 선택 앵커가 안 생긴다.
        self._pick_press_pos = None
        # 태스크 카드 4행 클릭 콜백 — MainWindow가 설정. (pos) -> bool, 소비 시 True.
        self.task_click_handler = None
        # 태스크 카드 4행 호버 콜백 — MainWindow가 설정. (pos) -> 구역 안이면 True.
        self.task_hover_handler = None
        # ENTRY 모드 여부 — 호버 포인터 범위 판정용 (설정/해제는 MainWindow).
        self.pick_entry_mode = False
        self.setMouseTracking(True)

    def mousePressEvent(self, event):
        try:
            from PySide6.QtWidgets import QToolTip

            QToolTip.hideText()
        except Exception:  # noqa: BLE001, S110 — 숨기기 실패 무시
            pass
        task_handler = getattr(self, "task_click_handler", None)
        if task_handler is not None and event.button() == Qt.MouseButton.LeftButton:
            try:
                if task_handler(event.pos()):
                    event.accept()
                    return
            except Exception:  # noqa: BLE001, S110 — 클릭 처리가 기본 동작을 막지 않음
                pass
        handler = getattr(self, "pick_click_handler", None)
        if handler is not None and event.button() == Qt.MouseButton.LeftButton:
            try:
                # 데이터행 press는 기록만 — 토글은 release가 같은 행일 때.
                # super()는 살려 선택 앵커를 남긴다 (드래그 선택 가능).
                # 비데이터행은 종전대로 즉시 핸들러 (False면 아래 super로).
                if self._pick_row_at(event.pos()) is not None:
                    from PySide6.QtCore import QPoint
                    self._pick_press_pos = QPoint(event.pos())
                    super().mousePressEvent(event)
                    event.accept()
                    return
                if handler(event.pos()):
                    event.accept()
                    return
            except Exception:  # noqa: BLE001, S110 — 클릭 처리가 기본 동작을 막지 않음
                pass
        super().mousePressEvent(event)
        if event.button() == Qt.MouseButton.LeftButton:
            cursor = self.cursorForPosition(event.pos())
            block = cursor.block()
            if block.isValid():
                line_text = block.text()
                target_path = self._extract_target_path(block)
                self.log_clicked.emit(line_text, target_path)

    def mouseMoveEvent(self, event):
        super().mouseMoveEvent(event)
        try:
            if getattr(self, "pick_click_handler", None) is not None:
                if event.buttons() != Qt.MouseButton.NoButton:
                    return  # 드래그 선택 중에는 커서 고정 (선택 방해 금지)
                cursor = self.cursorForPosition(event.pos())
                block = cursor.block()
                if not block.isValid():
                    return
                ri = getattr(block.userData(), "row_index", None)
                if ri is not None:
                    # pick 표 행 위 — 행 하이라이트 대신 손가락 커서만.
                    if pick_hover_pointer(ri, cursor.positionInBlock(),
                                          bool(getattr(self, "pick_entry_mode", False))):
                        self.viewport().setCursor(Qt.CursorShape.PointingHandCursor)
                    else:
                        self.viewport().unsetCursor()
                    return
                # 표 밖(카드 버튼 등) — 카드 호버·툴팁으로 폴백 ([sav] 저장 노출용).
            hover = getattr(self, "task_hover_handler", None)
            if hover is None or event.buttons() != Qt.MouseButton.NoButton:
                self.viewport().unsetCursor()
                return
            try:
                in_zone = bool(hover(event.pos()))
            except Exception:  # noqa: BLE001 — 호버 실패는 기본 커서
                in_zone = False
            if in_zone:
                self.viewport().setCursor(Qt.CursorShape.PointingHandCursor)
            else:
                self.viewport().unsetCursor()
        except Exception:  # noqa: BLE001, S110 — 호버 실패가 렌더를 막지 않음
            pass

    def _pick_row_at(self, pos):
        """viewport 좌표의 pick 행 번호 — 데이터행 아니면 None."""
        try:
            cursor = self.cursorForPosition(pos)
            block = cursor.block()
            if not block.isValid():
                return None
            return getattr(block.userData(), "row_index", None)
        except Exception:  # noqa: BLE001 — 조회 실패는 비데이터행 취급
            return None

    def mouseReleaseEvent(self, event):
        press_pos = getattr(self, "_pick_press_pos", None)
        self._pick_press_pos = None
        handler = getattr(self, "pick_click_handler", None)
        # [클릭 vs 드래그] press와 같은 pick 행에서 손을 떼야 토글.
        # 벗어났으면 드래그 — 선택만 확정하고 토글 없음.
        # 더블클릭은 press·release가 두 번이라 토글이 상쇄되고 단어 선택만 남는다.
        if (press_pos is not None and handler is not None
                and event.button() == Qt.MouseButton.LeftButton):
            try:
                from PySide6.QtWidgets import QApplication

                moved = (event.pos() - press_pos).manhattanLength()
                if moved <= QApplication.startDragDistance():
                    ri_press = self._pick_row_at(press_pos)
                    if ri_press is not None and ri_press == self._pick_row_at(event.pos()):
                        super().mouseReleaseEvent(event)
                        try:
                            if handler(event.pos()):
                                event.accept()
                                return
                        except Exception:  # noqa: BLE001, S110 — 토글 실패 무시
                            pass
                        return
            except Exception:  # noqa: BLE001, S110 — 판정 실패는 기본 동작
                pass
        super().mouseReleaseEvent(event)

    def _extract_target_path(self, block) -> str | None:
        """클릭 블록의 원자 참조를 조회한다 (B2).

        [왜 부분일치가 아닌가] 종전엔 렌더 텍스트에 제목·basename이 들어있는지
        전 라이브러리를 순회해 동명 파일을 오매칭하고, 절단줄은 무응답이었다.
        블록 userData가 경로를 직접 들고, 없으면 None (표시용 텍스트는 못 믿는다).
        """
        try:
            ref = block.userData()
        except Exception:  # noqa: BLE001 — userData 접근 실패는 무응답
            return None
        if isinstance(ref, _MediaRef) and ref.path:
            return ref.path
        return None

    def attach_grid(self, column_count=3, color=None):
        """TUI 격자 오버레이를 부착한다. (main_window에서 1회 호출)"""
        from minint.ui.tui_grid import TuiGridOverlay

        self._grid_overlay = TuiGridOverlay(self, column_count=column_count, color=color)
        return self._grid_overlay

    def paintEvent(self, event):
        super().paintEvent(event)
        if self._grid_overlay is not None:
            self._paint_grid()

    def _paint_grid(self):
        # [확장 지점] 앞으로 가로줄/박스를 여기 추가한다.
        from PySide6.QtGui import QPainter

        p = QPainter(self.viewport())
        try:
            self._grid_overlay.paint(p)
        finally:
            p.end()


class ConciseLogConsole:
    """간결 로그 패널 전용 렌더러."""

    def __init__(self, text_edit):
        self.te = text_edit
        # [v3.13.0 BUG-23] 상태 줄 여부는 캐시가 아니라 **파생값**이다.
        # 예전엔 boolean 필드를 append/separator/clear/reflow/reset 5곳이 각자
        # 갱신했고, 그 복사본이 진실(_buffer)과 어긋나 BUG-22가 세 번 재발했다.
        # 이제 last_log_was_status는 _buffer[-1].is_status를 읽는 속성이라
        # **쓸 수 없고, 어긋날 수 없다.**
        self.last_status_block_count = 1
        # [BUG-22] add_task_separator가 남긴 큐 경계 개행 — 다음 append가 보존.
        self._pending_blank = False
        # [핵심] 자동 워드랩 금지 — QTextEdit이 임의로 줄을 접으면 '│' 줄기 없는
        # 침범 줄이 생겨 트리 문법이 파괴된다. 줄바꿈은 format_tree_item의
        # 예산 기반 wrap이 유일해야 하며, 화면 초과분은 가로로 흘러버리는 것을
        # 방지하기 위해 가로 스크롤로 흘린다.
        self.te.setLineWrapMode(QTextEdit.LineWrapMode.NoWrap)
        # [가로 스크롤 금지] 넘치는 내용은 '…' 절단이 처리 — 스크롤바가 생기지 않는다.
        self.te.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        # [폰트 엔진 보정] ClearType 서브픽셀 컬러 번짐 방지, 힌팅 해제, 1px 글리프 틈새 방지 자간 압축
        self.te.setFont(get_tui_font(10))
        # [행 높이] 레이아웃이 고정하므로 폴백 글리프를 축소하지 않는다.
        # 전량 원본 크기 렌더 — BUG-7 축소 기구는 LAY-4b에서 삭제 (실측 승인).
        # [LAY-1d] 행 기하 소유 — stock 레이아웃을 고정 행 레이아웃으로 교체 (§12).
        # NoWrap 문서는 textWidth가 0이라 줄 폭을 viewport에서 준다.
        # [소유권] setDocumentLayout 후에도 Python 래퍼를 살려둔다 —
        # 지역 변수로 두면 GC가 C++ 객체를 먼저 지워 문서가 댕글링을 문다 (실측).
        # [순환] 폭 클로저가 te를 직접 물면 console→layout→te→console 고리가
        # 돼 teardown GC에서 터진다. weakref로 끊는다.
        import weakref

        te = self.te
        te_ref = weakref.ref(te)

        def _viewport_width():
            w = te_ref()
            return w.viewport().width() if w is not None else 0.0

        self._row_layout = TuiTextDocumentLayout(
            te.document(), TUI_ROW_H, width_provider=_viewport_width,
        )
        te.document().setDocumentLayout(self._row_layout)
        # 예산 동기화 캐시 — (뷰포트 폭, 글자 폭)이 바뀔 때만 재계산
        self._budget_key = None
        # [리플로우 대비] 원본 로그 버퍼 — msg는 잘리지 않은 전체를 보관하고,
        # 화면에는 렌더 시점 예산으로 잘라서 그린다. 창 폭 변경 시 재구성 루트.
        # list[dict] = {msg, is_status, is_error, fg_color, no_wrap, component_id, is_progress}
        self._buffer = deque(maxlen=4096)
        # 진행률 갱신형 라인 추적: component_id -> buffer index
        self._progress_lines: dict[str, int] = {}
        # [리사이즈 안정화] 리사이즈 드래그 시 clear로 인한 텍스트 증발 방지용 디바운스 타이머
        self._resize_timer = QTimer(self.te)
        self._resize_timer.setSingleShot(True)
        self._resize_timer.setInterval(60)
        self._resize_timer.timeout.connect(self._do_reflow)


    def _sync_budget(self):
        """로그를 찍는 시점 기준으로 트리 줄바꿈 예산을 재동기화한다."""
        vp_w = self.te.viewport().width()
        char_w = self.te.fontMetrics().horizontalAdvance(" ")
        if vp_w <= 0 or char_w <= 0:
            return
        key = (vp_w, char_w)
        if key != self._budget_key:
            self._budget_key = key
            update_tree_budget(self.te)

    def on_resize(self):
        """콘솔 뷰포트 폭/폰트 변화 감시 — 바뀌면 예산 갱신 + 디바운스 reflow."""
        vp_w = self.te.viewport().width()
        char_w = self.te.fontMetrics().horizontalAdvance(" ")
        if vp_w <= 0 or char_w <= 0:
            return
        key = (vp_w, char_w)
        if key != self._budget_key:
            self._budget_key = key
            update_tree_budget(self.te)
            if self._buffer:
                self._resize_timer.start()

    def _do_reflow(self):
        if self._buffer:
            self.reflow()

    def append(self, msg, is_status=False, is_error=False, fg_color=None, no_wrap=False,
               component_id: str | None = None, is_progress: bool = False,
               verdict: dict | None = None, verbatim: bool = False,
               row_ids: list | None = None, spans=None, media_ref: str | None = None,
               line_spans: list | None = None):
        """빈 줄 생성 차단 및 정밀 문단 삭제 파이프라인.

        [v3.13.0] verdict는 **판정 사실**이다(문자열이 아니다). 버퍼에 그대로
        보관해 reflow 때 `_line_segments()`가 되읽는다. 이게 없으면 뷰는
        완성된 문자열을 파싱해 색을 정해야 하고, 그건 §12-48이 금지한 패턴이다.

        [진행률 갱신형 계약] 진행률/진행 중 상태 로그는 반드시 is_status=True로
        호출할 것 — ConciseLogConsole이 직전 상태 블록을 같은 줄에 덮어쓴다
        (Single-Line In-Place Status, HANDOVER §6). is_status=False로 emit하면
        매 틱 새 줄이 쌓여 '한 행 = 한 정보' 규칙을 위반한다. DL/LIVE 틱,
        DEPS 다운로드 %, PO 서버 진행 등 모든 반복 로그가 해당.

        [다중 컴포넌트 진행률 갱신형] component_id와 is_progress=True로 호출하면
        해당 컴포넌트의 기존 진행 라인을 갱신한다 (여러 컴포넌트 동시 갱신형 지원).
        이 라인은 is_status 로그에 의해 지워지지 않으며, 완료 시 is_progress=False로
        호출하면 히스토리로 확정된다.

        [줄바꿈 계약] 줄바꿈 결정은 발행자(raw() 경유 LogEvent → 구독자) 측의
        no_wrap 플래그를 그대로 따르며, 렌더 레이어에서 문자열 내용을 다시
        뜯어 판단하지 않는다(정규식 라우팅 제로). LogEvent 경유분(컬럼 포맷·
        프리포맷)은 True, 큐 호환용 bare 문자열은 False다.
        """
        self._sync_budget()  # 현재 뷰포트/폰트 기준 예산 보장 — 자동랩 침범 방지
        clean_msg = str(msg)     # 인자로 들어온 msg를 함수 진입 즉시 안전한 문자열로 바인딩

        # [U26] 스티키 바텀 — 바닥에 붙어 있을 때만 새 로그를 따라간다.
        # 위를 보고 있는데 백그라운드 로그가 오면 끌려 내려가던 전도를 막는다.
        # 허용 오차 2px (최대값 반올림·폰트 경계 흔들림 흡수).
        _sb0 = self.te.verticalScrollBar()
        _stick = _sb0.value() + 2 >= _sb0.maximum()
        _saved0 = _sb0.value()

        # 진행률 갱신형: 기존 라인 갱신
        if component_id and is_progress:
            self._update_progress_line(
                component_id, clean_msg, is_error, fg_color, no_wrap,
                media_ref=media_ref, spans=spans, verdict=verdict)
            return

        # 진행률 완료: 진행 중이던 기존 버퍼 엔트리의 is_progress를 False로 잠그고 제자리 확정
        if component_id and not is_progress and component_id in self._progress_lines:
            idx = self._progress_lines.pop(component_id)
            if 0 <= idx < len(self._buffer):
                self._buffer[idx]["msg"] = clean_msg
                self._buffer[idx]["is_progress"] = False
                self._buffer[idx]["is_status"] = False
                self._buffer[idx]["is_error"] = is_error
                self._buffer[idx]["spans"] = spans
                self._buffer[idx]["verdict"] = verdict
            # 버퍼 제자리 라인을 완료 메시지로 갱신한 뒤 즉시 화면에 확정 박제!
            self.reflow()
            return

        clean_msg = str(msg)     # 인자로 들어온 msg를 함수 진입 즉시 안전한 문자열로 바인딩
        doc = self.te.document()
        cursor = self.te.textCursor()

        # 0. 바닥 여백용 빈 블록을 치운다 — 새 로그는 항상 내용 위에 붙고,
        #    여백은 삽입 완료 후 다시 깔린다(상시 유지).
        #
        #    [_pending_blank] 직전 add_task_separator()가 만든 개행 1줄은 지우면 안 된다.
        #    separator는 버퍼 항목이지 padding이 아니라, 다음 로그 앞에 남아 있어야 할
        #    실제 큐 경계다. 그래서 keep_one=True로 1줄을 보존한다.
        keep_blank = self._pending_blank
        self._pending_blank = False
        self._strip_tail_padding(keep_one=keep_blank)

        # 1. 상태 줄 덮어쓰기 — **규칙은 하나뿐**이다.
        # is_status인 줄만 직전 상태 줄을 덮어쓴다. 덮어쓰면 그 자리가 빈 블록이
        # 되고 _open_insertion_point()가 재사용한다. 덮어쓰지 않으면 상태 줄은
        # 자리에 히스토리로 확정되고 새 줄이 그 아래 추가된다.
        # (BUG-22: 예전엔 last_log_was_status만 보고 무조건 지워, [public]가
        #  메타 결과줄을 삭제했다.)
        if is_status and self.last_log_was_status and not doc.isEmpty():
            self._remove_status_blocks()

        # [리플로우 대비] 원본 로그를 버퍼에 보관
        self._buffer_push(
            {"msg": clean_msg, "is_status": is_status, "is_error": is_error,
             "fg_color": fg_color, "no_wrap": bool(no_wrap),
             "component_id": component_id, "is_progress": is_progress,
             # [v3.13.0] 판정 사실 보관 — reflow 때 색 판정에 쓰인다.
             "verdict": dict(verdict) if verdict else None,
             # [verbatim 블록] 완성 조판 — reflow 때도 파싱하지 않는다.
             "verbatim": bool(verbatim),
             # [행 매핑] 삽입 줄과 1:1인 행 번호 (pick 표 클릭용).
             "row_ids": list(row_ids) if row_ids is not None else None,
             # [B5] 발행 시점 확정 토큰 — reflow 때도 문자열을 뜯지 않는다.
             "spans": list(spans) if spans is not None else None,
             "line_spans": list(line_spans) if line_spans is not None else None,
             # [B2] 클릭 원자 참조 — reflow 때도 블록에 복원한다.
             "media_ref": media_ref}
        )

        # 2. 새 줄을 넣을 위치를 정한다 (빈 칸 재사용 · 큐 경계 개행 보존).
        cursor = self._open_insertion_point(doc, keep_blank)

        # 3. [핵심] 줄바꿈(\n) 사이에만 insertBlock()을 호출하여 문장 끝 불필요한 빈 줄 생성 완전 차단
        #    비트리 일반 라인(pip 출력 등)은 예산 폭을 넘기면 여기서 wrap한다 —
        #    NoWrap 콘솔에서 화면 초과분이 가로로 흘러버리는 것을 방지.
        #    [리플로우] 렌더 시점 예산으로 msg를 잘라서 그린다 (원본은 버퍼 보존).
        inserted = self._insert_clamped(
            cursor, clean_msg, is_status, is_error, fg_color, bool(no_wrap), verdict,
            bool(verbatim), row_ids, spans, media_ref, line_spans, component_id,
        )

        # 4. 블록 수 기록 — wrap 포함 실제 삽입 블록 수.
        #    [BUG-23] last_log_was_status는 여기서 설정하지 않는다. 파생
        #    속성이라 _buffer[-1].is_status에서 자동으로 읽힌다.
        self.last_status_block_count = max(1, inserted)

        # 5. 바닥 여백 상시 유지 — 마지막 로그와 콘솔 바닥 사이 2줄 간격
        cursor.movePosition(QTextCursor.MoveOperation.End)
        self._add_tail_padding(cursor)

        self.te.moveCursor(QTextCursor.MoveOperation.End)
        sb = self.te.verticalScrollBar()
        # [U26] 스티키 — 붙어 있었으면 바닥으로, 올라가 있었으면 제자리.
        sb.setValue(sb.maximum() if _stick else min(_saved0, sb.maximum()))

    def insert_after_component(self, anchor_id: str, msg, is_status=False, is_error=False,
                             fg_color=None, no_wrap=False,
                             component_id: str | None = None, is_progress: bool = False,
                             verdict: dict | None = None, verbatim: bool = False,
                             row_ids: list | None = None, spans=None, media_ref: str | None = None,
                             line_spans: list | None = None) -> bool:
        """앵커 줄 바로 아래에 블록 삽입 — 포맷 선택기 카드 앵커용.

        append와 같은 항목 dict를 버퍼의 앵커 뒤에 끼우고 reflow로
        다시 그린다 (문서 직접 수술 없음 — 버퍼가 진실). 진행줄 인덱스는
        재주사로 맞춘다. 앵커가 없거나 버퍼가 가득 차면 False를 돌려
        호출부가 append 폴백을 타게 한다.
        """
        try:
            if not anchor_id:
                return False
            idx = None
            for i, e in enumerate(self._buffer):
                if e.get("component_id") == anchor_id:
                    idx = i
            if idx is None:
                return False
            clean_msg = str(msg)
            entry = {
                "msg": clean_msg, "is_status": bool(is_status),
                "is_error": bool(is_error), "fg_color": fg_color,
                "no_wrap": bool(no_wrap), "component_id": component_id,
                "is_progress": bool(is_progress),
                "verdict": dict(verdict) if verdict else None,
                "verbatim": bool(verbatim),
                "row_ids": list(row_ids) if row_ids is not None else None,
                "spans": list(spans) if spans is not None else None,
                "line_spans": list(line_spans) if line_spans is not None else None,
                "media_ref": media_ref,
            }
            try:
                self._buffer.insert(idx + 1, entry)
            except IndexError:  # 가득 찬 deque는 append 폴백
                return False
            self._rebuild_progress_index()
            self.reflow()
            return True
        except Exception:  # noqa: BLE001 — 삽입 실패는 append 폴백
            return False

    def _surgical_replace(self, component_id: str, entry: dict,
                          old_msg: str | None) -> bool:
        """다중 블록 제자리 치환 — 피커 키press 경로용 (W-9, P-1b).

        피커 표는 버퍼 1엔트리→문서 K블록 연속 런이다 (verbatim 표식은
        K블록 전부에 귀속 ID를 든다). 끝 블록부터 K개를 한 줄씩 갈아낀다.
        줄 수 변경·빈줄 불일치·탐색 실패면 False (reflow 폴백).
        verbatim 표식은 손대지 않는다 — reflow 경로와 동일한 표식이라
        새로 어긋날 수 없다.
        """
        try:
            new_lines = str(entry.get("msg") or "").split("\n")
            old_k = str(old_msg or "").count("\n") + 1
            if len(new_lines) != old_k or not entry.get("no_wrap"):
                return False
            doc = self.te.document()
            blk = doc.lastBlock()
            last = None
            for _ in range(self._SURGICAL_SCAN_CAP):
                if not blk.isValid():
                    break
                if getattr(blk.userData(), "component_id", None) == component_id:
                    last = blk
                    break
                blk = blk.previous()
            if last is None:
                return False
            # 런 시작 — 끝에서 K-1칸 뒤. 경계(이전 블록 타 ID) 확인.
            first = last
            for _ in range(old_k - 1):
                _p = first.previous()
                if not _p.isValid():
                    return False
                first = _p
            _prev = first.previous()
            if (_prev.isValid() and getattr(
                    _prev.userData(), "component_id", None) == component_id):
                return False
            before = doc.blockCount()
            _ls = entry.get("line_spans")
            cursor = QTextCursor(doc)
            cursor.beginEditBlock()
            try:
                _b = first
                for _i, _line in enumerate(new_lines):
                    if not _b.isValid():
                        return False
                    _pos, _len = _b.position(), _b.length()
                    if _line == "" and _len < 2:
                        _b = _b.next()
                        continue
                    if _len < 2:
                        return False
                    cursor.setPosition(_pos)
                    cursor.setPosition(
                        _pos + _len - 1, QTextCursor.MoveMode.KeepAnchor)
                    cursor.removeSelectedText()
                    cursor.setPosition(_pos)
                    _sub = dict(entry)
                    _sub["msg"] = _line
                    # [W-9] userData 보존 — _render_entry가 첫 줄에 표식을
                    # 덧씌우면 verbatim run이 깨져 오버레이가 표를 잃는다.
                    _sub["media_ref"] = None
                    _sub["component_id"] = None
                    _sub["line_spans"] = (
                        _ls[_i:_i + 1] if isinstance(_ls, list)
                        and _i < len(_ls) else None)
                    if self._render_entry(cursor, _sub, mark=False) != 1:
                        return False
                    _b = _b.next()
            finally:
                cursor.endEditBlock()
            if doc.blockCount() != before:
                self.reflow()  # tripwire — 어긋나면 전체로 치유
            return True
        except Exception:  # noqa: BLE001 — surgical 실패는 reflow가 받는다
            return False

    def replace_component(self, component_id: str, msg: str, *, is_error: bool = False,
                            spans=None, line_spans=None) -> bool:
        """제자리 갱신형 컴포넌트 로그를 새 메시지로 교체한다."""
        for entry in self._buffer:
            if entry.get("component_id") == component_id:
                old_msg = entry.get("msg")
                entry["msg"] = str(msg)
                entry["is_error"] = is_error
                if spans is not None:
                    entry["spans"] = list(spans)
                if line_spans is not None:
                    entry["line_spans"] = list(line_spans)
                if not self._surgical_replace(component_id, entry, old_msg):
                    self.reflow()
                return True
        return False

    def scroll_to_row(self, row_id) -> bool:
        """행 번호 블록이 뷰포트 밖에 있으면 최소 이동으로 노출시킨다.

        [U25] 키보드 선택이 화면 밖으로 나가도 스크롤이 안 따라오던 수리.
        안에 있으면 손대지 않는다. pick 표 행(`row_index` 표시 블록) 전용 —
        같은 번호가 여럿이면 가장 마지막(최신) 블록을 쓴다.
        """
        if row_id is None:
            return False
        try:
            doc = self.te.document()
            target = None
            blk = doc.begin()
            while blk.isValid():
                ud = blk.userData()
                if (getattr(ud, "verbatim", False)
                        and getattr(ud, "row_index", None) == row_id):
                    target = blk
                blk = blk.next()
            if target is None:
                return False
            layout = doc.documentLayout()
            sb = self.te.verticalScrollBar()
            rect = layout.blockBoundingRect(target)
            top = rect.top() - sb.value()
            bottom = rect.bottom() - sb.value()
            vh = self.te.viewport().height()
            if vh <= 0:
                return False
            margin = max(1, int(rect.height()))
            if top < 0:
                sb.setValue(max(0, int(sb.value() + top - margin)))
                return True
            if bottom > vh:
                sb.setValue(sb.value() + int(bottom - vh + margin))
                return True
            return False
        except Exception:  # noqa: BLE001 — 스크롤 실패가 선택을 막지 않음
            return False

    def scroll_row_to_top(self, row_id, context_lines: int = 3) -> bool:
        """지정 행을 뷰포트 상단에 고정 — 피커 오픈용 (#1부터 보기).

        scroll_to_row(최소 이동)와 달리 이미 화면에 보여도 상단으로
        당긴다. 표 머리말이 함께 보이게 context_lines만큼 위에서 잡고
        문서 상단에서는 0에 클램프한다. 레이아웃 미완(null rect)이면
        False — 호출부가 지연 재시도한다.
        """
        if row_id is None:
            return False
        try:
            doc = self.te.document()
            target = None
            blk = doc.begin()
            while blk.isValid():
                ud = blk.userData()
                if (getattr(ud, "verbatim", False)
                        and getattr(ud, "row_index", None) == row_id):
                    target = blk
                blk = blk.next()
            if target is None:
                return False
            layout = doc.documentLayout()
            sb = self.te.verticalScrollBar()
            rect = layout.blockBoundingRect(target)
            if rect.isNull() or rect.height() <= 0:
                return False
            vh = self.te.viewport().height()
            if vh <= 0:
                return False
            above = max(0, int(context_lines or 0)) * rect.height()
            sb.setValue(max(0, int(rect.top() - above)))
            return True
        except Exception:  # noqa: BLE001 — 스크롤 실패가 선택을 막지 않음
            return False

    def scroll_component_to_top(self, component_id: str | None) -> bool:
        """카드 L1 블록을 뷰포트 상단에 고정 — 피커 오픈용 (카드부터 보기).

        같은 component_id면 가장 마지막(최신) 블록을 쓴다.
        해당 블록이 없거나 레이아웃 미완이면 False.
        """
        if not component_id:
            return False
        try:
            doc = self.te.document()
            target = None
            blk = doc.begin()
            while blk.isValid():
                ud = blk.userData()
                if (isinstance(ud, _MediaRef)
                        and ud.component_id == component_id):
                    target = blk
                blk = blk.next()
            if target is None:
                return False
            rect = doc.documentLayout().blockBoundingRect(target)
            if rect.isNull() or rect.height() <= 0:
                return False
            vh = self.te.viewport().height()
            if vh <= 0:
                return False
            sb = self.te.verticalScrollBar()
            sb.setValue(max(0, int(rect.top())))
            return True
        except Exception:  # noqa: BLE001 — 스크롤 실패가 선택을 막지 않음
            return False

    def _buffer_retain(self, keep) -> None:
        """조건 유지 필터 — deque 상한을 보존한다.

        리스트로 바꿔치면 maxlen이 사라져 버퍼·문서가 무한히 자란다.
        틱이 계속 붙는 장시간 세션에서 reflow·재주사가 무거워져
        버벅임→프리징으로 간다 (버퍼·틱 충돌).
        """
        buf = self._buffer
        if isinstance(buf, deque):
            self._buffer = deque(
                (e for e in buf if keep(e)), maxlen=buf.maxlen or 4096)
        else:
            self._buffer = [e for e in buf if keep(e)]

    def finalize_lines(self, items) -> int:
        """진행줄 일괄 마감 — 버퍼 제자리 확정 후 reflow 1회 (P-1).

        카드 마감 4줄이 append 4연발로 reflow 4회(약 1.4s/건)를 내던
        폭풍을 1회로 줄인다. items는 (component_id, msg, spans,
        is_error) 목록. 미시드분은 건너뛴다. 확정한 줄 수를 돌려준다.
        """
        done = 0
        for cid, msg, spans, is_error in items:
            idx = self._progress_lines.pop(cid, None)
            if idx is None or not (0 <= idx < len(self._buffer)):
                continue
            e = self._buffer[idx]
            if e.get("component_id") != cid:
                continue
            e["msg"] = str(msg)
            e["is_progress"] = False
            e["is_status"] = False
            e["is_error"] = bool(is_error)
            e["spans"] = list(spans) if spans is not None else None
            done += 1
        if done:
            self.reflow()
        return done

    def remove_components(self, ids) -> int:
        """진행줄 일괄 제거 — retain·인덱스·reflow 각 1회 (P-1).

        카드 삭제 4줄이 remove 4연발로 reflow 4회를 내던 폭풍을
        1회로 줄인다. 지운 줄 수를 돌려준다.
        """
        want = set(ids or [])
        if not want:
            return 0
        before = len(self._buffer)
        self._buffer_retain(lambda e: e.get("component_id") not in want)
        removed = before - len(self._buffer)
        if not removed:
            return 0
        for cid in want:
            self._progress_lines.pop(cid, None)
        self._rebuild_progress_index()
        self.reflow()
        return removed

    def remove_component(self, component_id: str) -> bool:
        """component_id 엔트리 제거 (버퍼+화면) — 다음 표시는 끝에서 새로 난다.

        [위치 고정 버그] remove가 빈 문자열 치환이면 husk 엔트리가 옛 자리에
        남아, 다음 pick 표가 이전 작업 분석줄 다음에 튀어나온다.
        clear_component(진행 슬롯 전용)와 달리 추적 여부와 무관하게 제거한다.
        """
        if not component_id:
            return False
        before = len(self._buffer)
        self._buffer_retain(lambda e: e.get("component_id") != component_id)
        if len(self._buffer) == before:
            return False
        self._progress_lines.pop(component_id, None)
        self._rebuild_progress_index()
        self.reflow()
        return True

    def clear_component(self, component_id: str) -> bool:
        """추적 중인 진행 슬롯을 화면·버퍼에서 제거한다.

        [사용자 결정] 설치가 끝나면 슬롯은 사라진다 — 성공 마감 줄을
        남기지 않는다. 실패는 남긴다(증거, finalize 경로). F12·파일에는
        전량 남으므로 잃는 정보가 없다. 추적 중이 아니면 False를 돌려
        호출부가 기존 경로(append/finalize)로 폴백한다.
        """
        if not component_id or component_id not in self._progress_lines:
            return False
        self._progress_lines.pop(component_id, None)
        self._buffer_retain(lambda e: e.get("component_id") != component_id)
        self._rebuild_progress_index()
        self.reflow()
        return True

    def _buffer_push(self, entry: dict) -> None:
        """버퍼 추가 + deque 추방 시 진행줄 인덱스 동반 이동 (S1).

        maxlen 상한(4096)에 걸리면 왼쪽이 떨어지며 저장 인덱스가 전부
        어긋난다 — 틱이 엉뚱한 항목을 덮쓰기 전에 여기서 같이 당긴다.
        """
        buf = self._buffer
        if isinstance(buf, deque) and buf.maxlen and len(buf) >= buf.maxlen:
            self._progress_lines = {
                k: i - 1 for k, i in self._progress_lines.items() if i - 1 >= 0}
        buf.append(entry)

    def _rebuild_progress_index(self) -> None:
        """버퍼 필터링 후 진행줄 인덱스 재구성 (S1).

        중간 항목 제거(close/remove)는 뒤쪽 인덱스를 전부 어긋나게 한다.
        꼬리 pop만 하는 drop_trailing과 달리 여기는 전수 재주사가 필수다.
        """
        self._progress_lines = {
            e.get("component_id"): i
            for i, e in enumerate(self._buffer)
            if e.get("component_id") and e.get("is_progress")}

    def _update_progress_line(
        self, component_id: str, msg: str, is_error: bool, fg_color: str,
        no_wrap: bool, media_ref: str | None = None,
        spans: list | None = None, verdict: dict | str | None = None,
    ):
        """특정 컴포넌트의 진행률 라인을 갱신 (버퍼 교체 + surgical).

        [S1] 틱은 문서 1블록만 고친다 — 전체 reflow(O(N))는 폴백.
        렌더 함수는 reflow와 공유(`_render_entry`)하므로 두 경로가
        어긋날 수 없다 (BUG-22류 이중 기록 원천 차단).
        """
        idx = self._progress_lines.get(component_id)
        if idx is None or not (0 <= idx < len(self._buffer)) or (
                self._buffer[idx].get("component_id") != component_id):
            # 어긋난 인덱스는 재주사로 치유 (추방·필터 경합 대비).
            self._rebuild_progress_index()
            idx = self._progress_lines.get(component_id)
        if idx is None:
            # [재입양] 완료 잠금된 예전 엔트리를 살린다 — 같은 component로
            # 새 엔트리를 쌓으면 reflow가 둘 다 그려 복제 카드가 된다
            # (스냅샷 연속 누적 실측). 가장 마지막 잠금분을 깨운다.
            for _i in range(len(self._buffer) - 1, -1, -1):
                if self._buffer[_i].get("component_id") == component_id:
                    idx = _i
                    break
        entry = {
            "msg": msg,
            "is_status": False,
            "is_error": is_error,
            "fg_color": fg_color,
            "no_wrap": bool(no_wrap),
            "component_id": component_id,
            "is_progress": True,
            "media_ref": media_ref,
            "spans": spans,
            "verdict": verdict,
        }
        if idx is not None and 0 <= idx < len(self._buffer) and (
                self._buffer[idx].get("component_id") == component_id):
            # 기존 버퍼 엔트리 갱신 (재입양 포함 — 잠금이 풀린다)
            self._buffer[idx] = entry
            self._progress_lines[component_id] = idx
        else:
            # 새 진행 라인 추가
            self._buffer_push(entry)
            self._progress_lines[component_id] = len(self._buffer) - 1

        if not self._surgical_progress(component_id, entry):
            self.reflow()

    # 뒤쪽부터 뒤진다 — 진행줄은 보통 꼬리에 산다. 못 찾으면 reflow 폴백.
    # 상한은 버퍼 maxlen(4096)과 쌍을 이룬다: 매립 카드도 스캔으로 잡고
    # reflow 폭풍을 막는다. 스캔 1건은 getattr 수준이라 상한을 채워도 수 ms.
    # (실측: 3000줄 문서 매립 틱 2596ms → 12ms)
    _SURGICAL_SCAN_CAP = 4096

    def _surgical_progress(self, component_id: str, entry: dict) -> bool:
        """진행줄 1블록 제자리 재렌더 — 성공 True, 아니면 False(reflow 요)."""
        try:
            msg = str(entry.get("msg") or "")
            # 단일 블록 보증: 개행 없음 + wrap 없음(no_wrap→1줄, 실측 아님 구조).
            if "\n" in msg or not entry.get("no_wrap"):
                return False
            doc = self.te.document()
            blk = doc.lastBlock()
            found = None
            for _ in range(self._SURGICAL_SCAN_CAP):
                if not blk.isValid():
                    break
                if getattr(blk.userData(), "component_id", None) == component_id:
                    found = blk
                    break
                blk = blk.previous()
            if found is None:
                return False
            before = doc.blockCount()
            pos, length = found.position(), found.length()
            if length < 2:
                return False
            cursor = QTextCursor(doc)  # 가시 커서 untouched (선택 보존)
            cursor.beginEditBlock()
            try:
                cursor.setPosition(pos)
                cursor.setPosition(pos + length - 1, QTextCursor.MoveMode.KeepAnchor)
                cursor.removeSelectedText()
                cursor.setPosition(pos)
                if self._render_entry(cursor, entry) != 1:
                    return False
            finally:
                cursor.endEditBlock()
            if doc.blockCount() != before:
                self.reflow()  # tripwire — 어긋나면 전체로 치유
            return True
        except Exception:  # noqa: BLE001 — surgical 실패는 reflow가 받는다
            return False

    def _render_entry(self, cursor, e: dict, *, mark: bool = True) -> int:
        """버퍼 항목 1건 렌더 — reflow·surgical 공유 단일 출처 (S1).

        mark=False면 verbatim 재표식을 건너뛴다 (surgical 제자리 치환용 —
        기존 표식을 살린다).
        """
        if e.get("is_separator"):
            return 0
        return self._insert_clamped(
            cursor, e["msg"], e.get("is_status", False), e.get("is_error", False),
            e.get("fg_color"), e.get("no_wrap", False), e.get("verdict"),
            bool(e.get("verbatim", False)), e.get("row_ids"), e.get("spans"),
            e.get("media_ref"), e.get("line_spans"), e.get("component_id"),
            mark=mark,
        )

    def add_task_separator(self):
        """새 작업 큐가 시작될 때 **개행 1줄**(insertBlock)을 삽입한다.

        [v3.12.7 정정] 이전 docstring은 "1줄 여백"이었으나 실제 메커니즘은
        `QTextCursor.insertBlock()` 1회 = **개행 한 줄**이다. "여백"으로 읽히면
        tail padding(TAIL_PADDING_BLOCKS)과 혼동되므로 용어를 개행으로 통일한다.

        [호출 계약] 어떤 경우든 새 큐가 시작되면 1회 호출한다 —
        미디어가 같아도, 다운로드가 끝난 뒤에도, 오류로 끝났어도,
        분석만 하고 다운로드하지 않았어도 동일하다. 판별 로직으로 가드하지 않는다.

        - 버퍼가 비어있으면(문서 시작 전) 무시.
        - 직전 버퍼 항목이 이미 구분자면 중복 추가하지 않는다(멱등).

        [A안 v3.12.8] separator 뒤에는 tail padding을 다시 깐다지 않는다.
        separator는 "개행 1줄"이 정확히 1줄이어야 한다(규칙 §12-43).
        예전에는 insertBlock()로 개행한 뒤 _add_tail_padding()으로 2줄을 더 깔고,
        _pending_blank로 다음 append가 1줄을 더 살려. 결과적으로 separator 자리에
        빈 줄 3줄이 쌓여 "두 줄처럼" 보였다. 곧바로 다음 로그가 붙을 자리이므로
        여백은 필요 없다 — 다음 append()가 정상적으로 다시 깐다.
        """
        if not self._buffer:
            return
        if self._buffer and self._buffer[-1].get("is_separator"):
            self._pending_blank = True
            return

        # [v3.13.0 BUG-25] 여기서 **판정하지 않는다.** 호출부(분석 기동 신호)가
        # 한 번만 부르고, 여기서는 중복 금지만 본다 — 그것도 버퍼 구조에서 나온다.
        # 이전의 `if self.last_log_was_status: return` 게이트는 개행 여부를
        # '로그가 몇 줄이냐'에 달랐고, ANAL 결과가 2줄(재생목록)이면 개행이
        # 사라졌다(§12-43·§12-48).

        self._buffer.append({
            "msg": "",
            "is_status": False,
            "is_error": False,
            "fg_color": None,
            "no_wrap": True,
            "component_id": None,
            "is_progress": False,
            "is_separator": True,
        })
        doc = self.te.document()
        if not doc.isEmpty():
            self._strip_tail_padding()
            cursor = self.te.textCursor()
            cursor.movePosition(QTextCursor.MoveOperation.End)
            # [v3.13.0 BUG-22] 살아있는 상태 줄은 여기서 지우지 **않는다**.
            # 위에서 이미 return했으므로 직전 로그는 일반 줄이고, 여기 오는
            # 동안 상태 줄이 새로 생기지는 않는다. 개행 1줄만 넣는다.
            #   [_add_tail_padding 호출하지 않음] separator는 정확히 1줄이어야
            #   한다(규칙 §12-43). 여백은 다음 append()가 다시 깐다.
            #   [_pending_blank] 다음 append()의 _strip_tail_padding이 이
            #   개행을 지우지 않도록 1줄을 보존해야 한다.
            cursor.insertBlock()
            self._pending_blank = True

    def detach_batch_slots(self) -> list:
        """이전 배치의 진행 슬롯을 역사로 굳힌다 (추적 해제 + is_progress=False).

        [바 세대 교체 — 사용자 확정 2026-10-10] 호출은 다운로드 기동
        (`_start_download`)에서 배치 키가 바뀔 때만 한다. 분석
        separator에서는 굳히지 않는다 — 아직 도는 배치가 있으면
        그 틱이 끝으로 새끼줄을 낳고 옛 바가 멈춘 채로 굳는다 (실측).
        Start는 IDLE에서만 되므로 여기 오는 시점에 옛 배치는 끝난
        상태다. 제거가 아니라 굳히기라 옛 바·옛 결론이 증거로 남고,
        다음 시드·틱·결론은 끝에서 새 줄을 만든다. 추적 중인 게
        없으면 no-op. 같은 batch 재시작은 호출 자체를 안 하므로
        같은 슬롯을 0부터 재사용한다.

        [전수 동결] 추적 인덱스 1건만 굳히지 않고 같은 ID의 진행 중
        항목을 전부 굳힌다. 장시간 세션에서 인덱스가 어긋나 있으면
        추적 밖 핫 엔트리가 남아 다음 틱이 옛 블록을 제자리에서
        덮는다 (4번째가 3번째 바를 잡아먹은 실측). 전수 동결 후에는
        rebuild가 되살릴 수 없어 새 틱이 반드시 새 줄을 만든다.

        [세대 접두어] 슬롯 ID는 세대별로 파생(`dl_progress#N`)되므로
        기본 ID 일치뿐 아니라 `#` 접미 파생까지 전부 굳힌다.

        굳힌 ID 목록을 돌려준다 (기동 진단용).
        """
        _detached = []
        for _base in ("dl_progress", "batch-result"):
            if self._progress_lines.pop(_base, None) is not None:
                _detached.append(_base)
            for _suffixed in [k for k in self._progress_lines
                              if k.startswith(_base + "#")]:
                self._progress_lines.pop(_suffixed, None)
                _detached.append(_suffixed)
            for _e in self._buffer:
                _cid = _e.get("component_id") or ""
                if (_cid == _base or _cid.startswith(_base + "#")) \
                        and _e.get("is_progress"):
                    _e["is_progress"] = False
        return _detached

    def drop_trailing_failures(self) -> int:
        """새 분석 기동 시 직전 실패 블록 제거 (P4).

        뒤에서부터 is_error 항목 + 고아 상태줄을 걷고 구분자·일반줄에서 멈춘다.
        이전 분석은 끝난 상태이므로(기동 중 재기동은 run_analysis 가드) 뒤쪽
        상태줄은 죽은 줄이다. 성공 분석은 뒤가 일반 결과줄이라 no-op.
        앞쪽 인덱스는 안 건드리므로 _progress_lines 보존. F12 미러는 별도라 유지.
        반환: 제거 수.
        """
        n = 0
        buf = self._buffer
        while buf:
            last = buf[-1]
            if last.get("is_separator"):
                break
            if last.get("is_error"):
                buf.pop()
                n += 1
                continue
            if last.get("is_status") and not last.get("is_progress"):
                buf.pop()
                n += 1
                continue
            break
        if n:
            self._progress_lines = {
                k: i for k, i in self._progress_lines.items() if i < len(buf)}
            self.reflow()
        return n

    def clear_status_line(self):
        """남아있는 분석 상태 줄을 지운다 (빈 자리는 남긴다).

        [v3.13.0 BUG-24] tail padding을 먼저 걷어야 상태 줄에 닿는다.
        [근본 — 실측]
          append 직후 doc = ['READY', 'analyzing...', '', '']
          clear 후  doc = ['READY', 'analyzing...', '', '']   ← 지워지지 않음
        append()는 5단계에서 tail padding 2줄을 깔기 때문에 **문서 마지막
        블록이 항상 빈 여백**이다. _remove_status_blocks()는 마지막 블록의
        텍스트만 지우므로 여백만 닦고 살아있는 'analyzing...'을 그대로 둔
        채 끝난다. 버퍼는 pop되므로 문서/버퍼가 어긋나고, 재진입한
        'analyzing...'이 그 위에 **새 줄로** 쌓인다(2줄).

        [왜 지금 드러났나] 개행 정책을 '분석 기동 신호'로 통일하는 검증 중
        우연히 발견했다. BUG-22와 별개로 원래 있던 결함이다.

        [해법] 다른 모든 경로(append / remove_last_blocks)와 **같은 순서**를
        따른다 — padding 제거 → 상태 줄 정리 → padding 복원.
        """
        if not self.last_log_was_status:
            return
        self._strip_tail_padding()
        self._remove_status_blocks()
        self._add_tail_padding()
        if self._buffer and self._buffer[-1].get("is_separator"):
            self._pending_blank = True

    def _remove_status_blocks(self):
        """상태 로그 블록을 '빈 홈 블록 1개'로 정리하고 **버퍼에서도 제거한다**.

        블록 경계는 (n-1)개만 병합하고 마지막 블록은 텍스트만 지워 빈 채로
        남긴다. 기존 방식(n회 clear+병합)은 상태 줄의 첫 블록을 직전 블록에
        병합해버려서, 직전 블록이 작업 구분 여백(빈 줄)이면 여백이 먹혔다 —
        '중단 로그 바로 아래에 다음 작업 로그가 붙는' 현상의 원인.

        [v3.13.0 BUG-22] **버퍼도 같이 정리한다.** 문서만 지우면 reflow()
        (창 조절)가 버퍼로 문서를 통째로 재구성하면서 지워진 줄을 되살린다 —
        사용자 화면: READY와 'analyzing...'이 창을 조절하니 튀어나왔다.
        문서와 버퍼는 언제나 같은 내용을 보여야 한다.

        [append()와 같은 규칙] 버퍼의 마지막 엔트리가 문서의 마지막 상태 줄에
        대응한다 — append()가 "직전 상태 줄을 덮어쓴다"고 선언했으므로.

        [BUG-23] 이 함수는 호출자에게 아무 신호도 남기지 않는다. 예전엔
        `_just_removed_status = True`를 여기서 설정해 append()가 '빈 자리가
        생겼다'는 사실을 전달했는데, 그건 **문서가 이미 답을 가진 질문**이었다.
        플래그가 문서와 어긋날 수 있으므로 제거했다 — _open_insertion_point()가
        문서를 직접 읽는다.
        """
        if self._buffer and self._buffer[-1].get("is_status"):
            self._buffer.pop()
        cursor = self.te.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        for _ in range(max(0, self.last_status_block_count - 1)):
            cursor.movePosition(
                QTextCursor.MoveOperation.StartOfBlock,
                QTextCursor.MoveMode.KeepAnchor,
            )
            cursor.removeSelectedText()
            if not cursor.atStart():
                cursor.deletePreviousChar()
            cursor.movePosition(QTextCursor.MoveOperation.End)
        # 마지막 남은 상태 블록의 텍스트만 제거 (블록/여백은 유지)
        cursor.movePosition(
            QTextCursor.MoveOperation.StartOfBlock,
            QTextCursor.MoveMode.KeepAnchor,
        )
        cursor.removeSelectedText()

    def _open_insertion_point(self, doc, keep_blank: bool) -> QTextCursor:
        """새 로그를 넣을 커서를 반환한다 (Single-Line In-Place Status).

        [BUG-13] '상태 줄을 덮어쓴 빈 자리'와 '큐 경계 개행'은 둘 다 빈 블록이라
        문서만으로 구분이 안 된다. 상태 줄 자리를 덮으면 'analyzing...'이 결과
        위에 남고, 큐 경계를 덮으면 큐 간 구분이 사라진다. 구분의 진실은
        **버퍼**(separator가 명시 항목)이고 keep_blank가 그 신호다.

        [BUG-23] 예전엔 `_just_removed_status` 플래그로 "방금 지웠다"를
        전달했으나, 그건 **문서가 이미 답을 가진 질문**이었다. 플래그가 진실보다
        오래 살아남아 두 표현이 어긋나는 것이 BUG-22의 재발 원인이었다.
        """
        # [BUG-11] 상태 줄 제거는 문서를 변조하므로 커서를 변조 **후에** 얻는다.
        # 변조 전 커서를 재사용하면 위치가 stale이 되어 잉여 개행이 생긴다.
        cursor = self.te.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        if doc.isEmpty():
            return cursor
        # 빈 칸이고 그것이 '지킬 개행'이 아니면 그 자리에 쓴다.
        # 그 외(내용이 있거나, 지킬 개행이거나)는 1줄을 더 연다.
        if not doc.lastBlock().text() and not keep_blank:
            return cursor
        cursor.insertBlock()
        return cursor

    @property
    def last_log_was_status(self) -> bool:
        """직전 로그가 덮어쓰기 대상 상태 줄인가 — **파생값**(BUG-23).

        예전엔 boolean 필드였고 5곳이 각자 갱신했다. 그 복사본이 진실
        (_buffer)과 어긋나는 순간이 BUG-22의 세 번의 재발이었다. 이제
        버퍼를 직접 읽으므로 **쓸 수 없고, 어긋날 수 없다.**
        """
        return bool(self._buffer and self._buffer[-1].get("is_status"))

    def _render_clamp(self, line):
        """렌더 시점 절단 — 헤더는 두고 msg만 viewport 우측까지 픽셀 정렬.

        원본(msg 전체)은 _buffer에 보존되고, 이 함수는 화면 표시만
        viewport 픽셀 폭에 맞춰 **오른쪽을** 자른다. 핵심은 display_width
        (east_asian_width 기반 문자 단위 추정)가 아니라 fontMetrics의
        horizontalAdvance로 *실제 픽셀 폭*을 재는 것이다 — Cascadia Mono는
        한글 2칸·latin 1칸이 섞여 있고, 문자 단위 추론만으로는 짤림 위치가
        들쭉날쭉해진다. 픽셀 단위 절단으로 한영 혼용에 무관하게 viewport
        우측에서 일정하게 끝난다.

        [잘리는 건 msg의 오른쪽뿐이다] 헤더는 컬럼 앵커라 절대 자르지 않고,
        잘림 표시 `…`도 **끝**에 붙인다 — 잘린 것이 오른쪽이므로 표시도
        오른쪽에 있어야 화면이 거짓말하지 않는다(→ _truncate_tail).

        우측에는 RIGHT_PADDING_PX 만큼 가독성 여백을 남긴다 — 글자
        가장자리가 프레임에 붙는 것을 막아 위 압박감을 줄인다.
        """
        fm = self.te.fontMetrics()
        viewport_px = self.te.viewport().width()
        if viewport_px <= 0:
            # 위젯이 아직 실측되지 않은 시점(초기화 직후) — 보수적으로 원본 유지
            return line
        # [헤더 경계는 문자 수로 확정한다 — 여기서 하드코딩이 맞다]
        # 헤더는 5+3+5+3+5 = **21자 고정폭**이고 그 값은 core가 단독 소유한다
        # (core/log_event.TUI_HEADER_CHARS). 같은 값이 필요한 곳이 세 군데다:
        #   - core/log_emitter._blank_header() : 헤더를 공백으로 지우되 폭은 유지
        #   - ui/tui_grid.py                  : QPainter가 그리는 세로 열 경계
        #   - 여기                            : 헤더/msg 경계
        # [v4.0.0][13] 타임스탬프 제거 — 종전 11+5+3+5+3+5 = 32자였다.
        # v3.13.0이 구분자 글리프 '│'를 공백 TUI_COLUMN_GAP(3)으로 바꿔서
        # **헤더를 찾을 문자열(" │ ")이 더 이상 존재하지 않는다.** 그래서
        # rpartition(" │ ")은 매칭에 실패하고, 헤더가 msg로 밀려 통째로 잘린다.
        # 헤더는 4컬럼 배치의 앵커이므로 이건 화면 배치 전체가 무너지는 결함이다.
        prefix_end = TUI_HEADER_CHARS + TUI_COLUMN_GAP
        if len(line) <= prefix_end:
            # 헤더만 있는 라인(MSG 없음) — 통째로 자른다
            return _truncate_tail(line, viewport_px - RIGHT_PADDING_PX, fm)
        head = line[:TUI_HEADER_CHARS]
        gap = line[TUI_HEADER_CHARS:prefix_end]
        # 예산은 헤더+구분 슬롯까지의 **실측 폭**으로 뺀다. 헤더가 앵커라
        # msg가 줄어드는 것은 괜찮고, 헤더가 잘리는 것은 안 된다.
        prefix_px = fm.horizontalAdvance(head + gap)
        msg_budget_px = viewport_px - prefix_px - RIGHT_PADDING_PX
        return head + gap + _truncate_tail(line[prefix_end:], msg_budget_px, fm)

    def _insert_clamped(self, cursor, msg, is_status, is_error, fg_color, no_wrap=False,
                        verdict=None, verbatim=False, row_ids=None, spans=None,
                        media_ref: str | None = None, line_spans=None,
                        component_id: str | None = None, mark: bool = True):
        """한 로그(다중 줄 허용)를 렌더 클램프 후 삽입. (삽입 블록 수 반환)

        append와 reflow가 공유하는 유일한 삽입 경로 — 파이프라인 중복 제거.
        no_wrap 플래그를 _flow_lines에 그대로 전달한다.
        [v3.13.0] verdict는 판정 사실이므로 삽입 경로 끝까지 전달한다.
        [verbatim] 완성 조판 블록이면 색·구조 추론을 건너뛰고 중립색으로 찍으며,
        삽입 블록에 표시를 남겨 그리드 오버레이가 건너뛰게 한다.
        [row_ids] 삽입 줄과 1:1 대응하는 행 번호 (pick 표 클릭 매핑용).
        wrap 등으로 개수가 어긋나면 무시한다.
        [line_spans] 줄별 [(텍스트, 역할)] — pick 표 선택 구간 민트용.
        lines와 1:1. 클램프 절단과 어긋나면 그 줄은 중립으로 둔다.
        """
        inserted = 0
        lines = msg.split("\n")
        li = 0
        for idx, raw in enumerate(lines):
            for f_idx, line in enumerate(_flow_lines(raw, no_wrap)):
                if idx > 0 or f_idx > 0:
                    cursor.insertBlock()
                # [B2] 원자 참조는 첫 블록에만 — 완료 줄은 단일 줄이다.
                # [S1] 진행줄 탐색 키도 함께 — surgical 갱신·reflow 동일 태그.
                if (media_ref or component_id) and inserted == 0:
                    try:
                        cursor.block().setUserData(
                            _MediaRef(media_ref, component_id))
                    except Exception:  # noqa: BLE001, S110 — 표시 실패가 렌더를 막지 않음
                        pass
                inserted += 1
                line = self._render_clamp(line)
                seg = (line_spans[li] if line_spans is not None
                       and li < len(line_spans) else None)
                li += 1
                fitted, ell = _fit_spans(seg, line) if seg is not None else (None, False)
                if fitted is not None:
                    # [U18] 줄별 구간 색 — 좌우 선택을 따로 칠한다.
                    for text, color in _spans_to_segments(fitted):
                        self._insert_text(cursor, text, color)
                    if ell:
                        self._insert_text(cursor, "…", LOG_COLOR_VALUE)
                elif verbatim:
                    # [U14] 선택행 민트 — line_spans 없는 구 경로 폴백.
                    color = (LOG_COLOR_ACCENT if line.startswith("> ")
                             else LOG_COLOR_VALUE)
                    self._insert_text(cursor, line, color)
                elif fg_color is not None and spans is None:
                    self._insert_text(cursor, line, fg_color)
                else:
                    for seg_text, color in _line_segments(
                        line, is_error, is_status, verdict, spans
                    ):
                        self._insert_text(cursor, seg_text, color)
        if verbatim and mark:
            rows = list(row_ids) if row_ids is not None else []
            self._mark_verbatim_blocks(cursor, inserted, rows or None,
                                       component_id)
        return inserted

    @staticmethod
    def _mark_verbatim_blocks(cursor, count, row_ids=None, component_id=None):
        """최근 삽입된 블록에 verbatim 표시 — 오버레이가 덕타이핑으로 읽는다."""
        try:
            ids = list(row_ids) if row_ids is not None else []
            if ids and len(ids) != int(count):
                ids = []
            # 커서(마지막 블록)부터 거슬러 올라가므로 뒤에서부터 매칭한다.
            ids = ids[::-1]
            blk = cursor.block()
            for n in range(max(0, int(count))):
                if not blk.isValid():
                    break
                blk.setUserData(_VerbatimMark(ids[n] if ids else None,
                                             component_id))
                blk = blk.previous()
        except Exception:  # noqa: BLE001, S110 — 표시 실패가 렌더를 막지 않음
            pass

    def _insert_text(self, cursor, text, color):
        """텍스트를 본문 폰트 그대로 삽입한다.

        [LAY-4b] 폴백 축소 삭제 — 행 높이는 레이아웃이 소유하므로 글리프를
        줄이지 않는다. 전량 원본 크기 (파일럿 풀사이즈 실측 승인).
        """
        fmt = QTextCharFormat()
        fmt.setFont(self.te.font())
        fmt.setForeground(QColor(color))
        cursor.insertText(text, fmt)

    def reflow(self):
        """창 폭 변경 시 전체 재렌더링 — 버퍼의 원본 로그를 새 예산으로 다시 그린다.

        상태 로그(is_status)는 연속 그룹의 마지막 것만 그려 Single-Line In-Place를
        유지한다. 진행률 라인(is_progress=True)은 모두 보존한다.

        [v3.13.0 BUG-22/23] **상태 변수를 만지지 않는다.** 리플로우는 문서를
        다시 그릴 뿐 로그를 추가/삭제하지 않는다. 그러므로 버퍼는 그대로이고
        last_log_was_status는 파생 속성이라 자동으로 옛 값을 유지한다.
        예전의 재계산/무조건 리셋은 전부 "진실을 다시 써서 어긋나게 만든" 코드였고
        그 탓에 리플로우 한 번으로 덮어쓴 상태 줄이 되살아났다(창을 조절하니
        READY와 'analyzing...'이 튀어나옴).
        """
        buf = self._buffer
        if not buf:
            return
        # [U25] 재조판은 제자리 — 스크롤 위치 보존. picker 이동·창 조절마다
        # 바닥으로 끌려내려가던 범인. 새 로그의 하단 점프는 append()가 담당.
        _sb = self.te.verticalScrollBar()
        _saved = _sb.value()
        self.te.clear()
        entries = self._collapse_status_runs(buf)
        self.last_status_block_count = 1
        self._pending_blank = bool(buf and buf[-1].get("is_separator"))

        doc = self.te.document()
        cursor = self.te.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        for idx, e in enumerate(entries):
            if idx > 0 or not doc.isEmpty():
                cursor.insertBlock()
            self._render_entry(cursor, e)

        # 바닥 여백 상시 유지
        cursor.movePosition(QTextCursor.MoveOperation.End)
        self._add_tail_padding(cursor)

        self.te.moveCursor(QTextCursor.MoveOperation.End)
        sb = self.te.verticalScrollBar()
        sb.setValue(min(_saved, sb.maximum()))

    def _collapse_status_runs(self, buf):
        """연속 상태 줄 그룹을 '마지막 것만' 남긴다 — Single-Line In-Place의 SSOT.

        [v3.13.0 BUG-22] 이 규칙을 reflow()만 갖고 있었다. 그 결과 두 표현이
        어긋났다:
          append()  → 문서에서만 상태 줄을 지운다(_remove_status_blocks)
          reflow()  → 버퍼를 통째로 다시 그리면서 '연속 중 마지막'을 남긴다
        창을 조절하면 reflow()가 발화해 버퍼 기준의 결과가 화면에 나타나고,
        이미 덮어써져消えた 'analyzing...'이 되살아났다(사용자 화면).

        [해법] 한 곳에서 계산하고 두 경로가 공유한다. 문서와 버퍼는
        언제나 같은 내용을 보여야 한다.
        """
        entries = []
        i = 0
        while i < len(buf):
            e = buf[i]
            if e.get("is_separator"):
                entries.append(e)
                i += 1
            elif e.get("is_status"):
                j = i
                while j + 1 < len(buf) and buf[j + 1].get("is_status"):
                    j += 1
                entries.append(buf[j])
                i = j + 1
            else:
                # 진행률 라인(is_progress)도 여기에 포함된다 — 전부 보존.
                entries.append(e)
                i += 1
        return entries

    def count_blocks_back_to(self, target_line: str) -> int:
        """직전 분석 결과가 차지한 전체 블록 수(뒤쪽 큐 경계 포함)를 센다.

        [BUG-17] 철회 대상은 '마지막 append의 블록 수'가 아니다. stop_analysis_anim은
        제목·[public]·포맷 3줄을 찍는데 last_status_block_count는 마지막 append의
        값(=1)이라 1줄만 철회되고 2줄이 화면에 남았다(사용자 화면: Rick Astley
        결과 중복).

        계산: 기준 라인의 위치를 찾고, 그 바로 앞의 **큐 경계(separator)**까지
        거슬러 올라간다. 그 사이의 블록 + 뒤에 붙은 separator가 철회 대상이다.
        뒤쪽 separator까지 포함하는 이유는, 분석 결과 뒤의 경계는 옛 결과와
        같은 큐에 속하므로 함께 치워야 새 'analyzing' 줄이 이전 큐 경계
        자리에 정확히 놓이기 때문이다.
        """
        entries = list(self._buffer)
        target = str(target_line).strip()
        tidx = None
        for i, entry in enumerate(entries):
            if entry.get("is_separator"):
                continue
            if str(entry.get("msg") or "").strip() == target:
                tidx = i
        if tidx is None:
            return 1
        start = tidx
        while start > 0 and not entries[start - 1].get("is_separator"):
            start -= 1
        return len(entries) - start

    def remove_last_blocks(self, count):
        """마지막 count개 블록을 흔적 없이 제거 (분석 결과 블록 철회용).

        _remove_status_blocks가 '빈 홈'을 남기는 것과 달리 블록 경계까지
        완전히 삭제한다 — '없었던 일'로 만드는 것이 목적. 문서 첫 블록
        (초기 안내문)은 항상 남긴다.
        """
        doc = self.te.document()
        if count <= 0 or doc.isEmpty():
            return
        # [v3.13.0 BUG-16] 큐 경계 개행(separator)은 철회 대상이 아니다.
        # keep_one=self._pending_blank — add_task_separator가 세운 개행은
        # "아직 소비되지 않은 큐 경계"이므로, 결과 블록 철회 중에도 살아남아야
        # 한다. 같은 URL 재분석 시 다음 'analyzing ...' 앞에 개행이 사라지는
        # 증상이 여기서 났다.
        self._strip_tail_padding(keep_one=self._pending_blank)
        count = min(count, doc.blockCount() - 1)
        if count <= 0:
            return
        cursor = self.te.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        for _ in range(count):
            cursor.movePosition(
                QTextCursor.MoveOperation.StartOfBlock,
                QTextCursor.MoveMode.KeepAnchor,
            )
            cursor.removeSelectedText()
            if not cursor.atStart():
                cursor.deletePreviousChar()
            cursor.movePosition(QTextCursor.MoveOperation.End)
        # [v3.13.0 BUG-17] 버퍼도 같은 수만큼 정리한다.
        #
        # [근본] 문서만 지우고 _buffer는 그대로 두면 두 표현이 어긋난다.
        # reflow()(창 폭 변경)는 _buffer로 문서를 통째로 재구성하므로,
        # 철회한 분석 결과가 리플로우 때 되살아난다. 화면과 버퍼는 언제나
        # 같은 내용을 보여야 한다.
        for _ in range(min(count, len(self._buffer))):
            self._buffer.pop()
        self._add_tail_padding()
        if self._buffer and self._buffer[-1].get("is_separator"):
            self._pending_blank = True

    def _strip_tail_padding(self, keep_one=False):
        """문서 끝의 여백용 빈 블록을 제거한다 (내용 블록이 마지막이 되도록).

        첫 블록은 어떤 경우에도 남긴다 — 문서 전체가 빈 블록뿐일 때는
        그 상태를 유지해야 QTextEdit '빈 문서' 판정(isEmpty)이 유효하기 때문.
        keep_one=True면 내용 블록 바로 뒤의 빈 블록 한 개는 남긴다 —
        작업 종료 시 보증된 여백(add_task_separator)이다.
        """
        doc = self.te.document()
        while doc.blockCount() > 1:
            b = doc.lastBlock()
            if b.text():
                break
            cursor = self.te.textCursor()
            cursor.movePosition(QTextCursor.MoveOperation.End)
            cursor.movePosition(
                QTextCursor.MoveOperation.StartOfBlock,
                QTextCursor.MoveMode.KeepAnchor,
            )
            cursor.removeSelectedText()
            if not cursor.atStart():
                cursor.deletePreviousChar()
        # keep_one — 마지막 내용 블록 바로 뒤 of 빈 블록 '한 개'를 보증한다.
        # (strip은 문서 앞쪽 크기와 무관하게 전부 걷으므로, 보증은 재삽입으로)
        if keep_one and not doc.isEmpty():
            b = doc.lastBlock()
            if b.text():
                cursor = self.te.textCursor()
                cursor.movePosition(QTextCursor.MoveOperation.End)
                cursor.insertBlock()

    def _add_tail_padding(self, cursor=None):
        """콘솔 바닥에 2줄 여백을 깐다 — 마지막 로그가 테두리에 붙지 않게.

        QSS padding-bottom(정적 여백)과 달리 문서 블록이라 스크롤 범위에
        포함되며, 새 로그 삽입 직전 _strip_tail_padding으로 걷어낸다.
        """
        if cursor is None:
            cursor = self.te.textCursor()
            cursor.movePosition(QTextCursor.MoveOperation.End)
        for _ in range(TAIL_PADDING_BLOCKS):
            cursor.insertBlock()

    def last_content_block_text(self):
        """바닥 여백 빈 블록을 건너뛴 마지막 내용 블록의 텍스트.

        setHtml 산출 블록은 줄구분자(U+2028)·공백 꼬리를 가질 수 있어
        toPlainText 기반 문자열과 비교 가능하도록 잘라낸다.
        """
        b = self.te.document().lastBlock()
        while b.isValid() and not b.text():
            b = b.previous()
        return b.text().rstrip("\u2028 \t") if b.isValid() else ""

TAIL_PADDING_BLOCKS = 2  # 콘솔 바닥에 상시 유지하는 여백 빈 블록 수
RIGHT_PADDING_PX = 20  # 픽셀 기반 절단 시 viewport 우측에 남기는 가독성 여백 (한글 1자 너비)
# TUI_HEADER_CHARS / TUI_COLUMN_GAP 은 파일 상단에서 정의한다(클래스보다
# 먼저 평가돼야 하므로). v3.13.0 BUG-7 참조.


def update_tree_budget(text_edit):
    """콘솔 뷰포트 폭을 글자 폭으로 나눠 트리 줄바꿈 예산을 동적 갱신한다.

    상한(100)을 두지 않는다 — 창을 가로로 늘리면 잘려 보이던 로그가
    유연하게 펼쳐진다. 초과분은 format_log_line의 '…' 절단이 처리한다.
    """
    from minint.core.diagnostics import log_emitter_service as log_emitter
    char_w = text_edit.fontMetrics().horizontalAdvance(" ")
    if char_w > 0:
        # document margin(8px × 2) + QSS 프레임 여백을 제외한 실제 텍스트 폭
        cols = (text_edit.viewport().width() - 16) // char_w
        log_emitter.TREE_TOTAL_WIDTH = max(40, int(cols))


def _truncate_tail(text, budget_px, fm):
    """msg를 **오른쪽에서** 자른다 — 앞(컬럼 앵커)은 절대 자르지 않는다.

    [방향 — 레거시가 맞다] 잘리는 것은 **끝(tail)** 이고 `…`도 **끝**에
    붙는다. 0aff1be가 "시간이 거꾸로 흐르지 않는다"는 이유로 앞자르기를
    도입했지만, 그것은 잘린 방향과 표시 위치가 어긋난 계약이었다.
      1. **컬럼 정렬**: 헤더가 고정폭이라 앞부분이 앵커다. 앞을 자르면
         STAGE/STATUS/SCOPE 열이 밀려 TuiGridOverlay의 세로줄과
         format_tree_item의 콜론 정렬이 깨진다.
      2. **F12가 원문 창고**: 잘린 오른쪽은 §12-47에 따라 F12에서 전량
         읽을 수 있다. TUI 한 줄에 다 담으려 하지 않아도 된다.
    [한계 — 명시] 로그에서 오류 원인은 줄 끝에 온다
    (`ERROR: connection refused at 10.0.0.5:5432`). 오른쪽을 자르면 그 원인은
    TUI에 안 보인다. 이건 방향을 뒤집어 고치는 게 아니라 1줄 규격의 본질적
    한계다 — 중간 생략 표기는 2줄을 요구하고, F12가 그 해법이다.

    [폭 측정] fontMetrics.horizontalAdvance로 **실제 픽셀 폭**을 잰다 —
    한글 2칸/latin 1칸이 섞여 있어 문자 수로 추론하면 짤림 위치가
    들쭉날쭉해진다.

    [v3.13.0 perf] O(N²) → O(N).
      이전 구현은 문자 1개마다 `"".join(out) + ch + "…"`로 문자열을 새로
      만들어 처음부터 다시 재었다(실측 17,884µs). 이제는 글자별 폭을 누적해
      한 번만 훑고(530µs), 힌팅 오차만큼만 뒤에서 되돌린다.
    """
    if budget_px <= 0:
        return ""
    ellipsis_px = fm.horizontalAdvance("…")
    if budget_px <= ellipsis_px:
        return "…"
    # [레거시 대비 개선] 전체가 들어가면 `…` 없이 원문을 그대로 보여준다.
    # 레거시는 매 문자마다 "지금까지 + ch + …"를 재다가 잘리면 잘린 줄에도
    # `…`를 붙였다 — 한 글자도 못 보인 빈_tail에 '잘림'을 표시한 셈이다.
    # 측정을 한 번만 하므로 평상시(대부분의 로그) 비용도 O(1)이다.
    if fm.horizontalAdvance(text) <= budget_px:
        return text

    limit = budget_px - ellipsis_px
    out, w = [], 0
    for ch in text:
        cw = fm.horizontalAdvance(ch)
        if w + cw > limit:
            break
        out.append(ch)
        w += cw
    # [가법 보정] 글자별 폭의 합이 실제 advance와 정확히 같지 않다(힌팅).
    # 실측: 합 567px vs 실제 574px. 초과분만 뒤에서 되돌린다 — 보통 0~2회.
    while out and fm.horizontalAdvance("".join(out) + "…") > budget_px:
        out.pop()
    result = "".join(out)
    return result + "…" if result else "…"


def _dim_hex(hex_color: str, factor: float = 0.5) -> str:
    """동일 hue 톤다운 — 배경 쪽으로 factor만큼 당긴다.

    미체크행 비활성화용. 새 역할 상수를 늘리는 대신 `_dim` 접미사로
    일반화한다. factor 0.5: 흰색→#7B7C7D 가독 유지.
    """
    from minint.ui.theme import BG_CONSOLE

    def _ch(h: str) -> int:
        return int(h, 16)

    r, g, b = _ch(hex_color[1:3]), _ch(hex_color[3:5]), _ch(hex_color[5:7])
    br, bg, bb = _ch(BG_CONSOLE[1:3]), _ch(BG_CONSOLE[3:5]), _ch(BG_CONSOLE[5:7])
    m = lambda c, base: round(base + (c - base) * factor)
    return f"#{m(r, br):02x}{m(g, bg):02x}{m(b, bb):02x}"


def _role_color(role: str) -> str:
    """spans 역할 → 색 매핑 단일 진실 (B5, E4 확장 + 2026-10-09 태그).

    렌더는 의미를 추론하지 않는다 — 역할별 매핑만 투영한다.
    E4 카드 역할: `accent`(불릿·해상도) · `dim`(코덱·BR) · `subtle`(상태).
    `*_dim` 접미사는 동일 hue 톤다운 (미체크행 비활성화용).
    """
    _ROLE_COLORS = {
        "value": LOG_COLOR_VALUE,
        "info": LOG_COLOR_INFO,
        "format_id": LOG_COLOR_FORMAT_ID,
        "check": LOG_COLOR_CHECK,
        "accent": LOG_COLOR_CARD_ACCENT,
        "lead": LOG_COLOR_CARD_LEAD,
        "res": LOG_COLOR_CARD_RES,
        "kind_list": LOG_COLOR_KIND_LIST,
        "dim": LOG_COLOR_CARD_DIM,
        "subtle": LOG_COLOR_CARD_SUBTLE,
        "kind_shorts": LOG_COLOR_KIND_SHORTS,
        "kind_live": LOG_COLOR_KIND_LIVE,
        "kind_streamed": LOG_COLOR_KIND_STREAMED,
        "kind_playlist": LOG_COLOR_KIND_PLAYLIST,
        # [A-1] 오디오 전용 모드 — RES 슬롯 한정 (흰 본문 인접 금지).
        "kind_audioonly": LOG_COLOR_KIND_AUDIOONLY,
        "pick_sel": LOG_COLOR_ACCENT,
        "bar_filled": LOG_COLOR_BAR_FILLED,
        "bar_head": LOG_COLOR_BAR_HEAD,
        "bar_empty": LOG_COLOR_BAR_EMPTY,
        # [2026-10-09] TUI 태그 브랜드 역할 — 태그 토큰에만.
        "tag_youtube": LOG_COLOR_TAG_YOUTUBE,
        "tag_chzzk": LOG_COLOR_TAG_CHZZK,
        "tag_twitch": LOG_COLOR_TAG_TWITCH,
        "tag_tiktok": LOG_COLOR_TAG_TIKTOK,
        "tag_naver": LOG_COLOR_TAG_NAVER,
        "tag_soop": LOG_COLOR_TAG_SOOP,
        "tag_bili": LOG_COLOR_TAG_BILI,
        # [2026-10-09] spans 경로 에러 리매핑용 — msg부는 빨강으로.
        "error": LOG_COLOR_ERROR,
        "warn": LOG_COLOR_WARN,
    }
    if role.endswith("_dim"):
        base = _ROLE_COLORS.get(role[:-4])
        if base is not None:
            return _dim_hex(base)
    return _ROLE_COLORS.get(role, LOG_COLOR_VALUE)


def _spans_to_segments(spans):
    """발행 시점 확정 토큰 → 색 매핑 (B5, E4 확장).

    렌더는 의미를 추론하지 않는다 — 역할별 매핑만 투영한다.
    E4 카드 역할: `accent`(불릿·해상도) · `dim`(코덱·BR) · `subtle`(상태).
    `*_dim` 접미사는 동일 hue 톤다운 (미체크행 비활성화용).
    """
    return [(text, _role_color(role)) for text, role in spans if text]


def _fit_spans(seg, line):
    """spans를 클램프된 줄에 맞춘다 — returns (spans|None, ellipsis?).

    [왜 필요한가] 줄별 spans는 발행 시점 전체 폭으로 조판되지만,
    `_render_clamp`가 뷰포트 예산에서 꼬리를 `…`로 자를 수 있다.
    그대로 두면 줄과 어긋나 색이 통째로 틀어지므로, 보이는 만큼만
    잘라낸다. 끝내 맞지 않으면 None (중립 폴백).
    """
    joined = "".join(t for t, _r in seg)
    if joined == line:
        return seg, False
    if line.endswith("…") and joined.startswith(line[:-1]):
        keep = len(line) - 1
        out, n = [], 0
        for text, role in seg:
            if n + len(text) <= keep:
                out.append((text, role))
                n += len(text)
            else:
                if n < keep:
                    out.append((text[:keep - n], role))
                break
        return out, True
    return None, False


def _line_segments(line, is_error, is_status=False, verdict=None, spans=None):
    """간결 로그 한 줄의 색 위계 — 구조는 딤, 값은 화이트, 상태만 액센트.

    [2026-10-09] spans가 있으면 태그 역할은 유지하고 나머지를 verdict로 덮는다 —
    에러줄도 브랜드 태그는 살리고 msg만 빨강으로 (어디서 났는지 즉시 식별).
    복구줄(degraded/rebuild)은 전행 주황이 덮어쓴다.
    """
    v = verdict or {}
    err = bool(is_error or v.get("is_error") or v.get("blocking"))
    if spans is not None:
        if err:
            out = []
            for text, role in spans:
                if not text:
                    continue
                if str(role).startswith("tag_"):
                    out.append((text, _role_color(role)))
                else:
                    out.append((text, LOG_COLOR_ERROR))
            return out
        if v.get("degraded") or v.get("rebuild"):
            return [(line, LOG_COLOR_WARN)]
        return _spans_to_segments(spans)
    # [v3.13.0] 컬럼 라인 판정을 " │ " → 헤더 고정폭으로 바꿨다(BUG-7).
    # '│'를 공백으로 치환하면서 그 문자열이 사라졌기 때문이다. 헤더는
    # TUI_HEADER_CHARS(21) 폭이라 길이만으로 판정할 수 있다.
    if len(line) > TUI_HEADER_CHARS:
        # [B5] 스펙 줄 ID 강조는 spans 매핑(위 분기)이 소유한다. spans 없이
        # 여기 오면 문자열을 뜯지 않고 중립색으로 둔다(§12-48).
        return _log_line_segments(line, verdict)
    if is_status:
        return [(line, LOG_COLOR_INFO)]
    # [R4] `[v]` 분기 삭제 — 발행자 0건 (grep 실측). 죽은 색 규칙이
    # 새 `[v...` 문자열을 잘못 칠하던 여지를 제거한다.
    if line.startswith(("[+]", "[~]")):
        return [(line, LOG_COLOR_INFO)]
    # [v3.13.0] '✔ ' 규칙 제거 — ✔ 이모지는 Apple Color Emoji로 폴백해
    # 12px TUI 폰트에서 검정으로 뭉개져 보였고(사용자 보고), 이모지가
    # 유발하는 행 높이 부풀림(BUG-7)의 원인 중 하나였다. 발행 측에서 제거.
    if line[:2] in (" ├", " └"):
        head, sep, tail = line.partition(": ")
        if sep:
            return [(head + sep, LOG_COLOR_STRUCT), (tail, LOG_COLOR_VALUE)]
        return [(line[:2], LOG_COLOR_STRUCT), (line[2:], LOG_COLOR_VALUE)]
    if line[:2] in (" │", "  "):
        # 줄기/들여쓰기 2칸만 딤 — 나머지는 전부 값(화이트)
        return [(line[:2], LOG_COLOR_STRUCT), (line[2:], LOG_COLOR_VALUE)]
    return [(line, LOG_COLOR_VALUE)]


def _log_line_segments(line, verdict=None):
    """컬럼 로그 라인의 색상 — 전면 화이트 롤백 (에러/경고만 유지).

    [v3.13.0] **판정은 verdict(발행 플래그)만 본다. 문자열 폴백 제거.**
    종전엔 `status == "FAIL"` / `in ("WARN","ABORT")`를 여기서 파싱했는데,
    그건 완성된 출력 문자열에서 판정을 되읽는 것이라 §12-48이 금지한
    패턴이다 — 표기를 조금만 바꿔도 색이 조용히 틀어진다.

    [_status_field() 삭제] STATUS 슬롯([8:13])을 잘라 태그를 읽던 함수가
    함께 제거됐다. 그 슬롯 자체는 계약이다 — TuiGridOverlay가 그 x좌표에
    세로줄을 그리고 _render_clamp()가 21자로 헤더를 자른다. **위치 계약은
    남기고, 거기서 값을 읽어 판정하던 것만 없앴다.**

    [verdict가 None인 경우] 판정 정보가 이 지점에 오기 전(경량 문자열 경로)
    이다. 그때는 **중립 색으로 두고 태그 문자열로 색을 추정하지 않는다.**
    추정은 "표기가 곧 사실"이라는 가정이고, 바로 그 가정 때문에 F12에
    `build needed`와 `Environment ready`가 연달아 찍혔다.
    """
    v = verdict or {}
    tag = v.get("tag")
    tag_color = _role_color(tag) if tag else LOG_COLOR_VALUE
    head, rest = line[:TUI_HEADER_CHARS], line[TUI_HEADER_CHARS:]
    if v.get("is_error") or v.get("blocking"):
        # [2026-10-09] 에러줄도 브랜드 태그는 유지, msg만 빨강.
        return [(head, tag_color), (rest, LOG_COLOR_ERROR)]
    if v.get("degraded") or v.get("rebuild"):
        return [(line, LOG_COLOR_WARN)]

    # [A-F5] 바 글리프 스캔 폐지 — 바 줄은 spans(bar_*)로 온다.
    # spans 없으면 중립색 (파일명 글리프 오착색 원천 차단).
    if tag:
        return [(head, tag_color), (rest, LOG_COLOR_VALUE)]
    return [(line, LOG_COLOR_VALUE)]
