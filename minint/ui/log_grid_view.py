"""log_grid_view — 격자 콘솔 위젯 (W-15).

GridTextEdit 단일 소유. 콘솔 버퍼·렌더와 무관한 QWidget 계층이다.
"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QTextEdit

from minint.ui.log_render import _MediaRef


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
