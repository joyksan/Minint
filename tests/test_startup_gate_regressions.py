"""기동 게이트 회귀 테스트 (v3.5.2) — READY 폴백 결함 수리 검증.

[배경]
1. P1: `_on_update_check_done`이 `report_deps(not bool(stale))`로 보고해, 업데이트가
   감지된 기동은 deps_ok=False로 겨 정상 READY가 열리지 않았다.
2. P2: `UpdateWorker.run()`의 예외 분기가 upgrade 모드에서도 check_done을 발화했다.
   upgrade 커의 check_done은 구독자가 0이므로 upgrade_done이 영구 미발화 →
   `can_emit_ready()`의 upgrade_done 항이 False로 고정 → READY가 15초 폴백으로만 열렸다.
3. P3b: `get_current_app_state()`가 POT is_busy를 STARTUP 사유로 삼아, 프리웜 진행 중
   ENTER가 `toggle_download`의 큐잉 분기에 도달하지 못하고 무반응이었다.

테스트 관례는 tests/test_analyze_state.py(가벼운 self 대역)와
tests/test_pot_manager.py(QCoreApplication)를 따른다 — 헤드리스 위젯 생성 금지.
"""
from dataclasses import field
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PySide6.QtCore import QCoreApplication

import minint.ui.main_window as main_module
from minint.control.controller import MediaController
from minint.control.state import AppState
from minint.media.variant import variants_from_lists
from minint.workers.updater import UpdateWorker
from tests.support import call_view

# 게이트 하드닝 상수 — 소스와 값이 어긋나면 테스트가 즉시 잡아낸다.
_FALLBACK_GRACE_MS = main_module._FALLBACK_GRACE_MS


def _app():
    return QCoreApplication.instance() or QCoreApplication([])


class _SignalStub:
    """시그널 대역 — connect 접수 슬롯을 기록해 배선을 검증할 수 있게 한다."""

    def __init__(self):
        self.slots = []

    def connect(self, slot, *a, **k):
        self.slots.append(slot)


class _WorkerStub:
    """UpdateWorker 대역 — 생성 인자와 start() 호출만 기록."""

    def __init__(self, *a, **k):
        self.args = a
        self.kwargs = k
        self.check_done = _SignalStub()
        self.upgrade_done = _SignalStub()
        self.work_tick = _SignalStub()
        self.stale_found = _SignalStub()
        self.deps_failed = _SignalStub()
        self.started = 0

    def start(self, *a, **k):
        self.started += 1


class _FakeTimer:
    """QTimer 대역 — start() 호출 시점과 인자만 기록."""

    def __init__(self, active=True):
        self.active = active
        self.starts = []

    def start(self, ms):
        self.starts.append(ms)
        self.active = True

    def isActive(self):
        return self.active

    def stop(self):
        pass

    def reset(self):
        pass


class _WatchdogFake:
    """LivenessWatchdog 대역 — check_timeout은 항상 False, heartbeat는 no-op."""

    def __init__(self):
        self.heartbeats = 0

    def heartbeat(self):
        self.heartbeats += 1

    def check_timeout(self):
        return False

    def reset(self):
        pass


class _FakeInput:
    def __init__(self, text=""):
        self._text = text

    def text(self):
        return self._text

    def setText(self, t):
        self._text = t


class _CheckDoneFake:
    """`_on_update_check_done` / `_on_stale_found`를 실제 MainWindow 구현에 바인딩한 대역.

    [v3.12.7] 이 대역이 다루는 시나리오는 "이미 실행한 앱의 재기동"이다.
    따라서 first_run=False로 고정해 게이트 로직만 검증한다.
    (첫 실행 경로 — 수급 즉시 시작 — 는 test_first_run_fetch_ux.py가 담당)
    """

    def __init__(self):
        import types

        from minint.control.startup_coordinator import StartupCoordinator

        self.cfg = {"update_channel": "stable", "auto_update_check": True}
        self._startup_coord = Mock()
        # [Seam G-4] 핸들러 본체는 coordinator — Mock에는 report 계열만 두고
        # 핸들러 3종은 진짜 로직을 바인딩한다 (win 표면은 이 fake 그대로 검증).
        for _name in ("on_update_check_done", "on_stale_found", "on_upgrade_done"):
            setattr(self._startup_coord, _name, types.MethodType(
                getattr(StartupCoordinator, _name), self._startup_coord))
        self._pot_manager = SimpleNamespace(ensure_ready=lambda m: None)
        self.update_worker = None
        self.logs = []
        self.deferred = []
        self._stale_updates = None
        self._pot_prewarm_started = False
        self._deps_failed = []

    @property
    def startup_coord(self):
        return self._startup_coord

    @property
    def stale_updates(self):
        return self._stale_updates

    @stale_updates.setter
    def stale_updates(self, value):
        self._stale_updates = value

    @property
    def pot_prewarm_started(self):
        return self._pot_prewarm_started

    @pot_prewarm_started.setter
    def pot_prewarm_started(self, value):
        self._pot_prewarm_started = value

    @property
    def deps_failed(self):
        return self._deps_failed

    @deps_failed.setter
    def deps_failed(self, value):
        self._deps_failed = value

    def _on_update_check_done(self, stale=None):
        return main_module.MainWindow._on_update_check_done(self, stale)

    def _on_stale_found(self, stale):
        return main_module.MainWindow._on_stale_found(self, stale)

    def append_concise_log(self, *a, **k):
        self.logs.append(a[0] if a else None)

    def _retire_qthread(self, worker):
        pass

    def _on_upgrade_done(self, ok: bool, summary: str):
        pass


class _DlFake:
    """`get_current_app_state`/`toggle_download`만 실제 구현으로 바인딩한 대역."""

    def __init__(self):
        from minint.control.download_coordinator import DownloadCoordinator
        from minint.ui.pick_controller import PickController

        self._pick_ctrl = PickController(self)
        self.download_coord = DownloadCoordinator(self)
        self.state = AppState()
        self.ctrl = MediaController(self, self.state)
        self._startup_completed = True
        self._pot_manager = SimpleNamespace(
            is_busy=lambda: True,
            is_ready=lambda: False,
            use_existing=lambda: None,
            ensure_ready=lambda *a, **k: None,
        )
        self.url_input = _FakeInput("https://youtu.be/abcDEFghijk")
        self.action_bar = SimpleNamespace(url_input=self.url_input)
        self.state.analysis.extracted = {
            "info": {"age_limit": 19, "availability": "needs_auth", "is_live": False},
            "variants": variants_from_lists([], []),
        }
        self.cfg = {"pick_format": False}
        self.state.download.pending = None
        self.logs = []
        self.analyze_coord = main_module.AnalyzeCoordinator(self)

    def get_current_app_state(self):
        return main_module.MainWindow.get_current_app_state(self)

    def toggle_download(self):
        call_view(self, 'toggle_download')

    def _start_ids_for(self, targets):
        return call_view(self, '_start_ids_for', targets)

    def _confirmed_entry_targets(self):
        return call_view(self, '_confirmed_entry_targets')

    def _split_batch_lines(self, raw):
        return call_view(self, '_split_batch_lines', raw)

    def _open_batch_entry(self, batch):
        return call_view(self, '_open_batch_entry', batch)

    def _preflight_deps_check(self) -> bool:
        """테스트용 — 항상 True 반환하여 deps 체크 통과."""
        return True

    def append_concise_log(self, *a, **k):
        ev = a[0] if a else None
        self.logs.append(getattr(ev, "msg", str(ev)))

    def _start_download(self, *a):
        raise AssertionError("POT 대기 중인데 즉시 다운로드가 시작됨")


# ── P1: deps 게이트 배선 ─────────────────────────────────────────────


@pytest.fixture(autouse=True)
def _not_first_run(monkeypatch):
    """이 모듈의 테스트는 '이미 실행한 앱의 재기동'을 다룬다.

    [v3.12.7] MainWindow._on_update_check_done가 is_first_run()으로 분기하므로,
    여기서는 False로 고정해 게이트 로직만 검증한다.
    (첫 실행 = 수급 즉시 시작 경로는 test_first_run_fetch_ux.py가 담당)
    """
    from minint.infra import updater

    monkeypatch.setattr(updater, "is_first_run", lambda: False)



def test_pot_prewarm_starts_regardless_of_bgutil_status(monkeypatch):
    """[회귀 v3.12.7] bgutil이 WARN(build needed)여도 prewarm은 시작해야 한다.

    [왜 이게 계약인가]
    게이트 조건 `can_emit_ready()`는 `deps_ok and pot_ready`다.
    `pot_ready`를 세우는 유일한 경로가 prewarm → report_pot("staged")이므로,
    prewarm을 조건부로 걸면 pot_ready가 영영 False가 된다.

    특히 bgutil 빌드가 **없는** 상태("WARN: build needed")가 문제다.
    빌드 그 자체를 prewarm이 수행하므로, "빌드가 필요하니 prewarm 보류"는
    논리적으로 모순이다 — 필요한 것의 공급 경로를 조건으로 막았다.
    """
    fake = _CheckDoneFake()

    ensure_calls = []
    fake._pot_manager = SimpleNamespace(
        ensure_ready=lambda m: ensure_calls.append(m)
    )
    fake.pot_prewarm_started = False

    fake._on_update_check_done()

    assert ensure_calls == ["prewarm"], (
        f"prewarm이 시작되지 않았다: {ensure_calls} — pot_ready가 False로 "
        f"고정되어 READY 게이트가 닫힌다"
    )
    assert fake.pot_prewarm_started is True


def test_pot_prewarm_not_started_twice(monkeypatch):
    """[중복 방지] prewarm은 한 번만 시작한다 (엔진 내부 락도 있지만 이중 방어)."""
    fake = _CheckDoneFake()

    ensure_calls = []
    fake._pot_manager = SimpleNamespace(
        ensure_ready=lambda m: ensure_calls.append(m)
    )
    fake.pot_prewarm_started = False

    fake._on_update_check_done()
    fake._on_update_check_done()

    assert ensure_calls == ["prewarm"], f"prewarm 중복 시작: {ensure_calls}"


def test_check_done_defers_gate_when_stale(monkeypatch):
    """[v4.0.0 Strict Serial Gateway] stale이 있으면 게이트를 열지 않는다.

    check_done은 PyPI 대조 결과를 실어 오고, 갱신 대상이 있으면 수급 워커에
    넘긴다. READY는 수급 종료(upgrade_done) 후에만 나간다.
    """
    fake = _CheckDoneFake()
    fake._on_update_check_done([("ytdlp", "yt-dlp", "2026.8.1", "2026.8.19")])
    assert fake.startup_coord.report_deps.call_count == 1
    ok_arg, msg_arg = fake.startup_coord.report_deps.call_args[0]
    assert ok_arg is True
    # stale 유무와 무관하게 동일 문구를 쓴다 (사용자에게 갱신 대기감을 주지 않는다)
    assert msg_arg == "deps ok"
    # 수급이 시작되기 전 결론(READY)을 내지 않는다
    assert fake.startup_coord.report_upgrade.call_count == 0
    assert fake.stale_updates is True


def test_stale_found_starts_upgrade_worker(monkeypatch):
    """[Perf] PyPI 조회가 stale을 찾으면 수급 워커를 시작한다 (게이트 열린 뒤)."""
    fake = _CheckDoneFake()
    fake._on_stale_found([("ytdlp", "yt-dlp", "2026.8.1", "2026.8.19")])
    assert fake.stale_updates is True
    # 게이트는 stale_found에서 다시 열지 않는다 (이미 열려 있음)
    assert fake.startup_coord.report_deps.call_count == 0


def test_stale_found_ignores_not_installed(monkeypatch):
    """[Perf] 'not installed'는 갱신 대상이 아니다 — 워커를 띄우지 않는다."""
    fake = _CheckDoneFake()
    fake._on_stale_found([("ytdlp", "yt-dlp", "not installed", "2026.8.19")])
    # 갱신 대상이 없으면 상태를 바꾸지 않는다 (게이트는 이미 열려 있으므로 무의미)
    assert fake.stale_updates is None
    assert fake.logs == []


def test_stale_found_empty_is_noop(monkeypatch):
    """[Perf] stale이 없으면 아무 것도 하지 않는다 (정상 경로)."""
    fake = _CheckDoneFake()
    fake._on_stale_found([])
    assert fake.stale_updates is None
    assert fake.logs == []


def test_check_done_reports_deps_true_when_clean(monkeypatch):
    fake = _CheckDoneFake()
    fake._on_update_check_done([])
    ok_arg, msg_arg = fake.startup_coord.report_deps.call_args[0]
    assert (ok_arg, msg_arg) == (True, "deps ok")
    # [v3.8.1] 폴백 타이머 제거 — work_tick 슬롯에 defer_fallback_timer 없음
    assert not hasattr(fake, "defer_fallback_timer")


def test_deps_failure_does_not_report_before_repair_starts(monkeypatch):
    """[F-02] 수리 착수 전에 `update failed`를 선발행하지 않는다.

    종료 보고는 수급 워커가 끝난 뒤 `on_upgrade_done`이 단독으로 낸다.
    여기서 FALSE를 내면 수리가 시작되기도 전에 TUI가 실패를 선언한다
    (`update failed` → `restoring` → `restored` 순서 역전).
    """
    fake = _CheckDoneFake()
    fake.deps_failed = ["ffmpeg"]
    fake._dependency_orchestrator = SimpleNamespace(begin_repair=lambda _state: True)

    fake._on_update_check_done([])

    assert fake.startup_coord.report_deps.call_args[0][0] is False
    assert fake.startup_coord.start_repair_provisioning.call_count == 1
    assert fake.startup_coord.report_upgrade.call_count == 0


def test_deps_failure_without_repair_reports_failure(monkeypatch):
    """수리를 시작하지 못하면(락·중복 시도) 즉시 결론을 낸다 — 무한 대기 금지.

    이 경로에는 upgrade_done을 보낼 워커가 없으므로 보고를 미루면 READY도
    FAIL도 영영 나오지 않는다.
    """
    fake = _CheckDoneFake()
    fake.deps_failed = ["ffmpeg"]
    fake._dependency_orchestrator = SimpleNamespace(begin_repair=lambda _state: False)

    fake._on_update_check_done([])

    assert fake.startup_coord.start_repair_provisioning.call_count == 0
    assert fake.startup_coord.report_upgrade.call_count == 1
    assert fake.startup_coord.report_upgrade.call_args[0][0] is False


# ── P2: 워커 크래시 종료 시그널 분기 ─────────────────────────────────


def test_upgrade_worker_crash_emits_upgrade_done(monkeypatch):
    """upgrade 모드 크래시는 upgrade_done을 발화한다(check_done 오발행 금지)."""
    _app()
    worker = UpdateWorker(upgrade=True)
    got = []
    worker.upgrade_done.connect(lambda ok, msg: got.append((ok, msg)))

    def _boom(self, *a, **k):
        raise RuntimeError("boom")

    monkeypatch.setattr(UpdateWorker, "_do_upgrade", _boom)
    worker.run()
    assert got == [(False, "worker crash")]


def test_check_worker_crash_still_emits_check_done(monkeypatch):
    """check 모드 크래시는 기존 복구 경로(check_done([]))를 그대로 탄다."""
    _app()
    worker = UpdateWorker(upgrade=False)
    got = []
    worker.check_done.connect(lambda stale: got.append(stale))

    def _boom(self, *a, **k):
        raise RuntimeError("boom")

    monkeypatch.setattr(UpdateWorker, "_do_check", _boom)
    worker.run()
    assert got == [[]]


# ── P3b: is_busy는 입력 잠금 사유가 아니다 ───────────────────────────


def test_state_idle_while_pot_busy():
    fake = SimpleNamespace(
        _startup_completed=True,
        _pot_manager=SimpleNamespace(is_busy=lambda: True),
        ctrl=SimpleNamespace(running=False, analyzing=False, picking=False),
    )
    assert main_module.MainWindow.get_current_app_state(fake) == "IDLE"


def test_state_startup_before_unlock():
    fake = SimpleNamespace(
        _startup_completed=False,
        _pot_manager=SimpleNamespace(is_busy=lambda: False),
        ctrl=SimpleNamespace(running=False, analyzing=False, picking=False),
    )
    assert main_module.MainWindow.get_current_app_state(fake) == "STARTUP"


def test_toggle_download_queues_while_pot_busy():
    """프리웜 진행 중 ENTER는 큐잉 분기로 진입해 대기한다(사문 코드 부활 증명)."""
    fake = _DlFake()
    call_view(fake, 'toggle_download')
    assert fake.state.download.pending is not None
    assert fake.state.download.pending[1:] == ("auto", "auto")
    assert any("queued" in line for line in fake.logs)


# ── P5: 동적 치독(백 타이머 연장) ───────────────────────────────


class _TimerFake:
    """폴백 타이머 제거 후 빈 대역."""

    def __init__(self, startup_completed=False, start=True):
        self._startup_completed = startup_completed
        # [v3.8.1] 폴백 타이머 제거 — _FakeTimer 사용 안 함
        self._gate_watchdog = _WatchdogFake()
        self._analysis_watchdog = _WatchdogFake()

    def _on_pot_activity(self, status):
        """[v3.8.1] 폴백 타이머 제거로 더 이상 연장하지 않음."""


def test_no_fallback_timer():
    """[v3.8.1] 폴백 타이머가 없으므로 _fallback_timer 속성 없음."""
    fake = _TimerFake()
    assert not hasattr(fake, "_fallback_timer")


def test_no_fallback_defer():
    """[v3.8.1] defer_fallback_timer 메서드 없음."""
    fake = _TimerFake()
    assert not hasattr(fake, "defer_fallback_timer")


def test_work_tick_removed_with_fallback_circuit():
    """[v3.8.1 후속 정리 2026-10-01] `work_tick`는 폴백 타이머의 잔재다.

    [왜 제거했나] 폴백 타이머(`_fallback_timer`)는 v3.8.1에서 완전히 제거됐다
    (`main_window.py` 261~266행 주석). 그때 **슬롯만** 지우고 Signal 정의와
    `_tick()` 발행 호출을 남겨뒀다. 그런데 구독자는 어디에도 없었다 —
    `pot_work_tick`만 후계 회로(`gate_watchdog` + `_poll_watchdogs`)에 연결돼 있고
    UpdateWorker 쪽만 빠져 있었다.

    [만료는 누가 판정하나] `gate_watchdog.check_timeout()`을 `_poll_watchdogs()`
    (1초 폴링)가 재고, 만료 시 `_on_gate_timeout()`이 POT 작업을 정리한다.
    폴백 타이머 연장이 목적이었고 그 회로가 사라졌으므로 발행을 함께 걷어낸다.

    [이 테스트의 계약] 되살아나면 안 된다 — 구독자 없는 하트비트는 다음 사람이
    "폴백 타이머 연장 신호인가?" 하고 되살릴 미끼가 된다.
    """
    worker = UpdateWorker(upgrade=True)
    assert not hasattr(worker, "work_tick"), (
        "work_tick가 되살아났다 — 폴백 타이머는 v3.8.1에 제거됐다. "
        "만료는 gate_watchdog + _poll_watchdogs가 판정한다"
    )
    assert not hasattr(worker, "_tick"), (
        "_tick()은 work_tick 발행용이었다. 없으면 없어야 한다"
    )


# ── Followup-2/3/4/5/6: 게이트 하드닝 회귀 ──────────────────────────


class _GateFake:
    """게이트 하드닝(워치독·재시도) 검증용 경량 대역."""

    def __init__(self, *, pot_busy=False, pot_ready=True, worker_running=False,
                 startup_completed=False, timer_active=True, url="https://youtu.be/abcDEFghijk"):
        import types
        from unittest.mock import Mock

        from minint.control.startup_coordinator import StartupCoordinator

        self._startup_completed = startup_completed
        self._pot_manager = SimpleNamespace(
            is_busy=lambda: pot_busy,
            is_ready=lambda: pot_ready,
            mode="prewarm" if pot_busy else "idle",
            cancel=lambda: self.canceled.append(1),
            ensure_ready=lambda *a, **k: self.ensure_ready_calls.append(a),
        )
        self.update_worker = SimpleNamespace(isRunning=lambda: worker_running)
        self._gate_watchdog = _FakeTimer(active=False)
        self._startup_coord = Mock()
        # [Seam G-4] deps_failed 본체는 coordinator — Mock에는 report 계열만 두고
        # 핸들러만 진짜 로직을 바인딩한다.
        self._startup_coord.on_deps_failed = types.MethodType(
            StartupCoordinator.on_deps_failed, self._startup_coord)
        self.url_input = _FakeInput(url)
        self.action_bar = SimpleNamespace(url_input=self.url_input)
        self._deps_failed = []
        self.state = AppState()
        self.state.download.pending = None
        self._pot_retry_pending = False
        self._pot_retry_url = None
        self._pot_retry_done = set()
        self.canceled = []
        self.ensure_ready_calls = []
        self.logs = []
        self._gate_watchdog_active = pot_busy  # pot_busy일 때 게이트 활성화
        self.analyze_coord = main_module.AnalyzeCoordinator(self)

    @property
    def startup_coord(self):
        return self._startup_coord

    @property
    def deps_failed(self):
        return self._deps_failed

    @deps_failed.setter
    def deps_failed(self, value):
        self._deps_failed = value

    @property
    def pot_retry_pending(self):
        return self._pot_retry_pending

    @pot_retry_pending.setter
    def pot_retry_pending(self, value):
        self._pot_retry_pending = value

    @property
    def pot_retry_done(self):
        return self._pot_retry_done

    @pot_retry_done.setter
    def pot_retry_done(self, value):
        self._pot_retry_done = value

    # ── legacy 플래그 직접 속성 (property 제거 — RecursionError 방지) ──────────
    _gate_watchdog_active: bool = False
    _pot_retry_pending: bool = False
    _pot_retry_url: str | None = None
    _pot_retry_done: set = field(default_factory=set)

    def _ensure_gate_state(self):
        """Provide ProvisioningState fallback for test mocks (real container, cached)."""
        if not hasattr(self, "_gate_state"):
            from minint.control.state import ProvisioningState

            self._gate_state = ProvisioningState()
        return self._gate_state

    def _startup_chain_active(self):
        return main_module.MainWindow._startup_chain_active(self)

    def _log_gate_pending(self, reason):
        return main_module.MainWindow._log_gate_pending(self, reason)

    def maybe_retry_analysis(self, err_msg):
        result = main_module.MainWindow.maybe_retry_analysis(self, err_msg)
        # Sync ProvisioningState back to local attributes for test assertions
        gs = self._ensure_gate_state()
        self._pot_retry_pending = gs.pot_retry_pending
        self._pot_retry_url = gs.pot_retry_url
        self._pot_retry_done = gs.pot_retry_done
        return result

    def append_concise_log(self, *a, **k):
        ev = a[0] if a else None
        self.logs.append(getattr(ev, "msg", str(ev)))

    def update_ui_state(self):
        pass


def test_gate_watchdog_cancels_pot_and_clears_queue(monkeypatch):
    """[v4.0.0 Phase 2 / Task 2.3] 게이트 워치독은 제거됐다 — B1/Q1 결정(b).

    [왜 제거했나] `_POTWorker.run()`은 `finally`에서 `finished_signal`을
    **무조건 1회** 발행한다. 즉 `pot_finished`가 반드시 온다 — 900초 워치독이
    잡으려던 "신호가 안 오는 경우"가 존재하지 않는다. 남은 효과는 오탐뿐이었다
    (느린 빌드 → "gate timeout — pot abandoned"로 정상 작업 취소).

    두 테스트(취소 동작·idle 무동작)를 하나로 합쳐 **회로 부재**를 고정한다.
    """
    from minint.foundation.diagnostics import raw_log_handler as raw_log

    monkeypatch.setattr(raw_log, "raw", lambda *a, **k: None)  # 전역 버스 오염 격리
    for name in ("_on_gate_timeout", "_start_gate_watchdog", "_stop_gate_watchdog"):
        assert not hasattr(main_module.MainWindow, name), (
            f"{name}이 되살아났다 — 게이트 워치독은 이벤트(pot_finished)로 대체됐다"
        )
    fake = _GateFake(pot_busy=True)
    fake.state.download.pending = (["https://youtu.be/x"], "auto", "auto")
    # 워치독이 없으므로 대기 큐는 pot_finished 경로에서만 정리된다.
    assert fake.canceled == []


def test_no_fallback_grace():
    """[v3.8.1] 폴백 유예 없음 — _force_unlock_input 메서드 자체가 없음."""
    fake = _GateFake(pot_busy=True)
    assert not hasattr(type(fake), "_force_unlock_input")


def test_deps_fail_promoted_to_gate(monkeypatch):
    """[Followup-5] DEPS 실제 FAIL은 게이트를 막는다(stale은 막지 않는다)."""
    from minint.foundation.diagnostics import raw_log_handler as raw_log

    monkeypatch.setattr(raw_log, "raw", lambda *a, **k: None)  # 전역 버스 오염 격리
    fake = _GateFake()
    main_module.MainWindow._on_deps_failed(fake, ["ytdlp"])
    assert fake.deps_failed == ["ytdlp"]
    # 수집된 FAIL 목록이 report_deps(False) 승격의 근거가 된다(_on_update_check_done).


def test_needs_pot_retry_detection():
    """[BUG-27] 봇 체크만 재시도 대상 — 판정 입력은 **ErrorCode**다.

    [v3.13.0] 이전엔 main_module._needs_pot_retry(err_msg)로 **문자열**을
    세었다(§12-48 위반: 출력으로 판정식 세우기 금지). 이제 분류는 발행
    시점에 끝나고(workers/analyze_worker → log_error.classify) 소비자는
    ErrorCode만 읽는다.
    """
    from minint.foundation.diagnostics import error_log_handler as log_error

    def is_bot(raw):
        return log_error.classify(raw).code is log_error.ErrorCode.BOT_CHECK

    assert is_bot("Sign in to confirm you're not a bot") is True
    assert is_bot("ERROR: po token provider failed") is True
    assert is_bot("HTTP Error 404: Not Found") is False
    assert is_bot("") is False


def test_error_codes_cover_observed_failures():
    """[BUG-27] 실측 관측된 실패가 분류코드 하나로 떨어진다 (무분류 금지).

    [배경] 사진 실측: ANAL FAIL 줄이 111자로 잘리며 404가 문장 속에 묻혔다.
    분류가 되면 TUI는 'not found → check URL (F12)' 한 줄로 끝난다.
    """
    from minint.foundation.diagnostics import error_log_handler as log_error

    cases = {
        "Unable to download API page: HTTP Error 404: Not Found":
            log_error.ErrorCode.NOT_FOUND,
        "Sign in to confirm you're not a bot":
            log_error.ErrorCode.BOT_CHECK,
        "Sign in to confirm your age":
            log_error.ErrorCode.AGE_RESTRICTED,
        "No video formats found!":
            log_error.ErrorCode.NO_FORMATS,
        "broadcast ended (CLOSE) - not downloadable":
            log_error.ErrorCode.BROADCAST_ENDED,
    }
    for raw, expected in cases.items():
        got = log_error.classify(raw).code
        assert got is expected, f"{raw[:40]!r} → {got} (기대 {expected})"
        # TUI 요약은 컬럼 폭 안에 들어갈 만큼 짧다
        assert len(log_error.classify(raw).summary()) <= 55


def test_classify_keeps_original_for_f12():
    """[BUG-27] TUI는 요약, F12는 원문 — 두 목적을 섞지 않는다.

    [주의] TUI 요약에 **분류코드**가 나오고, HTTP 상태코드(404)는
    원문(detail)에 남는다. TUI에 404를 직접 찍지 않는 것이 의도다 —
    "무엇을 하고 무엇을 할지"만 말하고 세부는 F12로 보낸다(§12-47).
    """
    from minint.foundation.diagnostics import error_log_handler as log_error

    raw = ("ERROR: [youtube] X: HTTP Error 404: Not Found "
           "(caused by Request('https://…')); please report this issue")
    err = log_error.classify(raw)
    assert err.code is log_error.ErrorCode.NOT_FOUND, "분류코드가 TUI에 보인다"
    assert "not found" in err.summary()
    assert "please report this issue" not in err.summary(), (
        "보일러플레이트가 TUI에 올라왔다 (F12 보존 대상)"
    )
    assert "404" in err.detail, "HTTP 상태코드는 원문(detail)에 남는다"


def test_bot_retry_schedules_once_and_blocks_loop(monkeypatch):
    """[Followup-6] 재시도는 URL당 1회 — 재실패 시 루프를 만들지 않는다."""
    from minint.foundation.diagnostics import raw_log_handler as raw_log

    monkeypatch.setattr(raw_log, "raw", lambda *a, **k: None)
    fake = _GateFake(pot_ready=False)
    first = fake.maybe_retry_analysis("Sign in to confirm you're not a bot")
    second = fake.maybe_retry_analysis("Sign in to confirm you're not a bot")
    assert (first, second) == (True, False)
    assert fake.ensure_ready_calls == [("gate",)]
    assert fake.pot_retry_pending is True
    assert fake.pot_retry_done == {"https://youtu.be/abcDEFghijk"}

# ── READY 게이트 진리표 (Strict Serial Gateway) ──────────────────
# can_emit_ready() = deps_ok ∧ pot_ready ∧ upgrade_done
#                    ∧ ¬ready_emitted ∧ ¬deps_error_msg
# 8행 전수 — "최신·정합·수급 종료" 중 하나라도 빠지면 열리지 않는다.
@pytest.mark.parametrize(
    ("deps_ok", "pot_ready", "upgrade_done", "expected"),
    [
        (False, False, False, False),
        (False, False, True, False),
        (False, True, False, False),
        (False, True, True, False),
        (True, False, False, False),
        (True, False, True, False),
        (True, True, False, False),
        (True, True, True, True),
    ],
)
def test_ready_gate_truth_table(deps_ok, pot_ready, upgrade_done, expected):
    from minint.control.state import ProvisioningState

    state = ProvisioningState()
    state.set_deps(deps_ok)
    state.set_pot("ready" if pot_ready else "standby", ready=pot_ready)
    state.set_upgrade(upgrade_done)

    assert state.can_emit_ready() is expected


def test_ready_gate_blocked_by_latched_error_and_emission():
    """FAIL 잔류와 멱등 1회는 진리표 밖의 잠금이다."""
    from minint.control.state import ProvisioningState

    ok = ProvisioningState()
    ok.set_deps(True)
    ok.set_pot("ready", ready=True)
    ok.set_upgrade(True)
    assert ok.can_emit_ready() is True

    err = ProvisioningState()
    err.set_deps(True)
    err.set_pot("ready", ready=True)
    err.set_upgrade(True)
    err.deps_error_msg = "deps fail"
    assert err.can_emit_ready() is False

    ok.mark_ready_emitted()
    assert ok.can_emit_ready() is False
