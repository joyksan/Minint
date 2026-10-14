"""log_row_view — 가상화 행 모델 + delegate (Y-2, 미배선).

QTextDocument(저장소+뷰 겸임)의 대체재. 행 데이터(Row, Y-1)와
뷰포트 렌더를 분리한다 — 보이는 행만 delegate가 그리고,
클릭·존재 판정은 블록 스캔이 아니라 모델 인덱스로 한다.
"""
from __future__ import annotations

from PySide6.QtCore import QAbstractListModel, QModelIndex, QObject, Qt
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import QStyledItemDelegate, QStyleOptionViewItem

from minint.foundation.diagnostics.log_event import TUI_COLUMN_WIDTH
from minint.ui.log_rows import Row
from minint.ui.theme import TUI_ROW_H, get_tui_font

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
            for text, color in row.spans or ((row.text, "#e8eaed"),):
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

    def _on_inserted(self, _parent, _first, _last) -> None:
        try:
            sb = self._view.verticalScrollBar()
            if sb.value() + 2 >= sb.maximum():
                self._view.scrollToBottom()
        except Exception:  # noqa: BLE001, S110 — 스크롤 실패 무시
            pass
