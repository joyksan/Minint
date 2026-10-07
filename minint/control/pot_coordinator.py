# pot_coordinator — POT 서버 수명주기 및 의존성 자가 치유 Coordinator (v4.0.0 Phase 3).
# 설계 철학 §3 원칙 3(네이밍 순도)을 준수하여 POTManager에서 POTCoordinator로 공식 승격되었습니다.
from __future__ import annotations

import threading
from pathlib import Path

from PySide6.QtCore import QObject, QThread, QTimer, Signal

from minint.core.diagnostics import raw_log_handler as raw_log
from minint.core.diagnostics.log_emitter_service import (
    emit_component,
    emit_error_standard,
)
from minint.core.diagnostics.log_event import LogEvent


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
            from minint.core.diagnostics import raw_log_handler as raw_log
            from minint.core.diagnostics.log_event import LogEvent
            from minint.core.diagnostics.raw_log_handler import log_f12_net
            raw_log.raw("POT", LogEvent(stage="POT", status="FAIL", scope="POT", msg=f"POT worker crashed: {e}", is_error=True), to_tui=False)
            log_f12_net(f"POT worker exception:\n{tb}", is_error=True, stage="POT", tag="pot-net")
        finally:
            self._cleanup()
            # [heal 후 deps 근거 — 2026-10-01]
            # deps 첫 검사(500ms)는 heal **이전**에 끝난다. 그래서 그 결과는
            # 손상 당시 상태다("ffmpeg not installed"). heal이 성공한 뒤에도
            # 옛 근거가 READY에 붙으면 준비 완료를 알리면서 미복구를 고백하는
            # 자기모순이 된다.
            #
            # [왜 여기가 정확한 위치인가] deps 검사는 subprocess를 쓴다.
            # GUI 스레드(시그널 슬롯)에서 돌리면 **창이 멈춘다** — 지연보다
            # 프리즈가 문제다. 이 워커는 heal을 실제로 수행한 백그라운드
            # QThread이므로 수 초를 여기서 지불하고, GUI는 신호로 받은 값만 쓴다.
            # (사용자 판단: "수초 지연은 충분히 지불할 수 있는 비용")
            # 판정하지 않는다 — deps **상태를 읽어 요약만** 만든다. READY를
            # 내는 권한은 StartupCoordinator 단독이다.
            self.env_summary = ""
            if self.outcome[0]:
                self.env_summary = self._collect_env_summary()
            self.finished_signal.emit(self.outcome[0], self.outcome[1], self.env_summary)

    def _collect_env_summary(self) -> str:
        """heal **후** deps 근거(버전 요약)를 만든다 — 판정하지 않는다."""
        try:
            from minint.infra import updater
            parts = []
            for label, _status, ver, gate in updater.check_deps():
                v = str(ver).split(" at ")[0].strip()
                if label == "ytdlp":
                    parts.append(f"ytdlp {v}")
                elif label == "ffmpeg":
                    # git 빌드 번호 간결화 (N-126889 → N-126889, 7.1 → 7.1)
                    parts.append(f"ffmpeg {v.split('-')[0] or v}")
                elif label == "node":
                    parts.append(f"node {v.split('.')[0] if '.' in v else v}")
                elif label in ("pot", "bgutil"):
                    from minint.infra.provisioning.verdict import Gate
                    parts.append("pot active" if gate is Gate.OK
                                 else f"pot {getattr(gate, 'value', gate)}")
            return " · ".join(dict.fromkeys(parts))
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

        # [결함 교정 2026-10-01] heal 진행 로그가 TUI에 안 떴다.
        #
        # [실측] ffmpeg 삭제 후 기동 → heal이 실제로 성공했는데(443,008B 복구)
        # TUI에 진행 bar가 한 번도 뜨지 않았다. 로그 버스에도 `is_progress`가
        # 0건이었다.
        #
        # [원인] 종전 조건: `mode != "prewarm" or force_tui or is_error`
        #   → `mode == "prewarm"`이고 `force_tui`도 `is_error`도 아니면 False.
        # 그런데 ffmpeg heal은 **prewarm 모드에서** 돈다
        #   (`_repair_broken_runtimes` → `ensure_ffmpeg(self._note)`,
        #    POTWorker(mode="prewarm")). 즉 heal 진행 로그가 **전부** 막혔다.
        #   `force_tui=True`는 "npm install"/"building" 같은 특정 문구만 얹혔고
        #   (문구 매칭 — §12-48 위반), ffmpeg의 "checking..."/"resolving"은
        #   해당하지 않아 막혔다.
        #
        # [해법 — 문구가 아니라 신호로] `is_progress`/`component_id`를 가진
        # **진행 이벤트**는 모드·문구와 무관하게 TUI로 보낸다. heal은 사용자가
        # 가장 기다리는 구간이므로 진행 bar가 계약이다.
        # [주의] ensure_ffmpeg는 `log(emit_component(...))`로 **LogEvent를
        # 그대로 넘긴다**. 즉 `component_id`/`is_progress`가 kwarg가 아니라
        # **이벤트 필드**에 실려 온다. kwarg만 보면 놓친다 — 양쪽 다 본다.
        is_component_event = bool(component_id or getattr(event, "component_id", None))
        is_progress = bool(is_progress or getattr(event, "is_progress", False))
        to_tui = bool(self.mode != "prewarm" or force_tui or is_error or is_progress or is_component_event)
        raw_log.raw("POT", event, to_tui=to_tui)

    def _dbg(self, msg):
        """raw 버스 단일 경유 — 직접 log_full.emit 금지 (F12 이중 적재 방지)."""
        text = msg.msg if isinstance(msg, LogEvent) else str(msg)
        event = LogEvent(stage="POT", status="RUN", scope="POT", msg=text, rendered=True)
        raw_log.raw("POT-DEBUG", event, to_tui=False)
    
    def _detect_missing(self):
        """heal 대상 의존성을 **감지만** 한다 — `self.missing`에 이름만.

        [판정은 하지 않는다] deps.check_deps()가 이미 정합성 신호를 냈다.
        여기서 같은 걸 다시 판정하면 두 구현이 어긋난다. 그래서 "안 됐나?"를
        물어보는 게 아니라 **"이 이름들이 없다"**를 사실로만 기록한다.

        [왜 감지만 하고 heal하지 않는가 — 2026-10-01]
        표준 WARN 문구는 **상위 POTManager가 한 곳에서** 만든다(표기 전담).
        여기서 문구를 만들면 감지 지점마다 표기가 갈린다(실측 회귀: 2곳이 각자
        만들어 주황 WARN도 아니고 `component_id` 없이 TUI 게이트에 막혔다).

        [왜 heal이 뒤로 미뤄지는가]
        순서 계약: 버전 헤드로그 → 누락 WARN 한 줄(주황) → heal 진행 바.
        감지·heal을 한 함수에서 연달아 하면 WARN이 진행 바 **뒤**에 온다.

        [사용자 계약 2026-10-01]
            버전 헤드로그
            → 의존성 누락 WARN 한 줄 (주황색, 의존성 이름 포함)
            → heal 진행 바
            → READY
        """
        from minint.infra import components_registry as components
        from minint.infra.node_provider_service import bundled_npm_ok, node_exe
        from minint.infra.pot_server_service import built_server_js
        from minint.infra.ytdlp.inprocess import package_entry

        # node — 바이너리 자체가 없거나 npm이 없는 '부분 손상'
        node = node_exe(probe_version=False)
        if not node or not bundled_npm_ok(node):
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
            if res is not None and res.success:
                # [Task 23] `deps_ytdlp` 슬롯에서 마감 — executor 진행과 같은 행 (§2.5).
                self._note(emit_component(
                    "DEPS", "OK", "YTDL", "ytdlp repaired",
                    component_id="deps_ytdlp",
                ), False)
            else:
                cause = res.error if res else "provision skipped"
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
            if res is not None and res.success:
                # [Task 23] `deps_bgutil` 슬롯에서 마감 — executor 진행과 같은 행 (§2.5).
                self._note(emit_component(
                    "DEPS", "OK", "BGUT", "bgutil repaired",
                    component_id="deps_bgutil",
                ), False)
            else:
                cause = res.error if res else "provision skipped"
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
                # [성공 표기 — 실측 결함 2026-09-30]
                # heal은 **성공**하는데 TUI에 `ffmpeg missing → check network (F12)`
                # 이 그대로 남아 화면은 실패처럼 보였다.
                #
                # [F12 격리 — 2026-10-01 사용자 지적]
                # "ffmpeg restored"를 TUI 한 줄로 띄우면 heal 진행 로그가 TUI를
                # 점유한다. TUI 계약은 **환경 준비 상태**만 보여주는 것이고
                # heal 세부는 F12 전용이다. 그러므로 성공은
                #   ① `component_id="ffmpeg"`로 같은 행을 갱신해 앞서 났던
                #     "ffmpeg missing" 실패 행을 덮어쓰고(고양)
                #   ② 문구 자체는 F12로만 보낸다(노이즈 격리)
                # READY("Environment ready")가 heal 완료를 TUI에 이미 알린다.
                self._note(emit_component(
                    "DEPS", "OK", "FFMP", "ffmpeg restored",
                    component_id="ffmpeg",
                ), False)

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

        # [v3.13.0] 런타임 자가치유 — deps가 "incomplete install"(부분 손상)로
        # 보고한 컴포넌트를 여기서 **재수급**한다. deps 판정은 파일시스템
        # 검사만이라(subprocess 0회) 빨랐고, 정작 "있다"고 말해서 놓쳤다가
        # POT가 매번 죽었다. deps가 이미 판정을 끝냈으므로 여기선 다시
        # 판단하지 않고 **수급만** 부른다 — 중복 판정·중복 네트워크를 피한다.
        self._heal_missing()

        if self.mode == "gate":
            try:
                from minint.infra import components_registry as components
                self._dbg("entering ffmpeg ensure phase")
                ff_err = _provision_ffmpeg_sync(self._note)
                # [ADR-020 — 명시 비교] 종전 `if ff_err:`였으나 이제 성공도
                # truthy 코드(FfmpegErr.OK)를 돌려주므로 falsy 판정은 역전된다.
                # 두 heal 경로(prewarm/gate)가 같은 계약을 공유하도록 통일한다.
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
                    # [성공 표기 — 실측 결함 2026-09-30] / [F12 격리 2026-10-01]
                    # gate 경로도 prewarm과 **같은 표기 계약**을 공유한다:
                    # `component_id="ffmpeg"`로 실패 행을 덮어쓰되, heal 세부는
                    # F12로만 보낸다. TUI는 READY("Environment ready")가 알린다.
                    self._note(emit_component(
                        "DEPS", "OK", "FFMP", "ffmpeg restored",
                        component_id="ffmpeg",
                    ), False)
            except Exception:  # noqa: BLE001 — ffmpeg ensure 실패는 표준 에러 발행
                self._note(emit_error_standard("DEPS", "FFMP", "setup failed", "check logs (F12)", is_error=True), False, True)
        else:
            self._dbg("ffmpeg ensure skipped (prewarm)")
        try:
            from minint.infra.pot_server_service import clean_stale_plugin
            if clean_stale_plugin():
                self._dbg("stale removed")
        except Exception as cp_ex:  # noqa: BLE001 — 플러그인 정리 실패는 디버그 로그 후 계속
            self._dbg(f"cleanup failed: {cp_ex}")
        self._note("probing server...", True)
        probe = probe_server()
        self._dbg(f"probe: state={probe.state.value!r}")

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
                    #
                    # [2026-10-06 사용자 정책] staged 신호는 유지하되 TUI에는
                    # 내지 않는다 — F12/파일 전용. "준비됐다"는 READY 한 줄이
                    # 말한다. force_tui 제거 (TUI 1줄 감소).
                    staged_msg = "server staged — lazy standby"
                    self._note(staged_msg, is_status=False)
                    self.outcome = (True, "prewarm staged")
                else:
                    # [ADR-020] 문자열 파싱 제거.
                    # `err`는 `ensure_node_server()`의 `Result.error`이고
                    # 이제 `Result.code`가 **구조 신호**다. 문구를 읽지 않는다.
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
            self._note("pot server starting...", True)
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
    pot_status_changed = Signal(str)
    pot_finished = Signal(bool, str, str)
    # [Followup-1] 빌드 수급 진행 하트비트 릴레이 — 문자열 없는 무페이로드 신호.
    pot_work_tick = Signal()

    # [누락 WARN — 상위 전파 2026-10-01]
    # 이 계층은 **중계만** 한다. 표준 WARN 문구는 상위 StartupCoordinator가
    # 만든다 — 기동 신호(누락/READY/pot status)를 한 곳에서 표기하는 계층이
    # 이미 그곳이고, 여기서 문구를 만들면 표기가 또 갈라진다.
    # 감지 지점(워커)이 이름을 알고, 이 계층이 올리고, 상위가 말한다.
    missing_detected = Signal(list)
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

    @staticmethod
    def _emit_bus_progress() -> None:
        try:
            from minint.core import event_bus as _bus_mod

            _bus_mod.emit(_bus_mod.PotProgress())
        except Exception:  # noqa: BLE001, S110 — 버스 발행 실패가 하트비트를 막지 않음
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
        # [누락 중계 2026-10-01] 워커는 **이름만** 알린다. 표준 WARN 문구는
        # 상위 StartupCoordinator가 만든다(기동 신호 표기의 단일 지점).
        worker.missing_detected.connect(self.missing_detected)
        # [v4.0.0 Phase 1] 같은 이름을 EventBus에도 던진다 — Coordinator가
        # Qt Signal 직결 없이 버스를 구독한다.
        worker.missing_detected.connect(self._emit_bus_missing)
        # [Followup-1] 빌드 수급 하트비트를 View로 릴레이 — 폴백 타이머 연장에 사용
        worker.heartbeat.connect(self.pot_work_tick)
        # [v4.0.0 Phase 1] 하트비트도 버스에 태운다.
        worker.heartbeat.connect(self._emit_bus_progress)
        worker.start()
        # [모드별 토큰] gate="starting" / prewarm="prewarm" — Coordinator가
        # 이 토큰을 raw 버스에 로그로 남긴다 (의미 왜곡 방지).
        self.pot_status_changed.emit("starting" if mode == "gate" else "prewarm")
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
        self.pot_status_changed.emit(self._mode if ok else "failed")
        # [수명 보증] 참조 해제는 run() 완전 반환 이후로 연기 — 워커 스레드가
        # 자기 자신을 파괴하는 SIGABRT 방지.
        self._retire(worker)
        # [근거 전달 2026-10-01] heal을 이미 마친 prewarm 경로에서는 그때 모은
        # summary(최종 deps 상태)를 그대로 쓴다. 빈 값이면 이번 워커의 것을 쓴다.
        self.pot_finished.emit(
            ok, self._mode if ok else "failed", env_summary or self._staged_env_summary
        )
        # [v4.0.0 Phase 1] 버스로도 알린다 — Coordinator가 직접 구독한다.
        # Qt Signal은 Phase 1 기간 병렬 유지.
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
                worker.terminate()
                worker.wait(1000)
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