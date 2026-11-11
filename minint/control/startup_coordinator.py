"""시작 시퀀스 단일 책임자 — Signal 경유, POTManager + raw 버스 연동."""

from __future__ import annotations

import threading
from typing import ClassVar

from PySide6.QtCore import QObject, QTimer, Signal

from minint.control.pot_coordinator import POTCoordinator
from minint.control.state import Freshness, ProvisioningState
from minint.foundation.diagnostics import raw_log_handler as raw_log
from minint.foundation.diagnostics.log_emitter_service import emit_error_standard
from minint.foundation.errors import Boundary, guard

# [v4.0.0 Phase 2] 기동 타이머 상수 — MainWindow에서 이관.
# 500ms: MainWindow.__init__ 중에는 Qt 이벤트 루프가 돌지 않으므로 deps 검사를
#        지연한다. 700ms: 페이로드 무결성 검증(22ms 블로킹)을 기동 프레임에서
#        분리한다. 1000ms: 게이트/분석 워치독 만료 폴링.
_UPDATE_CHECK_DELAY_MS = 500
_INTEGRITY_CHECK_DELAY_MS = 700
_WATCHDOG_POLL_INTERVAL_MS = 1000


def _real_stale(stale):
    """수급이 실제로 필요한 stale 행만 — 'not installed'는 감사(FAIL)가 맡는다."""
    return [s for s in (stale or ()) if s[2] and s[2] != "not installed"]


class StartupCoordinator(QObject):
    """기동 시퀀스 게이트.

    [Signal 기반]
    - Worker → Coordinator: report_*() (thread-safe)
    - Coordinator → View: EventBus 단독 (X-BUS-2로 Qt 릴레이 3종 삭제)
    - Coordinator → raw 버스: raw() (TUI=to_tui + F12 + history 전량)

    [v4.0.0 Phase 2 — 기동 소유권 회수]
    - MainWindow가 들고 있던 기동 타이머(singleShot 500/700, 1초 워치독 폴링)
      수명을 이 클래스가 소유한다. View는 `begin_startup()` 1회 호출만 하고,
      이후 순서(검사→수급→prewarm→READY)는 여기서 결정한다.
    - QTimer는 Qt 이벤트 루프를 요구하므로, 이 클래스는 QObject 수명을 따른다.
      parent가 없으면 타이머가 돌지 않는다 — 반드시 오래 사는 QObject를
      parent로 받는다.

    [구성 요소]
    - ProvisioningState: 단일 상태 (thread-safe)
    - POTManager: POT 서버 수명주기 (prewarm + gate)
    - raw_log: 로그 라우팅 (라벨링은 여기서 LogEvent로 동봉)
    """

    # ── View로의 Signal ──────────────────────────────────────
    # [X-BUS-2 #6/#8/#9] pot_status_changed/ui_unlocked/ready_emitted 삭제 —
    #   프로덕션 구독자 0. 상태 표기는 raw 버스로, 잠금 해제는 버스
    #   `StartupUnlocked`로 간다. 여기 남은 신호는 View가 **요청**하는 것뿐.
    # [v4.0.0 Phase 2] 기동 타이머가 Coordinator 소유가 되면서, 실제 작업
    # (워커 생성·무결성 검증)은 View가 요청 신호를 받아 수행한다. Coordinator는
    # **언제**를 결정하고, View는 **무엇을**을 실행한다 — 계층이 뒤집히지 않는다.
    update_check_due = Signal()      # singleShot(500) 만료 → deps 검사 시작
    integrity_check_due = Signal()   # singleShot(700) 만료 → 페이로드 검증
    watchdog_poll = Signal()         # 1초 주기 → 워치독 만료 폴링

    def __init__(
        self,
        pot_coordinator: POTCoordinator | None = None,
        parent=None,
        state: ProvisioningState | None = None,
    ):
        super().__init__(parent)
        pot = pot_coordinator
        if pot is None:
            raise TypeError("StartupCoordinator requires pot_coordinator")
        self._pot = pot
        self._state = state if state is not None else ProvisioningState()
        self._lock = threading.RLock()
        # deps 검사 근거(버전 요약). UpdateWorker가 **보고**하고 READY는
        # 여기서 낸다 — 하위 워커는 결론을 내리지 않는다(§READY 승격).
        self._env_summary: str = ""
        # [이중 보고 방지] Qt Signal + EventBus가 같은 완료를 두 번 보고한다.
        self._upgrade_summary: str | None = None
        # [B6] READY 합성 판정용 구조 카운터 — 요약 문자열을 읽지 않는다.
        self._upgrade_changed: int = 0
        self._upgrade_failed: int = 0
        # [수급 동사 — fetch/heal/update] 첫실행 수급을 "update"라 부르면
        # 거짓말이다. 동사는 수급을 시작한 쪽(MainWindow)이 상태 기계로
        # 정한다 — 로그 문자열을 읽지 않는다(§48). EventBus 경로는 동사
        # 없이 보고하므로 기본값 "update"를 유지한다.
        self._upgrade_kind: str = "update"

        # POTManager 시그널 연결 (pot_status_changed는 D-ORPHAN/X-BUS-2로 버스 이관)
        # pot_finished Qt 직결 제거 (X-BUS) — 버스 on_bus_pot_finished와
        # 동일 인자로 report_pot 이중 호출이라 중복 제거 (게이트 idempotent).
        # [누락 WARN — 기동 표기의 단일 지점 2026-10-01]
        # 워커는 **이름만** 알린다. 여기서 표준 WARN 문구를 만든다.
        # deps 판정(`report_deps`)·READY(`_try_emit_ready`)·pot 상태와
        # **같은 계층**이므로 기동 신호의 표기가 한 곳에 모인다.
        # [Task 9 · AD-9] Qt 직결 제거 — 로그 배선에서 Qt를 제외한다.
        # `missing_detected` Qt 신호는 살려두되(외부 구독자 호환),
        # WARN 발산은 EventBus(`DepsMissing` → `on_bus_missing`) 단일 경로만 쓴다.
        # 이중 수렴 시 동일 WARN 2회 발행을 막기 위해 `_on_missing_detected`에
        # dedup 가드도 둔다 (`report_upgrade` 선례).

        # [v4.0.0 Phase 2] 기동 타이머 소유 — MainWindow에서 이관.
        # QTimer는 이벤트 루프를 요구하므로 부모 QObject를 갖는다.
        self._watchdog_poll_timer: QTimer | None = None
        self._startup_timers_started = False

    @property
    def state(self) -> ProvisioningState:
        return self._state

    @property
    def env_summary(self) -> str:
        """READY 판정 근거로 쓰인 환경 요약."""
        return self._env_summary

    @env_summary.setter
    def env_summary(self, value: str) -> None:
        self._env_summary = value

    # ── 기동 시작 (v4.0.0 Phase 2) ──────────────────────────────

    def begin_startup(self) -> None:
        """기동 순서를 시작한다. View가 __init__ 끝에서 1회 호출한다.

        [책임 경계] Coordinator는 **언제**를 정하고, View는 **무엇을**을 한다.
        여기서는 singleShot 2개(검사 지연·무결성 지연)를 예약하고 폴링 타이머를
        켠다. 실제 워커 생성은 `update_check_due`를 받은 View가 한다.
        """
        if self._startup_timers_started:
            return
        self._startup_timers_started = True
        QTimer.singleShot(_UPDATE_CHECK_DELAY_MS, self.update_check_due.emit)
        QTimer.singleShot(_INTEGRITY_CHECK_DELAY_MS, self.integrity_check_due.emit)
        self._watchdog_poll_timer = QTimer(self)
        self._watchdog_poll_timer.setInterval(_WATCHDOG_POLL_INTERVAL_MS)
        self._watchdog_poll_timer.timeout.connect(self.watchdog_poll.emit)
        self._watchdog_poll_timer.start()

    def stop_startup(self) -> None:
        """기동 타이머 정지 — 앱 종료 시 View가 호출한다."""
        if self._watchdog_poll_timer is not None:
            self._watchdog_poll_timer.stop()

    # [누락 WARN — 표기 SSOT 2026-10-01]
    # 의존성 이름 → (scope, 누락 사유). 감지 지점은 이름을 알기만 하고
    # 문구를 만들지 않는다. 여기서만 만들어야 ① 주황 WARN 색이 일관되고
    # ② heal 진행 바보다 **먼저** 나가며 ③ 의존성이 늘어도 문구가 갈리지 않는다.
    _MISSING_LABEL: ClassVar[dict[str, tuple[str, str]]] = {
        "ffmpeg": ("FFMP", "ffmpeg missing"),
        "node": ("NODE", "node incomplete (npm missing)"),
        "ytdlp": ("YTDL", "ytdlp missing"),
        "bgutil": ("BGUT", "bgutil build missing"),
    }

    def _on_missing_detected(self, names) -> None:
        """감지된 의존성마다 **표준 WARN 한 줄**을 낸다 (주황색).

        [사용자 계약 2026-10-01]
            버전 헤드로그
            → 의존성 누락 WARN 한 줄 (주황색, 의존성 이름 포함)
            → heal 진행 바
            → READY

        [실측 회귀 — 무엇이 깨졌나]
        종전엔 감지 지점(워커)이 `_note("ffmpeg missing — restoring", True)`로
        직접 냈는데, ① `status="OK"`(stage=POT)라 주황색이 아니었고
        ② `component_id`가 없어 TUI 게이트에 막혀 **TUI에 아예 안 떴다**
        (캡처 실측: 헤드로그 다음이 곧 진행 바, 누락 줄 없음).

        [왜 상위인가] 감지와 표기를 분리하면 순서 계약을 지킬 수 있다 —
        워커는 `missing_detected`로 이름만 올린 **뒤에** heal(진행 바)을 시작한다.
        """
        # [Task 9 · AD-9] 이중 경로(Qt + Bus) 수렴 시 동일 WARN 2회 발행 방지.
        # `report_upgrade`의 동일 질병·동일 처방: 동일 이름 집합의 재보고는
        # 판정 유지 + 표기 생략. Qt 직결은 위 __init__에서 제거됐으나
        # 가드는 남긴다 (재연결돼도 2줄이 안 나온다).
        nameset = frozenset(names or ())
        if nameset and nameset == getattr(self, "_missing_warned", None):
            return
        self._missing_warned = nameset
        from minint.foundation.diagnostics.log_emitter_service import emit_error_warn
        for name in names or ():
            scope, cause = self._MISSING_LABEL.get(
                name, ("-", f"{name} missing")
            )
            # [Task 23] 진행 슬롯 ID와 통일 — WARN이 heal 진행 바와 같은 행을
            # 이어 쓴다 (`emit_error_warn` component_id 계약, §2.5).
            # ffmpeg 구경로는 bare 슬롯을 쓰므로(Task 17) 그쪽 행 공유는
            # Task 17에서 함께 정리한다.
            raw_log.raw(
                "startup",
                emit_error_warn("DEPS", scope, cause, "restoring...",
                                component_id=f"deps_{name}"),
                to_tui=True,  # [TUI] 누락 고지는 사용자 몫 — 숨기지 않는다
            )

    # ── 버스 발행 (근원 라벨링 단일 경유) ─────────────────────

    def _emit(self, stage, status, msg, is_status=False, is_error=False, ready=False,
              degraded=False):
        """READY/READY 경고 등 기동 라인을 LogEvent로 동봉해 버스로 발행."""
        from minint.foundation.diagnostics import raw_log_handler as raw_log
        from minint.foundation.diagnostics.log_event import LogEvent
        raw_log.raw(
            "startup",
            LogEvent(stage=stage, status=status, scope="MAIN", msg=msg,
                     is_status=is_status, is_error=is_error, ready=ready,
                     degraded=degraded),
            to_tui=True,
        )

    # ── Worker → Coordinator 보고 ────────────────────────────

    def retry_deps(self, win) -> None:
        """[v3.8.1 · T-C13] deps 에러 시 ENTER 재시도 — 수급 사이클을 다시 돈다.

        [왜 `toggle_download()`가 아닌가] 종전엔 에러 문구만 지우고
        `toggle_download()`를 불렀다. 그 경로는 `preflight_deps_check`에서
        다시 막히고 안내창만 띄운다 — **수급이 일어나지 않으므로** 사용자는
        "restart app" 안내만 반복해서 보았다. 재시도는 검사가 아니라
        수급이어야 한다.

        예산(`repair_attempted`)은 자동 시도 상한이다. ENTER는 사람의
        결정이므로 리셋하고, 같은 워커 경로(진행률·게이트 단일 마감)로 돈다.
        """
        from minint.infra.provisioning.orchestrator import LifecycleState
        from minint.infra.provisioning.verdict import State

        orch = getattr(win, "_dependency_orchestrator", None)
        if orch is None:
            return
        # 이미 수급 배치가 돌고 있으면 두 번째 배치를 띄우지 않는다. 예산을
        # 리셋한 뒤 begin_repair를 다시 부르면 워커가 하나 더 생기고, 이전
        # 워커는 _retire_qthread로 살아남아 같은 의존성을 두 번 받는다.
        # 결론은 진행 중인 배치가 낸다.
        if orch.state in (LifecycleState.PROVISIONING, LifecycleState.REPAIRING):
            return

        self._state.set_deps_error("")
        self._state.set_deps(False)   # 수급이 끝나야 게이트가 열린다
        win.action_bar.url_input.setFocus()
        orch.reset_retry_budget()
        if not orch.begin_repair(State.DAMAGE):
            return
        self.start_repair_provisioning(win)

    def report_deps(self, ok: bool, msg: str = "", summary: str = ""):
        with self._lock:
            if summary:
                self._env_summary = summary
            # [v3.8.1] deps 실패 시 영구 실패 고정 — 한 번 실패면 끝 (최소값 원칙)
            if not ok and not self._state.deps_error_msg:
                self._state.set_deps_error(msg)
                self._state.set_deps(False)
            elif ok and not self._state.deps_error_msg:
                # 실패 기록이 없을 때만 성공으로 갱신
                self._state.set_deps(True)
            self._try_emit_ready()

    # ── EventBus 구독 (v4.0.0 Phase 1) ──────────────────────────
    # Qt Signal 직접 연결 없이 버스로 보고를 받는다. MainWindow 같은 중앙
    # 라우터가 report_*를 호출해 주지 않아도 된다 — 워커가 버스에 던지면
    # 여기서 받는다.

    def on_bus_deps_checked(self, event) -> None:
        """UpdateWorker deps 검사 완료 → Coordinator 보고."""
        from minint.core.event_bus import DepsChecked

        assert isinstance(event, DepsChecked)
        stale = list(event.stale or ())
        if stale:
            self.report_deps(True, "deps ok (stale pending)")
        else:
            self.report_deps(True, "deps ok", summary=event.env_summary)

    def on_bus_deps_failed(self, event) -> None:
        """deps 게이트 실패 목록 → 입력 잠금 유지."""
        from minint.core.event_bus import DepsFailed

        assert isinstance(event, DepsFailed)
        labels = list(event.labels or ())
        if labels:
            self.report_deps(False, f"components missing — {', '.join(labels)}")
        else:
            self.report_deps(True, "deps ok")

    def on_bus_upgrade_done(self, event) -> None:
        """일괄 수급 완료 → 업그레이드 보고."""
        from minint.core.event_bus import UpgradeDone

        assert isinstance(event, UpgradeDone)
        self.report_upgrade(bool(event.ok), event.summary,
                            changed=int(event.changed), failed=int(event.failed))

    def on_bus_pot_finished(self, event) -> None:
        """POT 완료 → pot 보고."""
        from minint.core.event_bus import PotFinished

        assert isinstance(event, PotFinished)
        self.report_pot(bool(event.ok), event.msg, event.env_summary)

    def on_bus_missing(self, event) -> None:
        """누락 의존성 이름 목록 → 표준 WARN 발산."""
        from minint.core.event_bus import DepsMissing

        assert isinstance(event, DepsMissing)
        self._on_missing_detected(list(event.names or ()))

    def subscribe_bus(self, bus=None) -> None:
        """EventBus에 Coordinator 핸들러를 등록한다. 중복 등록 방지."""
        from minint.core import event_bus as _bus_mod

        b = bus or _bus_mod.get_bus()
        b.on(_bus_mod.DepsChecked, self.on_bus_deps_checked)
        b.on(_bus_mod.DepsFailed, self.on_bus_deps_failed)
        b.on(_bus_mod.UpgradeDone, self.on_bus_upgrade_done)
        b.on(_bus_mod.PotFinished, self.on_bus_pot_finished)
        b.on(_bus_mod.DepsMissing, self.on_bus_missing)
        # [D-ORPHAN] PotStatus 버스 구독 — Qt pot_status_changed 직결과 원자 스왑.
        b.on(_bus_mod.PotStatus, self.on_bus_pot_status)

    def unsubscribe_bus(self, bus=None) -> None:
        """EventBus 구독 해제 — 소유 창 소멸 시 호출 (누수 차단).

        바인딩 메서드는 소유자를 강 참조하므로 해제하지 않으면 죽은
        Coordinator의 핸들러가 전역 버스에 남아 이후 발행이 소멸된
        객체를 밟는다. `off()`는 동등 비교라 새 바인딩으로 해제된다.
        """
        from minint.core import event_bus as _bus_mod

        b = bus or _bus_mod.get_bus()
        for _et, _h in (
            (_bus_mod.DepsChecked, self.on_bus_deps_checked),
            (_bus_mod.DepsFailed, self.on_bus_deps_failed),
            (_bus_mod.UpgradeDone, self.on_bus_upgrade_done),
            (_bus_mod.PotFinished, self.on_bus_pot_finished),
            (_bus_mod.DepsMissing, self.on_bus_missing),
            (_bus_mod.PotStatus, self.on_bus_pot_status),
        ):
            with guard(Boundary.PROCESS, "startup_coordinator.unsubscribe_bus:331"):
                b.off(_et, _h)

    # ── 워커 팩토리 (A-8: ui→workers/infra import를 여기로) ──
    def start_update_check(self, win):
        from PySide6.QtCore import QThread

        if hasattr(win, "update_worker"):
            win._retire_qthread(win.update_worker)
        win.update_worker = self.make_update_worker(
            win, upgrade=False,
        )
        win.update_worker.check_done.connect(win._on_update_check_done)
        # [Strict Serial Gateway] check_done은 PyPI 대조까지 끝난 뒤 도착한다
        # (stale 목록 동봉). Qt stale_found 직결은 X-BUS-2에서 버스로 이관됐고,
        # 지금은 보조 경로다 — 중복 기동은 _stale_updates가 막는다.
        # [Followup-5] DEPS 검사 FAIL 목록 — 게이트 판정에 반영
        win.update_worker.deps_failed.connect(win._on_deps_failed)
        win.update_worker.start(QThread.Priority.LowPriority)

    def start_first_run_provisioning(self, win):
        """첫 실행 — 수급(progress bar)을 즉시 시작한다.
        [설계] 게이트를 즉시 열지 않는다. 의존성을 받아야 입력을 쓸 수 있으므로
        upgrade_done이 도착해야 열린다. 진행률은 UpdateWorker의 _provision_cb가
        진행률 바로 발행한다(yt-dlp/ffmpeg/node 각각 component_id로 제자리 갱신).
        """
        from minint.infra.provisioning.verdict import State

        win._stale_updates = False
        win._retire_qthread(win.update_worker)
        win._dependency_orchestrator.begin_repair(State.FIRST_RUN)

        # 게이트는 닫힌 채로 — 수급 완료 시 _on_upgrade_done이 연다
        self.report_deps(False, "first run: provisioning")

        win.update_worker = self.make_update_worker(
            win, upgrade=True, stale_updates=[],
            check_updates=win.cfg.get("auto_update_check", True),
        )
        win.update_worker.upgrade_done.connect(win._on_upgrade_done)
        win.update_worker.start()

    def start_repair_provisioning(self, win, stale=()):
        """Repair startup dependencies through the existing progress pipeline.

        `stale`(갱신 대상)도 **같은 워커**에 넘긴다 — 수리와 갱신을 분리하면
        한쪽이 끝난 순간 게이트가 열려 다른 쪽 수급 중에 READY가 나간다.
        """
        real_stale = _real_stale(stale)
        win._stale_updates = bool(real_stale)
        win._retire_qthread(win.update_worker)
        win.update_worker = self.make_update_worker(
            win, upgrade=True, stale_updates=real_stale,
            check_updates=win.cfg.get("auto_update_check", True),
        )
        win.update_worker.upgrade_done.connect(win._on_upgrade_done)
        win.update_worker.start()

    def on_update_check_done(self, win, stale=None):
        """검사 + 갱신 판정 완료 — 여기서 게이트의 **결론**이 정해진다.

        [v4.0.0 Strict Serial Gateway — 2026-10-24]
        `check_done`은 PyPI 대조 **뒤에** 도착한다(stale을 실어 온다). 따라서
        이 시점에 "수급이 필요한가"를 알 수 있다. 필요한 경우 READY를 내지
        않고 워커에 맡긴다 — READY는 수급 종료(`report_upgrade`) 후에만 열린다.
        """
        # [PLAN-20261005-DEPS-13 Task 2.1 / ADR-028]
        # heal 트리거는 판정 결과를 소비한다 — 재판정하지 않는다.
        # UpdateWorker._do_check가 이미 Gate.BLOCK 사실을 _deps_failed에 실었다.
        # MainWindow가 startup_state()를 재호출하면 워커 판정과 갈라져
        # 이중 진실이 된다. FIRST_RUN은 manifest 부재 기준이라 재사용이 타당하다.
        from minint.infra.provisioning.verdict import State
        from minint.infra.updater import is_first_run

        # [First run] 첫 실행은 검사 결과(not installed 등)를 띄우지 않고
        # 곧바로 수급(progress bar)을 시작한다. 의존성 라인 대신 진행률이
        # 바로 보이는 것이 정직하고, "고장났다"는 오해를 만들지 않는다.
        if is_first_run():
            self.start_first_run_provisioning(win, )
            return

        win._retire_qthread(win.update_worker)

        real_stale = _real_stale(stale)
        env_summary = getattr(win.update_worker, "env_summary", "") or ""
        deps_failed = list(getattr(win, "_deps_failed", []))
        # [T-C11] 최신 버전 조회 실패는 '갱신 없음'이 아니다. 게이트는 닫지
        # 않되(판정 불가 ≠ 판정 실패) READY에 근거 없음을 고지한다.
        unknown = list(getattr(win.update_worker, "unknown_updates", []) or [])
        self._state.set_freshness("unknown" if (unknown and not real_stale) else "fresh")

        if deps_failed:
            self.report_deps(
                False, "deps fail: " + ", ".join(deps_failed),
                summary=env_summary,
            )
            # deps 실패 시: 수리 후 _on_upgrade_done에서 prewarm 시작.
            # 갱신 대상도 **같은 워커**가 처리한다 — 워커가 둘이면 게이트가
            # 먼저 끝난 쪽에서 열려 수급 중 READY가 나간다.
            if win._dependency_orchestrator.begin_repair(State.DAMAGE):
                self.start_repair_provisioning(win, real_stale)
                return
        else:
            self.report_deps(True, "deps ok", summary=env_summary)
            # deps 정상 시: 즉시 prewarm 시작 (수리 없음 → upgrade_done 없음)
            if not win._pot_prewarm_started:
                win._pot_prewarm_started = True
                win._pot_manager.ensure_ready("prewarm")

        # [F-02] 수리 착수 전에는 결론을 내지 않는다 — 종료는 수급 워커의
        # on_upgrade_done이 단독 보고한다. 여기서 FALSE를 내면 수리가 시작되기도
        # 전에 `update failed`가 TUI에 선발행된다 (허위 FAIL).
        if real_stale:
            self.on_stale_found(win, real_stale)
            return  # READY는 수급 종료 후에만 (Strict Serial Gateway)

        # 갱신 대상 없음 = 최신·정합 확인 완료 → 게이트를 열어도 된다.
        # (수리를 시작하지 못한 경우에도 이 줄이 유일한 종료 보고다.)
        self.report_upgrade(not deps_failed, "")

    def on_stale_found(self, win, stale):
        """갱신 대상 확정 — 수급 워커를 시작한다 (이 기동에 1회).

        [v4.0.0] 이 경로는 이제 **게이트를 열지 않는다**. READY는 워커의
        upgrade_done → report_upgrade에서만 열린다.
        """
        from minint.foundation.diagnostics import log_emitter_service as log_emitter

        real_stale = _real_stale(stale)
        if not real_stale:
            return
        # [F-01] 주 경로(check_done)와 보조 경로(StaleFound 버스)가 같은 사실을
        # 두 번 전달한다 — 순서에 관계없이 워커는 하나만 띄운다.
        if getattr(win, "_stale_updates", False):
            return

        for label, _, cur, latest in real_stale:
            win.append_concise_log(
                log_emitter.emit_event(
                    "DEPS", "RUN", label.upper(), f"update {cur} to {latest} (wait)"
                ),
                is_status=False,
                is_error=False,
            )
        win._stale_updates = True

        win._retire_qthread(win.update_worker)
        win.update_worker = self.make_update_worker(
            win,
            upgrade=True,
            stale_updates=real_stale,
            channel=win.cfg.get("update_channel", "stable"),
            check_updates=win.cfg.get("auto_update_check", True),
        )
        win.update_worker.upgrade_done.connect(win._on_upgrade_done)
        # [P5] 수급 진행 하트비트 → 폴백 타이머 연장
        win.update_worker.start()

    def on_upgrade_done(self, win, ok: bool, summary: str, changed: int = 0, failed: int = 0):
        """업그레이드 완료 수신 — 실패 목록 리셋 및 prewarm 순차 실행."""
        from minint.infra.provisioning.orchestrator import LifecycleState

        # [수급 동사] orchestrator 상태 기계가 무엇을 돌렸는지 안다 —
        # PROVISIONING=첫수급(fetch), REPAIRING=복구(heal), 그 외=갱신(update).
        # complete_repair()가 상태를 되돌리기 전에 읽는다.
        orch_state = getattr(win._dependency_orchestrator, "state", None)
        kind = {
            LifecycleState.PROVISIONING: "fetch",
            LifecycleState.REPAIRING: "heal",
        }.get(orch_state, "update")
        if win._dependency_orchestrator.state in {
            LifecycleState.PROVISIONING,
            LifecycleState.REPAIRING,
        }:
            win._dependency_orchestrator.complete_repair(ok)
        if ok:
            win._deps_failed = []
            # [정책] FAIL은 잔류 (재시도로 해결 불가 — 증거).
            # ok된 중간줄(restoring)만 소비하고 ready만 남긴다.
            with guard(Boundary.PROCESS, "startup_coordinator.on_upgrade_done:512"):
                console = getattr(win, "console", None)
                if console is not None:
                    console.remove_component("deps-restoring")
        # [T-C15] 수급 배치 종료 — HUD 제거가 먼저다. 완료 후에도 바가 남아
        # 있으면 "아직 받는 중"으로 읽히고, READY보다 앞서 사라져야 한다.
        # 스탬프는 남는다(결과의 기록).
        if hasattr(win, "analyze_coord"):
            win.analyze_coord.remove_heal_hud()
        self.report_upgrade(ok, summary, kind=kind,
                                           changed=changed, failed=failed)
        # upgrade 완료 후 prewarm 순차 실행 (빌드 완료 → pot_ready)
        # [Task 5] deps-ok 경로(1324)와 동일한 가드 — 이미 시작했으면 재호출 금지.
        # 종전엔 가드 없이 `ensure_ready`를 직접 불러 이중 기동이 가능했다
        # (coordinator 내부 가드가 흡수했으나 flag 계약이 어긋나 있었다).
        if ok and not win._pot_prewarm_started:
            win._pot_prewarm_started = True
            win._pot_manager.ensure_ready("prewarm")
        # [Strict Serial Gateway] 수급이 끝났으므로 이 기동의 갱신 예약을 해제한다.
        # (다음 검사에서 같은 stale을 다시 수급할 수 있게 — 락이 아니라 표식이다.)
        win._stale_updates = False
        win.update_ui_state()

    def verify_payload_integrity(self, win):
        """배포판 무결성 검증 — 손상이면 안내창. 앱은 계속 돈다.

        [v3.13.0 P3-2] `integrity_notice`가 문구와 로깅을 소유한다.
        이 메서드는 **오케스트레이션만** 한다 — 판정·문구·로그 계약이
        흩어지면 세 군데가 서로 다른 말을 하게 된다.

        [예외를 삼키는 이유] 검증기 고장으로 앱이 죽으면 안 된다. 무결성
        확인을 시도하다 앱을 못 여는 것은 그 자체로 무결성 실패다.
        """
        from minint.control.integrity_notice import (
            report_startup_integrity,
            show_integrity_dialog,
        )
        from minint.infra.payload_manifest import verify_deployment

        try:
            report = verify_deployment()
        except Exception:  # noqa: BLE001 — 검증 실패가 기동을 막으면 안 된다
            return

        if report_startup_integrity(report):
            # [X-1] 표시 함수는 View가 주입한다 — control→ui import 금지.
            show_fn = getattr(win, "_show_info_message", None)
            if callable(show_fn):
                show_integrity_dialog(win, show_fn)

    def on_deps_failed(self, win, labels):
        """[Followup-5] DEPS 검사 FAIL 목록 수신 — 게이트 판정에 반영하며 상세 로그(F12)로 격리."""
        from minint.foundation.diagnostics import log_emitter_service as log_emitter
        from minint.foundation.diagnostics import raw_log_handler as raw_log

        win._deps_failed = list(labels or [])
        if win._deps_failed:
            raw_log.raw(
                "deps",
                log_emitter.emit_event("DEPS", "FAIL", "MAIN",
                                       "deps fail: " + ", ".join(win._deps_failed)),
                to_tui=False,
            )

    def on_pot_finished(self, win, ok: bool, msg: str):
        # [v4.0.0 Phase 2] gate 워치독 해제 제거 — 회로 자체가 사라졌다.
        # [카드 구독] 게이트 종료는 대기 카드를 갱신한다 — TUI 게이트
        # 진실은 카드 단일 (상태줄 은퇴). 성공이면 probing→ready로 뒤집고,
        # 실패면 대기 표시를 내린다. 시드 안 된 카드는 가드가 건너뛴다.
        # (pot_wait 기준 — gated는 판정 보관이라 건드리지 않는다.)
        with guard(Boundary.PROCESS, "startup_coordinator.on_pot_finished:584"):
            tm = getattr(win, "task_manager", None)
            con = getattr(win, "console", None)
            tasks = tm.list_tasks() if tm is not None and hasattr(tm, "list_tasks") else []
            for t in tasks:
                if not getattr(t, "pot_wait", False):
                    continue
                t.pot_wait = False
                if ok and con is not None:
                    # [X-1] 카드 갱신은 View 주입점 — control→ui import 금지.
                    refresh = getattr(win, "_refresh_task_card", None)
                    if callable(refresh):
                        try:
                            refresh(t)
                        except Exception:  # noqa: BLE001 — 개별 갱신 실패 무시
                            continue
        # [Followup-6] 봇 체크 재시도가 대기 중이면 POT 준비와 함께 재분석한다.
        if ok and win._ensure_gate_state().pot_retry.pending:
            win._run_pending_retry()
            return
        pending = getattr(win.state.download, "pending", None)
        if pending is None or not ok or not win._pot_manager.is_ready():
            return
        # 보류 소비를 먼저 — 아래 분기에서 복귀해도 이중 발화하지 않는다.
        win.state.download.pending = None
        if getattr(getattr(win, "ctrl", None), "running", False):
            # [이중 기동 차단 — 실측] 대기 중 수동 시작이면 보류분은 폐기한다.
            # 현재 다운로드가 우선이고, 옛 타겟 발화는 좀비 워커를 낳는다.
            with guard(Boundary.PROCESS, "startup_coordinator.on_pot_finished:614"):
                from minint.foundation.diagnostics.log_event import LogEvent

                raw_log.raw(
                    "dl",
                    LogEvent(stage="DL", status="SKIP", scope="POT",
                             msg="stale queued download dropped — manual start wins"),
                    to_tui=False,
                )
            return
        targets, v_id, a_id = pending
        win.download_coord._start_download(targets, v_id, a_id)

    def make_update_worker(self, win, *, upgrade: bool = False,
                           stale_updates=None, channel=None,
                           check_updates=None):
        """UpdateWorker 생성 — cfg는 win에서 읽는다 (W-14).

        수명주기(보관·연결·기동)는 호출부(view)가 계속 소유한다.
        여기서 옮기는 것은 생성 책임뿐이다.
        """
        from minint.workers.updater import UpdateWorker

        cfg = getattr(win, "cfg", None) or {}
        if channel is None:
            channel = cfg.get("update_channel", "stable")
        if check_updates is None:
            check_updates = cfg.get("auto_update_check", True)
        return UpdateWorker(
            win,
            upgrade=upgrade,
            stale_updates=[] if stale_updates is None else stale_updates,
            channel=channel,
            check_updates=check_updates,
        )

    def make_dependency_orchestrator(self):
        """DependencyOrchestrator 생성 (W-14)."""
        from minint.infra.provisioning.orchestrator import DependencyOrchestrator

        return DependencyOrchestrator()

    def on_bus_pot_status(self, event) -> None:
        from minint.core.event_bus import PotStatus

        assert isinstance(event, PotStatus)
        self._on_pot_status(event.status)

    def report_upgrade(self, ok: bool, summary: str, kind: str | None = None,
                       changed: int = 0, failed: int = 0):
        with self._lock:
            # 동사는 멱등 메타데이터다 — 중복 보고를 버려도 동사 정정은 살린다.
            # (Qt가 늦게 와도 READY 발산 전에 동사가 바로선다.)
            if kind in ("fetch", "heal", "update"):
                self._upgrade_kind = kind
            # [이중 보고 방지] Qt Signal(_on_upgrade_done)과 EventBus(UpgradeDone)가
            # 같은 완료를 두 번 보고한다. TUI `update ... provisioned` 중복 2줄의 원인.
            # 동일 summary의 재보고는 판정 유지 + 표기 생략한다.
            if self._state.upgrade_done and summary == self._upgrade_summary:
                return
            self._state.set_upgrade(True)
            self._upgrade_summary = summary
            # [B6] READY 합성 판정은 구조 필드로 — 요약 문자열 파싱 금지.
            self._upgrade_changed = int(changed)
            self._upgrade_failed = int(failed)
            if ok:
                # 업그레이드 성공 시 초기 미설치로 인한 deps 에러 리셋 및 정상화
                self._state.set_deps(True)
                self._state.set_deps_error("")
                # [T-C11] update/fetch 내역은 executor가 컴포넌트당 스탬프 1줄로
                # 이미 남겼다 — READY는 반복하지 않는다. heal만 READY에 붙는다.
            else:
                self._state.set_deps(False)
                if not self._state.deps_error_msg:
                    self._state.set_deps_error(summary or "update failed")
                # [정책] FAIL은 잔류한다 (재시도로 해결 불가 — 증거).
                raw_log.raw(
                    "startup",
                    emit_error_standard("SYS", "MAIN", "update failed", "check logs (F12)"),
                    to_tui=True,
                )
            self._try_emit_ready()

    def report_pot(self, ok: bool, msg: str, env_summary: str = ""):
        with self._lock:
            from minint.core.event_bus import PotState

            status = msg if ok else PotState.FAILED.value
            # [HANDOVER §9.4] prewarm 완료(staged) 및 gate 완료(ready) 시 pot_ready=True 승격.
            # [B6] 토큰 리터럴 비교 금지 — SSOT enum 멤버십으로.
            ready = ok and status in (PotState.READY.value, PotState.STAGED.value)
            # [근거 갱신 — 2026-10-01]
            # deps 첫 검사는 heal **이전**에 끝난다. 그 결과는 손상 당시 상태다
            # ("ffmpeg not installed"). heal이 성공한 뒤에도 옛 근거가 남으면
            # READY가 준비 완료를 알리면서 미복구 항목을 고백하는 자기모순이 된다.
            #
            # [누가, 어디서 재검사했나] 재검사는 GUI 스레드가 아니라 **heal을 실제로
            # 수행한 백그라운드 POTWorker**가 했다(`_POTWorker._collect_env_summary`).
            # deps 검사는 subprocess를 쓰므로 시그널 슬롯(즉 이 스레드)에서 돌리면
            # **창이 멈춘다** — 수 초 지연보다 프리즈가 나쁘다. 사용자가 지불한
            # 대가는 지연이 아니라 프리즈였다. 그래서 비용은 워커가 치르고
            # GUI는 신호로 받은 문자열만 쓴다.
            # 판정은 여전히 여기 단독이다 — 워커는 deps 상태를 **읽어 요약만** 만든다.
            if env_summary:
                self._env_summary = env_summary
            self._state.set_pot(status, ready=ready)
            # _on_pot_status("failed")에서 이미 표준 실패 에러를 TUI에 발행하므로
            # report_pot에서 중복 발행하지 않는다.
            self._try_emit_ready()


    def report_ready(self, ok: bool = True, msg: str = "ready"):
        with self._lock:
            if self._state.ready_emitted:
                return
            self._state.mark_ready_emitted()
            # WARN은 degraded 없이 흰색이 되므로 고지는 READY로 통일.
            self._emit("SYS", "READY", msg)
            # [D-ORPHAN] 폴백 경로도 버스로 알린다 — View가 Qt 직결 없이
            # StartupUnlocked만 구독한다 (READY 경로 :421과 동일).
            with guard(Boundary.PROCESS, "startup_coordinator.report_ready:736"):
                from minint.core import event_bus as _bus_mod

                _bus_mod.emit(_bus_mod.StartupUnlocked())

    # ── POTManager 시그널 핸들러 ──────────────────────────────

    def _on_pot_status(self, status: str):
        # View 포워드가 아니라 **표기**가 이 메서드의 역할이다 (X-BUS-2 #6).
        # [토글 계약] 시동 → 가동 → lazy 대기 전환이 메인/풀 로그에 모두 기록된다
        # (앱 동작 전량 기록 원칙 — HANDOVER §9).
        from minint.foundation.diagnostics.log_emitter_service import emit_event
        from minint.foundation.diagnostics.raw_log_handler import raw
        _POT_TOGGLE = {
            "prewarm":  ("RUN",  "server staging..."),
            "starting": ("RUN",  "server starting..."),
            "staged":   ("OK",   "server staged — lazy standby"),
            "ready":    ("OK",   "server running - ready"),
            # [A10] 액션 분리 — msg=cause만(F12/파일), action은 spans로 TUI에만.
            "failed":   ("FAIL", "server failed",
                         (("server failed", "value"), (" (check logs (F12))", "action"))),
        }
        entry = _POT_TOGGLE.get(status, ("RUN", str(status)))
        st, msg = entry[0], entry[1]
        spans = entry[2] if len(entry) > 2 else None
        # [TUI 정책] 게이트 진행의 TUI 진실은 카드 L3 단일 — 상태줄 은퇴.
        # probing/starting/ready 상태줄은 카드 스폰 전후로 어긋나
        # 고착·역전한다 (실측). F12 감사줄은 유지한다.
        to_tui = st == "FAIL"
        raw(
            "startup",
            emit_event("POT", st, "POT", msg, is_error=(st == "FAIL"),
                       is_status=(status == "ready"), spans=spans),
            to_tui=to_tui,
        )

    def _on_pot_finished(self, ok: bool, msg: str, env_summary: str = ""):
        self.report_pot(ok, msg, env_summary)

    # ── READY 발산 게이트 ────────────────────────────────────

    def _try_emit_ready(self):
        """READY 단일 발산점 — deps와 heal(prewarm/gate)을 **둘 다** 본다.

        [READY 승격 — 2026-10-01 구조 결함 교정]
        종전엔 UpdateWorker가 deps 검사 직후 `Environment ready`를 직접
        TUI에 냈다. 그러나 deps 검사는 **heal 이전**이다:

            00:49:01  Environment ready          ← 검사 결과만 보고 통과
            00:49:0x  ffmpeg missing — restoring ← heal이 아직 시작
            00:49:0x  ffmpeg restored            ← 복구 완료

        즉 "준비됐다"가 "복구 중"보다 앞에 있었다. 게다가 `all_ok`은 heal
        이전 판정이라 ffmpeg FAIL을 못 봤고, F12 요약에
        `ffmpeg not installed`가 붙은 채 `Environment ready`가 나갔다
        (요약은 실패를 고백하는데 표시는 준비 완료를 알림 — 자기모순).

        [해법 — 상위 단일 발산]
        판정권을 한 곳에 모은다. 이 좌표는 deps 시그널과 pot 시그널을
        모두 받으며, `can_emit_ready()`가 둘 다 참일 때만 READY를 낸다.
        하위 워커는 사실을 **보고**할 뿐 결론을 내리지 않는다.
        """
        with self._lock:
            if self._state.can_emit_ready():
                self._state.mark_ready_emitted()
                # [표기 계약 — T-C11] 스탬프와 READY의 역할 분리.
                # fetch/update는 executor가 컴포넌트당 한 줄(`old → new`)을 이미
                # 남겼다. READY가 그 내역을 다시 합성하면 같은 사실을 두 번 말한다.
                # heal은 **버전 전이가 없다** — 스탬프가 없으므로 READY가 유일한
                # 기록이다. 그래서 heal만 READY에 붙인다.
                update_summary = (self._upgrade_summary or "").strip()
                if (self._upgrade_kind == "heal" and update_summary
                        and (self._upgrade_changed > 0 or self._upgrade_failed > 0)):
                    ready_msg = f"heal {update_summary}, ready"
                else:
                    ready_msg = "environment ready"
                # [T-C11] 오프라인 기동 — 최신 버전을 확인하지 못했다. 게이트는
                # 열되(판정 불가 ≠ 판정 실패) 조용히 넘어가지 않는다: 한 줄 + 주황.
                degraded = self._state.freshness is Freshness.UNKNOWN
                if degraded:
                    ready_msg = f"{ready_msg} (update check unavailable)"
                self._emit("SYS", "READY", ready_msg, ready=True, degraded=degraded)
                # heal **후** deps 근거는 같은 순간 **F12로만** 흘린다. 근거는 사라지지
                # 않고 TUI는 조용해진다 — v3.13.0의 노이즈 격리 계약.
                if self._env_summary:
                    from minint.foundation.diagnostics.raw_log_handler import (
                        log_f12_net,
                    )
                    log_f12_net(f"env ready  ({self._env_summary})", tag="startup")
                # [v4.0.0 Phase 1] READY 발산을 버스로도 알린다. View는 Qt Signal
                # 직결 없이 버스를 구독한다 — 중앙 라우터 제거의 마지막 고리다.
                with guard(Boundary.PROCESS, "startup_coordinator._try_emit_ready:829"):
                    from minint.core import event_bus as _bus_mod

                    _bus_mod.emit(_bus_mod.StartupUnlocked())

    # ── 테스트 호환 프로퍼티 ──────────────────────────────────

    @property
    def ready_emitted(self):
        return self._state.ready_emitted

    @ready_emitted.setter
    def ready_emitted(self, value):
        self._state.set_ready_emitted(value)

    _ready_emitted = ready_emitted
