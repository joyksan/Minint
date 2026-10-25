"""log_row_view — 가상화 행 모델 + delegate (Y-2, 미배선).

QTextDocument(저장소+뷰 겸임)의 대체재. 행 데이터(Row, Y-1)와
뷰포트 렌더를 분리한다 — 보이는 행만 delegate가 그리고,
클릭·존재 판정은 블록 스캔이 아니라 모델 인덱스로 한다.
"""
from __future__ import annotations

from PySide6.QtCore import QAbstractListModel, QModelIndex, QObject, Qt, Signal
from PySide6.QtCore import QPoint as _QPoint
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import QListView, QStyledItemDelegate, QStyleOptionViewItem

from minint.foundation.diagnostics.log_event import TUI_COLUMN_WIDTH
from minint.ui.log_rows import Row
from minint.ui.theme import LOG_COLOR_VALUE, TUI_ROW_H, get_tui_font

ROW_ROLE = Qt.ItemDataRole.UserRole + 1


class LogRowModel(QAbstractListModel):
    """append-only 행 저장소 (+component 제자리 교체)."""

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._rows: list[Row] = []

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        """Qt override 규약 — camelCase 유지."""
        return 0 if parent.isValid() else len(self._rows)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or not (0 <= index.row() < len(self._rows)):
            return None
        if role in (Qt.ItemDataRole.DisplayRole, ROW_ROLE):
            return self._rows[index.row()]
        return None

    def append_rows(self, rows: list[Row]) -> None:
        if not rows:
            return
        first = len(self._rows)
        self.beginInsertRows(QModelIndex(), first, first + len(rows) - 1)
        self._rows.extend(rows)
        self.endInsertRows()

    def insert_rows(self, pos: int, rows: list[Row]) -> bool:
        """중간 삽입 — pick 앵커 (뷰 동기화)."""
        if not rows or not (0 <= pos <= len(self._rows)):
            return False
        self.beginInsertRows(QModelIndex(), pos, pos + len(rows) - 1)
        self._rows[pos:pos] = rows
        self.endInsertRows()
        return True

    def update_row(self, index: int, row: Row) -> bool:
        """제자리 교체 — 진행 틱 (surgical, reflow 없음)."""
        if not (0 <= index < len(self._rows)):
            return False
        self._rows[index] = row
        top = self.index(index, 0)
        self.dataChanged.emit(top, top, [ROW_ROLE])
        return True

    def row_index_of(self, component_id: str | None) -> int | None:
        """component 첫 행 인덱스 — `_progress_lines` 대체 (키 기반)."""
        if not component_id:
            return None
        for i, r in enumerate(self._rows):
            if r.component_id == component_id:
                return i
        return None

    def live_row_index_of(self, component_id: str | None) -> int | None:
        """살아있는(`live`) component의 첫 행 — frozen(detach) 부활 금지.

        [왜 리스트를 직접 훑나] `data(index(i, 0))`는 행마다 QModelIndex를
        만들고 Python `data()`를 왕복한다. 4,000행 실측 5.62ms/call →
        리스트 직접 순회 0.14ms/call. 진행틱이 매번 부르는 경로다(§66).
        """
        if not component_id:
            return None
        for i, row in enumerate(self._rows):
            if row.component_id == component_id and row.live:
                return i
        return None

    def last_row_index_of(self, component_id: str | None) -> int | None:
        """component 마지막 행 인덱스 — 재입양은 최신 세대를 깨운다."""
        if not component_id:
            return None
        for i in range(len(self._rows) - 1, -1, -1):
            if self._rows[i].component_id == component_id:
                return i
        return None

    def group_bounds(self, index: int) -> tuple[int, int]:
        """index가 속한 엔트리 그룹의 (start, count) — 같은 `group`은 연속."""
        if not (0 <= index < len(self._rows)):
            return (0, 0)
        g = self._rows[index].group
        start = index
        while start > 0 and self._rows[start - 1].group == g:
            start -= 1
        end = index + 1
        while end < len(self._rows) and self._rows[end].group == g:
            end += 1
        return (start, end - start)

    def group_count(self) -> int:
        """링에 남은 엔트리 수 — 구 `len(_buffer)`."""
        return len({r.group for r in self._rows})

    def group_runs(self) -> list[tuple[int, int]]:
        """엔트리 그룹별 (start, count) — 앞에서 뒤로."""
        runs: list[tuple[int, int]] = []
        i = 0
        n = len(self._rows)
        while i < n:
            g = self._rows[i].group
            j = i + 1
            while j < n and self._rows[j].group == g:
                j += 1
            runs.append((i, j - i))
            i = j
        return runs

    def snapshot(self) -> list[Row]:
        """행 스냅샷 — 테스트·진단용 읽기 전용 복사."""
        return list(self._rows)

    def remove_rows_at(self, pos: int, count: int) -> bool:
        if count <= 0 or not (0 <= pos < len(self._rows)):
            return False
        last = min(pos + count, len(self._rows)) - 1
        self.beginRemoveRows(QModelIndex(), pos, last)
        del self._rows[pos:last + 1]
        self.endRemoveRows()
        return True


class RowDelegate(QStyledItemDelegate):
    """행 그리기 — spans 확정色만 칠한다 (판정 제로)."""

    def __init__(self, parent: QObject | None = None,
                 font: QFont | None = None) -> None:
        super().__init__(parent)
        self._font = font or get_tui_font()

    def sizeHint(self, option: QStyleOptionViewItem, index: QModelIndex):
        from PySide6.QtCore import QSize

        return QSize(option.rect.width(), int(TUI_ROW_H))

    def paint(self, painter: QPainter, option: QStyleOptionViewItem,
              index: QModelIndex) -> None:
        row = index.data(ROW_ROLE)
        if not isinstance(row, Row):
            return super().paint(painter, option, index)
        painter.save()
        try:
            painter.setFont(self._font)
            fm = painter.fontMetrics()
            x = option.rect.x()
            y = option.rect.y() + fm.ascent()
            for text, color in row.spans or ((row.text, LOG_COLOR_VALUE),):
                if not text:
                    continue
                try:
                    painter.setPen(QColor(str(color)))
                except Exception:  # noqa: BLE001, S110 — 색 실패 시 기존 펜
                    pass
                painter.drawText(x, y, text)
                try:
                    x += fm.horizontalAdvance(text)
                except Exception:  # noqa: BLE001, S110 — 폭 실패 시 겹침 감수
                    pass
        finally:
            painter.restore()


def vline_xs(char_w: float, viewport_width: int, margin: float,
             column_count: int = 3) -> list[int]:
    """격자 세로줄 x — TAG 9폭 + 슬롯 가운데 (compute_column_x 동치)."""
    if char_w <= 0 or viewport_width <= 0:
        return []
    xs = []
    idx = 0
    for _ in range(column_count):
        idx += TUI_COLUMN_WIDTH
        idx += 1
        xs.append(int(margin + idx * char_w + char_w // 2))
        idx += 2
    return [x for x in xs if 0 <= x < viewport_width]


def content_ranges(geom: list[tuple[float, float, Row]]) -> list[tuple[float, float]]:
    """텍스트 있는 비verbatim 행의 y 구간 — 빈 줄·표는 제외, 인접 chaining."""
    ranges = []
    for i, (top, bottom, row) in enumerate(geom):
        if not row.text.strip() or row.verbatim:
            continue
        end = geom[i + 1][0] if i + 1 < len(geom) else bottom
        lo, hi = max(top, 0.0), max(end, bottom)
        if hi > lo:
            ranges.append((lo, hi))
    return ranges


def match_picker_run(rows: list[Row], want: list) -> list[int]:
    """verbatim run 인덱스 — row_id 완전일치, 꼬리 절단은 prefix 허용."""
    if not want:
        return []
    n = len(rows)
    i = 0
    while i < n:
        if not rows[i].verbatim:
            i += 1
            continue
        j = i
        while j < n and rows[j].verbatim:
            j += 1
        got = [r.row_id for r in rows[i:j]]
        if got == want or (got and len(got) <= len(want)
                           and want[:len(got)] == got):
            return list(range(i, j))
        i = j if j > i else i + 1
    return []


def rows_text(rows: list[Row]) -> str:
    """복사 — 행 텍스트 결합."""
    return "\n".join(r.text for r in rows)


class StickyFollower(QObject):
    """스티키 바텀 — 바닥에 있을 때만 새 행을 따라간다."""

    def __init__(self, view, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._view = view
        model = view.model()
        if model is not None:
            try:
                model.rowsInserted.connect(self._on_inserted)
            except Exception:  # noqa: BLE001, S110 — 연결 실패 시 미추적
                pass

    def _on_inserted(self, _parent, first: int, last: int) -> None:
        try:
            from minint.ui.theme import TUI_ROW_H

            sb = self._view.verticalScrollBar()
            # 삽입 전 바닥이었는지 — 새 행 높이만큼 되감아 판정한다.
            added = max(0, last - first + 1) * TUI_ROW_H
            if sb.value() + 2 + added >= sb.maximum():
                # 동기 레이아웃 후 이동 — processEvents 펌핑은 중첩
                # delivery(틱→시드 역전)를 유발하므로 금지.
                try:
                    self._view.executeDelayedItemsLayout()
                except Exception:  # noqa: BLE001, S110 — 미지원 시 생략
                    pass
                self._view.scrollToBottom()
        except Exception:  # noqa: BLE001, S110 — 스크롤 실패 무시
            pass


class LogListView(QListView):
    """가상화 TUI 뷰포트 — 보이는 행만 delegate가 그린다.

    핸들러 계약은 GridTextEdit과 동일 좌표(pos) 계약 — win 콜백 교체 없음.
    pick press/release 동일행, 호버 커서, media_ref 클릭, Ctrl+C 복사.
    """

    log_clicked = Signal(object)  # 클릭 행 media_ref (E-5c 경로)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.pick_click_handler = None
        self.task_click_handler = None
        self.task_hover_handler = None
        self.pick_entry_mode = False
        self.picker_row_ids: list | None = None
        self._pick_press: tuple[int, int] | None = None
        self.setMouseTracking(True)
        self.setUniformItemSizes(True)
        # [Y-2c4] 픽셀 스크롤 — 기본 행 단위(ScrollPerItem)는 maximum이
        # 행 개수라 핀고정·스티키 산술이 깨진다. QTextEdit과 동일 의미.
        self.setVerticalScrollMode(
            self.ScrollMode.ScrollPerPixel)
        from PySide6.QtWidgets import QFrame as _QF

        self.setFrameStyle(_QF.Shape.NoFrame)
        self.setSelectionMode(
            self.SelectionMode.ExtendedSelection)
        try:
            self.setFont(get_tui_font())
        except Exception:  # noqa: BLE001, S110 — 폰트 실패 시 기본
            pass

    def _row_at(self, pos):
        """viewport pos → (index, Row) — 무효면 (None, None)."""
        try:
            idx = self.indexAt(pos)
            if not idx.isValid():
                return None, None
            row = idx.data(ROW_ROLE)
            if not isinstance(row, Row):
                return None, None
            return idx.row(), row
        except Exception:  # noqa: BLE001 — 조회 실패는 빈곳 취급
            return None, None

    def _col_at(self, row: Row, x: int) -> int:
        from minint.ui.row_interact import col_at_px

        try:
            return col_at_px(row.text, self.fontMetrics(), float(x))
        except Exception:  # noqa: BLE001 — 측정 실패 시 0열
            return 0

    def _pick_row_at(self, pos):
        """viewport 좌표의 pick 행 번호 — 데이터행 아니면 None."""
        _i, row = self._row_at(pos)
        if row is None or not row.verbatim or row.row_id is None:
            return None
        return row.row_id

    def mousePressEvent(self, event) -> None:
        try:
            from PySide6.QtWidgets import QToolTip

            QToolTip.hideText()
        except Exception:  # noqa: BLE001, S110 — 숨기기 실패 무시
            pass
        if event.button() == Qt.MouseButton.LeftButton:
            task_handler = getattr(self, "task_click_handler", None)
            if task_handler is not None:
                try:
                    if task_handler(event.pos()):
                        event.accept()
                        return
                except Exception:  # noqa: BLE001, S110 — 막지 않음
                    pass
            handler = getattr(self, "pick_click_handler", None)
            if handler is not None:
                try:
                    if self._pick_row_at(event.pos()) is not None:
                        i, _r = self._row_at(event.pos())
                        self._pick_press = (i, 0)
                        super().mousePressEvent(event)
                        event.accept()
                        return
                    if handler(event.pos()):
                        event.accept()
                        return
                except Exception:  # noqa: BLE001, S110 — 막지 않음
                    pass
            super().mousePressEvent(event)
            _i, row = self._row_at(event.pos())
            if row is not None and getattr(row, "media_ref", None):
                try:
                    self.log_clicked.emit(row.media_ref)
                except Exception:  # noqa: BLE001, S110 — 발행 실패 무시
                    pass
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        super().mouseMoveEvent(event)
        try:
            if getattr(self, "pick_click_handler", None) is not None:
                if event.buttons() != Qt.MouseButton.NoButton:
                    return
                ri = self._pick_row_at(event.pos())
                if ri is not None:
                    from minint.ui.row_interact import pick_hover_pointer

                    _i, row = self._row_at(event.pos())
                    col = self._col_at(row, event.pos().x()) if row else 0
                    if pick_hover_pointer(
                            ri, col, bool(getattr(self, "pick_entry_mode", False))):
                        self.viewport().setCursor(Qt.CursorShape.PointingHandCursor)
                    else:
                        self.viewport().unsetCursor()
                    return
            hover = getattr(self, "task_hover_handler", None)
            if hover is None or event.buttons() != Qt.MouseButton.NoButton:
                self.viewport().unsetCursor()
                return
            try:
                in_zone = bool(hover(event.pos()))
            except Exception:  # noqa: BLE001 — 호버 실패는 기본 커서
                in_zone = False
            self.viewport().setCursor(
                Qt.CursorShape.PointingHandCursor if in_zone
                else Qt.CursorShape.ArrowCursor)
        except Exception:  # noqa: BLE001, S110 — 호버 실패가 렌더를 막지 않음
            pass

    def mouseReleaseEvent(self, event) -> None:
        press = getattr(self, "_pick_press", None)
        self._pick_press = None
        handler = getattr(self, "pick_click_handler", None)
        if (event.button() == Qt.MouseButton.LeftButton and handler is not None
                and press is not None):
            try:
                i, _r = self._row_at(event.pos())
                if i is not None and i == press[0]:
                    super().mouseReleaseEvent(event)
                    try:
                        if handler(event.pos()):
                            event.accept()
                            return
                    except Exception:  # noqa: BLE001, S110 — 토글 실패 무시
                        pass
                    return
            except Exception:  # noqa: BLE001, S110 — 판정 실패 무시
                pass
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event) -> None:
        try:
            if (event.modifiers() & Qt.KeyboardModifier.ControlModifier
                    and event.key() == Qt.Key.Key_C):
                sel = [i for i in self.selectedIndexes() if i.isValid()]
                if not sel:
                    cur = self.currentIndex()
                    sel = [cur] if cur.isValid() else []
                if sel:
                    from PySide6.QtWidgets import QApplication

                    rows = [s.data(ROW_ROLE) for s in sorted(sel, key=lambda x: x.row())]
                    QApplication.clipboard().setText(rows_text(
                        [r for r in rows if isinstance(r, Row)]))
                    event.accept()
                    return
        except Exception:  # noqa: BLE001, S110 — 복사 실패 무시
            pass
        super().keyPressEvent(event)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        try:
            self._paint_grid()
        except Exception:  # noqa: BLE001, S110 — 격자 실패가 본문을 막지 않음
            pass

    def _paint_grid(self) -> None:
        from PySide6.QtGui import QPainter as _P

        from minint.ui.theme import LOG_COLOR_VALUE as _grid_color

        model = self.model()
        if model is None:
            return
        vh = self.viewport().height()
        vw = self.viewport().width()
        try:
            cw = float(self.fontMetrics().horizontalAdvance(" "))
        except Exception:  # noqa: BLE001 — 측정 실패 시 중단
            return
        if cw <= 0:
            return
        p = _P(self.viewport())
        try:
            p.setPen(QColor(_grid_color))
            xs = vline_xs(cw, vw, 0.0, 1)
            # 보이는 행만 (전체 스캔 금지).
            top_idx = self.indexAt(_QPoint(0, 0))
            bot_idx = self.indexAt(_QPoint(0, max(0, vh - 1)))
            r0 = top_idx.row() if top_idx.isValid() else 0
            r1 = bot_idx.row() if bot_idx.isValid() else model.rowCount() - 1
            vis: dict[int, Row] = {}
            geom = []
            for r in range(max(0, r0), min(model.rowCount(), r1 + 1)):
                idx = model.index(r, 0)
                rect = self.visualRect(idx)
                row = idx.data(ROW_ROLE)
                if isinstance(row, Row):
                    vis[r] = row
                    geom.append((float(rect.top()), float(rect.bottom()), row))
            for x in xs:
                for lo, hi in content_ranges(geom):
                    p.drawLine(int(x), int(lo), int(x), int(hi))
            # picker hrule — run 첫 행 아래.
            want = getattr(self, "picker_row_ids", None)
            if want:
                keys = sorted(vis)
                hit = match_picker_run([vis[k] for k in keys], list(want))
                if hit:
                    rect = self.visualRect(model.index(keys[hit[0]], 0))
                    p.drawLine(0, int(rect.bottom()), vw, int(rect.bottom()))
        finally:
            p.end()
