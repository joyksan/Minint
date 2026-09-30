# POTManager
import threading
import time

from PySide6.QtCore import QObject, QThread, QTimer, Signal

from chzzktube.core import raw_log
from chzzktube.core.log_emitter import emit_error_standard
from chzzktube.core.log_event import LogEvent


class _POTWorker(QThread):
    # [v3.3.0] 로그는 raw 버스 단일 경유 — log_full 시그널 폐기.
    finished_signal = Signal(bool, str)
    # [Followup-1] 빌드 수급 진행 하트비트 — 문자열 없는 무페이로드 신호.
    # MainWindow가 기동 폴백 타이머 연장(defer_fallback_timer)에 사용한다.
    heartbeat = Signal()
    
    def __init__(self, parent=None, mode="prewarm"):
        super().__init__()
        self.mode = mode
        self._abort = False
        self._child_procs = []
        self._server_proc = None
        self.outcome = (False, "")
        self._current_phase = ""
        self._phase_start_time = 0.0
    
    def request_interruption(self):
        self._abort = True
        # [Followup-2] 자식 트리를 통째로 정리한다 — 종전 loop는 _child_procs가
        # 항상 빈 목록이라(append 0건) 아무것도 죽이지 못했다.
        from chzzktube.infra.pot_server import kill_tree
        for proc in list(self._child_procs):
            kill_tree(proc)
    
    def _tick(self):
        """[Followup-1] 빌드 수급 진행 하트비트 — 폴백 타이머 연장 및 사용자 피드백."""
        self.heartbeat.emit()
        if self._current_phase and self._phase_start_time:
            elapsed = int(time.time() - self._phase_start_time)
            if elapsed >= 3:
                msg = f"{self._current_phase} ({elapsed}s)"
                self._note(msg, is_status=True, force_tui=True)

    def run(self):
        try:
            self._run()
        except Exception as e:  # noqa: BLE001 — 워커 스레드 크래시를 outcome으로 캡슐화
            import traceback
            tb = traceback.format_exc()
            self.outcome = (False, f"crash: {e}")
            from chzzktube.core import raw_log
            from chzzktube.core.log_event import LogEvent
            from chzzktube.core.raw_log import log_f12_net
            raw_log.raw("POT", LogEvent(stage="POT", status="FAIL", scope="POT", msg=f"POT worker crashed: {e}", is_error=True), to_tui=False)
            log_f12_net(f"POT worker exception:\n{tb}", is_error=True, stage="POT", tag="pot-net")
        finally:
            self._cleanup()
            self.finished_signal.emit(self.outcome[0], self.outcome[1])
    
    def _cleanup(self):
        # [Followup-2] 자식 트리도 kill_tree로 정리 — 고아 프로세스 잔존 방지.
        from chzzktube.infra.pot_server import kill_tree
        for proc in list(self._child_procs):
            kill_tree(proc)
        self._child_procs.clear()
        # [수리] 정상 바인딩 성공 시(outcome[0] True + abort 아님)에는 서버를 살려두어야
        # yt-dlp/po_client가 토큰을 패칭할 수 있다. 실패나 abort일 때만 죽인다.
        if self._server_proc and (self._abort or not self.outcome[0]):
            try:
                kill_tree(self._server_proc)
            except Exception:  # noqa: BLE001, S110 — 서버 프로세스 정리 실패는 무시
                pass
            self._server_proc = None
    
    def _note(self, msg, is_status=False, is_error=False, component_id=None, is_progress=False, force_tui=False):
        """raw 버스 단일 경유 — 라벨링은 근원에서 LogEvent로 동봉."""
        if isinstance(msg, LogEvent):
            event = msg
        else:
            stage = "SYS" if is_error else "POT"
            status = "FAIL" if is_error else ("RUN" if is_status else "OK")
            event = LogEvent(stage=stage, status=status, scope="POT",
                             msg=str(msg),
                             is_status=is_status, is_error=is_error)
        if component_id:
            event.component_id = component_id
        if is_progress:
            event.is_progress = True

        msg_str = str(event.msg)
        if any(k in msg_str.lower() for k in ("npm install", "tsc compiling", "building", "source fetching")):
            self._current_phase = msg_str.split("(")[0].strip()
            self._phase_start_time = time.time()
            event.is_status = True
            force_tui = True

        to_tui = True if (self.mode != "prewarm" or force_tui or is_error) else False
        raw_log.raw("POT", event, to_tui=to_tui)

    def _dbg(self, msg):
        """raw 버스 단일 경유 — 직접 log_full.emit 금지 (F12 이중 적재 방지)."""
        text = msg.msg if isinstance(msg, LogEvent) else str(msg)
        event = LogEvent(stage="POT", status="RUN", scope="POT", msg=text, rendered=True)
        raw_log.raw("POT-DEBUG", event, to_tui=False)
    
    def _repair_broken_runtimes(self):
        """부분 손상된 런타임 재수급 — 판정 없이 **수급만** 담당한다.

        [판정은 하지 않는다] deps.check_deps()가 이미 정합성 신호를 냈다
        (verdict=block + "incomplete install"). 여기서 같은 걸 다시 판정하면
        두 구현이 어긋날 여지가 생긴다. 그래서 "안 됐나?"를 물어보는 게
        아니라 **"이 컴포넌트를 수급해라"**를 실행만 한다.

        [왜 여기서 heal하는가] 사용자가 의존성 몇 개만 지워도 앱이 스스로
        회복해야 한다(요구사항). deps 체크는 L0이라 빠르고(정직하지만 powerless),
        실제 수급은 워커 스레드에서 해야 메인 스레드를 막지 않는다.
        prewarm/gate 어느 모드에서나 돈다 — 손상 상태로 POT를 시작하면
        어차피 곧 실패한다.

        [보고] 수급 현황은 TUI에 그대로 흘린다(게이지 포함). 조용히
        고치면 사용자는 "무슨 일이 있었는지" 알 수 없다.
        """
        from chzzktube.infra import components
        from chzzktube.infra import pot_provider
        from chzzktube.infra.node_provider import bundled_npm_ok, node_exe

        # node — 바이너리는 있으나 npm이 없는 '부분 손상'
        node = node_exe(probe_version=False)
        if node and not bundled_npm_ok(node):
            self._note("node incomplete (npm missing) — reinstalling", True)
            if pot_provider.ensure_node_runtime(self._note):
                self._note("node repaired", False, force_tui=True)
            else:
                self._note(
                    emit_error_standard(
                        "DEPS", "NODE", "node incomplete",
                        "reinstall failed (F12)",
                        is_error=True,
                    ),
                    False, True,
                )

        # ffmpeg — deps가 파일 없음으로 보고했으면 여기서 받는다.
        # (prewarm은 원래 ffmpeg을 건너뛰었는데, 손상 상태로 POT를 시작하면
        #  어차피 bgutil 빌드가 ffmpeg 없이 진행되지 않는다)
        if not components.ffmpeg_exe():
            self._note("ffmpeg missing — restoring", True)
            if not components.ensure_ffmpeg(self._note):
                self._note(
                    emit_error_standard(
                        "DEPS", "FFMP", "ffmpeg missing",
                        "check network (F12)",
                        is_error=True,
                    ),
                    False, True,
                )

    def _run(self):
        from chzzktube.infra.po_client import (
            DEFAULT_HOST,
            DEFAULT_PORT,
        )
        from chzzktube.infra.pot_server import (
            built_server_js,
            latest_server_ver,
            probe_server,
            server_installed_ver,
        )
        self._dbg(f"POTWorker starting (mode={self.mode})")

        # [v3.13.0] 런타임 자가치유 — deps가 "incomplete install"(부분 손상)로
        # 보고한 컴포넌트를 여기서 **재수급**한다. deps 판정은 파일시스템
        # 검사만이라(subprocess 0회) 빨랐고, 정작 "있다"고 말해서 놓쳤다가
        # POT가 매번 죽었다. deps가 이미 판정을 끝냈으므로 여기선 다시
        # 판단하지 않고 **수급만** 부른다 — 중복 판정·중복 네트워크를 피한다.
        self._repair_broken_runtimes()

        if self.mode == "gate":
            try:
                from chzzktube.infra import components
                self._dbg("entering ffmpeg ensure phase")
                ff_err = components.ensure_ffmpeg(self._note)
                if ff_err:
                    # [v3.8.1] 표준 에러 헬퍼로 변환
                    if "binary incompatible" in ff_err.lower() or "not runnable" in ff_err.lower():
                        cause = "binary incompatible"
                        action = "retry mirror (1/3)"
                    elif "all mirrors exhausted" in ff_err.lower():
                        cause = "all mirrors exhausted"
                        action = "check network (F12)"
                    elif "checksum mismatch" in ff_err.lower() or "hash mismatch" in ff_err.lower():
                        cause = "checksum mismatch"
                        action = "retry mirror (1/3)"
                    elif "network" in ff_err.lower() or "timeout" in ff_err.lower() or "connection" in ff_err.lower():
                        cause = "network error"
                        action = "check network (F12)"
                    else:
                        cause = "setup failed"
                        action = "check logs (F12)"
                    self._note(emit_error_standard("DEPS", "FFMP", cause, action), False, True)
                else:
                    self._dbg("ffmpeg fetch done")
            except Exception:  # noqa: BLE001 — ffmpeg ensure 실패는 표준 에러 발행
                self._note(emit_error_standard("DEPS", "FFMP", "setup failed", "check logs (F12)", is_error=True), False, True)
        else:
            self._dbg("ffmpeg ensure skipped (prewarm)")
        try:
            from chzzktube.infra.pot_server import clean_stale_plugin
            if clean_stale_plugin():
                self._dbg("stale removed")
        except Exception as cp_ex:  # noqa: BLE001 — 플러그인 정리 실패는 디버그 로그 후 계속
            self._dbg(f"cleanup failed: {cp_ex}")
        self._note("probing server...", True)
        state, _detail = probe_server()
        self._dbg(f"probe: state={state!r}")

        # [v3.13.0 수정] probe가 "ok"를 받아도 **빌드 산출물 없으면 좀비다.**
        #
        # [왜 이게 문제였나 — 실측 2026-09-28]
        #   이전엔 `if state == "ok": outcome=True; return` 로 끝났다. 그 결과
        #   실행 파일이 사라져도(휴지통 이동) 프로세스는 메모리에서 살아 200을
        #   반환하고, 앱은 "pot server bound"로 보고하며 "server staged —
        #   lazy standby"까지 찍었다. F12는 "준비됐다"고 말하지만 재기동은
        #   불가능했다(스폰할 실행 파일이 없으므로).
        #
        # [판정 기준] 살아 있는가가 아니라 **산출물 존재 여부**다. 파일이
        #   없으면 어떤 파일로 떴는지 확인할 수 없다 — 검증도 재현도 안 된다.
        build_js = built_server_js()
        if state == "ok" and not build_js:
            self._dbg("[pot-zombie] probe ok but build MISSING — 좀비로 간주")
            from chzzktube.infra.pot_server import (
                ensure_pot_server_terminated,
            )
            ensure_pot_server_terminated(self._dbg)
            state, _detail = probe_server()
            self._dbg(f"re-probe after reap: state={state!r}")
            if state == "ok":
                self.outcome = (False, "pot server zombie (no build)")
                return

        if state == "ok" and build_js:
            self.outcome = (True, f"pot server bound ({DEFAULT_HOST}:{DEFAULT_PORT})")
            return
        if state == "ok":
            # 좀비 회수 후에도 살아 있으면 방치하지 않는다 — 정직하게 실패로
            # 보고해 게이트가 닫히게 한다(빌드 없음은 결함이다).
            self.outcome = (False, "pot server alive without build")
            return
        remote = latest_server_ver()
        local = server_installed_ver()
        if self.mode == "prewarm":
            self._dbg("prewarm mode — staging to disk, no spawn")
            from chzzktube.infra.pot_server import (
                acquire_prewarm_lock,
                release_prewarm_lock,
            )
            fd = acquire_prewarm_lock(timeout=0, log_func=self._dbg)
            if fd is None:
                self.outcome = (False, "prewarm skipped — build busy")
                return
            try:
                self._note("pot prewarm staging...", True)
                from chzzktube.infra.pot_server import (
                    _SERVER_FALLBACK_VER,
                    ensure_node_server,
                )
                ver = remote or local or _SERVER_FALLBACK_VER
                # [A3 수리] "빌드 존재=재빌드" 반전 로직 교정 — 기존 rebuild=have_build는
                # 매 기동마다 npm ci+tsc를 강제했다(HANDOVER §1.3 경량 prewarm 위반).
                # remote·local 버전이 실제 어긋난 스테일일 때만 재빌드한다.
                stale = bool(remote and local and remote != local)
                res = ensure_node_server(
                    self._note, self._dbg, ver, rebuild=stale,
                    tick_func=self._tick, proc_registry=self._child_procs,
                )
                err = res.error if not res.success else None
                if err is None and built_server_js():
                    # [v3.13.0 수정] staged 로그를 **항상** 낸다.
                    #
                    # [무엇이 틀렸나] 종전엔 `had_build = (self._phase_start_time
                    # > 0)` 로 걸었다. 그 값은 "이번 실행에 npm install/tsc
                    # 로그가 지나갔는가"인데, 두 번째 실행은 빌드가 이미 있어
                    # **재사용 경로**를 탄다 → 그 로그가 아예 안 나 →
                    # had_build=False → staged 로그가 조용히 사라진다.
                    #
                    # [왜 문제가냐] 이 줄은 POT가 "지금 준비됐다"를 말하는
                    # **유일한 신호**다. 조건부로 사라지면 화면만 보고는
                    # POT가 준비됐는지, 아니면 조용히 실패했는지 구별할 수
                    # 없다. 조용한 실패는 조용한 실패로 남는다.
                    #
                    # [문구는 사실만 말한다 — 2026-09-29 사용자 정정]
                    # 종전엔 "이번에 빌드했는지/재사용했는지"를 구분해
                    # `(reused)`를 붙였다. **없앤다.** 재사용이 기본 동작이지
                    # 예외가 아니므로 이를 알릴 이유가 없고, "무슨 뜻이지?"
                    # 라는 질문만 만든다. 첫 실행·실제 빌드에서 이미 충분히
                    # 안내된다.
                    #
                    # [아래 주석이 남아 있는 이유 — 삭제 금지]
                    # 종전엔 `had_build = (self._phase_start_time > 0)` 로
                    # 이 줄을 걸었다. 그 값은 "이번 실행에 npm install/tsc
                    # 로그가 지나갔는가"인데, 두 번째 실행은 빌드가 이미 있어
                    # **재사용 경로**를 탄다 → 그 로그가 아예 안 나 →
                    # had_build=False → staged 로그가 **조용히 사라졌다.**
                    # 이 줄은 POT가 "지금 준비됐다"를 말하는 **유일한 신호**다.
                    # 조건부로 사라지면 화면만 보고는 준비됐는지 조용히
                    # 실패했는지 구별할 수 없다.
                    # 즉: **표시 대상(빌드 여부)과 표시 조건(항상 출력)은
                    # 별개다.** 조건은 절대 조건부로 바꾸지 않는다.
                    staged_msg = "server staged — lazy standby"
                    self._current_phase = ""
                    self._phase_start_time = 0.0
                    self._note(staged_msg, is_status=False, force_tui=True)
                    self.outcome = (True, "prewarm staged")
                else:
                    self._current_phase = ""
                    # [v3.8.1] 표준 에러 헬퍼로 변환
                    if "binary incompatible" in err.lower() or "not runnable" in err.lower():
                        cause = "binary incompatible"
                        action = "retry mirror (1/3)"
                    elif "all mirrors exhausted" in err.lower():
                        cause = "all mirrors exhausted"
                        action = "check network (F12)"
                    elif "checksum mismatch" in err.lower() or "hash mismatch" in err.lower():
                        cause = "checksum mismatch"
                        action = "retry mirror (1/3)"
                    elif "network" in err.lower() or "timeout" in err.lower() or "connection" in err.lower():
                        cause = "network error"
                        action = "check network (F12)"
                    else:
                        cause = "setup failed"
                        action = "check logs (F12)"
                    self._note(emit_error_standard("POT", "POT", cause, action), is_status=False, is_error=True)
                    self.outcome = (False, f"prewarm fail: {err}")
            finally:
                release_prewarm_lock(fd, log_func=self._dbg)
            return
        if built_server_js():
            self._note("pot server starting...", True)
            from chzzktube.infra.pot_server import _spawn_existing
            proc = _spawn_existing(self._dbg)
            if proc is not None:
                self._server_proc = proc
                self.outcome = (True, f"pot server bound ({DEFAULT_HOST}:{DEFAULT_PORT})")
                return
        # [v3.8.1] 표준 에러 헬퍼로 변환
        self._note(emit_error_standard("DEPS", "FFMP", "bind fail", "check logs (F12)"), is_status=False, is_error=True)
        self.outcome = (False, "bind fail — age-only")
    
    def terminate(self):
        self.request_interruption()
        super().terminate()

class POTManager(QObject):
    # [v3.3.0] 로그는 raw 버스 단일 경유 — log_full 릴레이 시그널 폐기.
    pot_status_changed = Signal(str)
    pot_finished = Signal(bool, str)
    # [Followup-1] 빌드 수급 진행 하트비트 릴레이 — 문자열 없는 무페이로드 신호.
    pot_work_tick = Signal()

    def __init__(self):
        super().__init__()
        self._worker = None
        self._mode = "idle"
        self._pending_gate = False
        self._lock = threading.Lock()
        self._server_proc = None
        # [수명 보증] finished_signal(큐잉)은 run()이 아직 반환 전에 도착할 수
        # 있다. 이 시점에 마지막 참조를 끊으면 워커 스레드 자신이 QThread 객체를
        # 파괴하며 Qt qFatal("QThread: Destroyed while thread is still running")
        # → SIGABRT 크래시가 발생한다(2026-09-15 실측). run()이 완전히 반환된
        # 뒤(Qt 내장 finished 발화)까지 참조를 보관하는 대피소.
        self._retiring: list = []

    def _retire(self, worker) -> None:
        """워커를 finished(run() 완전 반환)까지 보관 후 deleteLater로 정리.

        Qt 시그널이 없는 테스트 더블(SimpleNamespace 등)은 보관 대상에서
        제외한다 — 실제 QThread만 수명 보증 대상이다.
        """
        if worker is None:
            return
        is_finished = getattr(worker, "isFinished", None)
        if callable(is_finished) and is_finished():
            return
        finished = getattr(worker, "finished", None)
        if finished is None:
            return
        finished.connect(worker.deleteLater)
        finished.connect(lambda w=worker: self._drop_retired(w))
        self._retiring.append(worker)

    def _drop_retired(self, worker) -> None:
        try:
            self._retiring.remove(worker)
        except ValueError:
            pass

    def ensure_ready(self, mode="gate"):
        if mode not in {"prewarm", "gate"}:
            raise ValueError(f"unknown POT mode: {mode}")
        with self._lock:
            # prewarm이 이미 완료되었거나(staged/ready) 진행 중이면 중복 실행 방지
            if mode == "prewarm" and self._mode in ("staged", "ready"):
                return
            worker = self._worker
            if worker is not None and worker.isRunning():
                if mode == "gate" and self._mode == "prewarm":
                    self._pending_gate = True
                return
            self._start_worker_locked(mode)

    def _start_worker_locked(self, mode: str) -> None:
        self._mode = mode
        worker = _POTWorker(mode=mode)
        self._worker = worker
        worker.finished_signal.connect(self._on_worker_finished)
        # [Followup-1] 빌드 수급 하트비트를 View로 릴레이 — 폴백 타이머 연장에 사용
        worker.heartbeat.connect(self.pot_work_tick)
        worker.start()
        # [모드별 토큰] gate="starting" / prewarm="prewarm" — Coordinator가
        # 이 토큰을 raw 버스에 로그로 남긴다 (의미 왜곡 방지).
        self.pot_status_changed.emit("starting" if mode == "gate" else "prewarm")

    def _on_worker_finished(self, ok: bool, msg: str):
        # Qt may deliver this callback after cancel(); ignore stale workers.
        with self._lock:
            worker = self._worker
            mode = self._mode
            if worker is None or worker is not self._worker:
                return
            if mode == "prewarm":
                if ok and self._pending_gate:
                    self._pending_gate = False
                    self._worker = None
                    self._mode = "staged"
                    self._retire(worker)  # [수명 보증] 조기 반환 경로도 동일
                    QTimer.singleShot(0, self._start_pending_gate)
                    return
                self._worker = None
                self._mode = "staged" if ok else "failed"
            elif mode == "gate":
                if ok and getattr(worker, "_server_proc", None):
                    self._server_proc = worker._server_proc
                self._worker = None
                self._mode = "ready" if ok else "failed"
            else:
                return

        # [토큰 정합] 상태 토큰은 실제 _mode("staged"/"ready")를 그대로 emit —
        # gate 성공을 "staged"로 잘못 보고하던 잠재 버그 수리.
        self.pot_status_changed.emit(self._mode if ok else "failed")
        # [수명 보증] 참조 해제는 run() 완전 반환 이후로 연기 — 워커 스레드가
        # 자기 자신을 파괴하는 SIGABRT 방지.
        self._retire(worker)
        # [READY 게이트 계약] pot_finished의 msg는 상태 토큰("staged"/"ready"/"failed")으로만
        # 발행한다 — StartupCoordinator.report_pot이 정확 일치로 READY를 판정한다.
        # 사람이 읽는 상세 메시지("prewarm staged", "pot server bound ...")는
        # 워커가 이미 로그 버스로 남겼으므로 여기서 중복 전달하지 않는다.
        self.pot_finished.emit(ok, self._mode if ok else "failed")

    def _start_pending_gate(self):
        """완료된 prewarm 워커의 Signal 처리 후 gate 워커를 시작한다."""
        with self._lock:
            if self._mode != "staged" or self._worker is not None:
                return
            self._start_worker_locked("gate")

    @property
    def mode(self):
        return self._mode

    def is_ready(self):
        with self._lock:
            return self._mode == "ready" and self._worker is None

    def use_existing(self):
        """외부/기존 POT 서버가 이미 /ping에 응답 중일 때 ready 상태로 승격.

        이 경로로는 gate 워커가 스폰되지 않으므로 pot_finished가 발행되지
        않는다 — _pending_download가 영구 큐잉되는 것을 막기 위해 즉시 ready로
        표시해야 한다 (Main._wait_pot_if_needed → toggle_download가 확인).
        """
        with self._lock:
            self._worker = None
            self._mode = "ready"

    def is_busy(self):
        return self._worker is not None and self._worker.isRunning()

    def cancel(self):
        with self._lock:
            worker = self._worker
            self._worker = None
            self._mode = "idle"
            if getattr(self, "_server_proc", None):
                from chzzktube.infra.pot_server import kill_tree
                kill_tree(self._server_proc)
                self._server_proc = None
        if worker and worker.isRunning():
            worker.request_interruption()
            if not worker.wait(2000):
                worker.terminate()
                worker.wait(1000)
        # [수명 보증] wait 타임아웃으로 스레드가 살아있을 수 있다 — 종료 보장 후 해제
        self._retire(worker)