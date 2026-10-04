# minint/ui/components/format_picker_overlay.py
"""[v4.0.0] 수동 포맷 선택 픽셀 렌더링 오버레이 (Pixel-rendered Format Picker).

Clean 2-Line 콘솔 텍스트를 오염시키지 않고, yt-dlp의 비디오/오디오 스트림 스펙을
좌우 2열 모노스페이스 박스로 픽셀 단위 렌더링하여 마우스/키보드로 직관적으로 선택할 수 있는 다이얼로그.
"""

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
