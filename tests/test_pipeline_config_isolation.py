"""tests/test_pipeline_config_isolation.py.

작업 도중 UI 설정(cfg)이 변경되어도 실행 중인 다운로드/분석 워커는
시작 시점의 불변 스냅샷(Immutable Snapshot)으로 격리되어 파이프라인이
오염되지 않음을 검증하는 단위 테스트.
"""

from unittest.mock import patch

import pytest
from PySide6.QtWidgets import QApplication

from minint.control.startup_coordinator import StartupCoordinator
from minint.workers.analyzer import AnalyzeWorker
from minint.workers.downloader import DownloadWorker


@pytest.fixture
def qapp():
    """QApplication 싱글톤 피스처."""
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


def test_download_worker_config_isolation():
    """DownloadWorker 생성 후 원본 cfg 딕셔너리를 수정해도

    워커 내부 cfg 및 생성되는 DownloadContext가 영향을 받지 않아야 함.
    """
    orig_cfg = {
        "download_path": "C:/original_path",
        "container": "mp4",
        "concurrent_fragments": 4,
        "audio_only": False,
    }

    worker = DownloadWorker(
        targets=["https://www.youtube.com/watch?v=sample12345"],
        cfg=orig_cfg,
    )

    # 원본 설정 변조
    orig_cfg["download_path"] = "C:/tampered_path"
    orig_cfg["concurrent_fragments"] = 16
    orig_cfg["audio_only"] = True

    # 불변성 검증: 워커 내부의 cfg는 시작 시점 스냅샷 유지
    assert worker.cfg["download_path"] == "C:/original_path"
    assert worker.cfg["concurrent_fragments"] == 4
    assert worker.cfg["audio_only"] is False

    # DownloadContext 추출 시에도 시작 시점 스냅샷이 전달되는지 검증
    ctx = worker.extract()
    assert ctx.cfg["download_path"] == "C:/original_path"
    assert ctx.cfg["concurrent_fragments"] == 4
    assert ctx.cfg["audio_only"] is False


def test_analyze_worker_config_isolation():
    """AnalyzeWorker 생성 후 원본 cfg 딕셔너리를 수정해도

    워커 내부 cfg가 영향을 받지 않아야 함.
    """
    orig_cfg = {
        "browser_cookie": "chrome",
        "cookie_file_path": "",
    }

    worker = AnalyzeWorker(
        target_url="https://www.youtube.com/watch?v=sample12345",
        cfg=orig_cfg,
    )

    # 원본 설정 변조
    orig_cfg["browser_cookie"] = "edge"
    orig_cfg["cookie_file_path"] = "C:/tampered/cookie.txt"

    # 불변성 검증
    assert worker.cfg["browser_cookie"] == "chrome"
    assert worker.cfg["cookie_file_path"] == ""


def test_main_window_start_download_snapshot_isolation(qapp):
    """MainWindow._start_download 진입 시 self.cfg의 deepcopy 스냅샷이

    워커에 전달되어, 작업 시작 후 MainWindow.cfg를 수정해도
    실행 중인 워커의 설정은 변경되지 않음을 검증.
    """
    from minint.ui.main_window import MainWindow

    with patch.object(MainWindow, "_start_update_check", lambda self: None), \
         patch.object(StartupCoordinator, "begin_startup", lambda self: None), \
         patch.object(DownloadWorker, "start", lambda self: None):  # 스레드 실제 구동 방지
        win = MainWindow()
        try:
            win.cfg["download_path"] = "C:/init_download_folder"
            win.cfg["container"] = "mkv"

            # 다운로드 개시
            win._start_download(
                targets=["https://www.youtube.com/watch?v=sample12345"],
                v_id="auto",
                a_id="auto",
            )

            # 다운로드 개시 직후 UI 측 설정 수정 (예: 사용자가 Settings 다이얼로그에서 변경)
            win.cfg["download_path"] = "C:/subsequent_download_folder"
            win.cfg["container"] = "mp4"

            # 검증: 실행 중인 워커의 설정은 시작 당시의 스냅샷으로 격리 보존
            active_worker = win.ctrl.worker_dl
            assert active_worker is not None
            assert active_worker.cfg["download_path"] == "C:/init_download_folder"
            assert active_worker.cfg["container"] == "mkv"

        finally:
            if hasattr(win, "_pot_manager") and win._pot_manager:
                win._pot_manager.cancel()
            win.deleteLater()
            qapp.processEvents()
