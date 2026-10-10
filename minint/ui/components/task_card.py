### task_card.py - 4줄 고정 높이 순백 모노크롬 TaskCardWidget
"""다중 다운로드 파이프라인의 개별 작업 카드 TUI 위젯.

ADR-17-02 규격에 따라 4줄 고정 높이(72px = 4 * 18.0px) 불변식을 유지하며,
5대 상태(READY, DOWNLOADING, FINISHED, PAUSED, FAILED/ABORTED)별
순백 모노크롬 기호 버튼(▷, ⌥, ↗, ❙❙, ▶, ⟳, ✕)을 노출한다.

- Guardrail 6: 인라인 QSS 0건. 모든 스타일은 theme.py 및 Qt 프로퍼티로 제어.
- Guardrail 3, 4: 버튼 동작 시 action_requested(action_name, task_id) 시그널만 방출.
"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from minint.core.task_model import DownloadTask, TaskState
from minint.ui.theme import TASK_CARD_H, TUI_ROW_H, get_tui_font


def render_gauge_bar(pct: float, width: int = 16) -> str:
    """TUI 스타일 진행률 게이지 바 문자열을 생성한다."""
    if pct <= 0.0:
        return "┈┈" * (width // 2)
    if pct >= 100.0:
        return "━" * width
    filled = int(width * (pct / 100.0))
    filled = max(0, min(width - 1, filled))
    empty = width - filled - 1
    return "━" * filled + "╸" + "┈" * empty


class TaskCardWidget(QFrame):
    """4줄 고정 높이(72px) 순백 모노크롬 TUI 태스크 카드 위젯."""

    action_requested = Signal(str, str)  # (action_name, task_id)

    GUTTER_WIDTH = 76
    SEP_WIDTH = 14

    def __init__(self, task: DownloadTask | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.task: DownloadTask | None = task

        self.setProperty("tuiRole", "task-card")
        self.setFixedHeight(TASK_CARD_H)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        self._init_ui()
        if self.task is not None:
            self.refresh_ui()

    def _init_ui(self) -> None:
        font = get_tui_font()
        self.setFont(font)

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # ── 1행: 플랫폼 Gutter + Sep + 상태 배지 + [작성자] · 제목 ──
        row1 = QWidget(self)
        row1.setFixedHeight(int(TUI_ROW_H))
        l1 = QHBoxLayout(row1)
        l1.setContentsMargins(0, 0, 0, 0)
        l1.setSpacing(6)

        self.lbl_gutter = QLabel("", row1)
        self.lbl_gutter.setFixedWidth(self.GUTTER_WIDTH)
        self.lbl_gutter.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.lbl_gutter.setFont(font)
        l1.addWidget(self.lbl_gutter)

        self.lbl_sep1 = QLabel("│", row1)
        self.lbl_sep1.setFixedWidth(self.SEP_WIDTH)
        self.lbl_sep1.setProperty("tuiRole", "sep")
        self.lbl_sep1.setFont(font)
        l1.addWidget(self.lbl_sep1)

        self.lbl_badge = QLabel("READY", row1)
        self.lbl_badge.setFont(font)
        l1.addWidget(self.lbl_badge)

        self.lbl_title = QLabel("", row1)
        self.lbl_title.setFont(font)
        self.lbl_title.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        l1.addWidget(self.lbl_title)

        main_layout.addWidget(row1)

        # ── 2행: 빈 Gutter + Sep + ▪ 해상도 + KIND + 코덱/포맷 ──
        row2 = QWidget(self)
        row2.setFixedHeight(int(TUI_ROW_H))
        l2 = QHBoxLayout(row2)
        l2.setContentsMargins(0, 0, 0, 0)
        l2.setSpacing(6)

        g_space2 = QLabel("", row2)
        g_space2.setFixedWidth(self.GUTTER_WIDTH)
        l2.addWidget(g_space2)

        self.lbl_sep2 = QLabel("│", row2)
        self.lbl_sep2.setFixedWidth(self.SEP_WIDTH)
        self.lbl_sep2.setProperty("tuiRole", "sep")
        self.lbl_sep2.setFont(font)
        l2.addWidget(self.lbl_sep2)

        self.lbl_lead = QLabel("▪ -", row2)
        self.lbl_lead.setProperty("tuiRole", "card-lead")
        self.lbl_lead.setFont(font)
        l2.addWidget(self.lbl_lead)

        self.lbl_kind = QLabel("", row2)
        self.lbl_kind.setFont(font)
        l2.addWidget(self.lbl_kind)

        self.lbl_codec = QLabel("", row2)
        self.lbl_codec.setProperty("tuiRole", "card-dim")
        self.lbl_codec.setFont(font)
        self.lbl_codec.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        l2.addWidget(self.lbl_codec)

        main_layout.addWidget(row2)

        # ── 3행: 빈 Gutter + Sep + 게이지바 + 진행률/속도/상태 + [ID] ──
        row3 = QWidget(self)
        row3.setFixedHeight(int(TUI_ROW_H))
        l3 = QHBoxLayout(row3)
        l3.setContentsMargins(0, 0, 0, 0)
        l3.setSpacing(6)

        g_space3 = QLabel("", row3)
        g_space3.setFixedWidth(self.GUTTER_WIDTH)
        l3.addWidget(g_space3)

        self.lbl_sep3 = QLabel("│", row3)
        self.lbl_sep3.setFixedWidth(self.SEP_WIDTH)
        self.lbl_sep3.setProperty("tuiRole", "sep")
        self.lbl_sep3.setFont(font)
        l3.addWidget(self.lbl_sep3)

        self.lbl_bar = QLabel("┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈", row3)
        self.lbl_bar.setFont(font)
        l3.addWidget(self.lbl_bar)

        self.lbl_pct = QLabel("", row3)
        self.lbl_pct.setFont(font)
        l3.addWidget(self.lbl_pct)

        self.lbl_status = QLabel("ready", row3)
        self.lbl_status.setFont(font)
        self.lbl_status.setProperty("tuiRole", "card-dim")
        l3.addWidget(self.lbl_status)

        self.lbl_id = QLabel("", row3)
        self.lbl_id.setFont(font)
        self.lbl_id.setProperty("tuiRole", "card-dim")
        self.lbl_id.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        l3.addWidget(self.lbl_id)

        main_layout.addWidget(row3)

        # ── 4행: 빈 Gutter + Sep + 순백 모노크롬 기호 버튼 바 ──
        row4 = QWidget(self)
        row4.setFixedHeight(int(TUI_ROW_H))
        l4 = QHBoxLayout(row4)
        l4.setContentsMargins(0, 0, 0, 0)
        l4.setSpacing(6)

        g_space4 = QLabel("", row4)
        g_space4.setFixedWidth(self.GUTTER_WIDTH)
        l4.addWidget(g_space4)

        self.lbl_sep4 = QLabel("│", row4)
        self.lbl_sep4.setFixedWidth(self.SEP_WIDTH)
        self.lbl_sep4.setProperty("tuiRole", "sep")
        self.lbl_sep4.setFont(font)
        l4.addWidget(self.lbl_sep4)

        btn_container = QWidget(row4)
        b_layout = QHBoxLayout(btn_container)
        b_layout.setContentsMargins(0, 0, 0, 0)
        b_layout.setSpacing(16)

        self.btn_start = self._make_btn("▷", "start", "다운로드 시작 / 재개 (Enter)")
        self.btn_options = self._make_btn("⌥", "options", "포맷 / 옵션 선택 (Format)")
        self.btn_folder = self._make_btn("↗", "folder", "저장 폴더 열기 / 위치 변경")
        self.btn_pause = self._make_btn("❙❙", "pause", "다운로드 일시정지 (Pause)")
        self.btn_play = self._make_btn("▶", "play", "완료 파일 즉시 재생 (Play)")
        self.btn_retry = self._make_btn("⟳", "retry", "다시 다운로드 / 재시도 (Retry)")
        self.btn_abort = self._make_btn("✕", "abort", "작업 취소 / 대기열에서 제거 (Esc)", danger=True)

        for btn in (
            self.btn_start,
            self.btn_options,
            self.btn_folder,
            self.btn_pause,
            self.btn_play,
            self.btn_retry,
            self.btn_abort,
        ):
            b_layout.addWidget(btn)

        b_layout.addStretch(1)
        l4.addWidget(btn_container)
        l4.addStretch(1)

        main_layout.addWidget(row4)

    def _make_btn(self, glyph: str, action: str, tooltip: str, danger: bool = False) -> QPushButton:
        btn = QPushButton(glyph, self)
        btn.setProperty("tuiRole", "sym-btn")
        if danger:
            btn.setProperty("variant", "danger")
        btn.setToolTip(tooltip)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setFont(get_tui_font())
        btn.clicked.connect(lambda: self._on_btn_clicked(action))
        return btn

    def _on_btn_clicked(self, action: str) -> None:
        task_id = self.task.task_id if self.task else ""
        self.action_requested.emit(action, task_id)

    def bind_task(self, task: DownloadTask) -> None:
        """새 태스크를 바인딩하고 UI를 갱신한다."""
        self.task = task
        self.refresh_ui()

    def update_state(self, state: TaskState) -> None:
        """상태 변경을 반영한다."""
        if self.task is not None:
            self.task.state = state
        self.refresh_ui()

    def update_progress(self, pct: float, speed: str = "", eta: str = "") -> None:
        """진행률 및 속도를 갱신한다."""
        if self.task is not None:
            self.task.update_progress(pct, speed, eta)
        self._refresh_row3()

    def _refresh_row1(self) -> None:
        if self.task is None:
            return

        # 플랫폼 Gutter
        plat = (self.task.platform or "MEDIA").upper()
        self.lbl_gutter.setText(plat)
        if "YOUTUBE" in plat:
            self.lbl_gutter.setProperty("tuiRole", "gutter-yt")
        elif "CHZZK" in plat:
            self.lbl_gutter.setProperty("tuiRole", "gutter-chz")
        else:
            self.lbl_gutter.setProperty("tuiRole", "gutter-default")

        # 상태 배지
        st = self.task.state
        if st in (TaskState.QUEUED, TaskState.READY, TaskState.ANALYZING):
            badge_text = "READY" if st == TaskState.READY else ("ANALYZING" if st == TaskState.ANALYZING else "QUEUED")
            self.lbl_badge.setText(badge_text)
            self.lbl_badge.setProperty("tuiRole", "badge-ready")
        elif st == TaskState.DOWNLOADING:
            self.lbl_badge.setText("DOWNLOADING")
            self.lbl_badge.setProperty("tuiRole", "badge-run")
        elif st == TaskState.FINISHED:
            self.lbl_badge.setText("DONE")
            self.lbl_badge.setProperty("tuiRole", "badge-done")
        elif st == TaskState.PAUSED:
            self.lbl_badge.setText("PAUSED")
            self.lbl_badge.setProperty("tuiRole", "badge-pause")
        else:  # FAILED, ABORTED
            self.lbl_badge.setText(st.value)
            self.lbl_badge.setProperty("tuiRole", "badge-fail")

        # 작성자 · 제목
        author = f"[{self.task.author}]" if self.task.author else ""
        title = self.task.title or self.task.url
        full_title = f"{author} · {title}" if author else title
        self.lbl_title.setText(full_title)

    def _refresh_row2(self) -> None:
        if self.task is None:
            return

        res = self.task.resolution or "-"
        self.lbl_lead.setText(f"▪ {res}")

        kind = (self.task.kind or "").upper()
        self.lbl_kind.setText(kind)
        if kind == "VOD":
            self.lbl_kind.setProperty("tuiRole", "kind-vod")
        elif kind == "LIVE":
            self.lbl_kind.setProperty("tuiRole", "kind-live")
        elif kind == "SHORTS":
            self.lbl_kind.setProperty("tuiRole", "kind-shorts")
        else:
            self.lbl_kind.setProperty("tuiRole", "card-dim")

        codecs = []
        if self.task.vcodec:
            codecs.append(self.task.vcodec)
        if self.task.acodec:
            codecs.append(self.task.acodec)
        codec_str = " · ".join(codecs) if codecs else ""
        if self.task.format_id:
            codec_str = f"{codec_str} ({self.task.format_id})" if codec_str else f"({self.task.format_id})"
        self.lbl_codec.setText(codec_str)

    def _refresh_row3(self) -> None:
        if self.task is None:
            return

        st = self.task.state
        pct = self.task.progress_pct

        # 비디오/태스크 ID
        self.lbl_id.setText(f"[{self.task.task_id}]")

        if st in (TaskState.QUEUED, TaskState.READY, TaskState.ANALYZING):
            self.lbl_bar.setText(render_gauge_bar(0.0))
            self.lbl_pct.setText("")
            self.lbl_status.setText("ready")
        elif st == TaskState.DOWNLOADING:
            self.lbl_bar.setText(render_gauge_bar(pct))
            self.lbl_pct.setText(f"{int(pct)}%")
            status_parts = []
            if self.task.speed:
                status_parts.append(self.task.speed)
            if self.task.eta:
                status_parts.append(self.task.eta)
            self.lbl_status.setText(" · ".join(status_parts) if status_parts else "downloading...")
        elif st == TaskState.FINISHED:
            self.lbl_bar.setText(render_gauge_bar(100.0))
            self.lbl_pct.setText("100%")
            size_mb = f"{self.task.file_size / (1024 * 1024):.1f} MB" if self.task.file_size > 0 else ""
            self.lbl_status.setText(f"finished ({size_mb})" if size_mb else "finished")
        elif st == TaskState.PAUSED:
            self.lbl_bar.setText(render_gauge_bar(pct))
            self.lbl_pct.setText(f"{int(pct)}%")
            self.lbl_status.setText("paused")
        else:  # FAILED, ABORTED
            self.lbl_bar.setText(render_gauge_bar(0.0))
            self.lbl_pct.setText("")
            err = self.task.error_msg or st.value.lower()
            self.lbl_status.setText(f"DL {st.value}: {err}")

    def _refresh_row4(self) -> None:
        if self.task is None:
            return

        st = self.task.state

        # 모든 버튼 기본 숨김
        for btn in (
            self.btn_start,
            self.btn_options,
            self.btn_folder,
            self.btn_pause,
            self.btn_play,
            self.btn_retry,
            self.btn_abort,
        ):
            btn.hide()

        # 5대 상태별 버튼 노출 사양
        if st in (TaskState.QUEUED, TaskState.READY, TaskState.ANALYZING):
            self.btn_start.show()
            self.btn_options.show()
            self.btn_folder.show()
            self.btn_abort.show()
        elif st == TaskState.DOWNLOADING:
            self.btn_pause.show()
            self.btn_folder.show()
            self.btn_abort.show()
        elif st == TaskState.FINISHED:
            self.btn_play.show()
            self.btn_folder.show()
            self.btn_retry.show()
            self.btn_abort.show()
        elif st == TaskState.PAUSED:
            self.btn_start.show()
            self.btn_folder.show()
            self.btn_retry.show()
            self.btn_abort.show()
        else:  # FAILED, ABORTED
            self.btn_folder.show()
            self.btn_retry.show()
            self.btn_abort.show()

    def refresh_ui(self) -> None:
        """모든 행의 UI 요소를 현재 태스크 상태에 맞추어 갱신한다."""
        self._refresh_row1()
        self._refresh_row2()
        self._refresh_row3()
        self._refresh_row4()
        # 스타일 리프레시 반영
        for w in (
            self.lbl_gutter,
            self.lbl_badge,
            self.lbl_lead,
            self.lbl_kind,
            self.lbl_status,
        ):
            w.style().unpolish(w)
            w.style().polish(w)

