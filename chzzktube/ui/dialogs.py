##### 팝업 다이얼로그 모음
from __future__ import annotations

import datetime
import os
from functools import partial
from typing import TYPE_CHECKING

from PySide6.QtCore import QPoint, QRect, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QTextCursor
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListView,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QStyledItemDelegate,
    QStyle,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from chzzktube.core import config
from chzzktube.core.cookies import get_browser_cookies
from chzzktube.ui import theme

if TYPE_CHECKING:
    from chzzktube.ui.main_window import MainWindow

try:
    import winsound
except ImportError:
    winsound = None


# ── 컨테이너 선택지 (P3-17) ───────────────────────────────────────────────
# [사용자 요구] "설정창 컨테이너 선택 드롭다운에 옅은 희색으로 지원
#  코덱 써놓자고" — 유저가 mp4를 고르기 **전에** 제약을 알아야 한다.
#
# [왜 문구를 바꿨나 — 실기동 2026-09-30]
# 종전엔 "mp4 (broad compatibility)"였다. 그런데 실측:
#     순정 yt-dlp가 616(vp9) + 251-2(opus) 를 고르고,
#     merge_output_format=mp4가 **한쪽 ext=mp4만 보고** mp4로 병합했다.
#     ffprobe: format=mp4 | video=vp9 | audio=opus
# "broad compatibility"는 **거짓말**이었다. VP9/Opus는 mp4에 정식 포함되지
# 않아 대다수 플레이어가 재생하지 못한다(유저: "영상 재생이 안 된다").
# → "broad compatibility"를 지우고 **실제 제약**을 적는다.
#
# [정직함이 우선] 지원하지 않는 조합을 "지원한다"고 적으면 유저가
# 조건을 보고 고르는데 결과가 나오지 않는다. 제약은 드러내야 한다.
#
# [P3-18 · 라벨 길이 — 되돌림] 라벨을 짧게 줄인 적이 있었다(잘림 때문).
# 그런데 되돌려보니 **잘림이 없었다** — 가로 배치에서 콤보 폭이 300px
# 남짓인데도 라벨이 그대로 들어갔다. 잘림이 났던 건 **세로 배치로
# 바꿨을 때**였고, 그것도 폭이 부족해서가 아니라 레이아웃이 바뀐 탓이다.
# 라벨을 줄이는 것으로 "해결"한 건 잘못이고, 정보를 덜어내는 대가를
# 치렀다. **긴 라벨 = 더 많은 정보**이므로 원본을 유지한다.
CONTAINER_OPTIONS = (
    ("mkv", "mkv  ·  all codecs (H.264/HEVC/AV1/VP9 + AAC/Opus)"),
    ("mp4", "mp4  ·  H.264/HEVC/AV1 only (no VP9/Opus)"),
    ("webm", "webm  ·  VP9/AV1 + Opus (web)"),
)


def show_info_message(parent, title, text, detail=None, is_error=False):
    """[교정] 기본 경로는 TUI 규격 TuiNoticeDialog로 위임 — 텍스트 중앙 정렬·
    플랫 버튼으로 앱 안내창 규격을 통일한다. setDetailedText가 필요한
    (detail 지정) 예외 케이스만 기존 QMessageBox 경로를 유지한다."""
    if detail:
        msg_box = QMessageBox(parent)
        msg_box.setIcon(QMessageBox.Icon.NoIcon)
        msg_box.setWindowTitle(title)
        prefix = "▲  " if is_error else "✓  "
        msg_box.setText(prefix + text)
        msg_box.setDetailedText(detail)
        msg_box.setStyleSheet(theme.MSGBOX_QSS)
        msg_box.addButton(
            "OK" if not is_error else "Close", QMessageBox.ButtonRole.AcceptRole
        )
        msg_box.exec()
        return
    prefix = "▲  " if is_error else "✓  "
    TuiNoticeDialog(
        parent,
        title=title,
        text=prefix + text,
        ok_label="Close" if is_error else "OK",
    ).exec()


class _FixedWidthComboView(QListView):
    """드롭다운 목록의 폭을 **항상 고정**한다 — Qt가 내용 폭으로 넓히는 것을 막는다.

    [왜 이게 유일한 해법인가 — 실측 2026-09-30, 3차례 실패 후 확정]
    Qt의 `QComboBoxPrivateContainer`(popup)는 띄울 때 폭을
    `view.sizeHintForColumn(0)`(= **텍스트 길이**)로 다시 계산한다.
    그래서 아래 방법들이 전부 실패했다:

      ① view.setMinimumWidth/MaximumWidth  → popup은 내용 폭(364px)으로 유지
      ② view.setFixedWidth                  → showPopup 시 Qt가 덮어씀
      ③ popup.setFixedWidth                 → showPopup 직후 Qt가 덮어씀

    **이 메서드의 반환값을 고치면 Qt의 계산 자체가 고정 폭을 쓴다.**
    호출 순서와 무관하게 ①②③이 이길 수밖에 없다. 이것이 표준 해법이다.

    [폭 정책] 닫힌 박스 폭 + `_POPUP_FRAME`(2). 그 2px는 Qt popup 컨테이너의
    좌우 1px가 목록 바깥에 붙는 자리라, 목록이 이를 흡수해야 좌우 끝이
    닫힌 박스와 맞춘다(사용자 실측 보정).
    """

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._force_width = 0

    def set_force_width(self, width: int) -> None:
        self._force_width = max(0, int(width))
        self.setMinimumWidth(self._force_width)
        self.setMaximumWidth(self._force_width)
        # Qt가 크기 계산을 다시 하도록 알린다 — 없으면 sizeHintForColumn의
        # 새 값이 popup 폭에 반영되지 않는다(실측).
        self.updateGeometry()

    def sizeHintForColumn(self, column: int) -> int:
        """[핵심] Qt popup 폭 계산의 유일한 입력 — 여기서 고정한다."""
        if self._force_width:
            return self._force_width
        return super().sizeHintForColumn(column)


class CustomComboBox(QComboBox):
    """표준 QComboBox 기반 콤보 — addItem(text, userData, icon) 계약 유지.

    [qfluentwidgets 의존 제거] 실제로 쓰던 기능은 시그니처 정규화뿐이었고,
    표준 위젯 + 다이얼로그 QSS로 통일해 PyQt-Fluent-Widgets 의존을 뗀다.

    [P3-18] **드롭다운 목록 양식을 클래스에서 강제한다.**
    설정창의 드롭다운은 하나도 같은 양식이 아니었다(청록 배경·체크표시·
    촘촘한 행). 이 클래스는 `_make_combo`가 만드는 **모든** 콤보의 공통
    기반이므로, 여기서 한 번만 맞추면 전부 통일된다.
    사용자가 원한 양식(닫힌 상태 = 정답):
      - 좌측 여백이 넉넉 (텍스트가 왼쪽 끝에 붙지 않는다)
      - 모서리가 **각지게** (둥근 테두리 금지)
      - 열린 목록의 폭 = 닫힌 박스 폭
      - 선택 표시 = 청록 **1px 테두리 박스** (배경색 아님)
      - 항목 간격이 넉넉 (테두리 상자가 들어갈 자리)
    """

    # ── 목록(드롭다운) 양식 상수 ──
    # [왜 delegate가 필요한가] QSS는 뷰의 **배경/텍스트 색**까지만 바꿀
    # 수 있다. ① 항목마다 다른 색(코덡 설명의 회색) ② 선택 시 테두리
    # 상자 ③ 좌측 여백 — 이 셋은 모두 delegate가 그려야 한다.
    _DIM_HINT_COLOR = "#6e6e6e"   # 보조 설명(비활성 시 잠금 표기)
    _HINT_COLOR = "#d4d4d4"       # 목록 설명 — 본문 톤(사용자 지정: 흰색)
    _DIM_HINT_SEP = "  ·  "      # 라벨 계약: "이름  ·  설명"
    _DOT_GAP_CHARS = 2            # 닷 좌우 간격(글자 수) — 라벨 `  ·  ` 와 동일
    # [P3-18] 목록 텍스트를 **닫힌 라벨과 같은 픽셀 위치**로 맞춘다.
    # 실측: 닫힌 라벨 ink x=14 / 목록 ink x=16 → 2px 오른쪽으로 어긋남.
    # 좌 −2, 상 −1(=위로 1px)로 두면 시작점이 정확히 겹친다.
    _ITEM_NUDGE_X = -1            # 목록 텍스트를 왼쪽으로 1px (실측 Δ=0)
    # [실측] nudge=0에서 이미 목록이 라벨보다 정확히 1px 위에 있다(Δ=-1).
    #   → nudge 없음이 정답. 값을 올려도 위쪽으로 더 못 나간다(0과 -1이 같음).
    # [실측] 라벨 ink y=7, 목록(행내) y=7 이 되려면 nudge=+1 이다.
    #   nudge=-1 → 목록 y=5 (2px 위)   nudge=0 → y=6 (1px 위)   nudge=+1 → y=7 ✅
    # [부호 주의] `adjusted` 와 달리 이 값은 **moveTop() 으로 직접** 적용한다.
    #   코드상 `if nudge_y: text_rect.moveTop(text_rect.top() + nudge_y)` 이므로
    #   **양수 = 아래쪽**이다. 위쪽으로 올리려면 음수를 넣는다.
    _ITEM_NUDGE_Y = -1            # 목록 텍스트를 위로 1px
    _ITEM_LEFT_PAD = 12          # 좌측 여백(px) — 닫힌 박스 텍스트 위치에 정렬
    _POPUP_FRAME = 2            # popup QFrame 좌우 1px씩 = 2px (사용자 실측 보정)
    _POPUP_Y_OFFSET = -1        # 메뉴를 위로 1px (사용자 요청 — 박스 아래 계단 현상)
    _ITEM_ROW_H = 24             # 행 높이(px) — 콤보 박스 높이(24)와 동일
    _ACCENT = "#4ec9b0"          # 선택 테두리 색 (기존 hover 청록과 동일 톤)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFont(theme.get_tui_font(10))
        # [P3-18] 닫힌 상태 라벨 대체용(자막 잠금 표기). None = 원본 그대로.
        self._display_override = None
        # [핵심 배선] 기본 view를 고정폭 view로 교체한다. 이 교체가 없으면
        # 아래 스타일 지정이 아무리 정확해도 Qt가 폭을 내용으로 다시 잡는다.
        self._list_view = _FixedWidthComboView(self)
        self.setView(self._list_view)
        self._list_view.setItemDelegate(_TuiComboDelegate(self))
        self._list_view.setFrameShape(QFrame.Shape.NoFrame)
        self._apply_view_style()
        self._apply_view_width()
        # [P3-18] Qt의 최종 배치 신호를 받아 view를 다시 맞춘다.
        # popup 컨테이너는 showPopup 때에야 만들어지므로 여기서는 뷰만
        # 걸어 두고, `showPopup`에서 컨테이너가 생기면 그때 다시 건다.
        self._list_view.installEventFilter(self)

    def addItem(self, text, userData=None, icon=None):
        if icon is not None:
            super().addItem(icon, text)
        else:
            super().addItem(text)
        if userData is not None:
            self.setItemData(self.count() - 1, userData)

    def set_display_override(self, text: str | None) -> None:
        """**닫힌 상태** 라벨만 대체한다 (자막 `Sub: None` 잠금 표기).

        [구현 — delegate를 통한다] `setItemText`/`setItemData`로 **항목
        문자열을 바꾸지 않는다.** 원본이 사라져 잠금 해제 시 복원이
        불가능해지기 때문이다(실측: PySide의 `setItemData`는 시그니처가
        `setItemData(index, value, role)` 순서라 오작 호출 위험도 있다).
        delegate가 `paint`에서 `_display_override`를 읽어 **그릴 때만**
        대체한다. 설정값(`currentData`)과 원본 라벨은 **한 번도** 바뀌지
        않으므로, 잠금을 풀면 이전 언어가 정확히 되살아난다.

        [왜 목록에는 안 뜨는가] 사용자가 "자막 체크때 드롭다운에 sub:None
        띄우면 안돼" 하고 확정했다. `setEnabled(False)`로 메뉴가 아예
        열리지 않고, delegate도 `popup_is_open()`으로 목록 그리기에서는
        override를 건너뛴다(이중 안전).
        """
        self._display_override = text
        self.update()

    def popup_is_open(self) -> bool:
        """메뉴(popup)가 열려 있는가 — 닫힌/목록 라벨을 구분하는 유일한 기준."""
        popup = self._list_view.parentWidget()
        return bool(popup is not None and popup is not self and popup.isVisible())

    # ── [P3-18] 닫힌 라벨 전면 교체 (QComboBox가 delegate를 안 쓰는 문제) ──
    def paintEvent(self, event):
        """닫힌 콤보의 **텍스트**를 우리가 직접 그린다.

        [왜 이렇게까지 하는가 — 실측]
        원래는 delegate에 `_display_override`를 걸었다. 그런데 계측해 보니
        **delegate.paint는 닫힌 콤보 박스에서 아예 호출되지 않는다**
        (호출 횟수 0, enabled/disabled 모두). Qt는 닫힌 상태의 라벨을
        `QComboBox`가 **직접** 그리고 delegate는 **목록 행에만** 쓴다.
        → `option.widget`으로 구별하려던 시도도, delegate에 걸어 둔
        override도 **닫힌 라벨에 영향을 줄 수 없었다.**

        [해법] `QComboBox.paintEvent`를 가로채어, override가 있으면 기본
        그리기 대신 **텍스트만** 직접 렌더한다. 테두리/화살표는 QSS가
        그대로 paint하게 두고(기본 구현을 부르고) 텍스트 위지만 덮어 그린다.
        """
        super().paintEvent(event)
        override = self._display_override
        if not override:
            return
        painter = QPainter(self)
        try:
            # [왜 y=1, 높이-2인가 — 실측]
            # 종전엔 `QRect(pad, 0, w, self.height())`로 **높이 전체**를
            # 덮었다. 그럼 위아래 테두리(1px)가 지워져 "푯말이 테두리를
            # 잡아먹는" 현상이 났다(사용자 캡처).
            # → 테두리 안쪽만 덮는다: y=1, 높이 = height-2.
            # [왜 x는 _ITEM_LEFT_PAD인가] QSS `padding: 3px 12px`가 이미
            # 12px를 주는데 거기서 또 12를 더해 24px로 밀렸다(왼쪽 과다).
            # → 목록과 **같아야** 하므로 `_ITEM_LEFT_PAD`(12)만 준다.
            fm = QFontMetrics(self.font())
            text_w = fm.horizontalAdvance(override)
            rect = QRect(
                self._ITEM_LEFT_PAD, 1,
                text_w + 2,
                self.height() - 2,
            )
            # [배경] QSS 조합박스 배경과 **같은 값**이어야 한다. 다르면
            # 덮은 자리가 미세하게 밝게 보인다(사용자 지적).
            painter.fillRect(rect, QColor(self._COMBO_BG))
            painter.setPen(QColor(self._LOCKED_COLOR))
            painter.drawText(
                rect,
                int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                override,
            )
        finally:
            painter.end()

    _COMBO_BG = "#141414"   # QSS 배경색과 동일 (지운 자리를 채운다)
    _LOCKED_COLOR = "#6e6e6e"  # 잠긴 표기 색 — delegate의 희색과 동일 톤

    def _apply_view_style(self) -> None:
        """목록 배경·테두리·hover를 설정한다 (QSS).

        [모서리 각지게] `border-radius: 0` — 사용자 지시 "드롭다운 모서리는
        둥글게 하지말고 각지게 해". view와 popup 컨테이너 **양쪽**에 걸어야
        어느 쪽이 그려도 각지게 된다.
        """
        self._list_view.setStyleSheet(
            "QListView{ background-color:#141414; border:none; border-radius:0; }"
            "QListView::item{ border:none; padding:0px; }"
            # [선택 배경 제거] 청록 배경이 아니라 1px 청록 **테두리 상자**다.
            "QListView::item:selected{ background:transparent; color:#d4d4d4; }"
            "QListView::item:hover{ background:transparent; }"
        )
        self._list_view.setSpacing(0)
        popup = self._list_view.parentWidget()
        if popup is not None and popup is not self:
            popup.setStyleSheet(
                "QFrame{ background-color:#141414; border:none; border-radius:0; }"
            )

    def _apply_view_width(self) -> None:
        """목록 폭 = 닫힌 박스 폭 + `_POPUP_FRAME`(2).

        [왜 +2px인가] Qt popup 컨테이너의 좌우 1px가 목록 바깥에 붙는다.
        사용자가 본 "좌우 2px씩 어긋남"이 이것이다. 목록이 2px 넓어
        그 자리를 흡수하면 좌우 끝이 닫힌 박스와 맞춘다.

        [왜 이 호출로 충분한가] 실제 폭 강제는
        `_FixedWidthComboView.sizeHintForColumn()`이 한다. Qt는 popup을
        띄울 때 그 값을 읽어 폭을 정하므로, 여기서 값을 넣어 두면
        Qt의 계산 결과 자체가 고정 폭이 된다(덮어쓰기가 아니다).
        """
        self._list_view.set_force_width(self.width() + self._POPUP_FRAME)


    def resizeEvent(self, event):
        """콤보 폭이 바뀌면 목록 폭도 **따라간다**."""
        super().resizeEvent(event)
        self._apply_view_width()

    def showPopup(self):
        """팝업을 띄운 **뒤** 위치를 바로잡는다.

        [결정적 실험 — 실측 2026-09-30]
        delegate 유무 × view 폭 고정 여부를 4가지 조합으로 돌린 결과
        **Δright가 전부 40px로 동일**했다.
            delegate 없음 (원본 양식)      popup 340  Δright +40
            delegate 있음                 popup 340  Δright +40
            delegate 없음 + view 폭고정    popup 340  Δright +40
            delegate 있음 + view 폭고정    popup 340  Δright +40
        → **delegate도, 폭 고정도 원인이 아니다.** Qt가 popup 폭을 자기
        계산(텍스트 길이 + 여백)으로 정하며 그 계산은 덮어쓸 수 없다.
        원본 양식도 똑같이 어긋나 있었다 — 즉 앱 버그가 아니라 Qt의 방식이다.
        그래서 폭을 밀어붙이지 말고 **위치만 맞춘다**: popup 좌측을 콤보
        좌측에 붙이고, 넓기만 하면 좁힌다.
        """
        super().showPopup()
        # popup 컨테이너에 이벤트 필터를 건다 (Qt 마지막 배치 = 여기).
        popup = self._list_view.parentWidget()
        if popup is not None and popup is not self:
            popup.installEventFilter(self)
        self._align_popup()

    def _fit_view(self, width: int, height: int) -> None:
        """view를 popup 안쪽 (0,0,width,height) 에 **밀착**한다."""
        self._list_view.setContentsMargins(0, 0, 0, 0)
        self._list_view.setViewportMargins(0, 0, 0, 0)
        self._list_view.setGeometry(0, 0, width, height)

    def eventFilter(self, obj, event):
        """[Qt 최종 배치 대응] Qt가 showPopup 마지막에 view를 되돌린다.

        [실측] showPopup/단일Shot 어느 쪽으로도 잡히지 않았다. Qt는
        `QComboBoxPrivateContainer`가 **보이는 순간(LayoutRequest/Show)**에
        자식을 마지막으로 배치한다. → **그 신호를 받아** 한 번 더 맞춘다.
        이 경로가 유일하게 실제로 먹힌다(6회 시도 후 확정).
        """
        from PySide6.QtCore import QEvent

        if obj is self._list_view.parentWidget() and event.type() in (
            QEvent.Type.LayoutRequest,
            QEvent.Type.Show,
            QEvent.Type.Resize,
        ):
            popup = self._list_view.parentWidget()
            if popup is not None and popup.isVisible():
                row_h = self._list_view.sizeHintForRow(0) or self._ITEM_ROW_H
                self._fit_view(popup.width(), row_h * max(1, self.count()))
        return super().eventFilter(obj, event)

    def _align_popup(self) -> None:
        """popup이 콤보 바로 아래에 오도록 맞춘다 — **세로는 Qt에 맡긴다.**

        [버그 — "드롭다운이 위로 날아간다" (사용자 지적, 2026-09-30)]
        Qt는 화면 **하단**에 가까운 콤보면 목록을 **위쪽**으로 펼친다
        (아래 공간이 없으므로). 그런데 우리는 좌우를 맞추려고 `popup.move()`
        를 부르면서 **Qt가 고른 세로 좌표를 덮어썼다.** 그 결과 아래에서
        열려야 할 popup이 combo **위쪽**(화면 밖)으로 튀었다.
        실측: combo bottom y=76, popup y=42 → 34px 위로 날아감.
        → **세로(y)는 절대 건드리지 않는다.** 좌우(좌우 1px)만 맞춘다.
        이것이 "드롭다운 폭/위치는 콤보와 같게, 세로는 자연스럽게"라는
        요구를 만족하는 유일한 방법이다.

        [아래 여백 0px — 실측]
            popup_h 78 − (행24 × 3 = 72) = 6px  ← Qt가 view 위아래에 넣은 여백
        view를 popup 안쪽 (0,0) 에 **직접** 붙여 없앤다. `setGeometry`를
        쓰는 이유: `setContentsMargins`만으로는 Qt가 `setFixedWidth` 시점에
        되살린다(실측).

        [항목 잘림 방지 — 실측]
        높이는 **항목 수 × 행 높이**로 잡아야 Qt가 view를 content보다 작게
        만들지 않는다. 그랬던 적에 3행째(webm)가 화면 밖으로 밀려
        "항목을 빼먹었다"는 인상이 났다(실제론 잘린 것).
        """
        popup = self._list_view.parentWidget()
        if popup is None or popup is self or not popup.isVisible():
            return

        row_h = self._list_view.sizeHintForRow(0) or self._ITEM_ROW_H
        content_h = row_h * max(1, self.count())

        # [1] 폭 = 콤보 폭 + popup 좌우 1px (세로 y는 Qt 값 유지)
        want = self.width() + self._POPUP_FRAME
        if popup.width() > want:
            popup.setFixedWidth(want)
            popup.move(
                self.mapToGlobal(QPoint(0, 0)).x() - self._POPUP_FRAME, popup.y()
            )
        else:
            popup.move(self.mapToGlobal(QPoint(0, 0)).x(), popup.y())

        # [2] 높이 = 항목 수만큼 (잘림 방지)
        # [순서] setFixedWidth **뒤에** 해야 popup이 content를 담는다.
        # 폭을 먼저 잡아 Qt가 view 높이를 content 기준으로 재계산하게 만든다.
        popup.setFixedHeight(content_h)
        popup.resize(popup.width(), content_h)

        # [3] view를 마지막에 (0,0) 에 붙인다 — resize가 재배치하므로 끝이 안전
        self._fit_view(popup.width(), content_h)


class _TuiComboDelegate(QStyledItemDelegate):
    """드롭다운 항목 1줄을 그린다 — 여백 · 선택 상자 · 보조 설명.

    [세 가지 일을 한 곳에서 한다 — 분산시키면 양식이 갈린다]
      1. 좌측 여백 `_ITEM_LEFT_PAD`
      2. 선택 시 청록 1px 테두리 상자 (배경색 아님)
      3. "이름  ·  설명" 에서 설명만 회색

    [왜 배경색으로 안 하는가 — 사용자 지시]
    "마우스 올릴때 청록색 여백으로 표시하는건 제거해. 이건 원래 드롭다운
    양식 따르고." → QSS의 `selection-background-color`(#1d3a34)는 뺀다.
    "대신 원래 드롭다운 양식에 있던 체크표시는 없애. 대신 선택항목 표시하는건
    항목 **주변 청록색 박스**로 하이라이트."
    → 배경이 아니라 **테두리**가 선택 표시다. 1px 상자에는 자리가 필요해서
    행 높이를 21px → `_ITEM_ROW_H`로 늘렸다("지금 텍스트 밀도로는 1px
    청록색 박스 넣기 불가능할듯" — 사용자 관찰 그대로).
    """

    def __init__(self, combo) -> None:
        super().__init__(combo)
        self._combo = combo
        # [P3-18] 목록 폰트를 **설정창 라벨과 동일**하게 맞춘다.
        # [왜 여기서 지정하는가] delegate의 `paint`가 그릴 때 쓰는 폰트는
        # Qt가 **뷰에서** 가져온다. 뷰는 QSS의 `font-size: 11px`를 따르고,
        # 그 결과 목록만 커져 라벨과 어긋나고 행 높이가 벌어진다
        # (실측: 라벨 Sans Serif 9px vs 목록 Sans Serif 11px).
        # → delegate가 **자기 폰트**로 그리도록 만든다.
        # [P3-18] 목록 폰트를 **TUI SSOT**로 통일한다.
        # [왜 여기서 지정하는가] delegate의 `paint`가 그릴 때 쓰는 폰트는
        # Qt가 **뷰에서** 가져온다. 뷰는 QSS `font-size`를 따르므로
        # 여기서 안 고정하면 목록만 라벨과 다른 크기로 그려진다
        # (실측: 라벨 9px / 목록 11px → 위아래 여백이 벌어진다).
        # → `theme.get_tui_font(10)`(= 콤보 본문과 동일, Cascadia Mono)를
        #   **항상** 쓴다. QSS가 무엇을 말하든 이 값이 이긴다.
        self._item_font = theme.get_tui_font(10)

    def _const(self, name: str, default):
        """`_TuiComboDelegate` 속성을 읽는다 — 다른 콤보에도 붙일 수 있게.

        [왜 fallback이 있는가] 이 delegate를 `CustomComboBox` 밖의 일반
        `QComboBox`에 붙여 **비교 실험**할 수 있어야 한다(폭 문제를
        delegate 때문인지 분리하기 위해). 전용 속성이 없으면 기본값.
        """
        return getattr(self._combo, name, default)

    def sizeHint(self, option, index) -> QSize:
        """[핵심] Qt popup 폭 계산 입력 ② — delegate는 **텍스트 길이**를 준다.

        [왜 여기가 진짜 통로인가 — 실측 2026-09-30]
        `_FixedWidthComboView.sizeHintForColumn`을 고정했더니 그 값은
        302를 반환했는데 **popup은 여전히 364**였다. 추적 결과:
            view.sizeHintForColumn(0) = 302   (고정됨 ✅)
            view.visualRect(row).width() = **322**  ← delegate가 준 값
            popup width              = 364
        Qt는 목록 폭을 정할 때 **delegate의 sizeHint**(텍스트 실측 길이)를
        쓴다. `_ITEM_ROW_H`만 고정하고 폭을 그대로 두면 거기가 322가 되고,
        그 위에 Qt 여백이 더해져 364가 된다.

        → 여기서 **폭도 고정**한다. 그러면 Qt가 무엇을 읽든 고정 폭이 나온다.
        [무회귀] 높이는 그대로 `_ITEM_ROW_H`(행 간격 계약).
        """
        return QSize(self._const("_ITEM_LEFT_PAD", 12) * 2, self._const("_ITEM_ROW_H", 30))

    def _head_widths(self):
        """항목별 `이름` 부분의 최대 폭을 돌려준다 — 닷 세로 정렬용.

        [왜 필요한가 — 사용자 캡처 2026-09-30]
        `mkv`(3) / `mp4`(3) / `webm`(4) 라 이름 길이가 달라 닷이
        일자로 안 맞았다. "mkv, mp4 뒤에 공백 추가해서 닷 세로정렬 맞춰"
        → 이름을 **가장 긴 이름에 맞춰** 오른쪽 공백을 보충한다.

        [왜 매번 스캔하는가] 목록 길이는 고정이 아니다(설정 추가 시 바뀐다).
        캐시하면 항목 추가 후 정렬이 깨진다. 3~7개 항목이니 비용이 없다.
        """
        combo = self._combo
        sep = self._const("_DIM_HINT_SEP", "  ·  ")
        # [P3-18] paint와 **같은 폰트**로 재야 닷 정렬이 어긋나지 않는다.
        fm = QFontMetrics(self._item_font)
        widths = []
        for i in range(combo.count()):
            raw = combo.itemText(i) or ""
            head, found, _tail = raw.partition(sep)
            widths.append(fm.horizontalAdvance(head))
        return max(widths) if widths else 0

    def paint(self, painter, option, index) -> None:
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        text = index.data(Qt.ItemDataRole.DisplayRole) or ""
        sep = self._const("_DIM_HINT_SEP", "  ·  ")

        # [P3-18 · 목록에서는 원본 라벨 유지] 자막 잠금 표기(`Sub: None`)는
        # **닫힌 박스에만** 보인다. 사용자가 "자막 체크때 드롭다운에 sub:None
        # 띄우면 안돼" 하고 확정했다.
        # [왜 여기가 안전장치인가] 닫힌 라벨은 여기서 그려지지 않는다 —
        # 실측에서 delegate.paint 호출 횟수가 0이었다(enabled/disabled 모두).
        # Qt가 QComboBox로 직접 그리고 delegate는 **목록 행에만** 쓴다.
        # 닫힌 라벨 교체는 `CustomComboBox.paintEvent`가 담당한다.
        # 그래도 popup이 열렸는데 잠금 상태인 극단 상황에서도 목록이 오염
        # 되지 않도록, 여기서 원본 라벨을 강제한다.
        override = getattr(self._combo, "_display_override", None)
        in_popup = bool(
            hasattr(self._combo, "popup_is_open") and self._combo.popup_is_open()
        )
        if override and in_popup:
            text = self._combo.itemText(index.row())
        head, found, tail = text.partition(sep)

        # [배경] 선택/비선택 모두 **투명** — 상자가 유일한 선택 표시다.
        painter.save()
        painter.fillRect(option.rect, Qt.GlobalColor.transparent)

        # [여백] 닫힌 박스의 텍스트 시작 위치에 맞춘다.
        # (QSS padding 12px = 목록 좌측 여백. popup의 좌우 1px는
        #  _POPUP_FRAME(2)으로 폭에 이미 흡수했으므로 여기서 또 뺄
        #  값이 없다 — 뺐다가 1px 왼쪽으로 밀리는 실수가 있었다.)
        # [좌우 2px — 사용자가 남은 어긋남의 해법으로 지시]
        # "남은 어긋남 좌우 2px이면 텍스트 우측으로 2px만큼 밀면될거같은데"
        # popup은 콤보보다 좌우 1px씩 넓고, 목록은 그 안에서 12px 여백으로
        # 시작한다. → 목록 좌측 여백을 12 → 14로 키워 **시작 위치를 맞춘다.**
        # 폭이 아니라 **텍스트 시작점**을 맞춘다는 점이 중요하다(박스 테두리는
        # 그대로 두므로 폭 어긋남이 눈에는 보이지 않는다).
        pad = self._const("_ITEM_LEFT_PAD", 12) + self._const("_POPUP_FRAME", 2)
        # [P3-18] 목록 폰트 통일 — Qt가 뷰에서 가져온 폰트 대신
        # **delegate가 정한 폰트**로 그린다(9px = 설정창 라벨과 동일).
        painter.setFont(self._item_font)
        option.font = self._item_font
        fm = QFontMetrics(self._item_font)
        # [좌·상 미세 조정] 닫힌 라벨과 목록의 **시작점**을 맞춘다.
        # 콤보 본문은 QSS padding+테두리로 정렬되고 목록은 delegate가 그리므로
        # 기본적으로 어긋난다(실측 x: 라벨 14 / 목록 16 = 2px).
        # `adjusted()`의 top 값은 **음수일 때 위로** 이동한다.
        # [무회귀] 행 안에서 이동만 하므로 선택 상자와의 정렬은 유지된다
        # (실측: 0행·1행 모두 행 내 오프셋 6px로 동일).
        nudge_x = self._const("_ITEM_NUDGE_X", 1)
        nudge_y = self._const("_ITEM_NUDGE_Y", 1)
        # [텍스트는 baseline을 직접 올린다 — rect를 움직이지 않는다]
        #
        # [왜 rect 조정이 안 먹혔나 — 실측]
        # ① `adjusted(l,t,r,b)`는 네 변을 모두 이동시켜 rect가 **커지고**,
        #    `drawText(AlignVCenter)`가 그 중앙에 그리므로 nudge가 0이 된다.
        #    (QRect(0,24,400,24) + nudge -1/-2/-4 → 중앙 모두 35px)
        # ② 상단만 옮겨도 `drawText`는 rect 중앙 정렬이라 **부분적으로**만
        #    올라가 값이 잘린다(0과 -1이 동일, -2부터 이동).
        # → rect는 원본 그대로 두고, 그릴 때 **y 좌표만 직접** 뺀다.
        #    이것이 텍스트만 정확히 올리는 유일한 방법이다.
        # [세로 보상 — 텍스트만 직접 위로]
        # rect는 그대로 두고 y만 -= nudge_y. `drawText(AlignVCenter)`가
        # rect 중앙에 그리므로, rect 높이를 유지한 채 **위치만** 올리면
        # 텍스트가 정확히 nudge_y px 올라간다.
        text_rect = option.rect.adjusted(pad + nudge_x, 0, -pad, 0)
        if nudge_y:
            text_rect.moveTop(text_rect.top() + nudge_y)
        align = int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

        # [이름 색] 선택 시 청록(기존 selection-color 톤), 아니면 본문색.
        name_color = QColor(self._const("_ACCENT", "#4ec9b0")) if selected else QColor("#d4d4d4")
        painter.setPen(name_color)
        if found:
            # [닷 세로 정렬] 이름을 가장 긴 이름 폭에 맞춰 오른쪽 공백을
            # 보충한다. "mkv"/"mp4"(3자)와 "webm"(4자)의 **구분자 닷**이
            # 일자로 맞아떨어진다 — 문자열에 공백을 박아 넣지 않고 **그릴
            # 때** 밀어내므로 라벨 정의는 그대로 두고 표현만 정렬한다.
            max_head = self._head_widths()
            # [구분자 닷 위치 — 고정 오프셋]
            # [왜 공백 폭을 더하지 않는가 — 실측] 이 폰트에서 공백은 7px다.
            # `max_head(28) + space(7) = 35`가 되어 닷이 오른쪽으로 밀린다.
            # 정렬은 **모노스페이스가 아니라** 이름 끝의 **픽셀 위치**를
            # 맞춰야 하므로, 이름 최장폭 + 상수 간격(6px)으로 고정한다.
            # [단위 — px가 아니라 글자 수] Cascadia Mono는 전 글자 7px
            # 고정폭이라 gap=6(px)은 글자보다 짧고, 최장 이름 webm(28px)
            # 끝에 닷이 겹쳐 사라졌다(실측). 글자 수로 주면 정확히 맞춘다.
            # [닷 좌우 공백 — 라벨과 **같은 2칸**] [사용자 지정]
            # "mkv   ·   all codecs 의 · <- 이거 좌우 공백을 통일하라는거야.
            #  드롭다운걸 라벨거로 통일."
            # 라벨은 `이름  ·  설명` 이라 닷 좌우가 2칸이다. 목록은
            # 이름/닷/설명을 **따로** 그리므로 좌우를 각각 2칸으로 준다.
            # 1칸이면 닷에 붙어 라벨보다 촘촘해 보인다.
            gap = self._const("_DOT_GAP_CHARS", 2) * fm.horizontalAdvance(" ")
            dot_x = max_head + gap
            painter.drawText(text_rect, align, head)
            painter.setPen(name_color)
            painter.drawText(
                text_rect.adjusted(dot_x, 0, 0, 0), align, sep.strip()
            )
            # [설명 색 — 흰색] [사용자 지정] "드롭다운 설명 텍스트도 걍
            # 흰색으로 바꾸는게 나을 듯." 회색(#6e6e6e)은 코덡 설명이
            # **읽히지 않을 만큼** 약했고, 선택 표시(청록 상자)만으로 충분하다.
            # 앱의 나머지 텍스트 톤(#d4d4d4)으로 맞춘다.
            painter.setPen(QColor(self._const("_HINT_COLOR", "#d4d4d4")))
            # [닷 뒤 간격 — 라벨과 **같은 2칸**]
            # 라벨은 `이름  ·  설명` 이라 닷 좌우가 2칸(14px)이다(실측).
            # 목록은 닷과 설명을 **따로** 그리므로 닷 뒤를 명시적으로
            # 2칸 밀어야 라벨과 간격이 같아진다. 1칸이면 닷에 붙는다.
            painter.drawText(
                text_rect.adjusted(
                    dot_x + fm.horizontalAdvance(sep.strip()) + gap, 0, 0, 0
                ),
                align,
                tail,
            )
        else:
            painter.drawText(text_rect, align, text)

        # [선택 상자] 항목 **주변** 1px 청록 테두리. 배경이 아니라 테두리.
        # [왜 폭을 다시 잡는가] Qt가 준 `option.rect`는 뷰보다 넓을 수
        # 있다(팝업 좌우 1px 포함). 그러면 상자가 테두리 밖으로 삐져나와
        # "콤보박스 높이/폭과 조금 다르다"는 인상이 남는다(사용자 지적).
        # → 목록 **뷰port** 폭에 맞춰 1px 안쪽으로 그린다.
        if selected:
            vw = self._combo.view().viewport().width() or option.rect.width()
            box = QRect(
                option.rect.x(), option.rect.y(),
                min(option.rect.width(), vw), option.rect.height(),
            )
            painter.setPen(QColor(self._const("_ACCENT", "#4ec9b0")))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(box.adjusted(0, 0, -1, -1))
        painter.restore()


# 2026-09-15 가로 폭 360 -> 280으로 수정
class ExitConfirmDialog(QDialog):
    """[교정] 컴팩트 280x125 규격, 칠흑 배경, 텍스트 완전 중앙 정렬"""
    def __init__(self, parent=None, is_running=False):
        super().__init__(parent)
        self.is_running = is_running
        self.setWindowTitle("ChzzkTube")
        self.setFixedSize(280, 125)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowContextHelpButtonHint)
        self.setStyleSheet(theme.DIALOG_BG_QSS)
        self.setFont(theme.get_tui_font(10))

        vbox = QVBoxLayout(self)
        vbox.setSpacing(14)
        vbox.setContentsMargins(16, 16, 16, 16)

        msg = "⚠️ A download is in progress.\nStop and exit ChzzkTube?" if self.is_running else "Exit ChzzkTube?"

        lbl = QLabel(msg)
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl.setWordWrap(True)
        lbl.setStyleSheet("font-size: 11px; color: #e3e3e3; line-height: 1.4;")
        vbox.addWidget(lbl)

        btn_box = QHBoxLayout()
        btn_box.setSpacing(8)

        btn_exit = QPushButton("Exit")
        btn_exit.setStyleSheet(theme.BTN_EXIT_DANGER_QSS)
        btn_exit.clicked.connect(lambda: self.done(1))

        btn_cancel = QPushButton("Cancel")
        btn_cancel.setStyleSheet(theme.BTN_NEUTRAL_QSS)
        btn_cancel.clicked.connect(lambda: self.done(0))

        btn_box.addWidget(btn_exit)
        btn_box.addWidget(btn_cancel)
        vbox.addLayout(btn_box)


class DepsProvisioningDialog(QDialog):
    """수급 중 종료 확인 다이얼로그 — 280×125, 중앙 정렬, 영문 (HANDOVER §4.1 준수)."""
    def __init__(self, parent=None, is_upgrading=False, is_pot_busy=False):
        super().__init__(parent)
        self.setWindowTitle("ChzzkTube")
        self.setFixedSize(280, 125)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowContextHelpButtonHint)
        self.setStyleSheet(theme.DIALOG_BG_QSS)
        self.setFont(theme.get_tui_font(10))

        vbox = QVBoxLayout(self)
        vbox.setSpacing(14)
        vbox.setContentsMargins(16, 16, 16, 16)

        parts = []
        if is_upgrading:
            parts.append("updating dependencies")
        if is_pot_busy:
            parts.append("preparing pot server")
        msg = " ".join(parts) if parts else "provisioning in progress"
        msg += ".\nstop and exit?"

        lbl = QLabel(msg)
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl.setWordWrap(True)
        lbl.setStyleSheet("font-size: 11px; color: #e3e3e3; line-height: 1.4;")
        vbox.addWidget(lbl)

        btn_box = QHBoxLayout()
        btn_box.setSpacing(8)

        btn_stop = QPushButton("Stop && Exit")
        btn_stop.setStyleSheet(theme.BTN_EXIT_DANGER_QSS)
        btn_stop.clicked.connect(lambda: self.done(1))

        btn_continue = QPushButton("Continue")
        btn_continue.setStyleSheet(theme.BTN_NEUTRAL_QSS)
        btn_continue.clicked.connect(lambda: self.done(0))

        btn_box.addWidget(btn_stop)
        btn_box.addWidget(btn_continue)
        vbox.addLayout(btn_box)


class CookieSelectDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.selected_type = None
        self.selected_path = ""
        self.setWindowTitle("Load cookies…")
        self.setFixedSize(320, 220)  # [수정] 300x380 -> 320x220 컴팩트화
        self.setStyleSheet(theme.DIALOG_BG_QSS)
        self.setFont(theme.get_tui_font(10))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        grid = QGridLayout()
        grid.setSpacing(6)

        buttons = [
            ("Cookies.txt", "file"),
            ("Chrome", "chrome"),
            ("Firefox", "firefox"),
            ("Edge", "edge"),
            ("Opera", "opera"),
            ("Brave", "brave"),
            ("Vivaldi", "vivaldi"),
            ("Chromium", "chromium"),
            ("Whale", "whale"),
        ]

        # [수정] 2열 그리드 배치
        # [수정] partial을 이용한 클린 바인딩
        for idx, (text, b_type) in enumerate(buttons):
            btn = QPushButton(text)
            btn.setStyleSheet(theme.BTN_GRID_QSS)
            btn.clicked.connect(partial(self.on_select, b_type))
            grid.addWidget(btn, idx // 2, idx % 2)

        layout.addLayout(grid)

    def on_select(self, b_type):
        if b_type == "file":
            path, _ = QFileDialog.getOpenFileName(
                self,
                "Netscape HTTP Cookie Files",
                "",
                "Text Files (*.txt);;All Files (*.*)",
            )
            if path:
                self.selected_type = "cookie_file"
                self.selected_path = path
                self.accept()
            return

        else:
            if b_type in ["chrome", "edge", "whale", "chromium", "brave", "vivaldi"]:
                try:
                    import yt_dlp.cookies

                    yt_dlp.cookies.extract_cookies_from_browser(b_type)
                except Exception as ex:  # noqa: BLE001
                    show_info_message(
                        self,
                        "Error",
                        f"Failed to read browser ({b_type}) cookies.\n\nThe browser may be running, or\nsecurity policy (permission denied) blocks access.",
                        detail=str(ex),
                        is_error=True,
                    )
                    return

            self.selected_type = b_type
            self.selected_path = ""
            self.accept()

        self.selected_type = b_type
        self.selected_path = ""
        self.accept()


class ActionCountdownDialog(QDialog):
    """[교정] 칠흑 배경(#0d0d0d) 동화, 둥근 모서리 박멸, 플랫 TUI 스타일 재구축"""
    def __init__(self, action_type, parent=None):
        super().__init__(parent)
        self.action_type = action_type
        self.remaining_seconds = 60
        action_names = {"sleep": "sleep", "shutdown": "PC shutdown", "exit_app": "exit"}
        self.action_name = action_names.get(action_type, "action")

        self.setWindowTitle("Post-Download Action")
        self.setFixedSize(300, 125)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowContextHelpButtonHint)
        self.setStyleSheet(theme.DIALOG_BG_QSS)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(14)

        self.lbl_msg = QLabel(
            f"Download complete.\n<b>{self.remaining_seconds}s</b> until [<b>{self.action_name}</b>] runs."
        )
        self.lbl_msg.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_msg.setStyleSheet("font-size: 11px; color: #e0e0e0; line-height: 1.4;")
        layout.addWidget(self.lbl_msg)

        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(8)

        self.btn_now = QPushButton("Run Now")
        self.btn_now.setStyleSheet(theme.BTN_EXIT_DANGER_QSS)
        self.btn_now.clicked.connect(self.execute_now)

        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.setStyleSheet(theme.BTN_NEUTRAL_QSS)
        self.btn_cancel.clicked.connect(self.cancel_action)

        btn_layout.addWidget(self.btn_now)
        btn_layout.addWidget(self.btn_cancel)
        layout.addLayout(btn_layout)

        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self.update_timer)
        self.timer.start()

    def update_timer(self):
        self.remaining_seconds -= 1
        if self.remaining_seconds <= 0:
            self.timer.stop()
            self.accept()
        else:
            self.lbl_msg.setText(
                f"Download complete.\n<b>{self.remaining_seconds}s</b> until [<b>{self.action_name}</b>] runs."
            )

    def execute_now(self):
        self.timer.stop()
        self.accept()

    def cancel_action(self):
        self.timer.stop()
        self.reject()


class TuiNoticeDialog(QDialog):
    """[신규] TUI 규격 통합 안내창 — ExitConfirmDialog와 동일 규격(280x125,
    칠흑 배경, 텍스트 중앙 정렬). show_info_message의 QMessageBox를 대체하며,
    alt_label 지정 시 부가 버튼(View 등)이 추가된다. done 코드로 구분:
    RESULT_OK(0, 기본) / RESULT_ALT(2, 부가 — View 누르면 확인창이 닫히고
    호출자가 부가 동작을 이어간다)."""

    RESULT_OK = 0
    RESULT_ALT = 2

    def __init__(self, parent=None, title="", text="", ok_label="OK", alt_label=None):
        super().__init__(parent)
        self.setWindowTitle(title or "ChzzkTube")
        self.setFixedSize(280, 125)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowContextHelpButtonHint)
        self.setStyleSheet(theme.DIALOG_BG_QSS)
        self.setFont(theme.get_tui_font(10))

        vbox = QVBoxLayout(self)
        vbox.setSpacing(14)
        vbox.setContentsMargins(16, 16, 16, 16)

        lbl = QLabel(text)
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl.setWordWrap(True)
        lbl.setStyleSheet("font-size: 11px; color: #e3e3e3; line-height: 1.4;")
        vbox.addWidget(lbl)

        btn_box = QHBoxLayout()
        btn_box.setSpacing(8)

        if alt_label:
            btn_alt = QPushButton(alt_label)
            btn_alt.setStyleSheet(theme.BTN_NEUTRAL_QSS)
            btn_alt.clicked.connect(lambda: self.done(self.RESULT_ALT))
            btn_box.addWidget(btn_alt)

        btn_ok = QPushButton(ok_label)
        btn_ok.setStyleSheet(theme.BTN_NEUTRAL_QSS)
        btn_ok.clicked.connect(self.accept)
        btn_box.addWidget(btn_ok)

        vbox.addLayout(btn_box)


class CookieViewerDialog(QDialog):
    """[교정] 10px 고밀도 TUI 뷰어 및 플랫 Close 버튼"""
    def __init__(self, title_text, content_text, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title_text)
        self.setFixedSize(650, 480)
        self.setStyleSheet(theme.DIALOG_BG_QSS)
        self.setFont(theme.get_tui_font(10))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        self.te_content = QTextEdit(self)
        self.te_content.setReadOnly(True)
        self.te_content.setFont(theme.get_tui_font(10))
        # [수정] 자동 줄바꿈 차단 및 8칸 탭 스톱 설정으로 TSV 컬럼 정렬 유지
        self.te_content.setLineWrapMode(QTextEdit.LineWrapMode.NoWrap)
        font_metrics = self.te_content.fontMetrics()
        self.te_content.setTabStopDistance(font_metrics.horizontalAdvance(" ") * 8)
        self.te_content.setPlainText(content_text)
        self.te_content.setStyleSheet(theme.TE_CONTENT_QSS)
        layout.addWidget(self.te_content)

        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        btn_close = QPushButton("Close")
        btn_close.setFixedWidth(90)
        btn_close.setStyleSheet(theme.BTN_CLOSE_QSS)
        btn_close.clicked.connect(self.accept)
        btn_layout.addWidget(btn_close)
        layout.addLayout(btn_layout)


# [raw 상세 로그] DEPS 확인 시 실제 CLI를 실행해 셸에서 친 것과 동일한 원문을
# 2026-09-15 모던 TUI 하이퍼미니멀리즘 전면 개편
# F12 상세 로그에 기록한다. yt-dlp --version → '2026.08.19',
# ffmpeg -version → 'ffmpeg version 9.0' 식의 터미널 출력 그대로.
class SettingsDialog(QDialog):
    """하이퍼미니멀 모던 TUI 스타일 설정 패널 (Flat, Monospace, Borderless)."""

    def __init__(self, parent: MainWindow | None = None, is_running: bool = False):
        super().__init__(parent)
        self.parent_win: MainWindow | None = parent  # [교정] 따옴표 제거로 UP037 박멸
        self.cfg = (
            parent.cfg
            if parent and hasattr(parent, "cfg")
            else config.load_config()
        )
        self.is_running = is_running
        self._loading = True

        self.setWindowTitle("Settings")
        self.setFixedSize(660, 680)
        self.setStyleSheet(theme.TUI_STYLE)
        self.setFont(theme.get_tui_font(10))

        self.init_ui()
        self.load_settings()
        self._loading = False

    def closeEvent(self, event):
        event.accept()

    # ── 자체 방어적 위임 메서드 ───────────────────────────────
    def save_cfg(self):
        if self.parent_win and hasattr(self.parent_win, "save_cfg"):
            self.parent_win.save_cfg()
        else:
            config.save_config(self.cfg)

    def update_ui_state(self):
        if self.parent_win and hasattr(self.parent_win, "update_ui_state"):
            self.parent_win.update_ui_state()

    # ── [복구] 누락되었던 TUI 빌더 헬퍼 4종 ────────────────────
    def _tui_sep(self):
        """1px 단색 TUI 구분선 생성."""
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setStyleSheet("background-color: #1a1a1a; max-height: 1px; min-height: 1px; border: none;")
        return line

    def _sec_header(self, text):
        """아스키 스타일 섹션 헤더 라벨 생성."""
        lbl = QLabel(f"// {text}")
        lbl.setStyleSheet("color: #4ec9b0; font-weight: bold; font-size: 11px; padding-top: 6px;")
        return lbl

    def _key_label(self, text, width=120):
        """키 라벨 고정폭 생성 — **폰트는 TUI SSOT**를 따른다.

        [P3-18 · 폰트 통일] 종전엔 `setStyleSheet("font-size: 11px")`를
        썼는데, QSS `px`는 pt 기준이라 실제 렌더가 9px로 떨어졌다. 그
        결과 **라벨(9px) / 콤보 본문(12px) / 목록(11px)** 셋이 갈렸다.
        → QSS 폰트 지정을 **떼고** `theme.get_tui_font()`(TUI SSOT)을 쓴다.
        QSS는 **색만** 남긴다. 이것이 "전부 Cascadia Mono로 통일"의 한 축이다.
        """
        lbl = QLabel(text)
        lbl.setFixedWidth(width)
        lbl.setFont(theme.get_tui_font(10))
        lbl.setStyleSheet("color: #888888;")
        return lbl

    def _make_combo(self, options):
        """TUI 스타일 드롭다운 콤보박스 생성 — 닫힌 상태 양식(사진 기준).

        [P3-18] 닫힌 박스와 열린 목록의 양식을 **같게** 만든다.
          - 좌측 여백: `padding: 3px 12px` (delegate의 `_ITEM_LEFT_PAD`와
            같은 12px. 목록 쪽 여백이 이 값이므로 두 곳이 어긋나면
            텍스트가 드롭다운에서 순간 왼쪽으로 튄다.)
          - 모서리: `border-radius: 0` — 사용자 지시 "드롭다운 모서리는
            둥글게 하지말고 각지게 해"
          - 선택 배경: **제거**. 청록 배경이 아니라 1px 청록 **테두리
            상자**로 표시한다(delegate가 그린다). QSS의
            `selection-background-color: #1d3a34`는 뺀다.
        """
        cb = CustomComboBox()
        cb.setStyleSheet("""
            QComboBox { background-color: #141414; color: #d4d4d4; border: 1px solid #282828; border-radius: 0; padding: 3px 12px; }
            QComboBox:hover { border-color: #4ec9b0; }
            QComboBox::drop-down { border: none; width: 14px; }
            QComboBox QAbstractItemView { background-color: #141414; color: #d4d4d4; border: none; border-radius: 0; outline: none; }
            QComboBox QAbstractItemView::item { border: none; padding: 0px; }
            QComboBox QAbstractItemView::item:selected { background: transparent; color: #d4d4d4; }
            QComboBox QAbstractItemView::item:hover { background: transparent; }
        """)
        for k, v in options:
            cb.addItem(v, k)
        return cb

    # ── UI 조립 ───────────────────────────────────────────────
    def init_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # 1. 상단 스크롤 영역
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setStyleSheet(theme.SETTINGS_SCROLL_QSS)

        body = QWidget()
        body.setStyleSheet("background-color: #0d0d0d;")
        scroll.setWidget(body)
        outer.addWidget(scroll, 1)

        layout = QVBoxLayout(body)
        layout.setSpacing(8)
        layout.setContentsMargins(20, 14, 20, 14)

        # ── 1. CONTAINER & FORMAT ──
        layout.addWidget(self._sec_header("CONTAINER & FORMAT"))
        layout.addWidget(self._tui_sep())

        # [P3-18] 컨테이너는 원래대로 **가로** 배치(임의 변경 아님).
        # 세로로 바꿨던 이유는 라벨이 382px를 요구해 잘렸기 때문이었는데,
        # 그건 **세로 배치가 아니라 라벨이 길어서** 생긴 문제였다.
        # 라벨을 짧게 되돌렸으므로 가로로 충분하다 — 300px 안에 들어간다.
        r_cont = QHBoxLayout()
        r_cont.addWidget(self._key_label("Container"))
        self.cb_container = self._make_combo(list(CONTAINER_OPTIONS))
        self.cb_container.currentIndexChanged.connect(
            lambda: self._apply_change("container", self.cb_container.currentData())
        )
        r_cont.addWidget(self.cb_container, 1)
        layout.addLayout(r_cont)

        r_res = QHBoxLayout()
        r_res.addWidget(self._key_label("Max Resolution"))
        self.cb_max_res = self._make_combo([
            ("none", "None (Source Max)"),
            ("2160", "4K (2160p)"),
            ("1440", "2K (1440p)"),
            ("1080", "1080p"),
            ("720", "720p"),
            ("480", "480p"),
            ("360", "360p"),
        ])
        self.cb_max_res.currentIndexChanged.connect(
            lambda: self._apply_change("max_video_res", self.cb_max_res.currentData())
        )
        r_res.addWidget(self.cb_max_res, 1)

        self.chk_pick = QCheckBox("Manual Select")
        self.chk_pick.setStyleSheet("color: #d4d4d4; font-size: 11px;")
        self.chk_pick.toggled.connect(lambda on: self._apply_change("pick_format", on))
        r_res.addWidget(self.chk_pick)
        layout.addLayout(r_res)

        r_sl = QHBoxLayout()
        r_sl.addWidget(self._key_label("Subtitles"))

        # [P3-18 · 잠금 표기는 고정이며 선택 항목이 **아니다**]
        # [사용자 확정] "자막 체크때 드롭다운에 sub:None 띄우면 안돼.
        #  자막 설정의 유일 진실은 체크박스 설정이야!!"
        # → 언어는 **자막**이고, 켜는 스위치는 **체크박스 하나**다.
        #   드롭다운은 "켜져 있을 때 어느 언어인가"만 정한다.
        #   꺼져 있으면 드롭다운은 **잠기고** `Sub: None`으로 고정 표기된다.
        #   `none`을 목록 항목으로 넣으면 "이걸 켜도 안 되는 건가?"라는
        #   잘못된 해석을 만든다 — 진실이 아닌 게 진실처럼 보인다.
        #   잠긴 표기는 **닫힌 상태에만** 보인다(메뉴는 아예 열리지 않는다).
        self.cb_sublangs = self._make_combo([
            ("all", "Sub: all"),
            ("ko,en", "Sub: ko+en"),
            ("ko", "Sub: ko"),
            ("en", "Sub: en"),
        ])
        self.cb_sublangs.currentIndexChanged.connect(
            self._on_subtitle_langs_changed
        )
        r_sl.addWidget(self.cb_sublangs, 1)

        self.cb_frags = self._make_combo([
            (4, "Frag: 4"),
            (1, "Frag: 1"),
            (8, "Frag: 8"),
            (16, "Frag: 16"),
        ])
        self.cb_frags.currentIndexChanged.connect(
            lambda: self._apply_change("concurrent_fragments", self.cb_frags.currentData())
        )
        r_sl.addWidget(self.cb_frags, 1)
        layout.addLayout(r_sl)

        # ── 2. COOKIE & CLIENT ──
        layout.addSpacing(6)
        layout.addWidget(self._sec_header("COOKIE & CLIENT"))
        layout.addWidget(self._tui_sep())

        r_cookie = QHBoxLayout()
        r_cookie.addWidget(self._key_label("Cookie Source"))
        self.lbl_cookie_status = QLabel(self._cookie_status_text())
        self.lbl_cookie_status.setStyleSheet("color: #ce9178; font-size: 11px;")
        r_cookie.addWidget(self.lbl_cookie_status, 1)

        self.cookie_buttons = []
        for text, func in [("View", self.view_cookie), ("Load", self.load_cookie), ("Reset", self.reset_cookie)]:
            btn = QPushButton(f"[ {text} ]")
            btn.setStyleSheet(theme.TUI_STYLE)
            btn.setProperty("class", "tui-tag")
            btn.clicked.connect(func)
            self.cookie_buttons.append(btn)
            r_cookie.addWidget(btn)
        layout.addLayout(r_cookie)

        # [v3.13.0] "YT Player Client" 선택 제거 — 순정 위임.
        # 클라이언트를 고르는 건 yt-dlp의 몫이다. 앱이 지정하면 순정 폴백
        # 체인(_DEFAULT_CLIENTS)이 덮어써져 순정이 못 고르는 상황을 앱이
        # 못 고르게 된다. 설정 화면에 두면 "이걸 바꾸면 유리하다"는 잘못된
        # 기대만 만든다 — 실제로는 순정보다 나쁘다.

        # ── 3. DOWNLOAD OPTIONS ──
        layout.addSpacing(6)
        layout.addWidget(self._sec_header("DOWNLOAD OPTIONS"))
        layout.addWidget(self._tui_sep())

        self.chk_sub = QCheckBox("Embed subtitles (SRT auto-convert + merge)")
        self.chk_thumb = QCheckBox("Embed thumbnail (cover art)")
        self.chk_chapters = QCheckBox("Embed chapters + metadata")
        self.chk_audio = QCheckBox("Audio only (extract MP3)")
        self.chk_dedup = QCheckBox("Auto-remove duplicate URLs")
        self.chk_fast = QCheckBox("Fast segmented download (multi-thread)")
        self.chk_auto_open = QCheckBox("Open download folder on finish")
        self.chk_sound = QCheckBox("Play notification sound on complete")

        self.chk_sub.toggled.connect(self._on_embed_subtitles_toggled)
        self.chk_thumb.toggled.connect(lambda v: self._apply_change("embed_thumbnail", v))
        self.chk_chapters.toggled.connect(lambda v: self._apply_change("embed_chapters", v))
        self.chk_audio.toggled.connect(self._on_audio_only_toggled)
        self.chk_dedup.toggled.connect(lambda v: self._apply_change("remove_duplicates", v))
        self.chk_fast.toggled.connect(lambda v: self._apply_change("fast_download", v))
        self.chk_auto_open.toggled.connect(lambda v: self._apply_change("auto_open_folder", v))
        self.chk_sound.toggled.connect(lambda v: self._apply_change("play_sound", v))

        chk_grid = QHBoxLayout()
        chk_col1 = QVBoxLayout()
        chk_col2 = QVBoxLayout()
        chk_col1.setSpacing(6)
        chk_col2.setSpacing(6)

        for w in [self.chk_sub, self.chk_thumb, self.chk_chapters, self.chk_audio]:
            w.setStyleSheet("color: #d4d4d4; font-size: 11px;")
            chk_col1.addWidget(w)

        for w in [self.chk_dedup, self.chk_fast, self.chk_auto_open, self.chk_sound]:
            w.setStyleSheet("color: #d4d4d4; font-size: 11px;")
            chk_col2.addWidget(w)

        chk_grid.addLayout(chk_col1)
        chk_grid.addSpacing(14)
        chk_grid.addLayout(chk_col2)
        layout.addLayout(chk_grid)

        # ── 4. AUTOMATION & UPDATE ──
        layout.addSpacing(6)
        layout.addWidget(self._sec_header("AUTOMATION & UPDATE"))
        layout.addWidget(self._tui_sep())

        r_comp = QHBoxLayout()
        r_comp.addWidget(self._key_label("Post-Action"))
        self.cb_completion = self._make_combo([
            ("none", "None (Idle)"),
            ("sleep", "Enter Sleep Mode"),
            ("shutdown", "Shutdown Computer"),
            ("exit_app", "Exit Program"),
        ])
        self.cb_completion.currentIndexChanged.connect(
            lambda: self._apply_change("completion_action", self.cb_completion.currentData())
        )
        r_comp.addWidget(self.cb_completion, 1)
        layout.addLayout(r_comp)

        r_upd = QHBoxLayout()
        r_upd.addWidget(self._key_label("Update Channel"))
        self.cb_update_channel = self._make_combo([
            ("stable", "Stable (Release)"),
            ("nightly", "Nightly (Latest bypass)"),
        ])
        self.cb_update_channel.currentIndexChanged.connect(
            lambda: self._apply_change("update_channel", self.cb_update_channel.currentData())
        )
        r_upd.addWidget(self.cb_update_channel, 1)

        self.chk_auto_update = QCheckBox("Check updates on launch")
        self.chk_auto_update.setStyleSheet("color: #d4d4d4; font-size: 11px;")
        self.chk_auto_update.toggled.connect(lambda on: self._apply_change("auto_update_check", on))
        r_upd.addWidget(self.chk_auto_update)
        layout.addLayout(r_upd)

        # ── 5. FILENAME TEMPLATE ──
        layout.addSpacing(6)
        layout.addWidget(self._sec_header("FILENAME TEMPLATE"))
        layout.addWidget(self._tui_sep())

        r_fn = QHBoxLayout()
        r_fn.addWidget(self._key_label("Pattern"))
        self.cb_prefix = self._make_combo([
            ("none", "Prefix: None"),
            ("uploader", "Prefix: [Channel]"),
            ("date_dash_uploader", "Prefix: YYYY-MM-DD [Channel]"),
            ("date_compact_uploader", "Prefix: YYYYMMDD [Channel]"),
            ("date_dash", "Prefix: YYYY-MM-DD"),
            ("date_compact", "Prefix: YYYYMMDD"),
        ])
        self.cb_prefix.currentIndexChanged.connect(
            lambda: self._apply_change("filename_prefix", self.cb_prefix.currentData())
        )
        r_fn.addWidget(self.cb_prefix, 2)

        self.cb_suffix = self._make_combo([
            ("id_res_fps", "Suffix: [ID] [Res] [fps]"),
            ("id_res", "Suffix: [ID] [Res]"),
            ("id", "Suffix: [ID]"),
        ])
        self.cb_suffix.currentIndexChanged.connect(
            lambda: self._apply_change("filename_suffix", self.cb_suffix.currentData())
        )
        r_fn.addWidget(self.cb_suffix, 2)
        layout.addLayout(r_fn)

        self.lbl_filename_preview = QLabel("Preview : title.mp4")
        self.lbl_filename_preview.setStyleSheet("color: #4ec9b0; font-size: 11px; padding-left: 120px;")
        layout.addWidget(self.lbl_filename_preview)

        self.cb_prefix.currentIndexChanged.connect(self.update_filename_preview)
        self.cb_suffix.currentIndexChanged.connect(self.update_filename_preview)
        self.cb_container.currentIndexChanged.connect(self.update_filename_preview)

        layout.addStretch()

        # 2. 하단 고정 풋터 액션 바
        outer.addWidget(self._tui_sep())

        footer = QWidget()
        footer.setStyleSheet("background-color: #0d0d0d;")
        footer_layout = QHBoxLayout(footer)
        footer_layout.setContentsMargins(18, 8, 18, 10)

        lbl_ver = QLabel(f"{config.APP_NAME} {config.APP_VERSION}")
        lbl_ver.setStyleSheet("color: #555555; font-size: 11px;")
        footer_layout.addWidget(lbl_ver)

        footer_layout.addStretch()

        btn_done = QPushButton("[ Close: Esc ]")
        btn_done.setProperty("class", "tui-tag")
        btn_done.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_done.clicked.connect(self.close)
        footer_layout.addWidget(btn_done)

        outer.addWidget(footer)

    # ── 비즈니스 로직 & 내부 헬퍼 ──────────────────────────────
    def update_filename_preview(self):
        today = datetime.datetime.now().astimezone()
        date_dash = today.strftime("%Y-%m-%d")
        date_compact = today.strftime("%Y%m%d")

        prefix_map = {
            "none": "",
            "uploader": "[Channel] ",
            "date_dash_uploader": f"{date_dash} [Channel] ",
            "date_compact_uploader": f"{date_compact} [Channel] ",
            "date_dash": f"{date_dash} ",
            "date_compact": f"{date_compact} ",
        }
        suffix_map = {
            "id_res_fps": " [PLCAxEuddBvAs] [1080p] [60fps]",
            "id_res": " [PLCAxEuddBvAs] [1080p]",
            "id": " [PLCAxEuddBvAs]",
        }
        p_text = prefix_map.get(self.cb_prefix.currentData(), "")
        s_text = suffix_map.get(self.cb_suffix.currentData(), "")
        ext = self.cb_container.currentData() or "mp4"
        self.lbl_filename_preview.setText(f"Preview : {p_text}Video_Title{s_text}.{ext}")

    def load_settings(self):
        def set_combo(cb, val):
            idx = cb.findData(val)
            if idx >= 0:
                cb.setCurrentIndex(idx)

        set_combo(self.cb_container, self.cfg.get("container", "mkv"))
        set_combo(self.cb_completion, self.cfg.get("completion_action", "none"))
        set_combo(self.cb_prefix, self.cfg.get("filename_prefix", "none"))
        set_combo(self.cb_suffix, self.cfg.get("filename_suffix", "id"))
        set_combo(self.cb_update_channel, self.cfg.get("update_channel", "stable"))
        set_combo(self.cb_max_res, self.cfg.get("max_video_res", "none"))
        set_combo(self.cb_sublangs, self.cfg.get("subtitle_langs", "all"))
        set_combo(self.cb_frags, self.cfg.get("concurrent_fragments", 4))
        self.chk_pick.setChecked(self.cfg.get("pick_format", False))

        self.chk_sub.setChecked(self.cfg.get("embed_subtitles", False))
        # [P3-18] 체크 로드 직후 잠금 상태를 맞춘다. 이게 없으면 체크가 꺼진
        # 상태로 열어도 드롭다운이 살아 있고 `Sub: ko`가 그대로 보인다 —
        # 아무 효과 없는 설정을 고르게 되는 그 빵점(사용자 지적)이 남는다.
        self._sync_subtitle_lock()
        self.chk_thumb.setChecked(self.cfg.get("embed_thumbnail", False))
        self.chk_chapters.setChecked(self.cfg.get("embed_chapters", True))
        self.chk_audio.setChecked(self.cfg.get("audio_only", False))
        self.chk_dedup.setChecked(self.cfg.get("remove_duplicates", True))
        self.chk_fast.setChecked(self.cfg.get("fast_download", True))
        self.chk_auto_open.setChecked(self.cfg.get("auto_open_folder", True))
        self.chk_sound.setChecked(self.cfg.get("play_sound", True))
        self.chk_auto_update.setChecked(self.cfg.get("auto_update_check", True))
        self.update_filename_preview()

    def view_cookie(self):
        cookie_src = self.cfg.get("browser_cookie", "none")
        content = "no cookies loaded."
        if cookie_src == "cookie_file" and os.path.exists(self.cfg.get("cookie_file_path", "")):
            try:
                with open(self.cfg["cookie_file_path"], "r", encoding="utf-8") as f:
                    file_size = os.path.getsize(self.cfg["cookie_file_path"])
                    content = f.read(5000) + ("\n... (truncated)" if file_size > 5000 else "")
            except Exception as ex:  # noqa: BLE001
                content = f"file read error: {ex}"
        elif cookie_src not in ["none", "auto"]:
            try:
                # [교정] 인라인 import get_browser_cookies 제거
                cookie_data = get_browser_cookies()
                if cookie_data:
                    lines = []
                    for host, kv_dict in cookie_data.items():
                        lines.append(f"[{host}]")
                        for k, v in kv_dict.items():
                            lines.append(f"  {k} = {v}")
                        lines.append("")
                    content = f"[{cookie_src}] extracted browser cookies:\n\n" + "\n".join(lines)
                else:
                    content = f"[{cookie_src}] browser returned no cookies (running browser or permission denied)"
            except Exception as ex:  # noqa: BLE001
                content = f"cookie lookup error: {ex}"

        viewer = CookieViewerDialog("Cookie Viewer (details)", content, self)
        viewer.exec()

    def load_cookie(self):
        dlg = CookieSelectDialog(self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.cfg["browser_cookie"] = dlg.selected_type
            self.cfg["cookie_file_path"] = dlg.selected_path
            self.save_cfg()
            self._refresh_cookie_status()
            names = {"cookie_file": "Cookies.txt"}
            src_name = names.get(dlg.selected_type, dlg.selected_type)
            notice = TuiNoticeDialog(
                self,
                title="ChzzkTube",
                text=f"\u2713 Cookie configured.\n({src_name})",
                alt_label="View",
            )
            if notice.exec() == TuiNoticeDialog.RESULT_ALT:
                self.view_cookie()

    def reset_cookie(self):
        self.cfg["browser_cookie"] = "none"
        self.cfg["cookie_file_path"] = ""
        self.save_cfg()
        self._refresh_cookie_status()
        show_info_message(self, "Reset", "Cookie cleared.")

    def _cookie_status_text(self):
        src = self.cfg.get("browser_cookie", "none")
        names = {
            "none": "None",
            "auto": "Auto (browser)",
            "cookie_file": "Cookies.txt",
        }
        label = names.get(src, f"Browser ({src})")
        if src == "cookie_file" and self.cfg.get("cookie_file_path"):
            label += f" \u2014 {os.path.basename(self.cfg['cookie_file_path'])}"
        return f"Current: {label}"

    def _refresh_cookie_status(self):
        self.lbl_cookie_status.setText(self._cookie_status_text())

    def _apply_change(self, key, value):
        if getattr(self, "_loading", False):
            return
        self.cfg[key] = value
        self.save_cfg()

    # ── 자막: 체크박스가 유일한 진실 (P3-18) ────────────────────────────
    _SUB_LOCKED_TEXT = "Sub: None"

    def _on_embed_subtitles_toggled(self, on: bool) -> None:
        """`Embed subtitles` 체크 → 드롭다운 잠금/해제.

        [사용자 확정] "자막 설정의 유일 진실은 체크박스 설정이야!!"
        실측 근거: `embed_subtitles=False`면 `writesubtitles`조차 설정되지
        않아 **자막을 아예 받지 않는다**(별도 .srt도 안 생긴다).
        → 체크가 꺼졌는데 드롭다운이 살아 있으면, 아무 효과가 없는 설정을
        고르게 만든다. 그게 빵점이다. 확실히 잠근다.
        """
        self._apply_change("embed_subtitles", on)
        self._sync_subtitle_lock()

    def _sync_subtitle_lock(self) -> None:
        """체크 상태에 맞춰 자막 드롭다운을 잠그고 표기를 고정한다.

        [왜 setItemText로 덮어쓰지 않는가] 닫힌 라벨을 `Sub: None`으로
        바꾸면 **원본이 사라져** 체크를 되돌렸을 때 되살릴 수 없다.
        → 원본을 `_sub_original_label`에 기억하고, **뷰를 그리는 시점**에
        대체 텍스트를 끼워 넣는다(`CustomComboBox.set_display_override`).
        설정값(`currentData`)은 **한 번도 건드리지 않는다** — 잠근 동안
        언어를 바꾸지 않으므로, 체크를 켜면 원래 설정이 그대로 살아 있다.
        """
        cb = self.cb_sublangs
        enabled = bool(self.chk_sub.isChecked())
        cb.setEnabled(enabled)
        if enabled:
            cb.set_display_override(None)
            cb.setToolTip("")
            idx = cb.findData(self.cfg.get("subtitle_langs", "all"))
            if idx >= 0 and idx != cb.currentIndex():
                cb.setCurrentIndex(idx)
        else:
            # [잠김] 닫힌 상태에 `Sub: None`을 보인다. 메뉴는 아예 열리지
            # 않는다(setEnabled(False)). 값은 그대로다.
            cb.set_display_override(self._SUB_LOCKED_TEXT)
            cb.setToolTip("Enable 'Embed subtitles' to choose subtitle languages")

    def _on_subtitle_langs_changed(self) -> None:
        """드롭다운 변경 — 잠겨 있으면 무시한다(방어적)."""
        if not self.chk_sub.isChecked():
            return  # 잠긴 상태에서 값이 바뀌면 안 된다
        self._apply_change("subtitle_langs", self.cb_sublangs.currentData())

    def _on_audio_only_toggled(self, on):
        self._apply_change("audio_only", on)
        self.update_ui_state()


class VerboseLogWindow(QDialog):
    """상세(Full Detailed) 로그 전용 서브 윈도우 — 메인 뷰에서 상세 로그 탭을
    분리해 접근한다(F12). MainWindow가 외부로 유출하는 상세 로그를 그대로
    미러링하며, 항상 하단(최신)을 팔로우한다."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Full Log (F12)")
        self.resize(760, 480)
        self.setStyleSheet(theme.DIALOG_BG_QSS)
        self.setFont(theme.get_tui_font(10))

        self.te = QTextEdit(self)
        self.te.setReadOnly(True)
        self.te.setStyleSheet(theme.TE_CONTENT_QSS)
        self.te.setFont(theme.get_tui_font(10))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)
        layout.addWidget(self.te)

        btn_row = QHBoxLayout()
        self.lbl_info = QLabel("")
        self.lbl_info.setStyleSheet("color: #888888; font-size: 11px;")
        self.lbl_info.setFont(theme.get_tui_font(10))
        btn_close = QPushButton("[ Close: Esc ]")
        btn_close.setProperty("class", "tui-tag")
        btn_close.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_close.setStyleSheet(theme.TUI_STYLE)
        btn_close.setFont(theme.get_tui_font(10))
        btn_close.clicked.connect(self.close)

        btn_row.addWidget(self.lbl_info)
        btn_row.addStretch(1)
        btn_row.addWidget(btn_close)
        layout.addLayout(btn_row)

        # 갱신형 라인 추적: component_id -> block number
        self._status_lines: dict[str, int] = {}

    def append(self, msg, is_status=False, component_id: str | None = None):
        if not msg:
            return
        if is_status and component_id:
            # 갱신형: component_id로 기존 라인 찾기/생성
            doc = self.te.document()
            cursor = self.te.textCursor()
            
            if component_id in self._status_lines:
                # 기존 블록 찾아서 내용 교체
                block_num = self._status_lines[component_id]
                block = doc.findBlockByNumber(block_num)
                if block.isValid():
                    cursor.setPosition(block.position())
                    cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor)
                    cursor.removeSelectedText()
                    cursor.insertText(str(msg))
                else:
                    # 블록이 없으면 새로 추가
                    cursor.movePosition(QTextCursor.MoveOperation.End)
                    cursor.insertBlock()
                    cursor.insertText(str(msg))
                    self._status_lines[component_id] = doc.blockCount() - 1
            else:
                # 새로 추가
                cursor.movePosition(QTextCursor.MoveOperation.End)
                cursor.insertBlock()
                cursor.insertText(str(msg))
                self._status_lines[component_id] = doc.blockCount() - 1
        elif is_status and not component_id:
            # 기존 방식: 마지막 줄만 갱신 (하위 호환)
            cursor = self.te.textCursor()
            cursor.movePosition(QTextCursor.MoveOperation.End)
            cursor.movePosition(QTextCursor.MoveOperation.StartOfBlock, QTextCursor.MoveMode.KeepAnchor)
            cursor.removeSelectedText()
            cursor.insertText(str(msg))
        else:
            self.te.append(msg)
        sb = self.te.verticalScrollBar()
        sb.setValue(sb.maximum())
        self.lbl_info.setText(f"mirroring — {self.te.document().blockCount()} lines")

    def set_content(self, text):
        self.te.setPlainText(text)
        self._status_lines.clear()
        self.lbl_info.setText(f"buffer — {self.te.document().blockCount()} lines")
