"""CustomComboBox — TUI 스타일 규격을 강제하는 커스텀 드롭다운 콤보박스 위젯.

[P3-18] 드롭다운 목록 양식을 클래스에서 강제한다:
- 좌측 여백이 넉넉 (텍스트가 왼쪽 끝에 붙지 않는다)
- 모서리가 각지게 (둥근 테두리 금지)
- 열린 목록의 폭 = 닫힌 박스 폭
- 선택 표시 = 청록 1px 테두리 박스 (배경색 아님)
- 항목 간격이 넉넉 (테두리 상자가 들어갈 자리)
"""
from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter
from PySide6.QtWidgets import (
    QComboBox,
    QListView,
    QStyle,
    QStyledItemDelegate,
    QWidget,
)

from minint.ui import theme

# [B8/A-F9] 힌트 역할 — 이름·힌트 합성 문자열의 매번 분할 대신 모델에 보관.
HintRole = Qt.ItemDataRole.UserRole + 1
# [플랫폼 태그 역할] 행별 지원 플랫폼 — 없으면 양쪽 전부(비디오 목록 등).
PlatformRole = Qt.ItemDataRole.UserRole + 2

#: 오디오 옵션별 지원 플랫폼 — CHZZK은 mp3에만 (사용자 확정).
#: m4a/webm/mkv 오디오는 YOUTUBE 경로 전용이다.
AUDIO_PLATFORMS = {
    "mp3": ("YOUTUBE", "CHZZK"),
    "mkv": ("YOUTUBE", "CHZZK"),
    "m4a": ("YOUTUBE",),
    "webm": ("YOUTUBE",),
}
#: 비디오 옵션별 지원 플랫폼 — webm은 치지직 불가 (H.264 비표준).
VIDEO_PLATFORMS = {
    "mkv": ("YOUTUBE", "CHZZK"),
    "mp4": ("YOUTUBE", "CHZZK"),
    "webm": ("YOUTUBE",),
}

# ── 컨테이너 선택지 (P3-17) ───────────────────────────────────────────────
CONTAINER_OPTIONS = (
    ("mkv", "mkv   ·  Full codec support (Master archive)"),
    ("mp4", "mp4   ·  Standard video (No VP9/Opus support)"),
    ("webm", "webm  ·  Streaming format (Web native)"),
)

# ── 오디오 전용 컨테이너 선택지 (6번, A-5 사용자 지정 순서) ─────────────
# audio_only on이면 설정 UI가 이 목록으로 갈아낀다. 값은 실제 확장자다.
# 순서: mkv → mp3 → mp4a → webm (사용자 지정, 음질순 아님).
# webm은 썸네일 미지원이라 맨 아래 + 못박기. 표시 head "mp4a"의 값은 "m4a"
# (산출물 확장자·PP 매핑 기준 — 표시만 사용자 어휘).
AUDIO_CONTAINER_OPTIONS = (
    ("mkv", "mkv   ·  Original audio (Master archive)"),
    ("mp3", "mp3   ·  Universal play (Re-encoded)"),
    ("m4a", "mp4a  ·  Apple / Modern device standard"),
    ("webm", "webm  ·  Web optimized audio (No thumbnail)"),
)


class _FixedWidthComboView(QListView):
    """드롭다운 목록의 폭을 **항상 고정**한다 — Qt가 내용 폭으로 넓히는 것을 막는다.

    [왜 이게 유일한 해법인가 — 실측 2026-09-30, 3차례 실패 후 확정]
    Qt의 `QComboBoxPrivateContainer`(popup)는 띄울 때 폭을
    `view.sizeHintForColumn(0)`(= **텍스트 길이**)로 다시 계산한다.
    따라서 sizeHintForColumn을 오버라이드하여 고정 폭을 반환한다.
    """

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._force_width = 0

    def set_force_width(self, width: int) -> None:
        self._force_width = max(0, int(width))
        self.setMinimumWidth(self._force_width)
        self.setMaximumWidth(self._force_width)
        self.updateGeometry()

    def sizeHintForColumn(self, column: int) -> int:
        """[핵심] Qt popup 폭 계산의 유일한 입력 — 여기서 고정한다."""
        if self._force_width:
            return self._force_width
        return super().sizeHintForColumn(column)


class CustomComboBox(QComboBox):
    """표준 QComboBox 기반 콤보 — addItem(text, userData, icon) 계약 유지."""

    # ── 목록(드롭다운) 양식 상수 ──
    _ITEM_ROW_H = 30  # 행 높이 (px) — 테두리 상자 여백 확보
    _ITEM_LEFT_PAD = 12  # 좌측 여백 (px) — 닫힌 콤보의 padding(12px)과 일치
    _ITEM_NUDGE_X = 1  # 텍스트 좌우 미세 보정 (px)
    _ITEM_NUDGE_Y = 1  # 텍스트 상하 미세 보정 (px)
    _POPUP_FRAME = 2  # Qt popup 컨테이너 좌우 프레임 합 (px)
    _ACCENT = theme.ACCENT  # 선택 상자 테두리 (테마 단일 출처)
    _HINT_COLOR = theme.LOG_COLOR_VALUE  # 설명 텍스트 (테마 단일 출처)
    _DIM_HINT_SEP = "  ·  "  # 이름과 설명 사이 구분자

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        # 1) 드롭다운 뷰를 고정폭 뷰로 교체
        self._list_view = _FixedWidthComboView(self)
        self.setView(self._list_view)
        # 2) 1줄 그리기 delegate 장착
        self._delegate = _TuiComboDelegate(self)
        self.setItemDelegate(self._delegate)
        # 3) 닫힌 박스 라벨 교체용 오버라이드 문자열
        self._display_override: str | None = None
        self._popup_active = False
        # [플랫폼 태그] 컨테이너 콤보만 True — 행 우측 끝 브랜드 칩.
        self.show_platform_tags = False

    def set_display_override(self, text: str | None) -> None:
        """닫힌 콤보박스에 표시할 텍스트를 강제한다 (예: 'Sub: None')."""
        self._display_override = text
        self.update()

    def popup_is_open(self) -> bool:
        """드롭다운 팝업이 현재 열려 있는지 여부."""
        return self._popup_active

    def showPopup(self) -> None:
        self._popup_active = True
        # 닫힌 상태의 폭에 맞춰 드롭다운 폭 고정
        if self._list_view is not None:
            self._list_view.set_force_width(self.width() + self._POPUP_FRAME)
        super().showPopup()
        self._adjust_popup_geometry()

    def hidePopup(self) -> None:
        self._popup_active = False
        super().hidePopup()
        self.update()

    def _fit_view(self, width: int, height: int) -> None:
        """뷰의 크기와 위치를 강제 조정."""
        if self._list_view is not None:
            self._list_view.setFixedSize(width, height)
            self._list_view.move(0, 0)

    def _adjust_popup_geometry(self) -> None:
        """Qt popup 컨테이너의 위치와 크기를 픽셀 단위로 정밀 보정."""
        popup = self.findChild(QWidget, "QComboBoxPrivateContainer")
        if popup is None or popup is self or not popup.isVisible():
            return

        row_h = self._list_view.sizeHintForRow(0) or self._ITEM_ROW_H
        content_h = row_h * max(1, self.count())

        # [1] 폭 = 콤보 폭 + popup 좌우 1px
        want = self.width() + self._POPUP_FRAME
        if popup.width() > want:
            popup.setFixedWidth(want)
            popup.move(
                self.mapToGlobal(QPoint(0, 0)).x() - self._POPUP_FRAME, popup.y()
            )
        else:
            popup.move(self.mapToGlobal(QPoint(0, 0)).x(), popup.y())

        # [2] 높이 = 항목 수만큼
        popup.setFixedHeight(content_h)
        popup.resize(popup.width(), content_h)

        # [3] view 배치
        self._fit_view(popup.width(), content_h)


def _split_head_hint(text: str, hint: str | None, sep: str) -> tuple:
    """드롭다운 행을 (head, matched, tail)로 나눈다.

    [중복 렌더 방지] DisplayRole 전문(`head · tail`) + HintRole 꼬리를
    그대로 이으면 `head · tail · tail` 이중 표기가 된다 (2026-10-10 실측).
    hint가 있으면 DisplayRole 꼬리를 걷어내고 head만 돌려준다.
    """
    text = str(text or "")
    hint = str(hint or "")
    if hint:
        suffix = sep + hint
        if text.endswith(suffix):
            return text[:-len(suffix)], True, hint
        return text, True, hint
    return (*text.partition(sep),)


#: 콤보 칩 전용 태그 (C3) — 로그 브랜드와 분리 소유 (테마 단일 출처).
_COMBO_MARKS = (
    ("YOUTUBE", theme.LOG_COLOR_TAG_YOUTUBE),
    ("CHZZK", theme.LOG_COLOR_TAG_CHZZK),
)


def platform_tag_marks(platforms=None) -> tuple:
    """플랫폼 브랜드 칩 — (텍스트, 색) 순서 고정.

    [C3] 콤보 전용 태그 — 로그 브랜드(theme.LOG_COLOR_TAG_*)와 분리 소유.
    사이트별 파서 증가 시 여기만 확장한다. 초기값은 톤다운 브랜드와 동일.
    컨테이너 드롭다운 7종(비디오3·오디오4) 우측 정렬용.
    `platforms`가 주어지면 해당 플랫폼만 (순서 유지), 없으면 양쪽 전부.
    """
    all_marks = _COMBO_MARKS
    if not platforms:
        return all_marks
    want = {str(p or "").upper() for p in platforms}
    return tuple((t, c) for t, c in all_marks if t in want)


class _TuiComboDelegate(QStyledItemDelegate):
    """드롭다운 항목 1줄을 그린다 — 여백 · 선택 상자 · 보조 설명."""

    def __init__(self, combo) -> None:
        super().__init__(combo)
        self._combo = combo
        self._item_font = theme.get_tui_font(10)
        # [플랫폼 태그] 기본보다 작게 — 우측 정렬 칩용.
        # 서브픽셀 AA 금지 (그레이스케일) — 빨강(R 서브픽셀만)과 민트(G+B)가
        # ClearType 프린지로 어긋나 보이는 실측. 픽셀 베이스라인은 원래 일치.
        self._tag_font = QFont(self._item_font)
        self._tag_font.setPointSize(max(7, self._item_font.pointSize() - 2))
        try:
            self._tag_font.setStyleStrategy(QFont.StyleStrategy.NoSubpixelAntialiasing)
        except Exception:  # noqa: BLE001, S110 — 미지원 Qt는 기본 AA 유지
            logger.debug("noqa: BLE001, S110 — 미지원 Qt는 기본 AA 유지", exc_info=True)
            pass

    def _const(self, name: str, default):
        return getattr(self._combo, name, default)

    def sizeHint(self, option, index) -> QSize:
        return QSize(self._const("_ITEM_LEFT_PAD", 12) * 2, self._const("_ITEM_ROW_H", 30))

    def paint(self, painter: QPainter, option, index) -> None:
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        text = index.data(Qt.ItemDataRole.DisplayRole) or ""
        sep = self._const("_DIM_HINT_SEP", "  ·  ")

        override = getattr(self._combo, "_display_override", None)
        in_popup = bool(
            hasattr(self._combo, "popup_is_open") and self._combo.popup_is_open()
        )
        if override and in_popup:
            text = self._combo.itemText(index.row())
        # [B8/A-F9] 모델 HintRole 우선 — 매번 partition은 폴백(외부 모델 호환).
        # head·tail 분할은 `_split_head_hint` 단일 출처 (이중 표기 방지).
        head, found, tail = _split_head_hint(
            text, index.data(HintRole), sep)

        painter.save()
        painter.fillRect(option.rect, Qt.GlobalColor.transparent)

        pad = self._const("_ITEM_LEFT_PAD", 12) + self._const("_POPUP_FRAME", 2)
        painter.setFont(self._item_font)
        option.font = self._item_font

        nudge_x = self._const("_ITEM_NUDGE_X", 1)
        nudge_y = self._const("_ITEM_NUDGE_Y", 1)

        text_rect = option.rect.adjusted(pad + nudge_x, 0, -pad, 0)
        if nudge_y:
            text_rect.moveTop(text_rect.top() + nudge_y)
        align = int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

        name_color = QColor(self._const("_ACCENT", theme.ACCENT)) if selected else QColor(theme.LOG_COLOR_VALUE)
        painter.setPen(name_color)
        if found and tail:
            head_with_sep = head + "  ·  "
            painter.drawText(text_rect, align, head_with_sep)
            painter.setPen(QColor(self._const("_HINT_COLOR", theme.LOG_COLOR_VALUE)))
            fm = QFontMetrics(self._item_font)
            sep_w = fm.horizontalAdvance(head_with_sep)
            painter.drawText(text_rect.adjusted(sep_w, 0, 0, 0), align, tail)
        else:
            painter.drawText(text_rect, align, text)

        # [플랫폼 태그] 컨테이너 콤보 한정 — 행 우측 끝에 작은 브랜드 칩.
        # 모델 텍스트에 넣지 않는다 (닫힌 박스·HintRole 분할 불변).
        # 행별 지원 플랫폼(PlatformRole)이 없으면 양쪽 전부(비디오 목록 등).
        if getattr(self._combo, "show_platform_tags", False):
            fm_tag = QFontMetrics(self._tag_font)
            plats = index.data(PlatformRole) or None
            marks = platform_tag_marks(plats)
            if marks:
                gap = fm_tag.horizontalAdvance("   ")
                total = gap + sum(
                    fm_tag.horizontalAdvance(t) for t, _c in marks) + fm_tag.horizontalAdvance(" ") * (len(marks) - 1)
                x = text_rect.right() - total
                painter.setFont(self._tag_font)
                v_align = int(Qt.AlignmentFlag.AlignVCenter)
                for i, (label, color) in enumerate(marks):
                    if i:
                        x += fm_tag.horizontalAdvance(" ")
                    else:
                        x += gap
                    painter.setPen(QColor(color))
                    painter.drawText(QRect(int(x), text_rect.top(),
                                           int(text_rect.right() - x + 1), text_rect.height()),
                                     v_align | int(Qt.AlignmentFlag.AlignLeft), label)
                    x += fm_tag.horizontalAdvance(label)
                painter.setFont(self._item_font)

        if selected:
            vw = self._combo.view().viewport().width() or option.rect.width()
            box = QRect(
                option.rect.x(), option.rect.y(),
                min(option.rect.width(), vw), option.rect.height(),
            )
            painter.setPen(QColor(self._const("_ACCENT", theme.ACCENT)))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(box.adjusted(0, 0, -1, -1))
        painter.restore()
