# pot_coordinator — POT 서버 수명주기 및 의존성 자가 치유 Coordinator (v4.0.0 Phase 3).
# 설계 철학 §3 원칙 3(네이밍 순도)을 준수하여 POTManager에서 POTCoordinator로 공식 승격되었습니다.
from __future__ import annotations

import threading
from pathlib import Path

from PySide6.QtCore import QObject, QThread, QTimer, Signal

from minint.foundation.diagnostics import raw_log_handler as raw_log
from minint.foundation.diagnostics.log_emitter_service import (
    emit_component,
    emit_error_standard,
)
from minint.foundation.diagnostics.log_event import LogEvent


def _provision_ffmpeg_sync(log_func):
    """ffmpeg 수급 — 신규 provisioning bridge 직결 (Task 5.2 / ADR-020)."""
    from minint.infra import components_registry as components
    from minint.infra.provisioning import bridge

    try:
        res = bridge.provision_component_sync("ffmpeg", log_func=log_func)
        if res is None or res.success:
            return components.FfmpegErr.OK
        # [B6/C-F3] 구조 코드 우선 — 문자열 역추론은 code 없을 때만 폴백한다.
        if getattr(res, "code", None) is not None:
            code = res.code
            if isinstance(code, components.FfmpegErr):
                return code
            try:
                return components.FfmpegErr(code)
            except ValueError:
                pass
        err_msg = (res.error or "").lower()
        if "incompatible" in err_msg:
            return components.FfmpegErr.BINARY_INCOMPATIBLE
        if "checksum" in err_msg:
            return components.FfmpegErr.CHECKSUM_MISMATCH
        if "network" in err_msg:
            return components.FfmpegErr.NETWORK
        if "exhausted" in err_msg:
            return components.FfmpegErr.ALL_MIRRORS_EXHAUSTED
        return components.FfmpegErr.SETUP_FAILED
    except Exception:  # noqa: BLE001
        return components.FfmpegErr.SETUP_FAILED


class _POTWorker(QThread):
    # [v3.3.0] 로그는 raw 버스 단일 경유 — log_full 시그널 폐기.
    # [2026-10-01] heal **후** deps 근거(버전 요약)를 세 번째 인자로 실어 보낸다.
    #   deps 첫 검사는 heal **이전**에 끝나므로, 근거가 손상 당시 상태로 남는다.
    #   이 워커는 heal을 실제로 수행한 **백그라운드 스레드**이므로 여기가
    #   재검사할 정확한 위치다(`_collect_env_summary`).
    finished_signal = Signal(bool, str, str)
    # [Followup-1] 빌드 수급 진행 하트비트 — 문자열 없는 무페이로드 신호.
    # MainWindow가 기동 폴백 타이머 연장(defer_fallback_timer)에 사용한다.
    heartbeat = Signal()
    # [누락 감지 — 상위 단일 발산 2026-10-01]
    # 감지 지점(워커)이 **이름만** 알린다고, 표준 WARN 문구는 상위
    # POTManager가 한 곳에서 만든다. 그래야 WARN이 heal 진행 바보다 **먼저**
    # 나오고(순서 계약), 표기가 감지 지점마다 갈리지 않는다.
    missing_detected = Signal(list)

    def __init__(self, parent=None, mode="prewarm"):
        super().__init__()
        self.mode = mode
        self._abort = False
        self._child_procs = []
        self._server_proc = None
        self.outcome = (False, "")
        # heal 후 deps 근거. `run()` finally에서 채워 신호로 실려간다.
        self.env_summary = ""
        # [누락 감지 — 상위 단일 발산 2026-10-01]
        # heal 대상 의존성 이름. 감지 지점은 **이름만** 쌓고, 표준 WARN 문구는
        # 상위 POTManager가 한 곳에서 만든다(표기 전담). 빈 목록 = 누락 없음.
        self.missing: list[str] = []
    
    def request_interruption(self):
        self._abort = True
        # [Followup-2] 자식 트리를 통째로 정리한다 — 종전 loop는 _child_procs가
        # 항상 빈 목록이라(append 0건) 아무것도 죽이지 못했다.
        from minint.infra.pot_server_service import kill_tree
        for proc in list(self._child_procs):
            kill_tree(proc)
    
    def run(self):
        try:
            # [순서 계약 — 2026-10-01] 헤드로그 → 누락 WARN(주황) → heal 진행 바.
            # 감지와 heal을 분리해, 표준 WARN이 진행 바보다 **먼저** 나가게 한다.
            # 감지 지점은 이름만 올리고(`missing_detected`), 상위 POTManager가
            # 그 신호를 받아 WARN을 한 곳에서 만든다.
            self._detect_missing()
            if self.missing:
                self.missing_detected.emit(list(self.missing))
            self._run()
        except Exception as e:  # noqa: BLE001 — 워커 스레드 크래시를 outcome으로 캡슐화
            import traceback
            tb = traceback.format_exc()
            self.outcome = (False, f"crash: {e}")
            from minint.foundation.diagnostics import raw_log_handler as raw_log
            from minint.foundation.diagnostics.raw_log_handler import log_f12_net
            raw_log.raw("POT", emit_error_standard("POT", "POT", "POT worker crashed", f"{type(e).__name__}: {e}"), to_tui=False)
            log_f12_net(f"POT worker exception:\n{tb}", is_error=True, stage="POT", tag="pot-net")
        finally:
            self._cleanup()
            # heal 후 근거는 재수집한다 — 첫 검사는 heal 이전 상태라 READY에 붙이면 자기모순이다.
            # subprocess 검사라 백그라운드 워커에서 수행한다(GUI 프리즈 방지). READY 발산은 StartupCoordinator 단독.
            self.env_summary = ""
            if self.outcome[0]:
                self.env_summary = self._collect_env_summary()
            self.finished_signal.emit(self.outcome[0], self.outcome[1], self.env_summary)

    def _collect_env_summary(self) -> str:
        """heal **후** deps 근거(버전 요약)를 만든다 — 판정하지 않는다.

        [B8/C-F10] 요약 로직 단일 출처 — `summarize_env_versions`로.
        """
        try:
            from minint.infra import updater
            return updater.summarize_env_versions(updater.check_deps())
        except Exception as e:  # noqa: BLE001 — 재검사 실패는 빈 요약(옛 근거 유지)
            self._dbg(f"env summary recheck failed: {type(e).__name__}: {e}")
            return ""
    
    def _cleanup(self):
        # [Followup-2] 자식 트리도 kill_tree로 정리 — 고아 프로세스 잔존 방지.
        from minint.infra.pot_server_service import kill_tree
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
    
    def _note(self, msg, is_status=False, is_error=False, component_id=None, is_progress=False, force_tui=False, f12_only=False):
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

        # 진행 이벤트(is_progress/component_id 보유)는 모드·문구와 무관하게 TUI로 보낸다.
        # ensure_ffmpeg는 LogEvent 필드로 실어 보내므로 kwarg·필드 양쪽을 본다.
        # [TUI 정책] 게이트 진행의 TUI 진실은 카드 L3 단일 — 상태줄 은퇴.
        # f12_only probe/starting은 F12 감사줄에만 남는다.
        is_component_event = bool(component_id or getattr(event, "component_id", None))
        is_progress = bool(is_progress or getattr(event, "is_progress", False))
        to_tui = bool(self.mode != "prewarm" or force_tui or is_error or is_progress or is_component_event)
        if f12_only:
            to_tui = False
        raw_log.raw("POT", event, to_tui=to_tui)

    def _dbg(self, msg):
        """raw 버스 단일 경유 — 직접 log_full.emit 금지 (F12 이중 적재 방지)."""
        text = msg.msg if isinstance(msg, LogEvent) else str(msg)
        event = LogEvent(stage="POT", status="RUN", scope="POT", msg=text, rendered=True)
        raw_log.raw("POT-DEBUG", event, to_tui=False)
    
    def _detect_missing(self):
        """heal 대상 의존성을 **감지만** 한다 — `self.missing`에 이름만.

        표기는 상위 POTManager 전담(중복 생성 금지). 감지·heal 분리는
        순서 계약(헤드로그 → 누락 WARN → heal 바 → READY) 때문이다.
        """
        from minint.infra import components_registry as components
        from minint.infra.node_provider_service import node_exe
        from minint.infra.pot_server_service import built_server_js
        from minint.infra.provisioning.manifest import component_intact
        from minint.infra.ytdlp.inprocess import package_entry

        # node — 바이너리 자체가 없거나 npm이 없는 '부분 손상'
        # [F8] npm 판정은 manifest 표에 위임 — 이중 판정 금지.
        node = node_exe(probe_version=False)
        if not node or not component_intact("node", node):
            self.missing.append("node")

        # yt-dlp — 대표 패키지 파일이 없으면 POT 실행 전 복구해야 한다.
        if not package_entry():
            self.missing.append("ytdlp")

        # ffmpeg — deps가 파일 없음으로 보고했으면 여기서 받는다.
        # (prewarm은 원래 ffmpeg을 건너뛰었는데, 손상 상태로 POT를 시작하면
        #  어차피 bgutil 빌드가 ffmpeg 없이 진행되지 않는다)
        if not components.ffmpeg_exe():
            self.missing.append("ffmpeg")

        # bgutil — 2단계 구분 (AD-8/Task 23): 소스가 없으면 bridge 수급 대상,
        # 소스만 있고 빌드만 없으면 prewarm의 POTProvisioner가 빌드하므로
        # heal에서 제외한다 (deps_integrity_flow.md §11 S3: WARN + 통과).
        # 소스 판정은 빌드 주인의 조건과 같다 (pot_server.bgutil_source_present).
        if not built_server_js():
            from minint.infra.pot_server_service import bgutil_source_present

            if not bgutil_source_present():
                self.missing.append("bgutil")

    def _heal_missing(self) -> None:
        """`self.missing`에 적힌 의존성만 실제로 받는다 (진행 바 포함)."""
        from minint.infra import components_registry as components
        from minint.infra import pot_provider_service as pot_provider
        from minint.infra.provisioning.bridge import provision_component_sync

        if "node" in self.missing:
            if pot_provider.ensure_node_runtime(self._note):
                # [Task 23] 진행 슬롯 ID와 통일 — node 수급 진행도 `deps_node`
                # 슬롯에 찍히므로, 마감도 같은 슬롯에서 확정돼야 한다 (§2.5).
                self._note(emit_component(
                    "DEPS", "OK", "NODE", "node repaired", component_id="deps_node",
                ), False)
            else:
                self._note(
                    emit_error_standard(
                        "DEPS", "NODE", "node incomplete",
                        "reinstall failed (F12)",
                        is_error=True,
                    ),
                    False, True,
                )

        if "ytdlp" in self.missing:
            # yt-dlp whl은 PYTHON_PKG — provision_component_sync bridge로 수급
            res = provision_component_sync("ytdlp", log_func=self._note)
            if res is None:
                # [F-06] None = "할 일 없음"(이미 최신 또는 다른 주체가 수급 중).
                # 종전엔 이걸 실패로 적어 허위 빨간 줄을 냈다(F-02 계열).
                pass
            elif res.success:
                # [Task 23] `deps_ytdlp` 슬롯에서 마감 — executor 진행과 같은 행 (§2.5).
                self._note(emit_component(
                    "DEPS", "OK", "YTDL", "ytdlp repaired",
                    component_id="deps_ytdlp",
                ), False)
            else:
                cause = res.error or "unknown"
                self._note(
                    emit_error_standard(
                        "DEPS", "YTDL", "ytdlp incomplete",
                        f"reinstall failed: {cause} (F12)",
                        component_id="ytdlp",
                        is_error=True,
                    ),
                    False, True,
                )

        if "bgutil" in self.missing:
            # bgutil은 2단계다 — bridge는 1단계(소스 수급)만 담당하고, 빌드(npm ci
            # + tsc)는 prewarm의 POTProvisioner.ensure()가 수행한다
            # (deps_architecture.md §3.3, design_philosophy.md §7.4).
            res = provision_component_sync("bgutil", log_func=self._note)
            if res is None:
                # [F-06] None = "할 일 없음" — 실패가 아니다.
                pass
            elif res.success:
                # [Task 23] `deps_bgutil` 슬롯에서 마감 — executor 진행과 같은 행 (§2.5).
                self._note(emit_component(
                    "DEPS", "OK", "BGUT", "bgutil repaired",
                    component_id="deps_bgutil",
                ), False)
            else:
                cause = res.error or "unknown"
                self._note(
                    emit_error_standard(
                        "DEPS", "BGUT", "bgutil incomplete",
                        f"reinstall failed: {cause} (F12)",
                        component_id="bgutil",
                        is_error=True,
                    ),
                    False, True,
                )

        # [Task 23 예외 — ffmpeg ID는 bare 유지] 구 ensure 경로의 진행 틱이
        # bare `ffmpeg` 슬롯에 찍히므로(_ffmpeg_progress_event), 여기서
        # `deps_ffmpeg`로 바꾸면 gate 모드 행 공유가 깨진다. 구/신 ffmpeg
        # 경로 통일이 Task 17 범위 — 그때 함께 옮긴다.
        if "ffmpeg" in self.missing:
            # [ADR-020 — 명시 enum 비교] 종전엔 `if not ensure_ffmpeg(...)`이었다.
            # ensure_ffmpeg가 성공 시 None을 돌려주는데 `not None` == True라
            # **성공을 실패로** 보고 아래 실패 줄을 띄웠다. 실측 로그:
            #     bootstrapped from host (/opt/homebrew/bin)   ← heal 성공
            #     ffmpeg missing → check network (F12)        ← 그 직후 실패로 오판
            # 이제 양쪽 값이 FfmpegErr 코드라 명시 비교만으로 판정된다.
            ff_err = _provision_ffmpeg_sync(self._note)
            if ff_err is not components.FfmpegErr.OK:
                # [표시는 소비자가 고른다] 코드를 받아 `_ffmpeg_err_event`로
                # (cause, action)을 정한다 — 우리 코드는 신호만 받는다.
                cause, action = components._ffmpeg_err_event(str(ff_err))
                self._note(
                    emit_error_standard(
                        "DEPS", "FFMP", cause, action,
                        component_id="ffmpeg",
                        is_error=True,
                    ),
                    False, True,
                )
            else:
                # 성공은 슬롯만 닫는다 (TUI 마감은 READY가 알린다).
                # close_slot: 줄 없이 추적 해제 — F12에는 남는다.
                _restored = emit_component(
                    "DEPS", "OK", "FFMP", "ffmpeg restored",
                    component_id="ffmpeg",
                )
                _restored.close_slot = True
                self._note(_restored, False)

    def _run(self):
        from minint.infra.po_client import (
            DEFAULT_HOST,
            DEFAULT_PORT,
        )
        from minint.infra.pot_server_service import (
            built_server_js,
            latest_server_ver,
            probe_server,
            server_installed_ver,
        )
        self._dbg(f"POTWorker starting (mode={self.mode})")

        # 런타임 자가치유 — deps 판정은 재사용하고 수급만 수행한다(중복 판정·네트워크 금지).
        self._heal_missing()

        if self.mode == "gate":
            try:
                from minint.infra import components_registry as components
                self._dbg("entering ffmpeg ensure phase")
                ff_err = _provision_ffmpeg_sync(self._note)
                # 성공도 truthy 코드를 돌려주므로 명시 비교한다(ADR-020, 두 heal 경로 동일 계약).
                if ff_err is not components.FfmpegErr.OK:
                    # 원인은 `FfmpegErr` **코드**로 온다. 표시 문구는
                    # 모듈(_ffmpeg_err_event)이 고른다 — 소비자는 신호만 받는다.
                    cause, action = components._ffmpeg_err_event(str(ff_err))
                    self._note(
                        emit_error_standard("DEPS", "FFMP", cause, action,
                                            component_id="ffmpeg", is_error=True),
                        False, True,
                    )
                else:
                    # gate도 prewarm과 같은 표기 계약(슬롯 닫기 + F12 전용).
                    _restored = emit_component(
                        "DEPS", "OK", "FFMP", "ffmpeg restored",
                        component_id="ffmpeg",
                    )
                    _restored.close_slot = True
                    self._note(_restored, False)
            except Exception:  # noqa: BLE001 — ffmpeg ensure 실패는 표준 에러 발행
                self._note(emit_error_standard("DEPS", "FFMP", "setup failed", "check logs (F12)", is_error=True), False, True)
        else:
            self._dbg("ffmpeg ensure skipped (prewarm)")
        # [F3] 구 플러그인 디렉터리 정리는 폐지 — 자기 자신을 지우게 된다
        # (ADR-008). 레거시 잔재는 F6 trash 단계에서 처리한다.
        self._note("probing server...", True, f12_only=True)
        probe = probe_server()
        self._dbg(f"probe: state={probe.state.value!r}")

        # probe ok라도 산출물 없으면 좀비 — 판정 기준은 산출물 존재 여부다.
        build_js = built_server_js()
        if probe.reachable and not build_js:
            self._dbg("[pot-zombie] probe ok but build MISSING — 좀비로 간주")
            from minint.infra.pot_server_service import (
                ensure_pot_server_terminated,
            )
            ensure_pot_server_terminated(self._dbg)
            probe = probe_server()
            self._dbg(f"re-probe after reap: state={probe.state.value!r}")
            if probe.reachable:
                self.outcome = (False, "pot server zombie (no build)")
                return

        if probe.reachable and build_js:
            from minint.infra.pot_server_service import listener_is_own

            # [G-3] 리스너 신원 확인 — 낯선 점유자의 서버는 adopted하지 않는다.
            if not listener_is_own():
                self.outcome = (False, "port held by foreign process — refusing adopted use")
                return
            self.outcome = (True, f"pot server bound ({DEFAULT_HOST}:{DEFAULT_PORT})")
            return
        if probe.reachable:
            # 좀비 회수 후에도 살아 있으면 방치하지 않는다 — 정직하게 실패로
            # 보고해 게이트가 닫히게 한다(빌드 없음은 결함이다).
            self.outcome = (False, "pot server alive without build")
            return
        remote = latest_server_ver()
        local = server_installed_ver()
        if self.mode == "prewarm":
            self._dbg("prewarm mode — staging to disk, no spawn")
            from minint.infra.pot_server_service import (
                acquire_prewarm_lock,
                release_prewarm_lock,
            )
            fd = acquire_prewarm_lock(timeout=0, log_func=self._dbg)
            if fd is None:
                self.outcome = (False, "prewarm skipped — build busy")
                return
            try:
                self._note("pot prewarm staging...", True)
                from minint.infra.pot_server_service import server_home
                from minint.infra.provisioning.pot_provisioner import POTProvisioner
                ver = remote or local
                if not ver:
                    self.outcome = (False, "latest pot server version unresolved")
                    return
                provisioner = POTProvisioner(Path(server_home()) / "server")
                res = provisioner.ensure(
                    self._note, self._dbg, ver,
                    proc_registry=self._child_procs,
                )
                err = res.error if not res.success else None
                if err is None and built_server_js():
                    # staged는 무조건 발행한다 — POT 준비의 유일한 신호라 조건부로 두면 조용한 실패가 된다.
                    # TUI에는 내지 않는다(F12/파일 전용). "준비됐다"는 READY가 말한다.
                    staged_msg = "server staged — lazy standby"
                    self._note(staged_msg, is_status=False)
                    self.outcome = (True, "prewarm staged")
                else:
                    # err는 Result.code 구조 신호로 분기 — 문구 파싱 금지(ADR-020).
                    code = getattr(res, "code", "") or ""
                    if code in ("NODE_MISSING", "NPM_MISSING", "SOURCE_MISSING",
                                "ARTIFACT_MISSING", "EXEC_BROKEN"):
                        cause, action = code, "check logs (F12)"
                    elif code == "TSC_FAILED":
                        # 소스 결함 — heal로 고쳐지지 않는다(재수급 낭비 방지)
                        cause, action = "build failed (source)", "check logs (F12)"
                    elif code in ("NPM_FAILED", "TIMEOUT"):
                        cause, action = "dependency install failed", "check network (F12)"
                    else:
                        cause, action = "setup failed", "check logs (F12)"
                    self._note(emit_error_standard("POT", "POT", cause, action), is_status=False, is_error=True)
                    self.outcome = (False, f"prewarm fail: {err}")
            finally:
                release_prewarm_lock(fd, log_func=self._dbg)
            return
        if built_server_js():
            self._note("starting...", True, f12_only=True)
            from minint.infra.pot_server_service import _spawn_existing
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

class POTCoordinator(QObject):
    # [v3.3.0] 로그는 raw 버스 단일 경유 — log_full 릴레이 시그널 폐기.
    # [X-BUS-2 #5] pot_status_changed 릴레이 삭제 — 버스(`PotStatus`)만 남는다.
    pot_finished = Signal(bool, str, str)
    # [Followup-1] 빌드 수급 진행 하트비트 릴레이 — 문자열 없는 무페이로드 신호.
    pot_work_tick = Signal()

    # [누락 WARN — 상위 전파 2026-10-01]
    # 이 계층은 **중계만** 한다. 표준 WARN 문구는 상위 StartupCoordinator가
    # 만든다 — 기동 신호(누락/READY/pot status)를 한 곳에서 표기하는 계층이
    # 이미 그곳이고, 여기서 문구를 만들면 표기가 또 갈라진다.
    # 감지 지점(워커)이 이름을 알고, 상위가 버스로 듣는다.
    # [X-BUS-2 #4] Qt 릴레이 신호는 삭제 — 버스(`DepsMissing`)만 남는다.
    def __init__(self):
        super().__init__()
        self._worker = None
        self._mode = "idle"
        # heal을 마친 prewarm이 모은 deps 근거. 게이트 워커가 이어받을 때 쓴다.
        self._staged_env_summary = ""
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

    # ── EventBus 발행 (v4.0.0 Phase 1) ──────────────────────────
    # Qt Signal과 병렬 발행 — Coordinator는 버스를 구독한다.

    @staticmethod
    def _emit_bus_missing(names) -> None:
        try:
            from minint.core import event_bus as _bus_mod

            _bus_mod.emit(_bus_mod.DepsMissing(names=tuple(names or ())))
        except Exception:  # noqa: BLE001, S110 — 버스 발행 실패가 누락 보고를 막지 않음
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
            if mode == "gate":
                self._reap_foreign_server_locked()
            self._start_worker_locked(mode)

    def _reap_foreign_server_locked(self) -> None:
        """이전 세션 고아가 포트를 잡고 있으면 probe가 살아있다고 속아
        spawn을 건너뛴다 (실측: 목요일 node가 4416 점유, 토큰도 그 유령이 발급).
        추적 중인 우리 proc이 살아있으면 손대지 않는다. _lock 보유 전제."""
        try:
            proc = self._server_proc
            if proc is not None:
                try:
                    alive = proc.poll() is None
                except Exception:  # noqa: BLE001 — 판정 실패는 사망 취급
                    alive = False
                if alive:
                    return
                self._server_proc = None
            from minint.infra import pot_server_service as _srv

            try:
                reachable = bool(_srv.probe_server().reachable)
            except Exception:  # noqa: BLE001 — probe 실패는 빈 포트로 취급
                reachable = False
            if reachable:
                _srv.kill_process_on_port()
        except Exception:  # noqa: BLE001, S110 — 회수 실패는 워커 probe에 위임
            pass

    def _start_worker_locked(self, mode: str) -> None:
        self._mode = mode
        worker = _POTWorker(mode=mode)
        self._worker = worker
        worker.finished_signal.connect(self._on_worker_finished)
        # [누락 중계 2026-10-01] 워커는 **이름만** 알린다. 표준 WARN 문구는
        # 상위 StartupCoordinator가 만든다(기동 신호 표기의 단일 지점).
        # [X-BUS-2 #4] Qt 중계 없이 버스로 직행 — Coordinator가 버스를 구독한다.
        worker.missing_detected.connect(self._emit_bus_missing)
        # [Followup-1] 빌드 수급 하트비트를 View로 릴레이 — 폴백 타이머 연장에 사용
        worker.heartbeat.connect(self.pot_work_tick)
        worker.start()
        # [모드별 토큰] gate="starting" / prewarm="prewarm" — Coordinator가
        # 이 토큰을 raw 버스에 로그로 남긴다 (의미 왜곡 방지).
        try:
            from minint.core import event_bus as _bus_mod

            _bus_mod.emit(_bus_mod.PotStatus(status="starting" if mode == "gate" else "prewarm"))
        except Exception:  # noqa: BLE001, S110
            pass

    def _on_worker_finished(self, ok: bool, msg: str, env_summary: str = ""):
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
                    # [근거 전달 2026-10-01] 이 경로는 `pot_finished`를 안 낸다
                    # (gate 워커가 이어받는다). 다만 heal은 **prewarm**에서 끝났으므로
                    # 이 시점의 summary가 최종 deps 상태다. 게이트 워커가 또 받아도
                    # 같지만, 한 번만 맞아도 되므로 여기서 보관해 넘긴다.
                    self._staged_env_summary = env_summary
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
        # [수명 보증] 참조 해제는 run() 완전 반환 이후로 연기 — 워커 스레드가
        # 자기 자신을 파괴하는 SIGABRT 방지.
        self._retire(worker)
        # [근거 전달 2026-10-01] heal을 이미 마친 prewarm 경로에서는 그때 모은
        # summary(최종 deps 상태)를 그대로 쓴다. 빈 값이면 이번 워커의 것을 쓴다.
        self.pot_finished.emit(
            ok, self._mode if ok else "failed", env_summary or self._staged_env_summary
        )
        # [v4.0.0 Phase 1] 버스로도 알린다 — Coordinator가 직접 구독한다.
        try:
            from minint.core import event_bus as _bus_mod

            _bus_mod.emit(_bus_mod.PotStatus(status=self._mode if ok else "failed"))
            _bus_mod.emit(_bus_mod.PotFinished(
                ok=bool(ok),
                msg=self._mode if ok else "failed",
                env_summary=env_summary or self._staged_env_summary,
            ))
        except Exception:  # noqa: BLE001, S110 — 버스 발행 실패가 완료 보고를 막지 않음
            pass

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
                from minint.infra.pot_server_service import kill_tree
                kill_tree(self._server_proc)
                self._server_proc = None
        if worker and worker.isRunning():
            worker.request_interruption()
            if not worker.wait(2000):
                # [§62 · 2026-10-24 실측] `QThread.terminate()`는 pthread_cancel로
                # 스레드를 즉시 소멸시킨다. 그 순간 스레드가 GIL을 쥐고 있으면
                # GIL이 **영원히 반환되지 않아 인터프리터 전체가 교착**한다.
                # 실측: pytest 배치가 89%에서 멈추고 모든 스레드가 `take_gil`에서
                # 대기했다(샘플러 스택). 재현은 간헐적 — terminate 타이밍에 달렸다.
                # 대신 유기한다: 협력 중단 요청은 이미 보냈고, `_retire`가
                # run() 반환(finished)까지 참조를 붙들었다가 deleteLater로 정리한다.
                pass
        # [수명 보증] wait 타임아웃으로 스레드가 살아있을 수 있다 — 종료 보장 후 해제
        self._retire(worker)


# 하위 호환성 alias
POTManager = POTCoordinator

__all__ = [
    "POTCoordinator",
    "POTManager",
    "_POTWorker",
    "_provision_ffmpeg_sync",
]
