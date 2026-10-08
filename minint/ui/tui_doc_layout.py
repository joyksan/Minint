### tui_doc_layout.py - TUI 행 기하 소유 레이아웃 (LAY-1b: draw)
"""QTextDocument의 행 위치를 앱 정책으로 강제하는 문서 레이아웃.

[원칙 §12] stock QTextDocumentLayout은 폴백 run의 ascent/descent를 행 높이에
반영한다 (FixedHeight 4경로 사망 실측). 이 레이아웃이 행 geometry의 단일 출처가
되고, overlay·hitTest는 여기서 산출한 값만 소비한다 (자체 직산식 금지).

[상태 LAY-1b] draw + geometry 구현. hitTest는 LAY-1c. 앱 미배선.
"""
from PySide6.QtCore import QObject, QPointF, QRectF, QSizeF, Qt
from PySide6.QtGui import (
    QAbstractTextDocumentLayout,
    QPainter,
    QTextBlock,
    QTextDocument,
    QTextLayout,
    QTextLine,
)


class TuiTextDocumentLayout(QAbstractTextDocumentLayout):
    """행 `y = row * row_height` 강제 레이아웃.

    [매핑 API] geometry 단일 출처 — overlay(LAY-3)와 hitTest(LAY-1c)는
    이 셋만 호출한다. 내부는 blockNumber를 써도 되나, 호출부는
    blockNumber를 직접 다루지 않는다 (§12.4).

    [현 전제] 1 text block = 1 visual row. 다중 매핑은 LAY-3 이후 (§12.4).
    """

    def __init__(self, doc: QTextDocument, row_height: float,
                 parent: QObject | None = None) -> None:
        super().__init__(doc if parent is None else parent)
        self._row_height = float(row_height)

    # ── geometry 단일 출처 API ──────────────────────────────

    def _content_width(self) -> float:
        """줄 바꿈 폭 — 문서 textWidth, 없으면 페이지 폭, 없으면 클립 불가."""
        doc = self.document()
        w = doc.textWidth()
        if w > 0:
            return w
        w = doc.pageSize().width()
        return w if w > 0 else 0.0

    def row_rect(self, row: int) -> QRectF:
        """visual row의 문서 좌표 rect."""
        return QRectF(0.0, row * self._row_height,
                      self._content_width(), self._row_height)

    def row_at(self, y: float) -> int | None:
        """문서 y가 속한 visual row. 범위 밖이면 None."""
        if y < 0 or self._row_height <= 0:
            return None
        row = int(y // self._row_height)
        if row >= self.document().blockCount():
            return None
        return row

    def block_for_row(self, row: int) -> QTextBlock | None:
        """visual row에 매핑된 text block. 없으면 None."""
        if row < 0:
            return None
        block = self.document().findBlockByNumber(row)
        return block if block.isValid() else None

    # ── QAbstractTextDocumentLayout 오버라이드 ───────────────

    def blockBoundingRect(self, block: QTextBlock) -> QRectF:
        return self.row_rect(block.blockNumber())

    def documentSize(self) -> QSizeF:
        return QSizeF(self._content_width(),
                      self.document().blockCount() * self._row_height)

    def draw(self, painter: QPainter,
             context: QAbstractTextDocumentLayout.PaintContext) -> None:
        """각 블록을 고정 row y에 그린다. shaping은 QTextLayout에 위임.

        [선택] context.selections(문서 절대 좌표)를 블록 상대 FormatRange로
        바꿔 넘긴다 — 빠뜨리면 텍스트 선택이 안 보인다 (LAY-2 계약).
        [wrap] 줄이 폭을 넘기면 후속 줄을 아래로 이어 그린다 (내용 손실 금지).
        NoWrap 전제라 LAY-1에서는 1줄이 정상.
        """
        doc = self.document()
        if doc is None or doc.isEmpty():
            return
        margin = doc.documentMargin()
        width = self._content_width()
        line_width = max(0.0, width - margin)
        block = doc.begin()
        row = 0
        while block.isValid():
            y = row * self._row_height
            layout = block.layout()
            # [순서] 조판(begin→create→end)을 먼저 끝내고 그린다.
            # layout 세션 중에 draw를 호출하면 세그폴트 (offscreen 실측).
            layout.beginLayout()
            lines = []
            line = layout.createLine()
            while line.isValid():
                line.setLineWidth(line_width)
                line.setPosition(QPointF(0.0, 0.0))
                lines.append(line)
                line = layout.createLine()
            layout.endLayout()
            y_off = 0.0
            for ln in lines:
                layout.draw(painter, QPointF(margin, y + y_off),
                            self._ranges_for_block(block, context),
                            context.clip if context.clip.isValid() else QRectF())
                y_off += ln.height()
            block = block.next()
            row += 1

    @staticmethod
    def _ranges_for_block(block: QTextBlock,
                          context: QAbstractTextDocumentLayout.PaintContext,
                          ) -> list:
        """문서 절대 선택 구간 → 블록 상대 FormatRange."""
        ranges = []
        bpos = block.position()
        bend = bpos + block.length()
        for sel in context.selections:
            s = sel.cursor.selectionStart()
            e = sel.cursor.selectionEnd()
            if e <= bpos or s >= bend or e <= s:
                continue
            r = QTextLayout.FormatRange()
            r.start = max(s, bpos) - bpos
            r.length = min(e, bend) - max(s, bpos)
            r.format = sel.format
            ranges.append(r)
        return ranges

    def hitTest(self, point: QPointF,
                accuracy: Qt.HitTestAccuracy) -> int:
        """문서 좌표 → 문자 위치. row 역매핑은 매핑 API 경유 (blockNumber 직결 금지).

        [줄 미조판 대비] draw 전에 hitTest가 먼저 올 수 있어 줄이 없으면
        여기서 조판한다 (그리기는 세션 밖 — LAY-1b 교훈).
        범위 밖·빈 문서는 -1.
        """
        doc = self.document()
        if doc is None or doc.isEmpty():
            return -1
        row = self.row_at(point.y())
        if row is None:
            return -1
        block = self.block_for_row(row)
        if block is None:
            return -1
        layout = block.layout()
        if layout.lineCount() == 0:
            layout.beginLayout()
            line = layout.createLine()
            while line.isValid():
                line.setLineWidth(max(0.0, self._content_width()
                                      - doc.documentMargin()))
                line.setPosition(QPointF(0.0, 0.0))
                line = layout.createLine()
            layout.endLayout()
        line = layout.lineAt(0)
        if not line.isValid():
            return block.position()
        x = point.x() - doc.documentMargin()
        if accuracy == Qt.HitTestAccuracy.ExactHit:
            cpos = QTextLine.CursorPosition.OnCharacters
        else:
            cpos = QTextLine.CursorPosition.CursorBetweenCharacters
        return block.position() + line.xToCursor(x, cpos)

    def pageCount(self) -> int:
        return 1

    def documentChanged(self, from_: int, charsRemoved: int, charsAdded: int) -> None:
        # [LAY-1] 줄 조판은 draw 시점에 한다 — 캐시 최적화는 LAY-3 이후.
        pass
