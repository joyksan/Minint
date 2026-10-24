"""입력 표면 — URL 변경·붙여넣기·드롭·TXT 로드·폴더 선택.

    [분할 근거] main_window.py 2,324줄 → 1,000줄 미만. 순수 이동이며
    동작 변경은 없다. MainWindow가 이 믹신을 상속해 메서드 해석 순서만
    바뀐다 — 호출부는 여전히 `win.<method>()`다.
"""
from __future__ import annotations

import os

from PySide6.QtWidgets import (
    QFileDialog,
)

from minint.core.task_model import DownloadTask
from minint.foundation.diagnostics import (
    raw_log_handler as raw_log,
)
from minint.foundation.diagnostics.log_event import LogEvent
from minint.foundation.site_detector import resolve_site
from minint.ui import theme
from minint.ui.dialogs import (
    SettingsDialog,
)

try:
    import winsound
except ImportError:
    winsound = None



class MainWindowInputMixin:
    def _update_path_label(self):
        path = self.cfg.get("download_path", "")
        self.path_label.setText(
            f"<span style='color:{theme.LOG_COLOR_INFO}; font-weight:bold;'>Path</span> "
            f"<span style='color:{theme.FG_DIM};'>{path}</span>"
        )

    def change_folder(self):
        folder = QFileDialog.getExistingDirectory(
            self, "Select Download Folder", self.cfg["download_path"]
        )
        if folder:
            self.cfg["download_path"] = os.path.normpath(folder)
            self._update_path_label()
            self.save_cfg()
            # [v4.0.0 Zero Redundancy] 다운로드 경로는 상단 헤더에 이미 표시되므로 TUI 배제, F12/파일에만 기록
            raw_log.raw(
                "path",
                LogEvent(
                    stage="SYS",
                    status="OK",
                    scope="PATH",
                    msg=f"download dir set: {self.cfg['download_path']}",
                    audit_only=True,
                ),
            )

    def open_settings(self):
        if hasattr(self, "settings_dlg") and self.settings_dlg and self.settings_dlg.isVisible():
            self.settings_dlg.activateWindow()
            return
        self.settings_dlg = SettingsDialog(self)
        self.settings_dlg.show()

    def pick_txt(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Select TXT File",
            self.cfg["download_path"],
            "Text Files (*.txt);;All Files (*.*)",
        )
        if path:
            self.action_bar.url_input.setText(os.path.normpath(path))

    def on_url_changed(self):
        self.analyze_timer.stop()
        text = self.action_bar.url_input.text().strip()

        if not text:
            self._last_input_len = 0
            self.extracted_data = {"info": None, "variants": []}
            self.base_anim_url = ""
            self._analysis_failed = False
            # [보류 stale 제거] 입력이 비면 POT 보류분은 무효 — 엉뚱한 URL 발화 방지.
            self._pending_download = None
            self._disarm_analysis_watchdog()
            self.ctrl.abandon_analysis()
            self.console.clear_status_line()
            # [v3.13.0 BUG-20] 철회 제거 — URL을 비우는 것까지 큐 경계다.
            # 이전 결과를 지우면 안 된다: 로그는 지워지지 않는다.
            self.update_ui_state()
            return

    def _on_url_drop(self, mime_data):
        """드래그드롭된 .txt 파일 URL 자동 추출."""
        if not mime_data.hasUrls():
            return
        for url in mime_data.urls():
            path = url.toLocalFile()
            if path.lower().endswith(".txt"):
                self.pick_txt_from_path(path)
                return
            if path.startswith(("http://", "https://")):
                self.action_bar.url_input.setText(path)
                return

    def pick_txt_from_path(self, path):
        """TXT 일괄 로드 — Coordinator 위임 껍데기."""
        from minint.ui.card_action_coordinator import pick_txt_from_path

        return pick_txt_from_path(self, path)

    def enqueue_urls_to_task_manager(self, urls: list[str]) -> list[DownloadTask]:
        """URL 목록 TaskManager 등록 — Coordinator 위임 껍데기."""
        from minint.ui.card_action_coordinator import enqueue_urls_to_task_manager

        return enqueue_urls_to_task_manager(self, urls)


def _txt_pseudo_entries(urls: list) -> list[dict]:
    """TXT 행 → enrich 입력. ie_key(워커용)+kind(표시·폴더용) 동시 기재.

    제목은 공란 유지 — tick_title 백필이 실측 제목을 채운다.
    판정은 URL 형상만 (네트워크 없음). 행 순서는 파일 순서 유지.
    """
    try:
        from minint.pipeline.classifier_service import ItemClassifier
    except Exception:  # noqa: BLE001 — 분류 실패 시 전행 video
        ItemClassifier = None
    out: list[dict] = []
    for _u in urls or []:
        _u = str(_u or "").strip()
        if not _u:
            continue
        try:
            _is_pl = (ItemClassifier.classify_target_kind(_u) == "Playlist"
                       if ItemClassifier is not None else False)
        except Exception:  # noqa: BLE001 — 판정 실패 시 video
            _is_pl = False
        # [제목 공란 유지] tick_title 백필(`not task.title` 조건)이
        # 실측 제목을 채운다. URL을 제목에 박으면 백필이 막힌다.
        # 표시는 ENTRY built가 url로 폴백한다.
        # [clip 표식] 치지직 클립행 — kind만 clip으로, enrich는 우회한다
        # (yt-dlp가 chzzk custom 경로를 못 풀어 unreachable 오표식 방지).
        _is_clip = (resolve_site(_u) == "chzzk"
                     and ("/clips/" in _u or "/clip/" in _u))
        out.append({"title": "",
                    "ie_key": "YoutubeTab" if _is_pl else "Youtube",
                    "kind": ("clip" if _is_clip
                             else "Playlist" if _is_pl else "video"),
                    "duration": None, "url": _u})
    return out
