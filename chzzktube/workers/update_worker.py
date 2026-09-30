### update_worker.py - DEPS 체크/자동 업그레이드 워커
"""시작 시퀀스의 의존성 확인·수급을 담당하는 백그라운드 워커 (UpdateWorker).

- _do_check : updater.check_deps() 결과를 DEPS 이벤트로(TUI 5줄), CLI 원문을
  raw 문자열로(F12) 버스 단일 경유 전송. stale 패키지는 check_done(list)으로 반환.
- _do_upgrade: ProvisioningManager를 통해 yt-dlp/ffmpeg/node/bgutil 일괄 수급.
  각 수급의 실제 진행 여부를 _had_action 판별해 '요약 결론' 1줄만 남긴다.
- [분리] dialogs.py에서 추출 — 대화상자 컬렉션과 워커의 수명·계층이 다르다.
- [시그널 계약] check_done(list) → main._on_update_check_done,
  upgrade_done(bool,str) → StartupCoordinator.report_upgrade.
- [v3.3.0] 로그는 raw 버스(raw_log.raw) 단일 경유 — line/full 시그널 폐기.
"""
import traceback

from PySide6.QtCore import QThread, Signal

from chzzktube.core import raw_log
from chzzktube.core.log_emitter import (
    emit_component,
    emit_error_standard,
    visibility_of,
)
from chzzktube.core.log_event import LogEvent
from chzzktube.infra import updater
from chzzktube.infra.provisioning.verdict import Gate

# CLI 원문 캡처 대상 — (label, args). _do_check에서 updater.cli_raw로 실행된다.
_RAW_VERSION_CMDS = (
    ("ytdlp", ("--version",)),
    ("ffmpeg", ("-version",)),
    ("node", ("--version",)),
    ("npm", ("--version",)),
)


class UpdateWorker(QThread):
    check_done = Signal(list)
    # [Perf] ready 게이트는 로컬 판정으로 즉시 열고, PyPI 조회 결과는 뒤따른다.
    # 게이트는 deps_ok(검사 완료)만 필요하므로 네트워크가 게이트를 막지 않는다.
    stale_found = Signal(list)
    upgrade_done = Signal(bool, str)
    work_tick = Signal()
    deps_failed = Signal(list)

    def __init__(self, parent=None, upgrade=False, stale_updates=None, channel='stable', check_updates=True):
        super().__init__(parent)
        self.upgrade = upgrade
        self.stale_updates = stale_updates or []
        self.channel = channel
        self.check_updates = check_updates
        self._cancelled = False

    def cancel(self):
        self._cancelled = True

    def run(self):
        try:
            if self.upgrade:
                self._do_upgrade()
            else:
                self._do_check()
        except Exception as e:  # noqa: BLE001 — 워커 크래시를 raw 버스 기록 후 정리 발행
            traceback.print_exc()
            raw_log.raw("deps", LogEvent(stage="DEPS", status="FAIL", scope="DEPS",
                                         msg=f"worker crash: {e}", is_error=True), to_tui=True)
            if self.upgrade:
                self.upgrade_done.emit(False, "worker crash")
            else:
                self.check_done.emit([])

    def _do_check(self):
        stale = []
        results = list(updater.check_deps(
            log_func=lambda m: raw_log.raw(
                "pot-readiness",
                LogEvent(stage="POT", status="RUN", scope="POT", msg=str(m)),
                to_tui=False,
            )
        ))
        # [v3.13.0] 게이트 판정을 status 문자열 대신 **발행자의 verdict**로 한다.
        #
        # [왜 바꾼가 — 실측 2026-09-28]
        #   종전: `all(status in ("OK","SKIP","WARN"))` — WARN까지 통과시켰다.
        #   그래서 F12에 이 두 줄이 연달아 찍혔다:
        #       build needed        ← 실제로는 빌드 없음
        #       Environment ready   ← 통과시켜 출발
        #   "빌드가 없는데 환경이 준비됐다"는 **거짓말**이고, 표기(TUI 컬럼
        #   태그)가 판정식이 된 전형이다(§12-48 위반의 확장).
        #
        #   이제 check_deps()가 각 항목에 Gate enum을 실어 준다.
        #   판정 테이블은 provisioning.verdict 한 곳에만 있다.
        #
        # [ADR-018 — 문자열 변환은 여기(Qt 경계)에서만]
        # enum을 여기서 boolean으로 내리는 것이 **유일하게 허용된 지점**이다.
        # 그 아래(log_console/log_mirror)는 플래그만 받아서 판정 문자열을
        # 다시 보지 않는다. 그래서 표기가 판정식이 되는 §12-48 위반이
        # 구조적으로 불가능해진다.
        gates = {label: gate for label, _, _, gate in results}
        blocking = [lb for lb, g in gates.items() if g is Gate.BLOCK]
        rebuild = [lb for lb, g in gates.items() if g is Gate.REBUILD]
        # [재빌드는 결함이다] "곧 수급한다"는 준비가 아니다. 게이트를 닫고
        # prewarm(실제 빌드 담당 경로)으로 넘긴다.
        all_ok = not blocking and not rebuild
        first_run = updater._first_run_cached()
        scope_map = {"ytdlp": "YTDL", "ffmpeg": "FFMP", "node": "NODE", "pot": "POT", "bgutil": "BGUT"}
        # 첫 실행: 무엇을 준비 중인지 1줄로 선언하고, 검사 결과는 띄우지 않는다.
        # 의존성 라인(not installed 등)이 곧바로 progress bar(수급 진행)로
        # 대체되므로 중복도 공포감도 없다.
        if first_run:
            raw_log.raw(
                "deps",
                LogEvent(
                    stage="DEPS", status="RUN", scope="SETUP",
                    msg="first launch - fetching dependencies",
                ),
                to_tui=True,
            )
        else:
            for label, status, ver, gate in results:
                raw_log.raw(
                    "deps",
                    emit_component(
                        "DEPS", status, scope_map.get(label, label), ver,
                        # [Qt 경계] enum → boolean 플래그. 여기서 한 번만
                        # 내려보내고, 아래로는 문자열 판정이 흐르지 않는다.
                        blocking=(gate is Gate.BLOCK),
                        rebuild=(gate is Gate.REBUILD),
                    ),
                    to_tui=False,
                )

            # [v3.13.0] TUI에 **한 줄 요약**을 낸다. 위 컴포넌트 행들은
            # 전부 to_tui=False라 F12에만 있고, 화면에는 "무슨 게
            # 왜 안 됐는지"가 한 단어도 없다. 게이트는 닫혔는데 사용자는
            # 그 사실을 화면에서 읽을 수 없었다.
            #
            # [한 줄만] 항목별로 다 찍으면 화면이 지저분해진다(요구사항).
            # 무엇이 막혔는지만 한 줄로 요약한다. 상세는 F12가 원본 창고다.
            if blocking:
                raw_log.raw(
                    "deps",
                    emit_component(
                        "DEPS", "FAIL", "SETUP",
                        f"components missing — {', '.join(blocking)}",
                        is_error=True,
                        blocking=True,
                    ),
                    to_tui=True,
                )
            elif rebuild:
                # 재구성 대상은 결함이 아니라 "지금 만드는 중"이다 — 빨강이 아니다.
                raw_log.raw(
                    "deps",
                    emit_component(
                        "DEPS", "WARN", "SETUP",
                        f"components need rebuild — {', '.join(rebuild)}",
                        rebuild=True,
                    ),
                    to_tui=True,
                )

        if all_ok:
            # [v3.13.0] 환경 준비 줄을 TUI / F12로 분리 발행한다.
            #   TUI: "Environment ready" 만 — 버전 요약은 정보 밀도를 해쳐
            #        표 한 줄을 길게 먹고, 이미 SYS OK 레벨이 준비 완료를
            #        말한다(요약은 중복 정보).
            #   F12: 버전 요약까지 — 디버깅에 필요한 유일한 출처.
            # '✔' 이모지는 v3.13.0에서 제거했다. Apple Color Emoji 폴백
            # ascent가 커서 12px TUI 폰트에서 검정으로 뭉개져 보였고,
            # 이모지가 유발하는 행 높이 부풀림(BUG-7)의 원인이기도 했다.
            summary_parts = []
            for label, _, ver, gate in results:
                v = str(ver).strip()
                # 절대 경로(" at C:\...") 이전의 순수 버전 정보만 추출
                clean_ver = v.split(" at ")[0].strip()
                if label == "ytdlp":
                    summary_parts.append(f"ytdlp {clean_ver}")
                elif label == "ffmpeg":
                    # git 빌드 번호 등 간결화 (예: N-126889 또는 7.1)
                    if clean_ver.startswith("N-"):
                        short_ff = "-".join(clean_ver.split("-")[:2])
                    else:
                        short_ff = clean_ver.split("-")[0]
                    summary_parts.append(f"ffmpeg {short_ff or clean_ver}")
                elif label == "node":
                    summary_parts.append(f"node {clean_ver.split('.')[0] if '.' in clean_ver else clean_ver}")
                elif label in ("pot", "bgutil"):
                    # [v3.13.0 수정] "pot active"를 라벨로 하드코딩하지 않는다.
                    # 종전엔 label만 보고 무조건 "active"를 붙여서
                    # "build needed"(빌드 없음)인데도 "pot active"가 찍혔다.
                    # 이제 **gate**가 말한다(ADR-018: enum 비교).
                    summary_parts.append(
                        "pot active" if gate is Gate.OK else f"pot {gate.value}"
                    )
            dedup_parts = list(dict.fromkeys(summary_parts))
            summary_str = " · ".join(dedup_parts)
            # TUI — 준비 완료만 알린다 (버전 요약 없음)
            raw_log.raw(
                "deps",
                LogEvent(stage="SYS", status="OK", scope="MAIN", msg="Environment ready", is_status=False),
                to_tui=True,
            )
            # F12 — 버전 요약까지 (디버깅 출처 보존)
            if summary_str:
                raw_log.raw(
                    "deps",
                    LogEvent(stage="SYS", status="OK", scope="MAIN", msg=f"Environment ready  ({summary_str})", is_status=False),
                    to_tui=False,
                )
        # [Perf] CLI raw 수집 제거 — 버전은 check_deps()가 manifest로 이미 확보했다.
        # 기동 시 4회 subprocess(~500ms)는 F12 전용 정보에 기도를 대가로 지불할 값이 없다.
        # 필요 시 F12 열람 시점에 지연 수집한다.
        #
        # [게이트 순서] deps_failed/check_done을 먼저 발행해 ready를 즉시 열고,
        # 그 다음 PyPI 조회(네트워크)를 수행한다. 게이트는 "검사를 끝냈는가"만
        # 물으므로 네트워크 왕복이 사용자 대기를 늘릴 이유가 없다.
        # [게이트] FETCH도 deps_failed로 올려 입력 잠금을 유지한다.
        # 첫 실행이라 "실패"가 아니지만 "준비 안 됨"이므로 막는 게 맞다.
        # [v3.13.0] 게이트는 **verdict**로 닫는다 — status 문자열이 아니다.
        #   block(미설치) + rebuild(재구성 필요) 모두 입력을 막는다.
        #   [왜 rebuild도 막는가] "곧 수급한다"는 준비가 아니다. 종전엔
        #   WARN을 통과시켜 "build needed"인데도 "Environment ready"를
        #   찍고 입력을 풀었다. 결함을 용인하는 설계였다.
        #   prewarm(=실제 빌드 담당 경로)이 deps_ok를 본 뒤 켜지므로,
        #   여기서 막아도 빌드는 진행된다 — 그저 "준비됐다"고 속이지 않는다.
        gate_failures = list(dict.fromkeys(blocking + rebuild))
        self.deps_failed.emit(gate_failures)
        self.check_done.emit([])

        if self.check_updates:
            for label, pypi_name, cur, latest in updater.outdated_packages(channel=self.channel):
                stale.append((label, pypi_name, cur, latest))
                raw_log.raw("pypi", f"[stale] {label} {cur} -> {latest}")
        else:
            raw_log.raw("pypi", "pypi update check: disabled (auto_update_check=off)")

        # 게이트가 열린 뒤에 갱신 필요를 알린다 — 수급 워커는 여기서야 시작된다.
        self.stale_found.emit(stale)

    def _provision_cb(self, msg, is_status=False, is_error=False,
                      component_id=None, is_progress=False):
        if isinstance(msg, LogEvent):
            event = msg
            if is_status:
                event.is_status = True
            if is_error:
                event.is_error = True
        else:
            event = LogEvent(
                stage="DEPS",
                status="FAIL" if is_error else ("RUN" if is_status else "OK"),
                scope="DEPS", msg=str(msg),
                is_status=is_status, is_error=is_error,
            )
        if component_id is not None:
            event.component_id = component_id
        if is_progress:
            event.is_progress = True

        component_id = getattr(event, "component_id", component_id)
        is_progress = bool(getattr(event, "is_progress", is_progress))

        # [v3.13.0] OK/DONE 문자열 집합 대신 공통 판정 함수.
        # [왜였나] 종전 `status in ("OK","DONE","FAIL","WARN","ABORT")`가
        # executor/manager/planner와 **각자 다른 집합**으로 복제돼 있었고,
        # 한 곳이 다른 곳과 어긋나 TUI 게이지가 굳는 버그가 났다
        # (CHANGELOG: "OK/DONE 마감 이벤트 차단"). 판정 로직은 한 곳에만 둔다.
        show = visibility_of(event)
        self._tick(event)
        raw_log.raw(
            "deps", event, to_tui=show,
            component_id=component_id, is_progress=is_progress,
        )

    @staticmethod
    def _had_action(tui_line):
        from chzzktube.core.log_event import safe_log_msg
        text = safe_log_msg(tui_line)
        verb = ("downloading", "fetching", "installing", "extracting",
                "reinstalling", "reconfiguring", "brew install")
        return any(v in text.lower() for v in verb)

    def _tick(self, tui_line):
        if self._had_action(tui_line):
            self.work_tick.emit()

    def _do_upgrade(self):
        import asyncio

        from chzzktube.infra.provisioning import ProvisioningManager

        # ProvisioningManager 단일 파이프라인으로 ytdlp, ffmpeg, node, bgutil 4개 컴포넌트 일괄 병렬 수급
        mgr = ProvisioningManager(log_func=lambda evt, **kwargs: self._provision_cb(
            evt,
            is_status=kwargs.get("is_status", getattr(evt, "is_status", False)),
            is_error=kwargs.get("is_error", getattr(evt, "is_error", False)),
            component_id=kwargs.get("component_id", getattr(evt, "component_id", None)),
            is_progress=kwargs.get("is_progress", getattr(evt, "is_progress", False)),
        ))

        try:
            # [대역폭 수호] stale_only=True로 이미 정상인 의존성의 불필요한 재수급 차단
            results = asyncio.run(mgr.ensure_all(stale_only=True, channel=self.channel))
        except Exception as e:  # noqa: BLE001 — 프로비저닝 예외는 raw 버스 + 거부 발행
            import traceback
            raw_log.raw("deps", f"provisioning error: {e}\n{traceback.format_exc()}", is_error=True)
            self.upgrade_done.emit(False, f"provisioning error: {e}")
            return

        ok = [r for r in results if r.success]
        failed = [r for r in results if not r.success]

        if ok:
            raw_log.raw("deps", f"{len(ok)} provisioned components ready", to_tui=False)
        if failed:
            for r in failed:
                raw_log.raw("deps", emit_error_standard("DEPS", r.component.upper(), r.error or "unknown", "check logs (F12)"), to_tui=True)

        ok_overall = (len(failed) == 0) and (len(ok) > 0 or len(results) == 0)
        summary = f"{len(ok)} ok, {len(failed)} failed" if failed else f"{len(ok)} components provisioned"
        self.upgrade_done.emit(ok_overall, summary)