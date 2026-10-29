"""Shared pytest setup: exactly one QApplication for the whole session.

Why this file exists
--------------------
Qt allows only one application object per process, and the class matters:
a bare ``QCoreApplication`` is NOT a GUI application.

``QApplication.instance()`` is inherited from ``QCoreApplication``, so it
returns whatever application already exists. A test module that created a
``QCoreApplication`` first therefore made later widget tests believe an
application was ready; constructing ``QTextEdit`` without a real
``QApplication`` aborts the interpreter (SIGABRT / EXC_BAD_ACCESS, see the
note in tests/test_log_console.py).

Creating the GUI application session-wide - before any test body runs -
removes the ordering dependency: widget tests reuse it, and Qt-only tests
that call ``QCoreApplication.instance() or QCoreApplication([])`` receive
it as well. Headless runs stay headless through QT_QPA_PLATFORM=offscreen.

yt-dlp package bootstrap
------------------------
Ensures the yt-dlp package dir (config.yt_dlp_package_dir()) is inserted at
sys.path[0] before any test imports yt_dlp. This mirrors the production
bootstrap in main.py and eliminates namespace-package mocks.

[ADR-016] 이전의 `.pylib` 오버레이를 대체한다. 같은 목적(sys.path 선두 주입)이
하나의 컴포넌트 폴더(`yt-dlp/`)로 옮겨졌고, 부트스트랩 책임도
`infra/ytdlp_inprocess`로 이전했다.
"""
import importlib
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

# 1) Bootstrap yt-dlp package overlay BEFORE any yt_dlp import
# This runs at module load time, before pytest collects tests
from minint.infra.ytdlp import inprocess as ytdlp_inprocess

_BOOTSTRAPPED = ytdlp_inprocess.bootstrap()

if _BOOTSTRAPPED:
    sys.path.insert(0, _BOOTSTRAPPED)
    # Force namespace package re-scan if yt_dlp already loaded
    if "yt_dlp" in sys.modules:
        yt_dlp_mod = sys.modules["yt_dlp"]
        overlay_pkg = os.path.join(_BOOTSTRAPPED, "yt_dlp")
        if os.path.isdir(overlay_pkg) and hasattr(yt_dlp_mod, "__path__") and overlay_pkg not in yt_dlp_mod.__path__:
            yt_dlp_mod.__path__.insert(0, overlay_pkg)
    importlib.invalidate_caches()

from collections.abc import Generator

import pytest


def pytest_configure(config):
    """Ensure .pylib is active for all test collection."""
    # Re-apply in case collection triggered new imports
    if _BOOTSTRAPPED and _BOOTSTRAPPED not in sys.path:
        sys.path.insert(0, _BOOTSTRAPPED)
    if "yt_dlp" in sys.modules:
        yt_dlp_mod = sys.modules["yt_dlp"]
        overlay_pkg = os.path.join(_BOOTSTRAPPED, "yt_dlp")
        if os.path.isdir(overlay_pkg) and hasattr(yt_dlp_mod, "__path__") and overlay_pkg not in yt_dlp_mod.__path__:
            yt_dlp_mod.__path__.insert(0, overlay_pkg)
        importlib.invalidate_caches()


@pytest.fixture(scope="session", autouse=True)
def qt_application():
    """세션 전체가 공유하는 QApplication (offscreen)."""
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app
    app.processEvents()


@pytest.fixture(scope="session")
def qapp(qt_application):
    """`qapp` = 세션 QApplication. 두 이름이 같은 객체를 가리켜야 한다.

    [왜 alias인가] Qt는 프로세스당 앱 객체를 하나만 허용한다. 같은 앱을
    `qt_application`(conftest·세션 SSOT)과 `qapp`(각 테스트 모듈에 지역
    정의) 두 이름으로 얻으면, 어느 쪽이 실제 인스턴스인지 추적이 어려워진다.
    여기서 alias를 선언하면 전 테스트가 **하나의** 객체를 공유한다.

    [실제 버그] `qapp`를 test_task_separator.py 안에만 지역 정의해 두면,
    그 파일을 import 하지 않는 모듈(예: test_v38_contracts.py)은 fixture를
    못 찾아 ERROR로 떨어진다 — 정작 검증하려는 로그 헤더 계약 테스트가
    실행조차 안 됐다.
    """
    return qt_application


@pytest.fixture
def win(qapp):
    """표준 MainWindow — 업데이트 체크·POT 프리웜을 끄고 teardown을 고정한다."""
    from unittest.mock import patch

    from minint.ui.main_window import MainWindow

    with patch.object(MainWindow, "_start_update_check", lambda self: None):
        w = MainWindow()
        if hasattr(w, "_pot_manager") and w._pot_manager:
            w._pot_manager.ensure_ready = lambda *a, **k: None
        try:
            yield w
        finally:
            if hasattr(w, "_pot_manager") and w._pot_manager:
                w._pot_manager.cancel()
            w._on_destroyed_unsubscribe()
            w.hide()
            w.deleteLater()
            qapp.processEvents()


@pytest.fixture(autouse=True)
def isolate_raw_log() -> Generator[None, None, None]:
    """각 단위 테스트 간 raw_log 버스 잔여 큐 플러시 및 오염 방지."""
    from minint.foundation.diagnostics import raw_log_handler as raw_log

    yield
    raw_log.flush(timeout=0.2)


@pytest.fixture(autouse=True)
def isolate_archive(tmp_path) -> Generator[None, None, None]:
    """테스트 간 완료 아카이브 격리 — 실측 DB 오염·교차 오염 방지."""
    import minint.core.download_archive as mod

    prev = mod._default
    arch = mod.DownloadArchive(tmp_path / "archive.db")
    mod._default = arch
    try:
        yield
    finally:
        try:
            arch.close()
        finally:
            mod._default = prev


def _reap_one_main_window(win) -> None:
    """창 1개의 잔여 타이머·워커를 조용히 회수한다 (raise 금지)."""
    # 1. stray spawn 차단 — 펜딩 디바운스가 teardown 펌핑에 발화 금지.
    for timer in (
        getattr(win, "analyze_timer", None),
    ):
        try:
            if timer is not None:
                timer.stop()
        except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
            pass
    # 1b. 기동 타이머 무력화 — 예약된 singleShot(500/700ms)이 teardown
    # 펌핑에 발화하면 실제 UpdateWorker·POT 워커가 떠서 종료 경합으로
    # fail-fast한다. 폴링 타이머 정지 + due 시그널 연결 해제로 무력화.
    try:
        coord = getattr(win, "_startup_coord", None)
        if coord is not None:
            try:
                _poll = getattr(coord, "_watchdog_poll_timer", None)
                if _poll is not None:
                    _poll.stop()
            except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
                pass
            for _sig_name, _slot in (
                ("update_check_due",
                 getattr(win, "_start_update_check", None)),
                ("integrity_check_due",
                 getattr(win, "_verify_payload_integrity", None)),
            ):
                try:
                    _sig = getattr(coord, _sig_name, None)
                    if _sig is not None and _slot is not None:
                        # 클래스 패치(mock)된 슬롯은 미연결이라
                        # RuntimeWarning만 난다 — 무시한다.
                        import warnings as _warnings

                        with _warnings.catch_warnings():
                            _warnings.simplefilter("ignore", RuntimeWarning)
                            _sig.disconnect(_slot)
                except Exception:  # noqa: BLE001, S110 — 미연결 해제 무시
                    pass
    except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
        pass
    # 2. 분석 워커 협력 중단 (대기 없음 — 3에서 유한 대기).
    try:
        ctrl = getattr(win, "ctrl", None)
        if ctrl is not None and hasattr(ctrl, "abandon_analysis"):
            ctrl.abandon_analysis()
    except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
        pass
    # 3. 실행 중 분석 워커 유한 대기 — terminate 금지 (§62).
    try:
        w = getattr(getattr(win, "ctrl", None), "worker_analyze", None)
        if w is not None:
            try:
                w._canceled = True
            except Exception:  # noqa: BLE001, S110 — 플래그 실패 무시
                pass
            try:
                if w.isRunning():
                    w.wait(8000)
            except Exception:  # noqa: BLE001, S110 — 대기 실패 무시
                pass
    except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
        pass
    # 4. POT 워커 — prod closeEvent와 같은 cancel (유한 대기 내장).
    try:
        pm = getattr(win, "_pot_manager", None)
        if pm is not None and hasattr(pm, "is_busy") and pm.is_busy():
            pm.cancel()
    except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
        pass
    # 5. update 워커 — 실행 중일 때만 정리.
    try:
        uw = getattr(win, "update_worker", None)
        if uw is not None and uw.isRunning():
            if hasattr(uw, "cancel"):
                uw.cancel()
            else:
                uw.wait(5000)
    except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
        pass
    # 6. 재시도 타이머·다운로드 워커 회수 — 테스트가 남긴 0.2s 재시도가
    # teardown 뒤 실제 네트워크 워커를 띄우는 것을 막는다. 재시도 대기를
    # 먼저 내리고, 컨트롤러가 소유한 워커를 유한 대기로 중단한다.
    try:
        ticker = getattr(win, "_retry_ticker", None)
        if ticker is not None:
            ticker.stop()
    except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
        pass
    try:
        dc = getattr(win, "download_coord", None)
        if dc is not None:
            dc._cancel_retry_waits()
    except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
        pass
    try:
        ctrl = getattr(win, "ctrl", None)
        if ctrl is not None:
            ctrl.shutdown(wait_ms=1000)
    except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
        pass
    try:
        tm = getattr(win, "task_manager", None)
        if tm is not None:
            tm.shutdown(wait_ms=1000)
    except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
        pass
    # 7. 버스 구독 해제 + 소멸 예약 — deleteLater만으로는 C++ 객체가 안 죽고
    # (펌핑 필요) 버스에 죽은 창 핸들러가 잔류한다. 해제 메서드를 직접
    # 호출한다 (destroyed 시그널은 소멸이 실제로 일어날 때만 발화).
    try:
        unsub = getattr(win, "_on_destroyed_unsubscribe", None)
        if callable(unsub):
            unsub()
    except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
        pass
    try:
        win.deleteLater()
    except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
        pass


@pytest.fixture(autouse=True)
def reap_main_window_strays():
    """실 MainWindow 잔여 타이머·워커 회수 — teardown abort 방지.

    [실측 결함] 액션바 디바운스 타이머(600ms)가 테스트 종료 뒤 teardown
    펌핑 때 발화해 진짜 AnalyzeWorker를 띄우고, 프로세스 종료와 경합해
    `QThread: Destroyed while thread '' is still running` qFatal로
    스위트 전체가 exit 1이 됐다
    (test_analysis_timeout + test_analyze_backfill 2건 조합으로 재현,
    QThread.start 스파이로 생성 경로 확정).
    테스트는 hide()+deleteLater()만 하고 closeEvent를 거치지 않으므로
    앱의 정상 종료 수순이 작동하지 않는다 — closeEvent의 다이얼로그
    없는 부분(타이머 정지 + 협력 중단 + 유한 대기)만 mirrors한다.
    terminate 금지 (§62).
    [실측 추가] deleteLater() + processEvents()만으로는 C++ 객체가 안 죽어
    버스에 죽은 창 핸들러가 잔류한다 — 해제 메서드를 직접 호출하고
    소멸을 예약한다 (destroyed 시그널은 실제 소멸 때만 발화).
    """
    yield
    try:
        from PySide6.QtWidgets import QApplication

        app = QApplication.instance()
    except Exception:  # noqa: BLE001 — Qt 없이 종료
        return
    if app is None:
        return
    try:
        wins = list(app.topLevelWidgets())
    except Exception:  # noqa: BLE001 — 조회 실패 무시
        return
    for win in wins:
        # 실제 MainWindow만 — duck typing (import 없이 FakeWindow 제외).
        if not (hasattr(win, "ctrl") and hasattr(win, "action_bar")):
            continue
        # [멱등] 창은 테스트 종료 뒤에도 살아남아(topLevel 잔류) 매
        # teardown마다 다시 보인다. 중복 회수는 disconnect 경고를
        # 수천 건 쏟아내므로 1회만 수행한다 (창은 테스트간 공유 안 됨).
        try:
            if getattr(win, "_suite_reaped", False):
                continue
        except Exception:  # noqa: BLE001, S110 — 조회 실패 시 회수 계속
            pass
        try:
            _reap_one_main_window(win)
        except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
            pass
        try:
            win._suite_reaped = True
        except Exception:  # noqa: BLE001, S110 — 표시 실패 무시
            pass


@pytest.fixture
def live(monkeypatch, tmp_path):
    """치지직 라이브 테스트용 전체 모킹 픽스처."""
    from unittest.mock import Mock, create_autospec

    import minint.pipeline.target_downloader as td
    import minint.sites.chzzk_api as api
    from minint.pipeline.dl_context import DownloadContext

    formats = [
        {"id": "1080", "height": 1080, "url": "https://media.example/1080.m3u8"},
        {"id": "720", "height": 720, "url": "https://media.example/720.m3u8"},
    ]
    info = {"title": "방송", "live_id": "abc", "live_status": "PROGRESS", "formats": formats}
    analysis = Mock(return_value=info)
    monkeypatch.setattr(api, "analyze_chzzk_live_api", analysis)
    youtube = Mock(return_value=False)
    monkeypatch.setattr(
        "minint.pipeline.live_recorder_handler.download_youtube_live", youtube)
    record = create_autospec(td._lr.record_live_stream, return_value=True)
    monkeypatch.setattr(td._lr, "record_live_stream", record)
    monkeypatch.setattr(td.raw_log, "raw", Mock())
    ctx = DownloadContext(cfg={"download_path": str(tmp_path)},
                          current_url="https://chzzk.naver.com/live/abc", is_live_hint=True)
    return ctx, info, analysis, youtube, record
