### tui_grid.py - TUI 격자 오버레이 (v3.13.0 BUG-7 근본 해결)
"""텍스트 글리프로는 그릴 수 없는 TUI 격자를 QPainter로 직접 렌더링한다.

[왜 이것이 근본인가]
TUI 표의 세로줄(│)을 유니코드 글리프로 그리면 두 가지 문제가 함께 발생한다.

1. **행 높이 균열** — 한 줄에 이모지/한글/CJK가 섞이면 Qt가 시스템 폰트로
   폴백하고, 그 폰트의 ascent가 커서 **그 줄만** 블록 높이가 부풀어난다
   (실측 14px → 20px). '│'는 baseline에 붙는 글리프라 그 줄만 6px 밀려
   내려가며 세로줄 기둥에 균열이 생긴다.

2. **열 위치 어긋남** — 폴백 폰트의 advance 폭이 달라 열 너비가 흔들린다.

[왜 다른 해법이 안 되는가 — 모두 실측으로 검증됨]
- 폰트 교체(Cascadia/Menlo/Monaco/SF Mono/Andale): **전부 무효**.
  폴백 대상(Apple Color Emoji·Apple SD Gothic)은 기본 폰트와 무관하게 같고,
  그 결과가 동일했다. 14/20/20/15/21px.
- QTextBlockFormat.setLineHeight(Single/Fixed/Minimum/Proportional):
  포맷은 저장되지만(lineHeight=14.0) QTextDocumentLayout이 레이아웃 단계에서
  행 높이를 재계산해 **전부 무효**.
- QSS `line-height` / `-qt-line-height` / `-qt-line-height-type`: **전부 무효**.
  Qt CSS가 해당 속성을 지원하지 않는다.

[해법]
행 높이를 고치는 게 아니라, **글리프를 포기하고 선을 직접 그린다.**
QPainter.drawLine()은 폰트·DPI·폴백과 무관하게 정수 픽셀 선을 보장한다.
텍스트는 원문 그대로 두고 격자만 덧그리는 오버레이이므로 **정보 손실이 없다**.

[확장성]
지금은 세로줄만 그린다. `_paint_*` 분기를 추가하면 가로줄·박스·프로그레스
트랙도 같은 계층에서 그릴 수 있다(글리프 한계가 없는 유일한 경로).
"""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPen

from minint.ui import theme


class TuiGridOverlay:
    """QTextEdit 위에 TUI 격자를 덧그리는 오버레이.

    QTextEdit 자체를 상속하지 않고, viewport의 paintEvent 이후에 동작한다.
    (상속하면 Qt 내부 paint 순서에 개입해야 해 불안정하다)

    [좌표 규약] 모든 좌표는 viewport(visible rect) 기준. 문서 좌표가 아니라
    실제로 보이는 스크롤 오프셋을 반영한 값이어야 한다.
    """

    # 세로줄은 텍스트의 '│'가 있을 열에만 그린다. 열 인덱스는
    # "STAGE │ STATUS │ SCOPE │ MSG" 포맷에서 고정이다.
    #   0        1        2        3
    #   STAGE    │ STATUS │ SCOPE  │ MSG
    # [v4.0.0][13] 타임스탬프가 제거되어 첫 컬럼이 0번 문자에서 시작한다.
    def __init__(self, text_edit, column_count=3, color=None):
        self.te = text_edit
        self.column_count = column_count
        # [v4.0.0][13] 격자 색은 theme 상수를 따른다 (리터럴 금지).
        #
        # [왜 상수 참조인가] 종전 여기와 VerboseGridOverlay에 각각 리터럴이
        # 박혀 있어 **한쪽만 고쳐지는 결함**이 실제로 발생했다. TUI는 밝은
        # #e8eaed인데 F12만 어두운 #5f6a72로 남아 "선이 얇다"는 보고가 왔다.
        # 두 곳이 같은 상수를 보게 하면 한쪽만 빠지는 일이 구조적으로 막힌다.
        #
        # [왜 이 값인가] 어두운 딤 그레이는 검은 배경에서 흐려 잘 보이지
        # 않았다(사용자 피드백). 명도 234 대 104로 2.24배 차이가 난다.
        self.color = color or QColor(theme.LOG_COLOR_VALUE)
        self._buffer = None

    def compute_column_x(self):
        """세로줄이 그려질 viewport x 좌표 목록을 계산한다.

        [설계] 열 x는 **고정폭 문자 폭**으로 계산한다. 폴백 폰트가 있어도
        헤더 부분([시각] STAGE STATUS SCOPE)은 전부 ASCII라 모든 폰트에서
        폭이 동일하다. 그래서 어떤 글리프가 뒤에 오든 열은 절대 어긋나지 않는다.
        """
        fm = self.te.fontMetrics()
        viewport_px = self.te.viewport().width()
        if viewport_px <= 0:
            return []

        # 문서 마진 반영한 텍스트 시작 x
        start_x = float(self.te.document().documentMargin())

        char_w = fm.horizontalAdvance(" ")
        if char_w <= 0:
            return []

        # [v3.13.0 BUG-7] 열 위치 = 구분 슬롯('   ' 3칸)의 **가운데**.
        #
        #   idx 0-4   STAGE  (5)
        #   idx 5-7   "   "  ← 슬롯 1, 선은 idx 6
        #   idx 8-12  STATUS (5)
        #   idx 13-15 "   "  ← 슬롯 2, 선은 idx 14
        #   idx 16-20 SCOPE  (5)
        #   idx 21-23 "   "  ← 슬롯 3, 선은 idx 22
        #   idx 24+   MSG
        # 헤더가 전부 ASCII라 뒤에 어떤 글리프가 오든 이 경계는 고정이다.
        # [v4.0.0][13] 타임스탬프 제거 — 시작 인덱스가 11 → 0 이다.
        xs = []
        idx = 0
        for _ in range(self.column_count):
            idx += 5          # STAGE / STATUS / SCOPE 5폭
            idx += 1          # 슬롯 가운데 글자로 이동 (3칸 슬롯의 2번째)
            xs.append(int(start_x + idx * char_w + char_w // 2))
            idx += 2          # 슬롯 나머지 2칸
        return [x for x in xs if 0 <= x < viewport_px]

    def content_row_ranges(self):
        """텍스트가 있는 블록의 viewport y 구간 목록을 반환한다.

        [설계] 선은 **로그가 실제로 찍힌 줄에만** 그린다. 개행(빈 블록)과
        tail padding 구간에는 선이 없어야 TUI 표가 '한 묶음'으로 읽힌다.
        그래서 뷰포트 전체 높이가 아니라 각 블록의 실제 경계를 쓴다.

        [주의] 블록 높이는 폰트 폴백에 따라 달라진다(이모지 줄 20px 등).
        이 구간을 그대로 쓰면 그 줄에서만 선이 두껍거나 위치가 어긋나 보일
        수 있으므로, **아래 인접 블록의 시작 y**를 현재 블록의 끝으로 삼아
        줄 사이 빈틈 없이 이어지게 한다(선 사이 구멍 방지).
        """
        doc = self.te.document()
        if doc.isEmpty():
            return []

        viewport_top = 0
        viewport_bottom = self.te.viewport().height()

        # 첫 보이는 블록 — Qt 버전에 따라 firstVisibleBlock()가 없을 수 있어
        # cursorForPosition(0,0)에서 역으로 찾는다(호환 경로).
        block = self._first_visible_block()
        if block is None or not block.isValid():
            return []

        # 블록별 (top, bottom) 수집
        #
        # [좌표계 — 왜 레이아웃 + 스크롤바로 계산하는가]
        # 이 PySide6 빌드에는 QTextEdit.blockBoundingRect() / firstVisibleBlock()
        # / contentOffset()가 **전부 없다**(실측 hasattr=False).
        # cursorRect()는 있으나 **현재 화면에 보이는 줄만** rect를 반환해
        # 블록 경계를 안정적으로 순회할 수 없다(실측: 전 블록 y=4 동일).
        # 그래서 documentLayout().blockBoundingRect()로 **문서 좌표**를 얻고
        # 세로 스크롤바 값으로 뷰포트 좌표로 옮긴다. contentOffset() 부재
        # 우회로 scrollbar().value()는 언제나 존재하고 문서 y - 스크롤 값이
        # 정확히 viewport y다(가로 스크롤은 항상 꺼져 있음).
        layout = self.te.document().documentLayout()
        scroll_y = self.te.verticalScrollBar().value()

        rects = []
        cur = block
        while cur.isValid():
            r = layout.blockBoundingRect(cur)
            top = r.top() - scroll_y
            bottom = r.bottom() - scroll_y
            if top > viewport_bottom:
                break
            rects.append((top, bottom))
            cur = cur.next()

        if not rects:
            return []

        # 텍스트가 있는 블록만 선을 그린다 — 개행/빈 블록은 제외.
        # [verbatim 블록 제외] 완성 조판(포맷 선택 표 등)에는 선을 덧그리지 않는다.
        # 발행자가 조판을 끝낸 텍스트를 렌더러가 다시 해석하는 것을 금지 (제9원칙).
        ranges = []
        cur = block
        for i, (top, bottom) in enumerate(rects):
            if cur.text().strip() and not getattr(cur.userData(), "verbatim", False):
                # 다음 블록의 top을 현재 블록의 bottom으로 써서 구멍을 없앤다.
                end = rects[i + 1][0] if i + 1 < len(rects) else bottom
                lo = max(top, viewport_top)
                hi = min(max(end, bottom), viewport_bottom)
                if hi > lo:
                    ranges.append((lo, hi))
            cur = cur.next()
        return ranges

    def _first_visible_block(self):
        """뷰포트 상단에 보이는 첫 블록을 반환한다.

        QTextEdit.firstVisibleBlock()는 Qt 빌드에 따라 없을 수 있다
        (PySide6 6.x 일부). cursorForPosition(0, 0)에서 블록을 얻는
        호환 경로를 사용한다. 수직 스크롤은 항상 바닥이므로 문서
        마지막 블록부터 위로 훑어 보이는 구간만 판정한다.
        """
        te = self.te
        getter = getattr(te, "firstVisibleBlock", None)
        if callable(getter):
            try:
                b = getter()
                if b.isValid():
                    return b
            except (AttributeError, TypeError):
                pass

        # 폴백: cursorForPosition 사용
        try:
            c = te.cursorForPosition(te.viewport().rect().topLeft())
            b = c.block()
            if b.isValid():
                return b
        except (AttributeError, TypeError):
            pass

        # 최후 폴백: 문서 첫 블록부터
        return te.document().begin()

    def paint(self, painter):
        """viewport 좌표계에 격자를 덧그린다.

        [왜 오프스크린 버퍼를 쓰는가] 위젯에 직접 QPainter를 쓰면 Qt가
        프레임 제시 전에 버퍼를 flush해 그림이 사라진다(실측: grab 시 0픽셀).
        오프스크린 QImage에 그린 뒤 drawImage로 덮는 방식은 Qt가 문서화한
        persistently한 장식 그리기 패턴이다.
        """
        xs = self.compute_column_x()
        ranges = self.content_row_ranges()
        if not xs or not ranges:
            return
        vw, vh = self.te.viewport().width(), self.te.viewport().height()
        if vw <= 0 or vh <= 0:
            return

        if (
            self._buffer is None
            or self._buffer.width() != vw
            or self._buffer.height() != vh
        ):
            self._buffer = QImage(vw, vh, QImage.Format.Format_ARGB32_Premultiplied)
        self._buffer.fill(Qt.GlobalColor.transparent)

        p = QPainter(self._buffer)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        pen = QPen(self.color)
        pen.setWidth(1)
        pen.setCosmetic(True)   # DPI와 무관하게 항상 1px
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for x in xs:
            for lo, hi in ranges:
                p.drawLine(x, lo, x, hi)
        p.end()

        p2 = QPainter(self.te.viewport())
        p2.drawImage(0, 0, self._buffer)
        p2.end()


class VerboseGridOverlay(TuiGridOverlay):
    """[v4.0.0 Plan 11] VerboseLogWindow (F12) 3칼럼 2선 정수 픽셀 그리드 오버레이.

    레이아웃 명세 (문자 슬롯 기준):
      - Col 1: [HH:MM:SS] LAYER (0~15)
      - Slot 1: '   ' 3칸 (16~18) -> Line 1 x좌표: idx 17
      - Col 2: MODULE (19~31, 13자 고정)
      - Slot 2: '   ' 3칸 (32~34) -> Line 2 x좌표: idx 33
      - Col 3: MSG / Detail (35+)
    """

    def __init__(self, text_edit, color=None):
        # [v4.0.0][13] 색을 넘기지 않는다 — 부모가 theme.LOG_COLOR_VALUE를 쓴다.
        # 종전 여기서 #5f6a72(딤 그레이)를 기본값으로 박아 TUI와 2.24배 밝기
        # 차이가 났고, 그 결과 F12 선이 "얇다"고 보였다. 두 표는 같은 톤이어야 한다.
        super().__init__(text_edit, column_count=2, color=color)

    def compute_column_x(self):
        fm = self.te.fontMetrics()
        viewport_px = self.te.viewport().width()
        if viewport_px <= 0:
            return []

        scroll_x = self.te.horizontalScrollBar().value()
        start_x = float(self.te.document().documentMargin()) - scroll_x
        char_w = fm.horizontalAdvance(" ")
        if char_w <= 0:
            return []

        # Line 1: Slot 1의 가운데 (idx 17)
        # Line 2: Slot 2의 가운데 (idx 33)
        col_slots = [17, 33]
        xs = [int(start_x + idx * char_w + char_w // 2) for idx in col_slots]
        return [x for x in xs if 0 <= x < viewport_px]

