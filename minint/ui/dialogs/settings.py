from __future__ import annotations

import datetime
import os
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from minint.foundation import config
from minint.infra.ytdlp.cookies import get_browser_cookies
from minint.ui import theme
from minint.ui.dialogs.cookie import CookieSelectDialog, CookieViewerDialog
from minint.ui.dialogs.custom_combo import (
    AUDIO_CONTAINER_OPTIONS,
    AUDIO_PLATFORMS,
    CONTAINER_OPTIONS,
    VIDEO_PLATFORMS,
    CustomComboBox,
    HintRole,
    PlatformRole,
)
from minint.ui.dialogs.notice import TuiNoticeDialog, show_info_message

if TYPE_CHECKING:
    from minint.ui.main_window import MainWindow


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

    def showEvent(self, event):
        super().showEvent(event)
        # [A-2/A-3] 모델리스라 상태가 밑에서 바뀐다 — 보일 때마다 게이트 재평가.
        self.refresh_state_gate()

    def _batch_scoped_enabled(self) -> bool:
        """배치 한정 설정(audio_only·container) 변경 가능 여부 — IDLE만.

        분석 카드·선택기와 맞물린 설정이라, 다운로드·분석·선택 중 변경은
        화면과 동작을 어긋나게 한다. 비행 중 워커는 cfg 스냅샷이라 안전하지만
        사용자에게는 "지금 바꾼 게 먹힌다"는 오해를 준다 — 잠그는 게 정직하다.
        """
        parent = getattr(self, "parent_win", None)
        get_state = getattr(parent, "get_current_app_state", None)
        if not callable(get_state):
            return True
        try:
            # [A-9] gate_state 직접 참조 — main_window 경유 순환 금지.
            from minint.control.gate_state import AppState

            return get_state() == AppState.IDLE
        except Exception:  # noqa: BLE001 — 상태 조회 실패는 막지 않음
            return True

    def refresh_state_gate(self) -> None:
        """열려 있는 다이얼로그의 배치 설정을 현 상태에 맞게 잠근다."""
        enabled = self._batch_scoped_enabled()
        for w in (getattr(self, "chk_audio", None),
                  getattr(self, "cb_container", None)):
            try:
                if w is not None:
                    w.setEnabled(enabled)
            except Exception:  # noqa: BLE001, S110 — 잠금 실패 무시
                logger.debug("noqa: BLE001, S110 — 잠금 실패 무시", exc_info=True)
                pass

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
        line.setStyleSheet(f"background-color: {theme.BORDER}; max-height: 1px; min-height: 1px; border: none;")
        return line

    def _sec_header(self, text):
        """아스키 스타일 섹션 헤더 라벨 생성."""
        lbl = QLabel(f"// {text}")
        lbl.setStyleSheet(f"color: {theme.ACCENT}; font-weight: bold; font-size: 11px; padding-top: 6px;")
        return lbl

    def _key_label(self, text, width=120):
        """키 라벨 고정폭 생성 — **폰트는 TUI SSOT**를 따른다.

        [P3-18 · 폰트 통일] 종전엔 `setStyleSheet("font-size: 11px")`를
        썼는데, QSS `px`는 pt 기준이라 실제 렌더가 9px로 떨어졌다. 그
        결과 **라벨(9px) / 콤보 본문(12px) / 목록(11px)** 셋이 갈렸다.
        → QSS 폰트 지정을 **떼고** `theme.get_tui_font()`(TUI SSOT)을 쓴다.
        QSS는 **색만** 남긴다. 이것이 "전부 JetBrains Mono로 통일"의 한 축이다.
        """
        lbl = QLabel(text)
        lbl.setFixedWidth(width)
        lbl.setFont(theme.get_tui_font(10))
        lbl.setStyleSheet(f"color: {theme.FG_DIM};")
        return lbl

    def _make_combo(self, options, platform_tags=False):
        """TUI 스타일 드롭다운 콤보박스 생성 — 닫힌 상태 양식(사진 기준).

        [P3-18] 닫힌 박스와 열린 목록의 양식을 **같게** 만든다.
          - 좌측 여백: `padding: 3px 12px` (delegate의 `_ITEM_LEFT_PAD`와
            같은 12px. 목록 쪽 여백이 이 값이므로 두 곳이 어긋나면
            텍스트가 드롭다운에서 순간 왼쪽으로 튄다.)
          - 모서리: `border-radius: 0` — 사용자 지시 "드롭다운 모서리는
            둥글게 하지말고 각지게 해"
          - 선택 배경: **제거**. 청록 배경이 아니라 1px 액센트 **테두리
            상자**로 표시한다(delegate가 그린다). QSS의
            `selection-background-color: #1d3a34`는 뺀다.
        """
        cb = CustomComboBox()
        cb.setStyleSheet(f"""
            QComboBox {{ background-color: {theme.BG_SURFACE}; color: {theme.LOG_COLOR_VALUE}; border: 1px solid {theme.BORDER}; border-radius: 0; padding: 3px 12px; }}
            QComboBox:hover {{ border-color: {theme.ACCENT}; }}
            QComboBox::drop-down {{ border: none; width: 14px; }}
            QComboBox QAbstractItemView {{ background-color: {theme.BG_SURFACE}; color: {theme.LOG_COLOR_VALUE}; border: none; border-radius: 0; outline: none; }}
            QComboBox QAbstractItemView::item {{ border: none; padding: 0px; }}
            QComboBox QAbstractItemView::item:selected {{ background: transparent; color: {theme.LOG_COLOR_VALUE}; }}
            QComboBox QAbstractItemView::item:hover {{ background: transparent; }}
        """)
        for k, v in options:
            cb.addItem(v, k)
        # [플랫폼 태그] 컨테이너 콤보만 행 우측 끝 브랜드 칩.
        cb.show_platform_tags = bool(platform_tags)
        # [B8/A-F9] 힌트를 모델에 1회 보관 — delegate 매번 partition 대신 조회.
        sep = getattr(cb, "_DIM_HINT_SEP", "  ·  ")
        for i in range(cb.count()):
            _head, found, tail = cb.itemText(i).partition(sep)
            if found:
                cb.setItemData(i, tail, HintRole)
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
        body.setStyleSheet(f"background-color: {theme.BG_WINDOW};")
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
        self.cb_container = self._make_combo(list(CONTAINER_OPTIONS),
                                               platform_tags=True)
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
        # [E3] pick_format 체크박스 폐지 — Format 버튼이 pick flow 담당.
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
        self.lbl_cookie_status.setStyleSheet(f"color: {theme.ACCENT_ALT}; font-size: 11px;")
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

        # ── 3. DOWNLOAD OPTIONS ──
        layout.addSpacing(6)
        layout.addWidget(self._sec_header("DOWNLOAD OPTIONS"))
        layout.addWidget(self._tui_sep())

        self.chk_sub = QCheckBox("Embed subtitles (SRT auto-convert + merge)")
        self.chk_thumb = QCheckBox("Embed thumbnail (cover art)")
        self.chk_chapters = QCheckBox("Embed chapters + metadata")
        self.chk_audio = QCheckBox("Audio only")
        self.chk_dedup = QCheckBox("Auto-remove duplicate URLs")
        self.chk_fast = QCheckBox("Fast segmented download (multi-thread)")
        self.chk_auto_open = QCheckBox("Open download folder on finish")
        self.chk_sound = QCheckBox("Play notification sound on complete")
        self.chk_autoremove = QCheckBox("Auto-remove finished cards")

        self.chk_sub.toggled.connect(self._on_embed_subtitles_toggled)
        self.chk_thumb.toggled.connect(lambda v: self._apply_change("embed_thumbnail", v))
        self.chk_chapters.toggled.connect(lambda v: self._apply_change("embed_chapters", v))
        self.chk_audio.toggled.connect(self._on_audio_only_toggled)
        self.chk_dedup.toggled.connect(lambda v: self._apply_change("remove_duplicates", v))
        self.chk_fast.toggled.connect(lambda v: self._apply_change("fast_download", v))
        self.chk_auto_open.toggled.connect(lambda v: self._apply_change("auto_open_folder", v))
        self.chk_sound.toggled.connect(lambda v: self._apply_change("play_sound", v))
        self.chk_autoremove.toggled.connect(lambda v: self._apply_change("auto_remove_finished", v))

        chk_grid = QHBoxLayout()
        chk_col1 = QVBoxLayout()
        chk_col2 = QVBoxLayout()
        chk_col1.setSpacing(6)
        chk_col2.setSpacing(6)

        for w in [self.chk_sub, self.chk_thumb, self.chk_chapters, self.chk_audio]:
            w.setStyleSheet(f"color: {theme.LOG_COLOR_VALUE}; font-size: 11px;")
            chk_col1.addWidget(w)

        for w in [self.chk_dedup, self.chk_fast, self.chk_auto_open, self.chk_sound, self.chk_autoremove]:
            w.setStyleSheet(f"color: {theme.LOG_COLOR_VALUE}; font-size: 11px;")
            chk_col2.addWidget(w)

        chk_grid.addLayout(chk_col1)
        chk_grid.addSpacing(14)
        chk_grid.addLayout(chk_col2)
        layout.addLayout(chk_grid)

        # [안1] 완료 카드 수동 일괄 정리 — 아카이브(히스토리)는 유지, 카드만 회수.
        self.btn_clear_finished = QPushButton("[ Clear finished cards ]")
        self.btn_clear_finished.setStyleSheet(f"color: {theme.LOG_COLOR_VALUE}; font-size: 11px;")
        self.btn_clear_finished.clicked.connect(self._on_clear_finished)
        layout.addWidget(self.btn_clear_finished)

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
        self.chk_auto_update.setStyleSheet(f"color: {theme.LOG_COLOR_VALUE}; font-size: 11px;")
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

        self.chk_playlist_index = QCheckBox("Playlist index prefix [01]")
        self.chk_playlist_index.setStyleSheet(f"color: {theme.LOG_COLOR_VALUE}; font-size: 11px;")
        self.chk_playlist_index.toggled.connect(
            lambda on: self._apply_change("playlist_index_prefix", on))
        layout.addWidget(self.chk_playlist_index)

        self.lbl_filename_preview = QLabel("Preview : title.mp4")
        self.lbl_filename_preview.setStyleSheet(f"color: {theme.ACCENT}; font-size: 11px; padding-left: 120px;")
        layout.addWidget(self.lbl_filename_preview)

        self.cb_prefix.currentIndexChanged.connect(self.update_filename_preview)
        self.cb_suffix.currentIndexChanged.connect(self.update_filename_preview)
        self.cb_container.currentIndexChanged.connect(self.update_filename_preview)

        layout.addStretch()

        # 2. 하단 고정 풋터 액션 바
        outer.addWidget(self._tui_sep())

        footer = QWidget()
        footer.setStyleSheet(f"background-color: {theme.BG_WINDOW};")
        footer_layout = QHBoxLayout(footer)
        footer_layout.setContentsMargins(18, 8, 18, 10)

        lbl_ver = QLabel(f"{config.APP_NAME} {config.APP_VERSION}")
        lbl_ver.setStyleSheet(f"color: {theme.LOG_COLOR_STRUCT}; font-size: 11px;")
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

        set_combo(self.cb_completion, self.cfg.get("completion_action", "none"))
        self._populate_container(bool(self.cfg.get("audio_only", False)))
        set_combo(self.cb_prefix, self.cfg.get("filename_prefix", "none"))
        set_combo(self.cb_suffix, self.cfg.get("filename_suffix", "id"))
        set_combo(self.cb_update_channel, self.cfg.get("update_channel", "stable"))
        set_combo(self.cb_max_res, self.cfg.get("max_video_res", "none"))
        set_combo(self.cb_sublangs, self.cfg.get("subtitle_langs", "all"))
        set_combo(self.cb_frags, self.cfg.get("concurrent_fragments", 4))
        # [E3] pick_format 체크박스 폐지 — 로드 불필요.

        self.chk_sub.setChecked(self.cfg.get("embed_subtitles", False))
        self.chk_playlist_index.setChecked(self.cfg.get("playlist_index_prefix", False))
        # [P3-18] 체크 로드 직후 잠금 상태를 맞춘다.
        self._sync_subtitle_lock()
        self.chk_thumb.setChecked(self.cfg.get("embed_thumbnail", False))
        self.chk_chapters.setChecked(self.cfg.get("embed_chapters", True))
        self.chk_audio.setChecked(self.cfg.get("audio_only", False))
        self.chk_dedup.setChecked(self.cfg.get("remove_duplicates", True))
        self.chk_fast.setChecked(self.cfg.get("fast_download", True))
        self.chk_auto_open.setChecked(self.cfg.get("auto_open_folder", True))
        self.chk_sound.setChecked(self.cfg.get("play_sound", True))
        self.chk_autoremove.setChecked(self.cfg.get("auto_remove_finished", False))
        self.chk_auto_update.setChecked(self.cfg.get("auto_update_check", True))
        self.update_filename_preview()

    def _on_clear_finished(self):
        """완료 카드 일괄 회수 — 건수를 버튼에 1회 표시."""
        try:
            win = getattr(self, "parent_win", None)
            n = win.clear_finished_tasks() if win is not None else 0
            self.btn_clear_finished.setText(f"[ Cleared {n} finished ]")
        except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
            logger.debug("noqa: BLE001, S110 — 정리 실패 무시", exc_info=True)
            pass

    def view_cookie(self):
        cookie_src = self.cfg.get("browser_cookie", "none")
        content = "no cookies loaded."
        if cookie_src == "cookie_file" and os.path.exists(self.cfg.get("cookie_file_path", "")):
            try:
                with open(self.cfg["cookie_file_path"], encoding="utf-8") as f:
                    file_size = os.path.getsize(self.cfg["cookie_file_path"])
                    content = f.read(5000) + ("\n... (truncated)" if file_size > 5000 else "")
            except Exception as ex:  # noqa: BLE001
                content = f"file read error: {ex}"
        elif cookie_src not in ["none", "auto"]:
            try:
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
            # [v4.0.0 Zero Redundancy] 쿠키 소스 변경은 F12/파일에만 감사 로그로 기록
            from minint.foundation.diagnostics import raw_log_handler as raw_log
            from minint.foundation.diagnostics.log_event import LogEvent
            raw_log.raw(
                "cook",
                LogEvent(stage="AUTH", status="OK", scope="COOK", msg=f"cookie source active: {src_name}", audit_only=True),
            )
            notice = TuiNoticeDialog(
                self,
                title="Minint",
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
        from minint.foundation.diagnostics import raw_log_handler as raw_log
        from minint.foundation.diagnostics.log_event import LogEvent
        raw_log.raw(
            "cook",
            LogEvent(stage="AUTH", status="OK", scope="COOK", msg="cookie cleared", audit_only=True),
        )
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
        # [v4.0.0 Zero Redundancy] 설정 변경은 UI에 이미 반영되므로 TUI 배제, F12/파일에만 감사 로그 기록
        from minint.foundation.diagnostics import raw_log_handler as raw_log
        from minint.foundation.diagnostics.log_event import LogEvent
        raw_log.raw(
            "cfg",
            LogEvent(stage="SYS", status="OK", scope="CFG", msg=f"set {key}={value}", audit_only=True),
        )

    # ── 자막: 체크박스가 유일한 진실 (P3-18) ────────────────────────────
    _SUB_LOCKED_TEXT = "Sub: None"

    def _on_embed_subtitles_toggled(self, on: bool) -> None:
        """`Embed subtitles` 체크 → 드롭다운 잠금/해제."""
        self._apply_change("embed_subtitles", on)
        self._sync_subtitle_lock()

    def _sync_subtitle_lock(self) -> None:
        """체크 상태에 맞춰 자막 드롭다운을 잠그고 표기를 고정한다."""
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
            cb.set_display_override(self._SUB_LOCKED_TEXT)
            cb.setToolTip("Enable 'Embed subtitles' to choose subtitle languages")

    def _on_subtitle_langs_changed(self) -> None:
        """드롭다운 변경 — 잠겨 있으면 무시한다(방어적)."""
        if not self.chk_sub.isChecked():
            return
        self._apply_change("subtitle_langs", self.cb_sublangs.currentData())

    def _on_audio_only_toggled(self, on):
        if not self._batch_scoped_enabled():
            # 상태가 바뀌는 사이 토글 — cfg에 손대지 않고 위젯만 복원.
            try:
                self.chk_audio.blockSignals(True)
                self.chk_audio.setChecked(bool(self.cfg.get("audio_only", False)))
            finally:
                self.chk_audio.blockSignals(False)
            self.refresh_state_gate()
            return
        self._apply_change("audio_only", on)
        self._populate_container(bool(on))
        self.update_filename_preview()
        self.update_ui_state()
        # [A-2/A-3] 분석済み IDLE이면 카드 2행을 새 모드로 즉시 재렌더.
        try:
            refresh = getattr(getattr(self, "parent_win", None),
                              "refresh_analysis_card", None)
            if callable(refresh):
                refresh()
        except Exception:  # noqa: BLE001, S110 — 카드 실패가 설정을 막지 않음
            logger.debug("noqa: BLE001, S110 — 카드 실패가 설정을 막지 않음", exc_info=True)
            pass

    def _populate_container(self, audio_only: bool) -> None:
        """컨테이너 드롭다운 갈아끼우기 (6번) — audio면 mp3/m4a/webm."""
        opts = list(AUDIO_CONTAINER_OPTIONS if audio_only else CONTAINER_OPTIONS)
        valid = {k for k, _v in opts}
        video_vals = {k for k, _v in CONTAINER_OPTIONS}
        cfg_val = self.cfg.get("container")
        if cfg_val in valid:
            want = cfg_val
        elif audio_only:
            if cfg_val in video_vals:
                self._last_video_container = cfg_val  # 복귀용 보관
            want = "mkv"
        else:
            last = getattr(self, "_last_video_container", None)
            want = last if last in valid else "mp4"
        cb = self.cb_container
        cb.blockSignals(True)
        try:
            cb.clear()
            for k, v in opts:
                cb.addItem(v, k)
            sep = getattr(cb, "_DIM_HINT_SEP", "  ·  ")
            # [플랫폼 태그] 옵션별 지원 플랫폼을 모델에 싣는다.
            # 비디오 목록도 webm-치지직 불가이므로 행마다 실는다.
            platemap = AUDIO_PLATFORMS if audio_only else VIDEO_PLATFORMS
            for i, (k, _v) in enumerate(opts):
                _head, found, tail = cb.itemText(i).partition(sep)
                if found:
                    cb.setItemData(i, tail, HintRole)
                cb.setItemData(i, list(platemap.get(
                    k, ("YOUTUBE", "CHZZK"))), PlatformRole)
            idx = cb.findData(want)
            if idx >= 0:
                cb.setCurrentIndex(idx)
        finally:
            cb.blockSignals(False)
        new_val = cb.currentData()
        if new_val != self.cfg.get("container"):
            if getattr(self, "_loading", False):
                self.cfg["container"] = new_val
            elif not self._batch_scoped_enabled():
                # [A-2/A-3] 상태 변경 사이 입력 — cfg에 손대지 않고 위젯만 복원.
                self._populate_container(bool(self.cfg.get("audio_only", False)))
            else:
                self._apply_change("container", new_val)
