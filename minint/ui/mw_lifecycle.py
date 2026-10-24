"""창 생명주기 — 종료·설정 저장·스레드 회수·표시 이벤트.

    [분할 근거] main_window.py 2,324줄 → 1,000줄 미만. 순수 이동이며
    동작 변경은 없다. MainWindow가 이 믹신을 상속해 메서드 해석 순서만
    바뀐다 — 호출부는 여전히 `win.<method>()`다.
"""
from __future__ import annotations

import platform

from PySide6.QtCore import (
    Qt,
)
from PySide6.QtWidgets import (
    QApplication,
)

from minint.core.task_model import TaskState
from minint.foundation import config
from minint.foundation.diagnostics import (
    log_history,
)
from minint.foundation.diagnostics import (
    raw_log_handler as raw_log,
)
from minint.foundation.diagnostics.log_event import LogEvent
from minint.ui.dialogs import (
    DepsProvisioningDialog,
    ExitConfirmDialog,
)

try:
    import winsound
except ImportError:
    winsound = None



class MainWindowLifecycleMixin:
    def save_cfg(self):
        config.save_config(self.cfg)

    def _load_config(self):
        """설정 로드 (기본값 + 기존 설정 병합). 상세 로직은 config 모듈에 위임."""
        return config.load_config()

    def center_on_screen(self):
        """가상 모니터 또는 창 위치 고정 문제를 방지하기 위해 화면 정중앙에 배치."""
        screen = QApplication.primaryScreen()
        if screen:
            geo = screen.availableGeometry()
            w = max(self.width(), 800)
            h = max(self.height(), 680)
            self.resize(w, h)
            x = geo.x() + (geo.width() - w) // 2
            y = geo.y() + (geo.height() - h) // 2
            self.move(x, y)

    def _terminate_pot_server(self):
        """POT 서버 프로세스 종료 — 좀비 방지의 마지막 한 조각.

        [배치 근거] 다음 2지점이 이 한 함수를 함께 부른다.
          - closeEvent(창 X)          : 정상 종료
          - aboutToQuit(앱 종료)      : 비정상 종료(QCoreApplication.quit)

        [판정 기준 — 산출물 무관] 종전 `ensure_pot_server_terminated`는
        빌드가 있으면 손대지 않아, 정상 종료할 때마다 node가 고아로
        남았다 (실측: 목요일 프로세스 3일 상주). 추적분은 cancel()로,
        추적 밖 잔재는 bgutil 커맨드 판명으로만 정리한다 (낯선 포트
        점유자는 살려둔다 — 멀티 인스턴스 오폭 방지).
        """
        try:
            pm = getattr(self, "_pot_manager", None)
            if pm is not None and hasattr(pm, "cancel"):
                pm.cancel()
        except Exception:  # noqa: BLE001, S110 — 추적분 정리 실패 무시
            pass
        try:
            from minint.foundation.diagnostics import raw_log_handler as raw_log
            from minint.infra.pot_server_service import reap_bgutil_orphans

            reap_bgutil_orphans(
                log_func=lambda m: raw_log.raw("POT-LIFECYCLE", str(m), to_tui=False)
            )
        except Exception as e:  # noqa: BLE001 — 종료 시 정리 실패는 앱을 막지 않는다
            # [P3-18] 이전엔 `as e`만 받고 `pass`로 삼켰다(미사용 변수 F841).
            # POT 서버가 안 죽으면 **다음 실행**에서 포트 충돌로 이어지는데
            # 원인이 **아무 데에도 안 남았다.** 조용히 삼키지 않고 남긴다.
            # [A5] 버스(audit_only) 단일 발행 — 파일 기록은 dispatcher가 맡는다.
            # 버스가 죽었을 때만 파일 직접 백업 (평시 중복 기록 금지, E-1b).
            try:
                from minint.foundation.diagnostics.log_event import LogEvent

                raw_log.raw(
                    "shutdown",
                    LogEvent(stage="SYS", status="FAIL", scope="POT",
                             msg=f"shutdown cleanup failed: {type(e).__name__}",
                             detail=f"{type(e).__name__}: {e}",
                             is_error=True, audit_only=True),
                    to_tui=False,
                )
            except Exception:  # noqa: BLE001 — 버스 사망 시 파일 직접 백업
                try:
                    from minint.foundation.diagnostics import log_history

                    log_history.log(
                        f"[pot-lifecycle] shutdown cleanup failed: {type(e).__name__}: {e}",
                        level="ERROR",
                    )
                except Exception:  # noqa: BLE001, S110 — 로그 실패도 무시(종료 경로)
                    pass

    def closeEvent(self, event):
        # 1. 최소화 상태 해제 및 Qt 표준 창 활성화
        self.setWindowState(
            self.windowState() & ~Qt.WindowState.WindowMinimized
            | Qt.WindowState.WindowActive
        )
        self.activateWindow()

        # [v3.13.0] POT 서버 킬체인 — 창 닫기 전에 반드시 호출한다.
        # [왜 app.exec()의 aboutToQuit에 두지 않는가] 창 X를 누르면 closeEvent가
        #   불리는데, 여기서 죽이지 않으면 다음 세션까지 살아남아 포트를 물고
        #   다음 스폰을 막는다. 특히 산출물(빌드)이 없는 프로세스는
        #   "살아 있지만 재현 불가"인 좀비라 두면 안 된다.
        self._terminate_pot_server()
        # [T-3] TXT enrich 중단 — 대기 없이 플래그만 (스레드 스스로 종료).
        try:
            self._enrich_ctrl._stop_all_txt_enrich()
        except Exception:  # noqa: BLE001, S110 — 중단 실패 무시
            pass

        is_running = getattr(self.ctrl, "running", False)
        # [TaskCard] 태스크 소유 다운로드도 감지 — ctrl만 보면 녹화가 비어 보인다.
        try:
            _tm_tasks = list(self.task_manager.list_tasks()) \
                if hasattr(self, "task_manager") else []
        except Exception:  # noqa: BLE001 — 조회 실패 시 없음
            _tm_tasks = []
        _tm_active = [t for t in _tm_tasks if t.state == TaskState.DOWNLOADING]
        _recording = [t for t in _tm_active
                      if str(getattr(t, "kind", "") or "").upper() == "LIVE"]
        is_running = bool(is_running or _tm_active)

        # 2. 수급 중(UpdateWorker/POTManager) 감지
        is_upgrading = (
            hasattr(self, "update_worker") 
            and self.update_worker is not None 
            and self.update_worker.isRunning()
        )
        is_pot_busy = (
            hasattr(self, "_pot_manager") 
            and self._pot_manager is not None 
            and self._pot_manager.is_busy()
        )

        parent_dlg = (
            self.settings_dlg
            if (hasattr(self, "settings_dlg")
                and self.settings_dlg
                and self.settings_dlg.isVisible())
            else self
        )

        # 수급 중이면 전용 다이얼로그 표시
        if is_upgrading or is_pot_busy:
            dlg = DepsProvisioningDialog(
                parent_dlg, 
                is_upgrading=is_upgrading, 
                is_pot_busy=is_pot_busy
            )
        elif _recording:
            # [녹화 중] Save & Exit — 부분 녹화 저장 후 종료.
            dlg = ExitConfirmDialog(parent_dlg, is_running=True, save_exit=True)
        else:
            dlg = ExitConfirmDialog(parent_dlg, is_running=is_running)

        # 3. [소리 복구 & 반짝임] Windows 시스템 알림 음(Beep) 재생 및 작업 표시줄 알림
        if platform.system() == "Windows":
            self._flash_dialog(dlg, winsound)

        result = dlg.exec()

        # [종료] 클릭 시 -> 스레드 안전 중단 후 즉시 종료
        if result == 1:
            # 수급 중 강제 종료 시 협조적 취소 요청
            if is_upgrading and hasattr(self, "update_worker") and self.update_worker is not None:
                self.update_worker.cancel()
            if is_pot_busy and hasattr(self, "_pot_manager") and self._pot_manager is not None:
                self._pot_manager.cancel()
            # [녹화 저장] 활성 태스크 중단 — 부분 녹화는 워커가 묶는다.
            # 잔류 ffmpeg 좀비 + 파일 핸들 방지. 3초 상한 대기.
            if _tm_active and hasattr(self, "task_manager"):
                try:
                    import time as _time

                    from PySide6.QtWidgets import QApplication

                    for _t in _tm_active:
                        try:
                            self.task_manager.abort_task(_t.task_id)
                        except Exception:  # noqa: BLE001, S110 — 개별 중단 실패 무시
                            pass
                    _deadline = _time.monotonic() + 3.0
                    while _time.monotonic() < _deadline:
                        try:
                            _left = [t for t in self.task_manager.list_tasks()
                                     if t.state == TaskState.DOWNLOADING]
                        except Exception:  # noqa: BLE001 — 조회 실패 시 종료
                            break
                        if not _left:
                            break
                        QApplication.processEvents()
                        _time.sleep(0.05)
                except Exception:  # noqa: BLE001, S110 — 종료 대기 실패 무시
                    pass

            if hasattr(self, "settings_dlg") and self.settings_dlg:
                self.settings_dlg.close()
            if getattr(self, "verbose_win", None) is not None:
                self.verbose_win.close()
            self._close_task_log()
            self.ctrl.shutdown(1000)
            if self.ctrl.worker_dl is not None and self.ctrl.worker_dl.isRunning():
                raw_log.raw(
                    "shutdown",
                    LogEvent(
                        stage="SYS", status="WARN",
                        msg="shutdown: download worker not stopped (1s) — cancelling then exiting",
                        is_error=False,
                    ),
                    to_tui=False,
                )
            # [스레드 경계] 종료 전 러닝 QThread 회수 — 좀비 분석 워커/기동 워커가
            # 살아있으면 Qt가 "QThread: Destroyed while thread is still running"
            # 경고와 함께 종료 크래시를 낼 수 있다. terminate 금지 원칙 유지,
            # 짧은 wait만 시도 (워커들은 취소 플래그로 자연 종료를 약속받는다).
            for w in list(getattr(self, "_zombie_workers", []) or []):
                if w is not None and w.isRunning():
                    w.wait(1500)
                    if w.isRunning():
                        raw_log.raw(
                            "shutdown",
                            LogEvent(
                                stage="SYS",
                                status="WARN",
                                msg="shutdown: orphaned analyze worker (1.5s) — forcing exit",
                                is_error=False,
                            ),
                            to_tui=False,
                        )
            # POTManager가 서버/워커 정리 담당
            self._pot_manager.cancel()

            # [A-2] TXT enrich 종료 대기 — 취소 플래그는 closeEvent 진입 시
            # 이미 발송済み, 여기서 bounded wait로 회수한다.
            try:
                self._enrich_ctrl._wait_txt_stopping()
            except Exception:  # noqa: BLE001, S110 — 대기 실패 무시
                pass

            for name in ("update_worker",):
                w = getattr(self, name, None)
                if w is not None and w.isRunning():
                    w.wait(1500)
                    if w.isRunning():
                        raw_log.raw(
                            "shutdown",
                            LogEvent(
                                stage="SYS",
                                status="WARN",
                                msg=f"shutdown: startup worker ({name}) not stopped (1.5s) — forcing exit",
                                is_error=False,
                            ),
                            to_tui=False,
                        )

            # 다운로드 워커의 라이브 녹화 프로세스 정리
            if hasattr(self.ctrl, "worker_dl") and self.ctrl.worker_dl is not None:
                try:
                    if hasattr(self.ctrl.worker_dl, "kill_live_process"):
                        self.ctrl.worker_dl.kill_live_process()
                except OSError:
                    pass

            # 프로비저닝 아티팩트 정리 (종료 시)
            import minint.infra.cleaner as _cleanup
            _cleanup.cleanup_on_shutdown()

            # [상태머신 ③] 종료 확정 — 다운로드 임시파일 일괄 삭제.
            # CLOSED batch 분은 손대지 않는다 (완성본·스킵본).
            # OPEN batch의 미완성분(_last_tmpfile)까지 지운다.
            try:
                _w = getattr(getattr(self, "ctrl", None), "worker_dl", None)
                _ctx = getattr(_w, "_ctx", None) if _w is not None else None
                _tmp = (getattr(_ctx, "_last_tmpfile", None)
                        if _ctx is not None else None)
                if getattr(self, "_last_dl_key", None) is None:
                    _tmp = None
                _cleanup.cleanup_download_tmps(
                    (self.cfg or {}).get("download_path") or "", _tmp)
            except Exception:  # noqa: BLE001, S110 — 정리 실패가 종료를 막지 않음
                pass

            # [v4.0.0 Zero Redundancy] 앱 정상 종료 마커 — 화면 지연(0ms) 없이 파일에 즉시 기록
            raw_log.raw(
                "shutdown",
                LogEvent(
                    stage="SYS",
                    status="END",
                    scope="MAIN",
                    msg="application shutdown completed",
                    audit_only=True,
                ),
            )

            # [A5] session_end 파일전용 정당 — 파일 세션 구분선(구조)이며,
            # F12 추적은 위 audit_only END 마커가 담당한다. 둘의 역할이 다르다.
            log_history.session_end()
            raw_log.flush()
            raw_log.shutdown()
            event.accept()

        # [취소] 클릭 시 -> 창 닫기 취소
        else:
            event.ignore()

    @staticmethod
    def _flash_dialog(dlg, winsound):
        """Windows에서 종료 확인 대화상자에 알림음 발생 + 작업 표시줄 반짝임."""
        from minint.infra.os_platform import flash_window, play_beep

        play_beep()
        hwnd = int(dlg.winId())
        flash_window(hwnd)

    def _on_destroyed_unsubscribe(self, _obj=None) -> None:
        """창 소멸 시 전역 버스 구독·디스패처 해제 (누수 차단).

        바인딩 메서드는 창을 강 참조하므로 해제하지 않으면 죽은 창의
        핸들러가 버스에 영원히 남아 이후 발행이 소멸된 C++ 객체를 밟는다.
        브릿지도 마찬가지 — 전역 디스패처가 죽은 브릿지를 가리키면
        이후 모든 bus.emit이 소멸 객체에 시그널을 쏜다.
        순수 파이썬 해제만 하므로 소멸 중 호출해도 안전하다.
        """
        try:
            from minint.core import event_bus as _bus_mod

            bus = _bus_mod.get_bus()
            for _et, _h in (
                (_bus_mod.DownloadFinished, self._on_bus_download_finished),
                (_bus_mod.TaskCardEvent, self._on_bus_task_card),
                (_bus_mod.AnalyzeResult, self._on_bus_analyze_result),
                (_bus_mod.AnalyzeError, self._on_bus_analyze_error),
                (_bus_mod.AnalyzeActivity, self._on_bus_analyze_activity),
                (_bus_mod.HealStarted, self._on_bus_heal_started),
                (_bus_mod.HealFinished, self._on_bus_heal_finished),
                (_bus_mod.StaleFound, self._on_bus_stale_found),
                (_bus_mod.StartupUnlocked, self._on_bus_startup_unlocked),
            ):
                try:
                    bus.off(_et, _h)
                except Exception:  # noqa: BLE001, S110 — 해제 실패 무시
                    pass
            try:
                coord = getattr(self, "_startup_coord", None)
                if coord is not None and hasattr(coord, "unsubscribe_bus"):
                    coord.unsubscribe_bus()
            except Exception:  # noqa: BLE001, S110 — 해제 실패 무시
                pass
            try:
                bridge = getattr(self, "_event_bridge", None)
                if bridge is not None and bus._dispatcher == bridge.dispatch:
                    bus.set_dispatcher(None)
            except Exception:  # noqa: BLE001, S110 — 해제 실패 무시
                pass
            # [raw_log 브릿지 해제] 죽은 브릿지의 emit이 디스패처 스레드에서
            # 호출되면 `Signal source has been deleted`가 터진다. 소멸 중
            # C++ 경합과 겹치면 fail-fast로 번질 수 있어 여기서 끊는다.
            try:
                from minint.foundation.diagnostics import raw_log_handler as _raw

                _bridge = getattr(self, "_gui_bridge", None)
                if _bridge is not None:
                    _raw.unsubscribe_concise(_bridge.tui_signal.emit)
                    _raw.unsubscribe_full(_bridge.full_signal.emit)
                    _raw.unsubscribe_task(_bridge.task_signal.emit)
            except Exception:  # noqa: BLE001, S110 — 해제 실패 무시
                pass
        except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
            pass

    def _retire_qthread(self, worker):
        if worker is None:
            return
        retired = getattr(self, "_retired_workers", None)
        if retired is None:
            retired = []
            self._retired_workers = retired
        if worker.isFinished() or worker in retired:
            return
        worker.finished.connect(worker.deleteLater)
        worker.finished.connect(lambda w=worker: self._drop_retired(w))
        retired.append(worker)

    def _drop_retired(self, worker):
        retired = getattr(self, "_retired_workers", [])
        try:
            retired.remove(worker)
        except ValueError:
            pass

    def showEvent(self, event):
        super().showEvent(event)
        if not getattr(self, "_centered_once", False):
            self._centered_once = True
            self.center_on_screen()
        if hasattr(self, "console"):
            self.console.on_resize()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "console"):
            self.console.on_resize()


def _mark_session_begin() -> None:
    """실행 세션 시작 마커 — 파일 경계 + F12 추적 (A5).

    [왜 둘 다인가] `session_begin()`은 파일 로그의 세션 구분선(구조)이라
    파일전용이 정당하다. 그러나 F12에서는 "언제 시작"이 안 보여 기동~종료
    추적이 끊겼다. 버스에 audit_only로 1줄 병행하면 TUI 오염 없이 F12에 남는다.
    """
    # [히스토리] 실행 세션 시작 마커 — 이후 모든 구성요소/PO 서버/다운로드 로그 기록
    log_history.session_begin(config._APP_NAME, config._APP_VERSION)
    raw_log.raw(
        "sys",
        LogEvent(stage="SYS", status="RUN", scope="MAIN", msg="session begin",
                 audit_only=True),
        to_tui=False,
    )
