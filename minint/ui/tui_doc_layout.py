### tui_doc_layout.py - TUI 행 기하 소유 레이아웃 (골격, 미배선)
"""QTextDocument의 행 위치를 앱 정책으로 강제하는 문서 레이아웃.

[원칙 §12] stock QTextDocumentLayout은 폴백 run의 ascent/descent를 행 높이에
반영한다 (FixedHeight 4경로 사망 실측). 이 레이아웃이 행 geometry의 단일 출처가
되고, overlay·hitTest는 여기서 산출한 값만 소비한다 (자체 직산식 금지).

[상태 LAY-1a] 껍데기만 — 앱에 배선하지 않아 동작 변화가 없다.
draw/hitTest 본 구현은 LAY-1b/1c.
"""
from PySide6.QtCore import QObject, QPointF, QRectF, QSizeF, Qt
from PySide6.QtGui import (
    QAbstractTextDocumentLayout,
    QPainter,
    QTextBlock,
    QTextDocument,
)


class TuiTextDocumentLayout(QAbstractTextDocumentLayout):
    """행 `y = row * row_height` 강제 레이아웃 (골격).

    [매핑 API] geometry 단일 출처 — overlay(LAY-3)와 hitTest(LAY-1c)는
    이 셋만 호출한다. 내부는 blockNumber를 써도 되나, 호출부는
    blockNumber를 직접 다루지 않는다 (§12.4).
    """

    def __init__(self, doc: QTextDocument, row_height: float,
                 parent: QObject | None = None) -> None:
        super().__init__(doc if parent is None else parent)
        self._row_height = float(row_height)

    # ── geometry 단일 출처 API ──────────────────────────────

    def row_rect(self, row: int) -> QRectF:
        """visual row의 문서 좌표 rect."""
        raise NotImplementedError

    def row_at(self, y: float) -> int | None:
        """문서 y가 속한 visual row. 범위 밖이면 None."""
        raise NotImplementedError

    def block_for_row(self, row: int) -> QTextBlock | None:
        """visual row에 매핑된 text block. 없으면 None."""
        raise NotImplementedError

    # ── QAbstractTextDocumentLayout 오버라이드 ───────────────

    def blockBoundingRect(self, block: QTextBlock) -> QRectF:
        raise NotImplementedError

    def documentSize(self) -> QSizeF:
        raise NotImplementedError

    def draw(self, painter: QPainter,
             context: QAbstractTextDocumentLayout.PaintContext) -> None:
        raise NotImplementedError

    def hitTest(self, point: QPointF,
                accuracy: Qt.HitTestAccuracy) -> int:
        raise NotImplementedError

    def pageCount(self) -> int:
        raise NotImplementedError

    def documentChanged(self, from_: int, charsRemoved: int, charsAdded: int) -> None:
        raise NotImplementedError
