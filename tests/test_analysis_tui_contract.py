"""분석 TUI 계약 — 생기 틱 + 카드리스 보존 + 정규 링크 재시도 + 분석時 예열."""
import re

from minint.foundation.diagnostics.log_event import LogEvent


def _win(qapp):
    from unittest.mock import patch

    from minint.ui.main_window import MainWindow

    with patch.object(MainWindow, "_start_update_check", lambda self: None):
        w = MainWindow()
        if hasattr(w, "_pot_manager") and w._pot_manager:
            w._pot_manager.ensure_ready = lambda *a, **k: None
        return w


def _close_win(qapp, w):
    try:
        if hasattr(w, "_pot_manager") and w._pot_manager:
            w._pot_manager.cancel()
        w._on_destroyed_unsubscribe()
        w.hide()
        w.deleteLater()
    finally:
        qapp.processEvents()


def test_retry_uses_normalized_link(qapp):
    """재시도는 기존 정규화 링크로 — 입력 폼 드리프트 방지, 매칭 폴백 없음."""
    from types import SimpleNamespace

    import minint.ui.main_window as main_module
    from minint.control.gate_state import GateState
    from minint.foundation.diagnostics import error_log_handler as log_error

    raw = "https://www.youtube.com/watch?v=Rd78fHWs1j8&pp=xyz&si=abc"
    seen = {}

    class _Bar:
        def __init__(self):
            self._text = raw

        def setText(self, v):
            self._text = v
            seen["input"] = v

        def text(self):
            return self._text

    gs = GateState(None, None)
    fake = SimpleNamespace(
        action_bar=SimpleNamespace(url_input=_Bar()),
        _ensure_gate_state=lambda: gs,
        _pot_manager=SimpleNamespace(
            is_ready=lambda: False,
            ensure_ready=lambda *a, **k: seen.setdefault("gate", True)),
    )
    err = log_error.AnalysisError(log_error.ErrorCode.BOT_CHECK, "x")
    assert main_module.MainWindow._maybe_retry_analysis(fake, err) is True
    assert "pp=" not in gs.pot_retry_url and "si=" not in gs.pot_retry_url
    assert "v=Rd78fHWs1j8" in gs.pot_retry_url
    assert seen.get("gate") is True
    assert seen.get("input") == gs.pot_retry_url


def test_bot_check_cardless_still_prints(qapp):
    win = _win(qapp)
    try:
        win.action_bar.url_input.setText("https://www.youtube.com/watch?v=zzzz0000000")
        win.base_anim_url = "https://www.youtube.com/watch?v=zzzz0000000"
        qapp.processEvents()
        before = win.console.view.model().rowCount()
        win._render_concise(
            LogEvent(stage="DL", status="WARN", scope="YTDL",
                     msg="ANALYSIS ERROR: bot check - retry shortly (F12)",
                     is_continuation=True),
            False, False)
        qapp.processEvents()
        assert win.console.view.model().rowCount() > before
    finally:
        _close_win(qapp, win)


def test_elapsed_tick_updates_slot_only_while_analyzing(qapp):
    from minint.foundation.diagnostics import raw_log_handler as raw_mod

    win = _win(qapp)
    try:
        url = "https://www.youtube.com/watch?v=Rd78fHWs1j8"
        win._seed_analysis_status(url)
        win._arm_analysis_watchdog()
        win.ctrl._set_analyzing(True)
        qapp.processEvents()
        win._poll_watchdogs()
        raw_mod.flush(timeout=2.0)
        qapp.processEvents()
        text = "\n".join(win.console.text_lines())
        assert re.search(r"analyzing\.\.\. · \d+s", text), text[-200:]
        before = win.console.view.model().rowCount()
        win._poll_watchdogs()
        raw_mod.flush(timeout=2.0)
        qapp.processEvents()
        assert win.console.view.model().rowCount() == before
        win.ctrl._set_analyzing(False)
        win._poll_watchdogs()
        raw_mod.flush(timeout=2.0)
        qapp.processEvents()
        assert win.console.view.model().rowCount() == before
    finally:
        _close_win(qapp, win)


def test_tick_msg_shapes():
    """틱 조립식 — n/m 먼저, 경과초 나중, 빠진 토큰 생략."""
    from minint.foundation.diagnostics.log_emitter_service import analysis_tick_msg

    assert analysis_tick_msg(None, None, 1) == "analyzing... · 1s"
    assert analysis_tick_msg(0, 3, None) == "analyzing... · (0/3)"
    assert analysis_tick_msg(2, 3, 9) == "analyzing... · (2/3) · 9s"


def test_poll_coexists_nm_with_secs(qapp):
    """폴링 틱이 보관된 (n/m)과 경과초를 한 줄에 공존 조립한다."""
    from minint.foundation.diagnostics import raw_log_handler as raw_mod

    win = _win(qapp)
    try:
        url = "https://www.youtube.com/watch?v=Rd78fHWs1j8"
        win._seed_analysis_status(url)
        win._arm_analysis_watchdog()
        win.ctrl._set_analyzing(True)
        qapp.processEvents()
        # enrich 구조 틱 도착 (문자열 파싱 없이 필드로 보관).
        win._render_concise(
            LogEvent(stage="ANAL", status="RUN", scope="YT",
                     msg="analyzing... · (2/3)",
                     component_id="analysis-progress", is_progress=True,
                     progress_n=2, progress_m=3),
            False, False)
        win._poll_watchdogs()
        raw_mod.flush(timeout=2.0)
        qapp.processEvents()
        text = "\n".join(win.console.text_lines())
        assert re.search(r"analyzing\.\.\. · \(2/3\) · \d+s", text), text[-200:]
    finally:
        _close_win(qapp, win)


def _run_for_pot(win, monkeypatch, url, ready=False, busy=False):
    """run_analysis 진입 — 분석 스폰·deps만 스텁, POT 매니저는 기록 대역."""
    calls = []
    monkeypatch.setattr(win, "_preflight_deps_check", lambda: True)
    monkeypatch.setattr(
        win.ctrl, "spawn_analyzer",
        lambda *a, **k: calls.append(("analyzer", a[0] if a else "")),
    )

    class _PM:
        def is_ready(self):
            return ready

        def is_busy(self):
            return busy

        def ensure_ready(self, mode="gate"):
            calls.append(("ensure", mode))

        def cancel(self):
            pass

    monkeypatch.setattr(win, "_pot_manager", _PM(), raising=False)
    win.action_bar.url_input.setText(url)
    win.action_bar._analyze_timer.stop()
    win.run_analysis()
    return calls


def test_analysis_start_warms_pot_for_youtube(qapp, monkeypatch):
    """YT 분석 시작 시 서버 down+idle이면 gate 예열 1회 — 추출과 병렬."""
    win = _win(qapp)
    try:
        calls = _run_for_pot(
            win, monkeypatch, "https://www.youtube.com/watch?v=Rd78fHWs1j8")
        assert ("ensure", "gate") in calls
        assert any(c[0] == "analyzer" for c in calls)
    finally:
        _close_win(qapp, win)


def test_analysis_start_skips_pot_for_chzzk(qapp, monkeypatch):
    """치지직은 PO가 없어 예열하지 않는다."""
    win = _win(qapp)
    try:
        calls = _run_for_pot(
            win, monkeypatch, "https://chzzk.naver.com/live/abcdef1234567890abcdef12")
        assert not [c for c in calls if c[0] == "ensure"]
        assert any(c[0] == "analyzer" for c in calls)
    finally:
        _close_win(qapp, win)


def test_analysis_start_skips_pot_when_ready(qapp, monkeypatch):
    """서버 ready/busy면 예열 스킵 — 매 분석 ensure 폭주 방지."""
    win = _win(qapp)
    try:
        calls = _run_for_pot(
            win, monkeypatch, "https://www.youtube.com/watch?v=Rd78fHWs1j8",
            ready=True)
        assert not [c for c in calls if c[0] == "ensure"]
    finally:
        _close_win(qapp, win)


def test_homepage_and_feed_rejected_before_analyzer():
    """홈페이지·추천피드·비URL은 분석기 기동 전 차단."""
    from minint.control.controller import MediaController

    ok = MediaController._analyzable
    assert ok("https://www.youtube.com/watch?v=Rd78fHWs1j8") is True
    assert ok("https://www.youtube.com/playlist?list=PLx") is True
    assert ok("https://www.youtube.com/@ch/videos") is True
    assert ok("https://youtube.com") is False
    assert ok("https://youtube.com/") is False
    assert ok("https://www.youtube.com/feed/recommended") is False
    assert ok("youtube.com") is False
    assert ok("asdfwerkzcv.lw,.l") is False
    assert ok("") is False


def test_feed_tab_judged_by_result_not_url():
    """FEED 게이트 — 추출 결과 필드로만 판정 (URL 추측 금지)."""
    from minint.workers.analyzer import _is_feed_tab

    feed = {"_type": "playlist", "extractor_key": "YoutubeTab",
            "title": "recommended"}
    assert _is_feed_tab(feed) is True
    assert _is_feed_tab({**feed, "title": "Home"}) is True
    channel = {"_type": "playlist", "extractor_key": "YoutubeTab",
               "title": "Some Channel - Videos"}
    assert _is_feed_tab(channel) is False
    assert _is_feed_tab({"_type": "playlist", "extractor_key": "Youtube",
                         "title": "recommended"}) is False
    assert _is_feed_tab({"_type": "video"}) is False
    assert _is_feed_tab(None) is False


def test_invalid_url_spam_collapses_to_one_slot_line(qapp):
    """무효 입력 연타 — analysis-error 슬롯 1줄 (스팸 방지)."""
    from minint.foundation.diagnostics.log_event import LogEvent

    win = _win(qapp)
    try:
        for _ in range(3):
            ev = LogEvent(stage="ANAL", status="FAIL", scope="-",
                          msg="invalid url (fix url)")
            ev.is_continuation = True
            ev.component_id = "analysis-error"
            win._render_concise(ev, False, True)
        qapp.processEvents()
        n = sum(1 for e in win.console._buffer
                if e.get("component_id") == "analysis-error")
        assert n == 1
    finally:
        _close_win(qapp, win)


def test_heal_hud_seed_and_remove(qapp):
    """HUD-HEAL — 브랜드 아래 시드, 종료 시 소멸, 중복 시드 금지."""
    from types import SimpleNamespace

    from minint.control.analyze_coordinator import AnalyzeCoordinator
    from minint.ui.log_console import ConciseLogConsole

    console = ConciseLogConsole()
    console.append("Minint v4.0.0", False, False, component_id="brand-header")
    qapp.processEvents()
    coord = AnalyzeCoordinator.__new__(AnalyzeCoordinator)
    coord.win = SimpleNamespace(console=console)
    assert coord.seed_heal_hud("deps") is True
    assert coord.seed_heal_hud("deps") is False
    lines = console.text_lines()
    assert lines[1] == "healing deps…"
    assert "repairing" in lines[2]
    assert lines[3] == ""
    assert coord.remove_heal_hud() is True
    assert "healing deps…" not in console.text_lines()
    assert coord.remove_heal_hud() is False


def test_heal_hud_absorbs_deps_progress(qapp):
    """HUD 바 — DEPS 진행 흡수 (pct·speed·nm, 카드 바와 동형)."""
    from types import SimpleNamespace

    from minint.control.analyze_coordinator import AnalyzeCoordinator
    from minint.ui.log_console import ConciseLogConsole

    console = ConciseLogConsole()
    console.append("Minint v4.0.0", False, False, component_id="brand-header")
    qapp.processEvents()
    coord = AnalyzeCoordinator.__new__(AnalyzeCoordinator)
    coord.win = SimpleNamespace(console=console)
    assert coord.seed_heal_hud("deps") is True
    assert coord.update_heal_hud(pct=45.0, speed="3.0M/s", nm="1.1/2.5 MB") is True
    qapp.processEvents()
    lines = console.text_lines()
    assert " 45% · 3.0M/s · 1.1/2.5 MB" in lines[2]
    # join 계약 — spans 합이 텍스트와 일치.
    from minint.ui.log_row_view import ROW_ROLE

    m = console.view.model()
    for i in range(m.rowCount()):
        r = m.data(m.index(i, 0), ROW_ROLE)
        assert "".join(t for t, _ in r.spans) == r.text


def test_spawn_refuses_garbage_with_bus_error(qapp):
    """정문 단일화 — spawn 거부 시 워커 없이 INVALID_URL 버스 발행."""
    from minint.control.controller import MediaController
    from minint.core import event_bus as bus

    ctrl = MediaController.__new__(MediaController)
    ctrl._worker_ref_lock = __import__("threading").RLock()
    ctrl.worker_analyze = None
    seen = []

    def _collect(ev):
        seen.append(ev)

    bus.on(bus.AnalyzeError, _collect)
    try:
        assert ctrl.spawn_analyzer("https://youtube.com", {}) is False
        assert ctrl.worker_analyze is None
        assert len(seen) == 1
        from minint.foundation.diagnostics.error_log_handler import ErrorCode

        assert seen[0].error.code is ErrorCode.INVALID_URL
    finally:
        try:
            bus.off(bus.AnalyzeError, _collect)
        except Exception:  # noqa: BLE001, S110 — 해제 실패 무시
            logger.debug("noqa: BLE001, S110 — 해제 실패 무시", exc_info=True)
            pass
