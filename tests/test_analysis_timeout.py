"""분석 타임아웃 계약 — 뷰 단독 소유, 워커는 무페이로드 하트비트만.

[배경] 종전에는 워커가 자기 `LivenessWatchdog`을 만들고 아무도 검사하지 않았으며
(`ANALYSIS_TIMEOUT_SEC` 미import + 죽은 `_timeout_timer.stop()` + 미연결
`_on_analysis_timeout`), 뷰의 워치독은 리셋·하트비트가 없어 앱 시작 45초 뒤부터
매초 "analysis timeout" 로그를 흘렸다.

[계약]
1. 워커는 `activity`(무페이로드)만 발행한다 — §5-21.
2. Controller는 워커 `activity`를 EventBus(`AnalyzeActivity`)로 포워딩하고,
   유기 시 연결을 끊는다 (X-BUS-2 — Qt 릴레이 경유 없음).
3. 뷰가 리셋·판정·복구를 단독 수행한다: `_on_analysis_timeout()`은
   워커 유기 + FAIL 1줄 마감, 강제 terminate 금지.
4. 분석 시작 때만 감시를 활성화하고 성공·실패·취소·만료 시 해제한다.
   비활성 감시는 폴링에서 만료를 재판정하지 않는다.

"""
from types import SimpleNamespace

from PySide6.QtCore import QObject, Signal

import minint.control.controller as controller_module
import minint.ui.main_window as main_module
from minint.control.controller import MediaController
from minint.control.state import AppState
from minint.foundation.diagnostics import log_emitter_service as log_emitter
from tests.support import call_view


class _StubAnalyzer(QObject):
    """AnalyzeWorker 대역 — 실제 시그널만 제공하고 스레드는 시작하지 않는다."""

    result_ready = Signal(dict)
    # [v3.13.0 BUG-27] 프로덕션 AnalyzeWorker와 동일한 시그니처.
    #   분류된 오류 사건(log_error.AnalysisError)을 실는다(str 아님).
    error_occurred = Signal(object)
    activity = Signal()
    heal_started = Signal(str)
    heal_finished = Signal()
    finished = Signal()

    def __init__(self, *args, **kwargs):
        super().__init__()
        self.args = args
        self.started = 0
        self._running = True

    def start(self):
        self.started += 1

    def isRunning(self):
        return self._running


class _FakeInput:
    def __init__(self, text=""):
        self._text = text

    def text(self):
        return self._text

    def setText(self, text):
        self._text = text


class _TimeoutFake:
    """`_on_analysis_timeout`만 실제 구현으로 바인딩한 대역."""

    def __init__(self, analyzing=True):
        from minint.ui.pick_controller import PickController

        self._pick_ctrl = PickController(self)
        self.state = AppState()
        self.abandoned = 0
        self.logs = []
        self.ui_updates = 0
        self._state = SimpleNamespace(analyzing=analyzing, picking=True)
        ctrl = SimpleNamespace(
            analyzing=analyzing,
            abandon_analysis=self._abandon,
            state=self._state,
            _set_picking=lambda v: setattr(self._state, "picking", v),
        )
        self.ctrl = ctrl
        self.url_input = _FakeInput("https://youtu.be/abcDEFghijk")
        self._analysis_watchdog_active = analyzing
        self.analyze_coord = main_module.AnalyzeCoordinator(self)

    def _abandon(self):
        self.abandoned += 1
        self._state.analyzing = False

    def _clear_pick_key_handler(self):
        call_view(self, '_clear_pick_key_handler')

    def update_ui_state(self):
        self.ui_updates += 1

    def append_concise_log(self, *args, **kwargs):
        event = args[0] if args else None
        self.logs.append(getattr(event, "msg", str(event)))

    def _platform_of_url(self):
        return "YT"

    def _get_gate_state(self):
        return self._ensure_gate_state()

    def _ensure_gate_state(self):
        from minint.control.state import ProvisioningState

        gs = getattr(self, "_gate_state", None)
        if gs is None:
            gs = self._gate_state = ProvisioningState()
        wd = getattr(self, "_analysis_watchdog", None)
        if wd is not None:
            gs.analysis_watchdog = wd
        return gs

    def _disarm_analysis_watchdog(self):
        self._analysis_watchdog_active = False
        return main_module.MainWindow._disarm_analysis_watchdog(self)

    def _on_analysis_timeout(self):
        return main_module.MainWindow._on_analysis_timeout(self)


# ── 1~2: 워커/컨트롤러 계약 ───────────────────────────────────────────


def test_controller_forwards_worker_activity(monkeypatch):
    """워커 activity → EventBus AnalyzeActivity 포워딩 (Qt 릴레이 경유 없음)."""
    from minint.core import event_bus

    monkeypatch.setattr(controller_module, "AnalyzeWorker", _StubAnalyzer)
    from minint.control.state import AppState

    ctrl = MediaController(SimpleNamespace(), AppState())
    ctrl.spawn_analyzer("https://youtu.be/abcDEFghijk", {})

    assert ctrl.worker_analyze.started == 1
    emitted = []
    real_emit = event_bus.get_bus().emit
    try:
        event_bus.get_bus().emit = emitted.append
        ctrl.worker_analyze.activity.emit()
    finally:
        event_bus.get_bus().emit = real_emit
    assert [type(e) for e in emitted] == [event_bus.AnalyzeActivity]


def test_abandon_analysis_disconnects_activity(monkeypatch):
    """유기된 워커의 늦은 하트비트가 버스로 새 이벤트를 못 만든다.

    종전 테스트는 이름과 달리 단언이 `worker is None`/`analyzing is False`뿐이라
    **연결 해제 자체를 검증하지 않았다**. 여기서는 하트비트 차단까지 본다.
    """
    from minint.core import event_bus

    monkeypatch.setattr(controller_module, "AnalyzeWorker", _StubAnalyzer)
    from minint.control.state import AppState

    ctrl = MediaController(SimpleNamespace(), AppState())
    ctrl.spawn_analyzer("https://youtu.be/abcDEFghijk", {})
    worker = ctrl.worker_analyze

    emitted = []
    real_emit = event_bus.get_bus().emit
    try:
        event_bus.get_bus().emit = emitted.append
        worker.activity.emit()
        assert len(emitted) == 1, "기동 중 하트비트는 버스로 실려야 한다"

        ctrl.abandon_analysis()
        worker.activity.emit()
    finally:
        event_bus.get_bus().emit = real_emit

    assert len(emitted) == 1, "유기 후 하트비트가 버스에 새 이벤트를 만들었다"
    assert ctrl.worker_analyze is None
    assert ctrl.analyzing is False
    # 좀비 워커 패턴 제거: worker는 정상 종료됨
    assert not hasattr(ctrl, "_zombie_workers") or ctrl._zombie_workers == []


# ── 3~4: 뷰 복구 계약 ────────────────────────────────────────────────


def test_view_timeout_recovers_and_logs_once():
    fake = _TimeoutFake(analyzing=True)
    fake._on_analysis_timeout()

    assert fake.abandoned == 1
    assert fake.ui_updates == 1
    assert len(fake.logs) == 1, fake.logs
    assert "analysis timeout" in fake.logs[0]
    assert fake._analysis_watchdog_active is False  # 만료 1회 판정 뒤 해제


def test_view_timeout_noop_when_not_analyzing():
    fake = _TimeoutFake(analyzing=False)
    fake._on_analysis_timeout()

    assert fake.abandoned == 0
    assert fake.logs == []
    assert fake.ui_updates == 0
    assert fake._analysis_watchdog_active is False  # 재판정 루프 차단


# ── 6: 무장/해제 계약 — 게이트·폴백과 동일 (만료의 영속 재판정 금지) ──


def test_poll_skips_disarmed_expired_watchdog():
    """마감된 분석의 만료는 폴링에서 재판정되지 않는다."""
    fake = _PollFake()
    fake._analysis_watchdog_active = False
    fake._poll_watchdogs()
    assert fake.timeout_calls == 0


class _ArmFake:
    """스폰 3곳의 무장 계약 검증용 대역."""

    def __init__(self):
        from minint.ui.pick_controller import PickController

        self._pick_ctrl = PickController(self)
        self.state = AppState()
        self.resets = []
        self.spawns = []
        self.cfg = {}
        self.url_input = _FakeInput("https://youtu.be/abcDEFghijk")
        self.action_bar = SimpleNamespace(url_input=self.url_input)
        self.ctrl = SimpleNamespace(
            spawn_analyzer=lambda *a, **k: self.spawns.append(a),
            _set_picking=lambda v: None,
            analyzing=True,
        )
        self.ctrl._set_analyzing = lambda v: setattr(self.ctrl, "analyzing", v)
        self.base_anim_url = ""
        self.state.analysis.pick_requested = False
        self.state.analysis.pick_targets = []
        self.state.analysis.seq = 0
        self.state.analysis.extracted_seq = 0
        # [Task 4-2] ProvisioningState 마이그레이션이 읽을 수 있도록
        # property shadow 없이 원본 watchdog 인스턴스 먼저 저장한다.
        class _W:
            def reset(inner):
                self.resets.append(1)
        # 인스턴스 dict에 Raw watchdog을 별도 키로 저장해
        # _ensure_gate_state의 __dict__ 마이그레이션이 읽을 수 있게 한다.
        self.__dict__["_analysis_watchdog_raw"] = _W()
        self._analysis_watchdog_active = False  # 직접 속성 — property 제거 (RecursionError 방지)
        # [작업 구분] 테스트용 플래그
        self._first_analysis_after_startup = True
        self.analyze_coord = main_module.AnalyzeCoordinator(self)

    def add_concise_task_separator(self):
        pass

    # ── legacy 플래그 직접 속성 (property 제거 — RecursionError 방지) ──────────
    _analysis_watchdog_active: bool = False

    def _ensure_gate_state(self):
        """Provide ProvisioningState fallback for test mocks — cached ProvisioningState."""
        from minint.control.state import ProvisioningState

        gs = getattr(self, "_gate_state", None)
        if gs is None:
            gs = self._gate_state = ProvisioningState(
                analysis_watchdog=getattr(self, "_analysis_watchdog", None),
            )
            gs.analysis_active = bool(getattr(self, "_analysis_watchdog_active", False))
            gs.pot_retry_pending = bool(getattr(self, "_pot_retry_pending", False))
            gs.pot_retry_url = getattr(self, "_pot_retry_url", None)
        elif getattr(self, "_analysis_watchdog", None) is not None:
            gs.analysis_watchdog = self._analysis_watchdog
        return gs

    @property
    def _analysis_watchdog(self):
        class _W:
            def reset(inner):
                self.resets.append(1)
        # 인스턴스 dict에 Raw watchdog을 별도 키로 저장해
        # _ensure_gate_state의 __dict__ 마이그레이션이 읽을 수 있게 한다.
        raw = self.__dict__.setdefault(
            "_analysis_watchdog_raw",
            _W(),
        )
        return raw

    def _preflight_deps_check(self) -> bool:
        """테스트용 — 항상 True 반환하여 deps 체크 통과."""
        return True

    def _is_url_analyzed(self, url=None):
        return main_module.MainWindow._is_url_analyzed(self, url)

    def _arm_analysis_watchdog(self):
        main_module.MainWindow._arm_analysis_watchdog(self)
        self._analysis_watchdog_active = True

    def _disarm_analysis_watchdog(self):
        main_module.MainWindow._disarm_analysis_watchdog(self)
        self._analysis_watchdog_active = False

    def _is_stale_analyze_signal(self):
        return main_module.MainWindow._is_stale_analyze_signal(self)

    def _start_pick_flow(self, url):
        return call_view(self, '_start_pick_flow', url)

    def _close_pick(self):
        return call_view(self, '_close_pick')

    def _clear_pick_key_handler(self):
        return call_view(self, '_clear_pick_key_handler')

    def _run_pending_retry(self):
        return main_module.MainWindow._run_pending_retry(self)

    def append_concise_log(self, *a, **k):
        pass

    def update_ui_state(self):
        pass

    def _platform_of_url(self, url: str | None = None) -> str:
        return main_module.MainWindow._platform_of_url(self, url)


def test_spawn_sites_arm_analysis_watchdog():
    """분석 스폰 3곳은 모두 워치독을 명시적으로 무장한다."""
    fake = _ArmFake()
    fake._discard_analysis_result = lambda: None
    main_module.MainWindow.run_analysis(fake)
    assert fake.resets == [1]
    assert fake._analysis_watchdog_active is True
    assert len(fake.spawns) == 1

    fake = _ArmFake()
    call_view(fake, '_start_pick_flow', 'https://youtu.be/abcDEFghijk')
    assert fake.resets == [1]
    assert fake._analysis_watchdog_active is True

    fake = _ArmFake()
    fake._pot_retry_url = "https://youtu.be/abcDEFghijk"
    fake._pot_retry_pending = True
    fake._run_pending_retry()
    assert fake.resets == [1]
    assert fake._analysis_watchdog_active is True


def test_run_analysis_spawns_once():
    """Enter 확정 진입은 분석 워커를 정확히 한 번 스폰한다."""
    fake = _ArmFake()
    fake._discard_analysis_result = lambda: None
    main_module.MainWindow.run_analysis(fake)
    assert len(fake.spawns) == 1


def test_guidance_errors_skip_card_and_popup():
    """안내 전용 오류(LL/WL/사적 플리) — 카드 없이 TUI 1줄, 팝업 없음."""
    from minint.foundation.diagnostics import error_log_handler as log_error

    def check(url, code, want_summary, want_f12):
        # 케이스 본문을 함수로 분리한다 — 루프 안에서 lambda를 정의하면
        # 지연 호출 시 마지막 반복의 지역변수를 잡는다 (B023).
        fake = _ArmFake()
        fake.url_input = _FakeInput(url)
        fake.action_bar = SimpleNamespace(url_input=fake.url_input)
        fake.ctrl._set_analyzing(True)
        removed, cleared, appended = [], [], []
        f12 = []
        fake.console = SimpleNamespace(
            clear_status_line=lambda: cleared.append(1),
            remove_component=lambda *a, **k: True,
        )
        task = SimpleNamespace(url=url, task_id="t1", state="analyzing")
        fake.task_manager = SimpleNamespace(
            list_tasks=lambda: [task],
            remove_task=lambda tid: removed.append(tid),
        )
        fake._close_pick = lambda: cleared.append("pick")
        fake.stop_analysis_anim = lambda ok=True: cleared.append(("anim", ok))
        fake.update_ui_state = lambda: cleared.append("ui")
        fake.append_concise_log = lambda ev, *a, **k: appended.append(ev)
        _orig_raw = main_module.raw_log.raw
        main_module.raw_log.raw = lambda *a, **k: f12.append((a, k))
        try:
            main_module.MainWindow.on_analyze_error(
                fake, log_error.AnalysisError(code, "yt-dlp source" if want_f12 else ""))
        finally:
            main_module.raw_log.raw = _orig_raw
        assert removed == ["t1"], url  # 흔적 회수 — FAILED 카드 없음
        assert len(appended) == 1 and appended[0].msg == want_summary, url
        assert appended[0].is_continuation is False, url  # 독립 블록 — 브랜드 직접
        assert f12 != [] if want_f12 else f12 == [], url

    for url, code, want_summary, want_f12 in [
        ("https://www.youtube.com/watch?v=k0ZyU1IFArU&list=LL",
         log_error.ErrorCode.LIKED_LIST,
         '"Liked videos" are not supported', False),
        ("https://www.youtube.com/playlist?list=WL",
         log_error.ErrorCode.WATCH_LATER,
         '"Watch later" are not supported', False),
        ("https://www.youtube.com/playlist?list=PLPRIVATE123",
         log_error.ErrorCode.PRIVATE_PLAYLIST,
         "private/unknown playlist (set up account cookies)", True),
        ("https://www.youtube.com/playlist?list=PLCIcKfHs",
         log_error.ErrorCode.NOT_FOUND,
         "not found (check URL (F12))", True),
        ("https://www.youtube.com/watch?v=ZYXWVUTSRQP",
         log_error.ErrorCode.ANALYSIS_FAILED,
         "analysis failed (check logs (F12))", True),
        ("https://www.youtube.com/watch?v=ABCDEFghijk",
         log_error.ErrorCode.AGE_RESTRICTED,
         "age restricted (set up account cookies)", True),
        ("https://www.youtube.com/watch?v=ABCDEFghijk",
         log_error.ErrorCode.AUTH_EXPIRED,
         "auth expired (set up account cookies)", True),
    ]:
        check(url, code, want_summary, want_f12)


class _EndFake:
    """분석 마감(성공/실패) 경로의 해제 계약 검증용 대역."""

    def __init__(self):
        ctrl = SimpleNamespace(analyzing=True, running=False, picking=False)
        ctrl._set_analyzing = lambda v: setattr(ctrl, "analyzing", v)
        ctrl._set_picking = lambda v: setattr(ctrl, "picking", v)
        self.ctrl = ctrl
        self.url_input = _FakeInput("https://youtu.be/abcDEFghijk")
        self.state = AppState()
        self.state.analysis.extracted = {"info": None, "variants": []}
        self.state.analysis.pick_requested = False
        self._analysis_watchdog_active = True
        self._pot_retry_pending = False
        self._pot_retry_url = None
        self._pot_retry_done = set()
        self.analyze_coord = main_module.AnalyzeCoordinator(self)

    def _disarm_analysis_watchdog(self):
        self._analysis_watchdog_active = False
        return main_module.MainWindow._disarm_analysis_watchdog(self)

    def _is_stale_analyze_signal(self) -> bool:
        """유령 분석 결과 판별 — 지운 뒤 \"stream analyzed\"가 한 번 더 뜨는 버그 차단."""
        if not self.ctrl.analyzing:
            return True
        return not bool(self.url_input.text().strip())

    def stop_analysis_anim(self, ok=True):
        pass

    def update_ui_state(self):
        pass

    def append_concise_log(self, *a, **k):
        pass

    def _ensure_pot_for_info(self, info):
        pass

    def _ensure_gate_state(self):
        """Provide ProvisioningState fallback for test mocks (real container)."""
        from minint.control.state import ProvisioningState

        gs = ProvisioningState()
        gs.pot_retry_pending = bool(self._pot_retry_pending)
        gs.pot_retry_url = self._pot_retry_url
        gs.pot_retry_done = set(self._pot_retry_done)
        return gs

    def _maybe_retry_analysis(self, err_msg):
        return False

    def on_analyze_success(self, data):
        """성공 시 분석 워치독 해제."""
        if self._is_stale_analyze_signal():
            return
        self._disarm_analysis_watchdog()
        self.ctrl._set_analyzing(False)
        self.state.analysis.extracted = data
        self._ensure_pot_for_info(data.get("info"))
        if data.get("is_playlist"):
            self.stop_analysis_anim()
            self.update_ui_state()
            return
        if getattr(self.state.analysis, "pick_requested", False):
            self.state.analysis.pick_requested = False
            call_view(self, '_show_pick_menu', data)
            self.update_ui_state()
            return
        self.stop_analysis_anim()
        self.update_ui_state()

    def on_analyze_error(self, err_msg):
        if self._is_stale_analyze_signal():
            return
        self._disarm_analysis_watchdog()
        self.ctrl._set_analyzing(False)
        self.state.analysis.extracted = {"info": None, "variants": []}
        pick_pending = getattr(self.state.analysis, "pick_requested", False)
        self.state.analysis.pick_requested = False
        if pick_pending:
            self.ctrl._set_picking(False)
        self.stop_analysis_anim(ok=False)
        self.update_ui_state()
        self.append_concise_log(
            log_emitter.emit_event("ANAL", "FAIL", "-", err_msg),
            True,
            True,
        )


def test_analysis_end_disarms_watchdog():
    """성공·실패 마감 모두 워치독을 해제한다."""
    fake = _EndFake()
    fake.on_analyze_success({"info": {}})
    assert fake._analysis_watchdog_active is False

    fake = _EndFake()
    fake.on_analyze_error("boom")
    assert fake._analysis_watchdog_active is False


# ── 5: 폴링 분기 ────────────────────────────────────────────────────


class _DeadWatchdog:
    def check_timeout(self):
        return False


class _ExpiredWatchdog:
    def check_timeout(self):
        return True


class _InactiveTimer:
    def isActive(self):
        return False


class _PollFake:
    """`_poll_watchdogs`만 실제 구현으로 바인딩한 대역."""

    def __init__(self):
        self._startup_completed = True
        self._analysis_watchdog = _ExpiredWatchdog()
        self._analysis_watchdog_active = True
        self.timeout_calls = 0
        self.analyze_coord = main_module.AnalyzeCoordinator(self)

    def _ensure_gate_state(self):
        """Provide ProvisioningState fallback for test mocks — cached ProvisioningState."""
        from minint.control.state import ProvisioningState

        gs = getattr(self, "_gate_state", None)
        if gs is None:
            gs = self._gate_state = ProvisioningState(
                analysis_watchdog=getattr(self, "_analysis_watchdog", None),
            )
            gs.analysis_active = bool(getattr(self, "_analysis_watchdog_active", False))
            gs.pot_retry_pending = bool(getattr(self, "_pot_retry_pending", False))
            gs.pot_retry_url = getattr(self, "_pot_retry_url", None)
        elif getattr(self, "_analysis_watchdog", None) is not None:
            gs.analysis_watchdog = self._analysis_watchdog
        return gs

    def _force_unlock_input(self):
        raise AssertionError("폴백이 잘못 발화")

    def append_concise_log(self, *a, **k):
        pass

    def _on_analysis_timeout(self):
        self.timeout_calls += 1

    def _poll_watchdogs(self):
        return main_module.MainWindow._poll_watchdogs(self)


def test_poll_dispatch_calls_analysis_timeout():
    """분석 워치독 만료가 복구 경로로 디스패치된다(로그만 남기던 회귀 차단)."""
    fake = _PollFake()
    fake._poll_watchdogs()
    assert fake.timeout_calls == 1


def test_timeout_polling_stops_until_next_analysis():
    """만료 복구는 1회이며 재분석은 이전 만료와 독립된 기한을 갖는다."""
    from unittest.mock import Mock

    from minint.infra.watchdog import ANALYSIS_TIMEOUT_SEC, LivenessWatchdog

    now = [0.0]
    fake = _TimeoutFake()
    fake._analysis_watchdog = LivenessWatchdog(
        ANALYSIS_TIMEOUT_SEC, clock=lambda: now[0]
    )
    fake._on_analysis_timeout = Mock(wraps=fake._on_analysis_timeout)
    main_module.MainWindow._arm_analysis_watchdog(fake)

    now[0] = ANALYSIS_TIMEOUT_SEC + 1
    main_module.MainWindow._poll_watchdogs(fake)
    for _ in range(5):
        now[0] += 100
        main_module.MainWindow._poll_watchdogs(fake)
    fake._on_analysis_timeout.assert_called_once()
    assert fake.abandoned == 1
    assert len(fake.logs) == 1

    fake.ctrl.analyzing = True
    main_module.MainWindow._arm_analysis_watchdog(fake)
    main_module.MainWindow._poll_watchdogs(fake)
    assert fake._on_analysis_timeout.call_count == 1
    now[0] += ANALYSIS_TIMEOUT_SEC + 1
    main_module.MainWindow._poll_watchdogs(fake)
    assert fake._on_analysis_timeout.call_count == 2
    assert fake.abandoned == 2


def test_finished_does_not_close_analyzing():
    """자연 종료는 참조만 해제 — analyzing 전이는 결과/에러 핸들러 몫.

    [X-BUS-2 회귀] finished가 버스 결과(브릿지 2홉)보다 항상 먼저 와서
    여기서 analyzing=False를 내리면 늦은 결과가 유령으로 폐기됐다
    ("analyzing..." 영구 정지). 상태는 결과 핸들러가 닫는다.
    """
    from minint.control.state import AppState

    ctrl = MediaController(SimpleNamespace(), AppState())
    ctrl._set_analyzing(True)
    ctrl.worker_analyze = SimpleNamespace()

    ctrl._on_analyzer_finished()

    assert ctrl.worker_analyze is None
    assert ctrl.analyzing is True


def test_late_bus_result_after_finished_is_processed(qapp):
    """finished가 먼저 와도 늦은 버스 결과는 처리된다 (race 재현).

    순서: analyzing True + URL 입력 → finished 선착(참조 해제) →
    버스 AnalyzeResult 후착 → ANAL OK 마감 + analyzing False.
    종전엔 후착 결과가 `_is_stale_analyze_signal`에 폐기됐다.
    """
    from unittest.mock import patch

    from minint.core.event_bus import AnalyzeResult

    with patch.object(main_module.MainWindow, "_start_update_check", lambda self: None):
        win = main_module.MainWindow()
        try:
            win.action_bar.url_input.setText("https://youtu.be/abcDEFghijk")
            # [stray 방지] 수동 구동 테스트라 디바운스 발화 금지 — 펌핑 중
            # 타이머가 `run_analysis`를 쏘면 진짜 네트워크 워커가 떠서
            # teardown abort + 늦은 버스 결과가 본 테스트를 오염시킨다.
            try:
                win.analyze_timer.stop()
            except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
                pass
            win.ctrl._set_analyzing(True)
            win.base_anim_url = ""  # run_analysis가 세팅하는 anim URL 대역
            # finished 선착 — 워커 참조 해제, analyzing은 유지돼야 한다.
            win.ctrl.worker_analyze = SimpleNamespace()
            win.ctrl._on_analyzer_finished()
            assert win.ctrl.analyzing is True

            # 버스 결과 후착 (재생목록 payload — 마감은 F12 감사로만 간다).
            # [v4.0.0 카드 단일화] 구 2줄 분석 카드는 TUI에 찍지 않는다.
            from minint.foundation.diagnostics import raw_log_handler as raw_mod

            got: list = []
            def _full_cb(ev, t=None):
                got.append(ev)
            raw_mod.subscribe_full(_full_cb)
            try:
                win._on_bus_analyze_result(AnalyzeResult(payload={
                    "is_playlist": True, "title": "pl",
                    "count": 3, "count_unit": "videos",
                    "v_list": [], "a_list": [],
                }))
                assert win.ctrl.analyzing is False
                assert win.state.analysis.extracted.get("title") == "pl"
                # 렌더는 비동기(raw 디스패처 + QueuedConnection) — F12 감사까지 폴링.
                import time

                from PySide6.QtTest import QTest

                win.show()
                deadline = time.monotonic() + 5.0
                while not any("pl" in str(getattr(e, "msg", "")) for e in got) and time.monotonic() < deadline:
                    QTest.qWait(100)
                    raw_mod.flush(timeout=2.0)
                assert any("pl" in str(getattr(e, "msg", "")) for e in got)
                # [배치 헤드] 목록 성공은 배치 카드로 표기된다 (침묵 금지).
                deadline = time.monotonic() + 5.0
                while "pl" not in "\n".join(win.console.text_lines()) and time.monotonic() < deadline:
                    QTest.qWait(100)
                    raw_mod.flush(timeout=2.0)
                assert "pl" in "\n".join(win.console.text_lines())
            finally:
                try:
                    raw_mod.unsubscribe_full(_full_cb)
                except Exception:  # noqa: BLE001, S110 — 구독 해제 실패 무시
                    pass
        finally:
            try:
                if getattr(win, "_pot_manager", None):
                    win._pot_manager.cancel()
            except Exception:  # noqa: BLE001, S110 — 정리 실패가 테스트를 막지 않음
                pass
            win.hide()
            win.deleteLater()


def test_extraction_lines_heartbeat_watchdog():
    """추출 로그 1줄 = heartbeat 1회 — 무출력 침묵만 만료된다."""
    from minint.workers.analyzer import _ActivityBridge

    beats = []
    bridge = _ActivityBridge(lambda: beats.append(1))
    bridge.debug("[youtube] Downloading webpage")
    bridge.info("[youtube] Downloading player 1234-abcd")
    bridge.warning("[youtube] age-restricted: some formats may be missing")
    bridge.error("[youtube] ERROR: sign in to confirm you're not a bot")
    assert len(beats) == 4


def test_silence_window_and_absolute_backstop():
    """45초는 무출력 침묵 한도, 900초는 heartbeat 무관 절대 상한."""
    from minint.infra.watchdog import (
        ANALYSIS_DEADLINE_SEC,
        ANALYSIS_TIMEOUT_SEC,
        LivenessWatchdog,
    )

    assert ANALYSIS_TIMEOUT_SEC == 45.0
    assert ANALYSIS_DEADLINE_SEC == 900.0
    now = [0.0]
    wd = LivenessWatchdog(
        ANALYSIS_TIMEOUT_SEC, clock=lambda: now[0],
        deadline_sec=ANALYSIS_DEADLINE_SEC,
    )
    # 살아있는 느림: 40초마다 출력이면 899초까지 만료 없음.
    for _ in range(22):
        now[0] += 40.0
        wd.heartbeat()
        assert wd.check_timeout() is False
    # 절대 상한: heartbeat와 무관하게 만료.
    now[0] = ANALYSIS_DEADLINE_SEC + 1
    assert wd.check_timeout() is True
    # 침묵 한도: 45초 무출력이면 절대 상한 전에도 만료.
    wd.reset()
    now[0] += ANALYSIS_TIMEOUT_SEC + 1
    assert wd.check_timeout() is True


def test_pilot_hook_gated_off_by_default(monkeypatch):
    """[S-2] prod 기본 미바인드 — env 없을 때 포트 안 연다."""
    import minint.entry as mw

    monkeypatch.delenv("MININT_ENABLE_PILOT", raising=False)
    assert mw._maybe_start_pilot(object()) is False


def test_pilot_hook_gated_on_with_env(monkeypatch):
    """[S-2] 세션 ON — env=1이면 기동 시도한다."""
    import minint.entry as mw

    monkeypatch.setenv("MININT_ENABLE_PILOT", "1")
    calls = []

    class _Hook:
        def __init__(self, win):
            calls.append(win)

    monkeypatch.setitem(__import__("sys").modules, "app_pilot_hook",
                        type("M", (), {"QtPilotHook": _Hook})())
    from types import SimpleNamespace

    win = SimpleNamespace()
    assert mw._maybe_start_pilot(win) is True
    assert calls == [win]
    assert win._pilot_hook is not None


def test_pilot_hook_has_no_eval():
    """[S-2b] eval 분기 삭제 — 선언형 액션만 남는다."""
    from tests.source_ast import call_names, name_ids, parse_path

    tree = parse_path("scripts/app_pilot_hook.py")
    assert "eval" not in call_names(tree)
    assert "eval" not in name_ids(tree)


def test_pilot_gate_frozen_closed(monkeypatch):
    """[S-2b] frozen에선 env=1이어도 미기동."""
    import minint.entry as _mw

    monkeypatch.setenv("MININT_ENABLE_PILOT", "1")
    monkeypatch.setattr(_mw.config, "is_frozen", lambda: True)
    assert _mw._maybe_start_pilot(object()) is False
