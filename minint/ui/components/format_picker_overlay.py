# minint/ui/components/format_picker_overlay.py
"""[v4.0.0] 수동 포맷 선택 픽셀 렌더링 오버레이 (Pixel-rendered Format Picker).

Clean 2-Line 콘솔 텍스트를 오염시키지 않고, yt-dlp의 비디오/오디오 스트림 스펙을
좌우 2열 모노스페이스 박스로 픽셀 단위 렌더링하여 마우스/키보드로 직관적으로 선택할 수 있는 다이얼로그.

[v4.0.0][12] 설계 계약:
- 행 데이터(`FormatRow`)와 좌표 산출(geometry)은 **순수 Python**이 소유한다.
- Qt는 `QPainter` 출력 백엔드와 이벤트 전달 계층으로만 사용한다.
- 따라서 아래 `FormatRow` / `normalize_*_formats()` 는 QWidget 인스턴스를 만들지 않는다.
"""

from dataclasses import dataclass
from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)

from minint.core.media import short_codec
from minint.ui import theme

# ── 표시 태그 SSOT ────────────────────────────────────────────────
TAG_BEST = "[BEST]"
TAG_COMPAT = "[COMPAT]"


@dataclass(frozen=True)
class FormatRow:
    """포맷 한 행의 순수 데이터 (조판 소유).

    Qt 위젯을 알지 않는다. `id` 는 확정 시 MainWindow로 방출되는 값이며,
    나머지 필드는 모두 **표시용으로 정규화된 문자열**이다.
    """

    id: str
    res: str = "-"
    fps: str = "-"
    codec: str = "-"
    ext: str = "-"
    bitrate: str = "-"
    tag: str = ""
    is_fallback: bool = False

    def video_cells(self) -> tuple:
        """비디오 컬럼 셀 (ID, RES, FPS, BITRATE, CODEC, EXT)."""
        return (self.id, self.res, self.fps, self.bitrate, self.codec, self.ext)

    def audio_cells(self) -> tuple:
        """오디오 컬럼 셀 (ID, BITRATE, CODEC, EXT)."""
        return (self.id, self.bitrate, self.codec, self.ext)


def _bitrate_text(value) -> str:
    """비트레이트를 표시 문자열로 정규화 (기존 `_populate_data` 규칙 이관)."""
    try:
        br = int(value or 0)
    except (TypeError, ValueError):
        return "-"
    if br <= 0:
        return "-"
    if br >= 1000:
        return f"{br / 1000:.1f}M"
    return f"{br}k"


def _audio_bitrate_text(value) -> str:
    """오디오 비트레이트 표시 문자열 (k 단위 유지 규칙 이관)."""
    try:
        br = int(value or 0)
    except (TypeError, ValueError):
        return "-"
    if br <= 0:
        return "-"
    if br >= 1000:
        return f"{round(br / 1000)}k"
    return f"{br}k"


def normalize_video_formats(v_list) -> list:
    """yt-dlp 비디오 포맷 dict → `FormatRow` 리스트.

    빈 입력 시 `id == "none"` fallback 행을 반환한다. 원본 dict는 수정하지 않는다.
    """
    rows = []
    for idx, f in enumerate(v_list or []):
        f = f or {}
        fid = str(f.get("format_id") or f.get("id") or "?")
        height = int(f.get("height") or 0)
        fps = f.get("fps") or 0
        try:
            fps_str = str(round(float(fps))) if fps else "-"
        except (TypeError, ValueError):
            fps_str = "-"
        vcodec = short_codec(f.get("vcodec"))
        ext = str(f.get("ext") or "mp4")
        tag = TAG_BEST if idx == 0 else (TAG_COMPAT if vcodec == "H264" else "")
        rows.append(
            FormatRow(
                id=fid,
                res=f"{height}p" if height else "audio",
                fps=fps_str,
                codec=vcodec,
                ext=ext,
                bitrate=_bitrate_text(f.get("tbr") or f.get("bitrate") or 0),
                tag=tag,
            )
        )
    if not rows:
        rows.append(FormatRow(id="none", res="-", fps="-", codec="-", ext="-",
                              bitrate="-", tag="", is_fallback=True))
    return rows


def normalize_audio_formats(a_list) -> list:
    """yt-dlp 오디오 포맷 dict → `FormatRow` 리스트.

    빈 입력 시 `id == "auto"` fallback 행을 반환한다. 원본 dict는 수정하지 않는다.
    """
    rows = []
    for idx, f in enumerate(a_list or []):
        f = f or {}
        fid = str(f.get("format_id") or f.get("id") or "?")
        raw_acodec = str(f.get("acodec") or "")
        acodec = short_codec(raw_acodec)
        ext = str(f.get("ext") or "m4a")
        is_aac = "AAC" in acodec or "aac" in raw_acodec.lower()
        tag = TAG_BEST if idx == 0 else (TAG_COMPAT if is_aac else "")
        rows.append(
            FormatRow(
                id=fid,
                res="-",
                fps="-",
                codec=acodec,
                ext=ext,
                bitrate=_audio_bitrate_text(
                    f.get("abr") or f.get("tbr") or f.get("bitrate") or 0
                ),
                tag=tag,
            )
        )
    if not rows:
        rows.append(FormatRow(id="auto", res="-", fps="-", codec="-", ext="-",
                              bitrate="-", tag="", is_fallback=True))
    return rows


# ── geometry SSOT (Task 2) ─────────────────────────────────────────
# 좌표는 모두 정수 픽셀이며, paint와 hit-test가 이 값들을 공유한다.

#: 좌/우 컬럼의 셀 문자 폭 (모노스페이스 기준 슬롯 수)
VIDEO_COL_WIDTHS = (5, 9, 5, 10, 11, 6)   # ID RES FPS BITRATE CODEC EXT
AUDIO_COL_WIDTHS = (5, 10, 12, 6)         # ID BITRATE CODEC EXT
#: 두 컬럼(비디오/오디오) 사이의 세로 구분선 슬롯 간격
COLUMN_GAP_SLOTS = 3
#: 행 높이(px)
ROW_HEIGHT = 18
#: 상단 여백/섹션 간격(px)
PAD_X = 12
PAD_TOP = 10
SECTION_GAP = 10
HEADER_ROW_HEIGHT = 16
TITLE_HEIGHT = 22
ACTIVE_HEIGHT = 24
FOOTER_HEIGHT = 22


@dataclass(frozen=True)
class ColumnSpec:
    """컬럼 하나가 차지하는 칸 목록과 픽셀 구간."""

    title: str
    headers: tuple
    widths: tuple          # 셀 문자 폭
    x: int                 # 첫 셀 x (px)
    char_w: int            # 한 칸 픽셀 폭

    @property
    def cell_count(self) -> int:
        return len(self.widths)

    def cell_x(self, cell: int) -> int:
        """특정 셀의 시작 x 좌표 (px)."""
        return self.x + char_slots_to_px(sum(self.widths[:cell]), self.char_w)

    @property
    def width_px(self) -> int:
        """컬럼 전체 픽셀 폭."""
        return char_slots_to_px(sum(self.widths), self.char_w)

    @property
    def header_text(self) -> str:
        """헤더 행 문자열 (셀 폭에 맞춰 정렬)."""
        return " ".join(
            h.ljust(w) for h, w in zip(self.headers, self.widths)
        )


def char_slots_to_px(slots: int, char_w: int) -> int:
    """문자 슬롯 수를 정수 픽셀로 환산."""
    return int(slots) * int(char_w)


def compute_column_x(video_slots: int, char_w: int) -> tuple:
    """좌(VIDEO) / 우(AUDIO) 컬럼의 시작 x 좌표를 반환한다.

    반환값은 항상 정수 픽셀 2개이며, 입력 순서와 무관하게 결정적이다.
    `char_w` 가 0 이하이면 최소 1px 로 클램프되어 두 컬럼이 겹치지 않는다.
    """
    char_w = max(int(char_w), 1)
    video_x = int(PAD_X)
    audio_x = (
        video_x
        + char_slots_to_px(video_slots, char_w)
        + int(COLUMN_GAP_SLOTS * char_w)
    )
    return (int(video_x), int(audio_x))


def compute_section_specs(char_w: int) -> tuple:
    """비디오/오디오 `ColumnSpec` 쌍을 산출한다.

    헤더와 데이터 행이 **동일한** `ColumnSpec` 를 공유하므로 열 정렬이 보장된다.
    """
    char_w = max(int(char_w), 1)
    video_x, audio_x = compute_column_x(sum(VIDEO_COL_WIDTHS), char_w)
    video = ColumnSpec(
        title="VIDEO FORMATS",
        headers=("ID", "RES", "FPS", "BITRATE", "CODEC", "EXT"),
        widths=VIDEO_COL_WIDTHS,
        x=video_x,
        char_w=char_w,
    )
    audio = ColumnSpec(
        title="AUDIO FORMATS",
        headers=("ID", "BITRATE", "CODEC", "EXT"),
        widths=AUDIO_COL_WIDTHS,
        x=audio_x,
        char_w=char_w,
    )
    return (video, audio)


def compute_row_y(index: int, char_w: int, n_rows: int) -> int:
    """데이터 `index` 행의 y 좌표(px)를 반환한다.

    `index` 가 범위를 벗어나면 마지막 행으로 클램프된다.
    """
    char_w = max(int(char_w), 1)
    first_row_y = (
        PAD_TOP
        + TITLE_HEIGHT
        + ACTIVE_HEIGHT
        + SECTION_GAP
        + HEADER_ROW_HEIGHT
        + SECTION_GAP
    )
    idx = max(int(index), 0)
    n_rows = max(int(n_rows), 1)
    if idx >= n_rows:
        idx = n_rows - 1
    return int(first_row_y + idx * ROW_HEIGHT)


def compute_body_top(char_w: int) -> int:
    """데이터 행 영역 시작 y(px)."""
    char_w = max(int(char_w), 1)
    return compute_row_y(0, char_w, 1)


def get_row_rect(spec: ColumnSpec, index: int, char_w: int) -> tuple:
    """행 사각형을 `(x, y, w, h)` 정수 튜플로 반환한다."""
    y = compute_row_y(index, char_w, 10**6)
    width = spec.width_px
    if spec.cell_count == len(AUDIO_COL_WIDTHS):
        # 오디오 컬럼은 TAG 를 본문 뒤에 덧붙인다.
        width += char_slots_to_px(1 + len(TAG_BEST), spec.char_w)
    return (int(spec.x), int(y), int(width), int(ROW_HEIGHT))


def hit_test(x: int, y: int, specs: tuple, char_w: int, n_rows: int) -> Optional[tuple]:
    """마우스 좌표 → `(column, index)` 또는 `None`.

    `column` 은 `"video"` / `"audio"` 문자열이다. 어느 행 사각형에도
    속하지 않으면 `None` 을 반환한다.
    """
    x = int(x)
    y = int(y)
    n_rows = max(int(n_rows), 1)
    top = compute_body_top(char_w)
    if y < top:
        return None
    index = (y - top) // ROW_HEIGHT
    if index >= n_rows:
        return None
    for key, spec in zip(("video", "audio"), specs):
        rx, ry, rw, _rh = get_row_rect(spec, index, char_w)
        if ry != compute_row_y(index, char_w, n_rows):
            continue
        if rx <= x < rx + rw:
            return (key, int(index))
    return None


class FormatPickerOverlay(QWidget):
    """콘솔 내부에 렌더링되는 yt-dlp 스트림 포맷 선택 박스."""

    # (video_format_id, audio_format_id) 확정 방출
    format_confirmed = Signal(str, str)
    format_cancelled = Signal()

    def __init__(self, v_list: list, a_list: list, parent=None) -> None:
        super().__init__(parent)
        self.v_list = list(v_list or [])
        self.a_list = list(a_list or [])
        self._selected_v_id = "auto"
        self._selected_a_id = "auto"

        self.setWindowFlags(Qt.WindowType.Widget)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setMinimumSize(720, 320)
        self.setStyleSheet("""
            QWidget {
                background-color: #0e1117;
                border: 1px solid #30363d;
                border-radius: 6px;
            }
            QLabel {
                font-family: 'Cascadia Mono', monospace;
                color: #c9d1d9;
            }
            QListWidget {
                background-color: #161b22;
                border: 1px solid #21262d;
                border-radius: 4px;
                color: #c9d1d9;
                font-family: 'Cascadia Mono', monospace;
                font-size: 11px;
                outline: none;
                padding: 4px;
            }
            QListWidget::item {
                padding: 4px 6px;
                border-radius: 3px;
            }
            QListWidget::item:hover {
                background-color: #21262d;
                color: #58a6ff;
            }
            QListWidget::item:selected {
                background-color: #1f6feb;
                color: #ffffff;
                font-weight: bold;
            }
        """)

        self._init_ui()
        self._populate_data()

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)

        # ── 상단 헤더 & ACTIVE 프리뷰 ──
        header_box = QHBoxLayout()
        title_lbl = QLabel("┌─ [ MANUAL FORMAT SELECT ]")
        title_lbl.setStyleSheet("color: #58a6ff; font-weight: bold; font-size: 12px;")
        header_box.addWidget(title_lbl)
        header_box.addStretch()
        layout.addLayout(header_box)

        self.lbl_active = QLabel("Loading...")
        self.lbl_active.setStyleSheet("""
            background-color: #161b22;
            border: 1px solid #30363d;
            border-radius: 4px;
            padding: 6px 10px;
            color: #7ee787;
            font-weight: bold;
            font-size: 11px;
        """)
        layout.addWidget(self.lbl_active)

        # ── 중앙 2열 분할 레이아웃 ──
        body_box = QHBoxLayout()
        body_box.setSpacing(12)

        # 1) 좌측: 비디오 열
        v_col = QVBoxLayout()
        v_col.setSpacing(4)
        self.lbl_v_header = QLabel("▶ VIDEO FORMATS (Focus)")
        self.lbl_v_header.setStyleSheet("color: #58a6ff; font-weight: bold; font-size: 11px;")
        v_sub_header = QLabel(
            f"{'ID':<4} {'RES':<8} {'FPS':<4} {'BITRATE':<9} {'CODEC':<10} {'EXT':<4}"
        )
        v_sub_header.setStyleSheet("color: #8b949e; font-size: 10px; padding-left: 6px;")
        self.list_video = QListWidget()
        self.list_video.setFont(theme.get_tui_font(10))
        self.list_video.itemSelectionChanged.connect(self._on_selection_changed)
        self.list_video.itemDoubleClicked.connect(lambda _: self._confirm_selection())
        v_col.addWidget(self.lbl_v_header)
        v_col.addWidget(v_sub_header)
        v_col.addWidget(self.list_video)
        body_box.addLayout(v_col, stretch=5)

        # 2) 우측: 오디오 열
        a_col = QVBoxLayout()
        a_col.setSpacing(4)
        self.lbl_a_header = QLabel("  AUDIO FORMATS")
        self.lbl_a_header.setStyleSheet("color: #8b949e; font-weight: bold; font-size: 11px;")
        a_sub_header = QLabel(
            f"{'ID':<4} {'BITRATE':<8} {'CODEC':<11} {'EXT':<4}"
        )
        a_sub_header.setStyleSheet("color: #8b949e; font-size: 10px; padding-left: 6px;")
        self.list_audio = QListWidget()
        self.list_audio.setFont(theme.get_tui_font(10))
        self.list_audio.itemSelectionChanged.connect(self._on_selection_changed)
        self.list_audio.itemDoubleClicked.connect(lambda _: self._confirm_selection())
        a_col.addWidget(self.lbl_a_header)
        a_col.addWidget(a_sub_header)
        a_col.addWidget(self.list_audio)
        body_box.addLayout(a_col, stretch=4)

        layout.addLayout(body_box)

        # ── 하단 단축키 가이드 바 ──
        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet("background-color: #21262d; max-height: 1px;")
        layout.addWidget(sep)

        hint_lbl = QLabel("[↑/↓] Navigate  │  [Tab] Switch Video/Audio  │  [Enter] Confirm & Download  │  [Esc] Cancel")
        hint_lbl.setStyleSheet("color: #8b949e; font-size: 10px; padding-top: 2px;")
        hint_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(hint_lbl)

    def _populate_data(self) -> None:
        """비디오 및 오디오 포맷 리스트 위젯 채우기."""
        # 비디오 채우기
        if self.v_list:
            for idx, f in enumerate(self.v_list):
                fid = str(f.get("format_id") or f.get("id") or "?")
                height = int(f.get("height") or 0)
                fps = f.get("fps") or 0
                res = f"{height}p" if height else "audio"
                fps_str = str(round(float(fps))) if fps else "-"
                tbr = int(f.get("tbr") or f.get("bitrate") or 0)
                br_str = f"{tbr / 1000:.1f}M" if tbr >= 1000 else (f"{tbr}k" if tbr > 0 else "-")
                vcodec = short_codec(f.get("vcodec"))
                ext = str(f.get("ext") or "mp4")
                tag = " [BEST]" if idx == 0 else (" [COMPAT]" if vcodec == "H264" else "")

                row_text = f"{fid:<4} {res:<8} {fps_str:<4} {br_str:<9} {vcodec:<10} {ext:<4}{tag}"
                item = QListWidgetItem(row_text)
                item.setData(Qt.ItemDataRole.UserRole, fid)
                item.setData(Qt.ItemDataRole.UserRole + 1, f)
                self.list_video.addItem(item)
            self.list_video.setCurrentRow(0)
        else:
            item = QListWidgetItem("none (audio only)")
            item.setData(Qt.ItemDataRole.UserRole, "none")
            self.list_video.addItem(item)
            self.list_video.setCurrentRow(0)

        # 오디오 채우기
        if self.a_list:
            for idx, f in enumerate(self.a_list):
                fid = str(f.get("format_id") or f.get("id") or "?")
                abr = int(f.get("abr") or f.get("tbr") or f.get("bitrate") or 0)
                br_str = f"{abr}k" if 0 < abr < 1000 else (f"{round(abr / 1000)}k" if abr >= 1000 else "-")
                acodec = short_codec(f.get("acodec"))
                ext = str(f.get("ext") or "m4a")
                tag = " [BEST]" if idx == 0 else (" [COMPAT]" if "AAC" in acodec or "aac" in str(f.get("acodec", "")).lower() else "")

                row_text = f"{fid:<4} {br_str:<8} {acodec:<11} {ext:<4}{tag}"
                item = QListWidgetItem(row_text)
                item.setData(Qt.ItemDataRole.UserRole, fid)
                item.setData(Qt.ItemDataRole.UserRole + 1, f)
                self.list_audio.addItem(item)
            self.list_audio.setCurrentRow(0)
        else:
            item = QListWidgetItem("auto (default audio)")
            item.setData(Qt.ItemDataRole.UserRole, "auto")
            self.list_audio.addItem(item)
            self.list_audio.setCurrentRow(0)

        self._current_focus = "video"
        self.list_video.setFocus()
        self._update_focus_indicators()
        self._on_selection_changed()

    def _update_focus_indicators(self) -> None:
        """현재 포커스에 따라 컬럼 헤더 하이라이트 갱신."""
        if getattr(self, "_current_focus", "video") == "video":
            self.lbl_v_header.setText("▶ VIDEO FORMATS (Focus)")
            self.lbl_v_header.setStyleSheet("color: #58a6ff; font-weight: bold; font-size: 11px;")
            self.lbl_a_header.setText("  AUDIO FORMATS")
            self.lbl_a_header.setStyleSheet("color: #8b949e; font-weight: bold; font-size: 11px;")
        else:
            self.lbl_v_header.setText("  VIDEO FORMATS")
            self.lbl_v_header.setStyleSheet("color: #8b949e; font-weight: bold; font-size: 11px;")
            self.lbl_a_header.setText("▶ AUDIO FORMATS (Focus)")
            self.lbl_a_header.setStyleSheet("color: #58a6ff; font-weight: bold; font-size: 11px;")

    def _on_selection_changed(self) -> None:
        """선택 행 변경 시 상단 ACTIVE 프리뷰 라벨 업데이트."""
        v_item = self.list_video.currentItem()
        a_item = self.list_audio.currentItem()

        v_desc = "-"
        if v_item:
            self._selected_v_id = v_item.data(Qt.ItemDataRole.UserRole)
            f = v_item.data(Qt.ItemDataRole.UserRole + 1) or {}
            height = f.get("height")
            fps = f.get("fps")
            fps_str = f"p{round(float(fps))}" if fps else "p"
            res = f"{height}{fps_str}" if height else "audio"
            vcodec = short_codec(f.get("vcodec"))
            v_desc = f"#{self._selected_v_id} {res} {vcodec}"

        a_desc = "-"
        if a_item:
            self._selected_a_id = a_item.data(Qt.ItemDataRole.UserRole)
            f = a_item.data(Qt.ItemDataRole.UserRole + 1) or {}
            abr = f.get("abr") or f.get("tbr") or ""
            abr_str = f"{abr}k" if abr else ""
            acodec = short_codec(f.get("acodec"))
            a_desc = f"#{self._selected_a_id} {acodec} {abr_str}".strip()

        self.lbl_active.setText(f"[Video: {v_desc}]  +  [Audio: {a_desc}]")

    def _confirm_selection(self) -> None:
        """선택 확정 후 다이얼로그 닫기."""
        self.format_confirmed.emit(str(self._selected_v_id), str(self._selected_a_id))
        self.close()

    def _cancel_selection(self) -> None:
        """선택 취소 후 다이얼로그 닫기."""
        self.format_cancelled.emit()
        self.close()

    def keyPressEvent(self, event) -> None:
        """키보드 내비게이션 및 단축키 핸들링."""
        key = event.key()
        if key in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
            if getattr(self, "_current_focus", "video") == "video":
                self._current_focus = "audio"
                self.list_audio.setFocus()
            else:
                self._current_focus = "video"
                self.list_video.setFocus()
            self._update_focus_indicators()
            event.accept()
            return
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._confirm_selection()
            event.accept()
            return
        if key == Qt.Key.Key_Escape:
            self._cancel_selection()
            event.accept()
            return
        super().keyPressEvent(event)
        self._update_focus_indicators()
