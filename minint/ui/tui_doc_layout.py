### tui_doc_layout.py - TUI 행 기하 소유 레이아웃 (LAY-1b: draw)
"""QTextDocument의 행 위치를 앱 정책으로 강제하는 문서 레이아웃.

[원칙 §12] stock QTextDocumentLayout은 폴백 run의 ascent/descent를 행 높이에
반영한다 (FixedHeight 4경로 사망 실측). 이 레이아웃이 행 geometry의 단일 출처가
되고, overlay·hitTest는 여기서 산출한 값만 소비한다 (자체 직산식 금지).

[상태 LAY-1b] draw + geometry 구현. hitTest는 LAY-1c. 앱 미배선.
"""
from PySide6.QtCore import QPointF, QRectF, QSizeF, Qt
from PySide6.QtGui import (
    QAbstractTextDocumentLayout,
    QPainter,
    QTextBlock,
    QTextDocument,
    QTextFrame,
    QTextLayout,
    QTextLine,
    QTextOption,
)


class TuiTextDocumentLayout(QAbstractTextDocumentLayout):
    """행 `y = row * row_height` 강제 레이아웃.

    [매핑 API] geometry 단일 출처 — overlay(LAY-3)와 hitTest(LAY-1c)는
    이 셋만 호출한다. 내부는 blockNumber를 써도 되나, 호출부는
    blockNumber를 직접 다루지 않는다 (§12.4).

    [현 전제] 1 text block = 1 visual row. 다중 매핑은 LAY-3 이후 (§12.4).
    """

    def __init__(self, doc: QTextDocument, row_height: float,
                 width_provider=None) -> None:
        # [생성자] 문서를 C++ 생성자에 넘긴다 — QAbstractTextDocumentLayout(doc).
        # 부모 QObject로 넘기면 document()가 null로 남아 blockWithMarkerAt 등
        # 기반 헬퍼가 null 문서에서 firstBlock()을 밟아 hover 즉시 사망 (lldb 실측).
        # [소유권] 생성자가 문서를 부모로 삼아 C++가 소유한다. Python 래퍼는
        # 배선처가 보관해 GC를 막는다 (console._row_layout, weakref 폭 제공자).
        super().__init__(doc)
        self._doc = doc
        self._last_size = QSizeF(0, 0)
        self._row_height = float(row_height)
        # NoWrap 문서는 textWidth가 0이다 (실측). 폭은 배선처가 준다.
        self._width_provider = width_provider

    # ── geometry 단일 출처 API ──────────────────────────────

    def _content_width(self) -> float:
        """줄 바꿈 폭 — textWidth → 페이지 폭 → 배선처 제공(viewport) 순."""
        doc = self._doc
        w = doc.textWidth()
        if w > 0:
            return w
        w = doc.pageSize().width()
        if w > 0:
            return w
        if self._width_provider is not None:
            try:
                return max(0.0, float(self._width_provider()))
            except Exception:  # noqa: BLE001, S110 — 폭 조회 실패는 0으로
                pass
        return 0.0

    def row_rect(self, row: int) -> QRectF:
        """visual row의 문서 좌표 rect."""
        return QRectF(0.0, row * self._row_height,
                      self._content_width(), self._row_height)

    def row_at(self, y: float) -> int | None:
        """문서 y가 속한 visual row. 범위 밖이면 None."""
        if y < 0 or self._row_height <= 0:
            return None
        row = int(y // self._row_height)
        if row >= self._doc.blockCount():
            return None
        return row

    def block_for_row(self, row: int) -> QTextBlock | None:
        """visual row에 매핑된 text block. 없으면 None."""
        if row < 0:
            return None
        block = self._doc.findBlockByNumber(row)
        return block if block.isValid() else None

    # ── QAbstractTextDocumentLayout 오버라이드 ───────────────

    def blockBoundingRect(self, block: QTextBlock) -> QRectF:
        return self.row_rect(block.blockNumber())

    def frameBoundingRect(self, frame: QTextFrame) -> QRectF:
        """프레임 소속 블록들의 행 범위 rect.

        [왜 필요한가] 드래그 선택·moveCursor(End) 경로가 프레임 rect를 요구한다.
        미구현이면 NotImplementedError가 blockBoundingRect 연쇄 호출을 타고
        SystemError 재귀 폭포가 된다 (실측 F12).
        우리 문서에 자식 프레임은 없으나 루트 외 범용으로 둔다.
        """
        doc = self._doc
        if doc is None or doc.isEmpty():
            return QRectF()
        first = doc.findBlock(frame.firstPosition())
        last = doc.findBlock(frame.lastPosition())
        if not first.isValid() or not last.isValid():
            return QRectF()
        top = first.blockNumber() * self._row_height
        bottom = (last.blockNumber() + 1) * self._row_height
        return QRectF(0.0, top, self._content_width(), bottom - top)

    def documentSize(self) -> QSizeF:
        return QSizeF(self._content_width(),
                      self._doc.blockCount() * self._row_height)

    def _layout_lines(self, block: QTextBlock, force: bool = False) -> None:
        """블록 줄 조판 — draw·hitTest·C++ 소비자(cursor rect 등) 공통 경로.

        [왜 eager인가] C++ 측은 줄이 조판돼 있다고 가정하고 QTextLine을 직접
        만진다. draw 때만 조판하면 첫 paint 전 mouseMove 등에서 미조판 줄을
        밟아 기동 40% 세그폴트 (파일럿 5회 중 2회 실측).

        [NoWrap 불변식 — 2026-10-10 실측] 블록 줄은 항상 정확히 1줄이다.
        창을 줄이는 드래그 중 viewport 폭이 줄면 QTextLayout이 같은 블록에
        2줄 이상을 만들고, draw()가 후속 줄을 아래로 이어 그리면서 다음 행의
        TAG 영역과 겹쳐 글리프가 깨졌다(리사이즈 겹글리프 실측).
        넘침분은 위젯 끝 클립 + reflow가 담당하므로(E-3 렌더 절단 삭제),
        여기서 줄을 나누면 기하 계약(1 block = 1 row)이 깨진다.
        """
        layout = block.layout()
        # [NoWrap 강제] QTextEdit(NoWrap) 설정은 커스텀 레이아웃의 수동
        # createLine 루프에 적용되지 않는다 — 폭이 줄면 줄이 나뉜다.
        # 블록의 textOption에 NoWrap을 박아 줄 나눔 자체를 막는다.
        try:
            opt = layout.textOption()
            if opt.wrapMode() != QTextOption.WrapMode.NoWrap:
                opt.setWrapMode(QTextOption.WrapMode.NoWrap)
                layout.setTextOption(opt)
                force = True
        except Exception:  # noqa: BLE001, S110 — 옵션 실패는 기존 경로 유지
            pass
        if layout.lineCount() > 0 and not force:
            return
        layout.clearLayout()
        layout.beginLayout()
        line = layout.createLine()
        line_width = max(0.0, self._content_width() - self._doc.documentMargin())
        while line.isValid():
            line.setLineWidth(line_width)
            line.setPosition(QPointF(0.0, 0.0))
            line = layout.createLine()
        layout.endLayout()

    def draw(self, painter: QPainter,
             context: QAbstractTextDocumentLayout.PaintContext) -> None:
        """각 블록을 고정 row y에 그린다. shaping은 QTextLayout에 위임.

        [선택] context.selections(문서 절대 좌표)를 블록 상대 FormatRange로
        바꿔 넘긴다 — 빠뜨리면 텍스트 선택이 안 보인다 (LAY-2 계약).
        [단일 줄] 블록당 첫 줄만 그린다. _layout_lines의 NoWrap으로
        항상 1줄이지만, 명시적 줄구분자(U+2028) 포함 텍스트 등 예외적
        후속 줄이 다음 행을 덮쓰는 것을 원천 차단한다(겹글리프 방어).
        넘침분은 위젯 끝에서 클립된다(E-3) — 초과분은 발행점 캡(E-1)의 몫이다.
        """
        doc = self._doc
        if doc is None or doc.isEmpty():
            return
        margin = doc.documentMargin()
        block = doc.begin()
        row = 0
        while block.isValid():
            y = row * self._row_height
            layout = block.layout()
            self._layout_lines(block)
            # [수직 중앙] 글리프를 행 중앙에 놓는다 — 상단 배치면 행 호흡이
            # 아래 여백으로 보여 격자셀이 어긋나 보인다. 행보다 키 큰 줄은
            # 상단 배치(아래로 오버플로, 클리핑 없음).
            first_h = layout.lineAt(0).height() if layout.lineCount() > 0 else 0.0
            y_off = max(0.0, (self._row_height - first_h) / 2.0)
            if layout.lineCount() > 0:
                # [순서] 조판 세션을 끝내고 그린다.
                # layout 세션 중에 draw를 호출하면 세그폴트 (offscreen 실측).
                layout.draw(painter, QPointF(margin, y + y_off),
                            self._ranges_for_block(block, context),
                            context.clip if context.clip.isValid() else QRectF())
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
        doc = self._doc
        if doc is None or doc.isEmpty():
            return -1
        row = self.row_at(point.y())
        if row is None:
            return -1
        block = self.block_for_row(row)
        if block is None:
            return -1
        layout = block.layout()
        self._layout_lines(block)
        line = layout.lineAt(0)
        if not line.isValid():
            return block.position()
        x = point.x() - doc.documentMargin()
        if accuracy == Qt.HitTestAccuracy.ExactHit:
            cpos = QTextLine.CursorPosition.CursorOnCharacter
        else:
            cpos = QTextLine.CursorPosition.CursorBetweenCharacters
        return block.position() + line.xToCursor(x, cpos)

    def pageCount(self) -> int:
        return 1

    def documentChanged(self, from_: int, charsRemoved: int, charsAdded: int) -> None:
        # [eager 조판] 바뀐 범위 블록의 줄을 여기서 조판한다. C++ 소비자가
        # 미조판 줄을 밟으면 터진다 (기동 40% 사망). draw·hitTest는 재사용만.
        # [repaint 예약] 바뀐 블록은 updateBlock, 삭제가 있으면 전체 update를
        # 발행한다. 안 보내면 repaint 자체가 예약되지 않아 버퍼만 자라고 화면이
        # 멈춘다 — 클릭·Alt+Tab 강제 repaint 때만 살아나는 증상 (실측).
        # [스크롤바] 크기 신호를 안 보내면 QTextEdit 스크롤 최대값이 고착된다
        # (U25/U26 회귀 실측). 줄 조판은 안 해도 크기 통지는 한다.
        doc = self._doc
        if charsRemoved > 0 or charsAdded > 0:
            try:
                first = doc.findBlock(from_)
                last = doc.findBlock(max(0, from_ + charsAdded - 1))
                last_no = last.blockNumber() if last.isValid() else -1
                blk = first
                while blk.isValid():
                    self._layout_lines(blk, force=True)
                    try:
                        self.updateBlock.emit(blk)
                    except Exception:  # noqa: BLE001, S110 — 예약 실패 무시
                        pass
                    if blk.blockNumber() >= last_no:
                        break
                    blk = blk.next()
            except Exception:  # noqa: BLE001, S110 — 조판 실패가 편집을 막지 않음
                pass
            if charsRemoved > 0:
                try:
                    self.update.emit()
                except Exception:  # noqa: BLE001, S110 — 예약 실패 무시
                    pass
        size = self.documentSize()
        if size != self._last_size:
            self._last_size = size
            self.documentSizeChanged.emit(size)
