"""분석 상태 머신 회귀 테스트 — ENTER 잠금/URL 클리어 크래시 수리 검증.

배경 (v3.4.0 회귀):
- `on_analyze_success`/`on_analyze_error`가 `ctrl.state["analyzing"]`을 해제하지 않아
  State-Button Matrix(`get_current_app_state`)가 ANALYZING에 영구 고정 → `toggle_download`가
  `state != "IDLE"`에서 조기 반환 → ENTER 잠금.
  (증상: 분석 완료 직후 "gated=False age_limit=0 availability=public" 로그와 함께 입력 무반응)
- `on_url_changed` URL 클리어 분기가 MVC 이관(94f1ee4)에서 사라진
  `_abandon_analyze_worker()`를 호출 → AttributeError.

여기서는 test_gate_integration.py와 동일하게 MainWindow 비공개 메서드를
가벼운 self 대역에 바인딩해 계약만 검증한다 (헤드리스 위젯 불필요).
"""
from types import SimpleNamespace

import pytest

import minint.ui.main_window as main_module
from minint.control.controller import MediaController
from minint.control.state import AppState, ProvisioningState
from minint.media.variant import variants_from_lists
from tests.support import call_view


class _FakeInput:
    def __init__(self, text="https://youtu.be/abcDEFghijk"):
        self._text = text
        self.enabled = True

    def text(self):
        return self._text

    def setText(self, t):
        self._text = t

    def setEnabled(self, v):
        self.enabled = bool(v)

    def setFocus(self):
        pass


class _FakeConsole:
    def __init__(self):
        self.cleared = 0
        self._components = {}

    def clear_status_line(self):
        self.cleared += 1

    def add_task_separator(self):
        pass

    def replace_component(self, component_id: str, msg: str, **kw):
        self._components[component_id] = msg


class _FakeMain:
    """MainWindow의 분석/상태 머신/URL 변경 메서드를 실제로 바인딩할 대역."""

    def __init__(self, url="https://youtu.be/abcDEFghijk"):
        from minint.ui.pick_controller import PickController

        self._pick_ctrl = PickController(self)
        self.ctrl = MediaController(self, AppState())
        from minint.control.download_coordinator import DownloadCoordinator

        self.download_coord = DownloadCoordinator(self)
        self.download_coord._start_download = self._start_download
        self._startup_completed = True
        self.base_anim_url = url
        self._pot_manager = SimpleNamespace(
            is_busy=lambda: False,
            is_ready=lambda: True,
            use_existing=lambda: None,
            ensure_ready=lambda *a, **k: None,
        )
        self.url_input = _FakeInput(url)
        self.action_bar = SimpleNamespace(url_input=self.url_input)
        self.console = _FakeConsole()
        self.state = AppState()
        self.state.analysis.extracted = {
            "info": {"age_limit": 0, "availability": "public", "is_live": False},
            "variants": variants_from_lists([], []),
            "yt_client": "auto",
        }
        self.cfg = {}
        self.started = []
        self.state.download.pending = None
        self.state.analysis.pick_requested = False
        self.state.analysis.pick_targets = []
        self.state.analysis.seq = 0
        self.state.analysis.extracted_seq = 0
        self._last_input_len = 0
        self.analyze_timer = SimpleNamespace(stop=lambda: None)
        # [Followup-3/5/6] gate 워치독·deps FAIL·봇 체크 재시도 계약 대역
        self._deps_failed = []
        self._pot_retry_pending = False
        self._pot_retry_done = set()
        self._pot_retry_url = None
        self.watchdog_started = 0
        self._analysis_watchdog_active = False
        self._gate_state = ProvisioningState()
        self.analyze_coord = main_module.AnalyzeCoordinator(self)

    # ── legacy 플래그 직접 속성 (property 제거 — RecursionError 방지) ──────────
    _analysis_watchdog_active: bool = False
    _pot_retry_pending: bool = False

    def _start_gate_watchdog(self):
        self.watchdog_started += 1

    def _preflight_deps_check(self) -> bool:
        """테스트용 — 항상 True 반환하여 deps 체크 통과."""
        return True

    def _ensure_gate_state(self):
        return self._gate_state

    def _disarm_analysis_watchdog(self):
        main_module.MainWindow._disarm_analysis_watchdog(self)
        self._analysis_watchdog_active = False

    def _start_ids_for(self, targets):
        return call_view(self, '_start_ids_for', targets)

    def _arm_analysis_watchdog(self):
        main_module.MainWindow._arm_analysis_watchdog(self)


    # ── 실제 MainWindow 메서드 바인딩 ─────────────────────────────
    def _is_stale_analyze_signal(self):
        return main_module.MainWindow._is_stale_analyze_signal(self)

    def get_current_app_state(self):
        return main_module.MainWindow.get_current_app_state(self)

    def on_analyze_success(self, data):
        main_module.MainWindow.on_analyze_success(self, data)

    def on_analyze_error(self, err_msg):
        main_module.MainWindow.on_analyze_error(self, err_msg)

    def _maybe_retry_analysis(self, err_msg):
        return main_module.MainWindow._maybe_retry_analysis(self, err_msg)

    def toggle_download(self):
        call_view(self, 'toggle_download')

    def on_url_changed(self):
        main_module.MainWindow.on_url_changed(self)

    def _ensure_pot_for_info(self, info):
        main_module.MainWindow._ensure_pot_for_info(self, info)

    def _is_url_analyzed(self, url=None):
        return main_module.MainWindow._is_url_analyzed(self, url)

    # ── stub ──────────────────────────────────────────────────────
    def append_concise_log(self, *a, **k):
        pass

    def add_concise_task_separator(self):
        pass

    def stop_analysis_anim(self, ok=True):
        pass

    def update_ui_state(self):
        pass

    def _start_download(self, targets, v_id, a_id):
        self.started.append((targets, v_id, a_id))

    def _confirmed_entry_targets(self):
        return call_view(self, '_confirmed_entry_targets')

    def _show_pick_menu(self, data):
        call_view(self, '_show_pick_menu', data)

    def _install_pick_devices(self, ctrl):
        call_view(self, '_install_pick_devices', ctrl)

    def _split_batch_lines(self, raw):
        return call_view(self, '_split_batch_lines', raw)

    def _open_batch_entry(self, batch):
        return call_view(self, '_open_batch_entry', batch)

    def _open_pick(self, data):
        call_view(self, '_open_pick', data)

    def _close_pick(self):
        call_view(self, '_close_pick')

    def _refresh_entry_picker(self, data):
        call_view(self, '_refresh_entry_picker', data)

    def _spec_component_id(self):
        return call_view(self, '_spec_component_id')

    def _on_pick_key(self, key, modifiers):
        call_view(self, '_on_pick_key', key, modifiers)

    def _clear_pick_key_handler(self):
        call_view(self, '_clear_pick_key_handler')

    def _on_format_confirmed(self, v_id, a_id):
        call_view(self, '_on_format_confirmed', v_id, a_id)

    def _on_format_cancelled(self):
        call_view(self, '_on_format_cancelled')

    def _discard_analysis_result(self):
        pass


def _public_data():
    return {
        "info": {"age_limit": 0, "availability": "public", "is_live": False},
        "variants": variants_from_lists([], []),
        "yt_client": "auto",
    }


def test_analyzing_cleared_on_success_unlocks_enter():
    """분석 성공 → analyzing 해제 → IDLE 복귀 → ENTER로 다운로드 재개."""
    m = _FakeMain()
    m.ctrl._set_analyzing(True)  # spawn_analyzer 직후 상태

    m.on_analyze_success(_public_data())

    assert m.ctrl.analyzing is False
    assert m.get_current_app_state() == "IDLE"
    # ENTER (toggle_download) — ANALYZING에 갇히면 started가 비어 있다.
    call_view(m, 'toggle_download')
    assert m.started == [(["https://youtu.be/abcDEFghijk"], "auto", "auto")]


def test_analyzing_cleared_on_error():
    """분석 실패도 상태 종료 — analyzing 해제되어 IDLE 복귀."""
    m = _FakeMain()
    m.ctrl._set_analyzing(True)

    m.on_analyze_error("minint.core.media info fail")

    assert m.ctrl.analyzing is False
    assert m.get_current_app_state() == "IDLE"




def test_start_silent_while_analyzing_is_quiet():
    """ANALYZING에서 toggle_download 호출은 아무 로그도 내지 않는다."""
    m = _FakeMain()
    m.ctrl._set_analyzing(True)
    emitted = []
    m.append_concise_log = lambda *a, **k: emitted.append(a)

    call_view(m, 'toggle_download')

    assert emitted == [], f"분석 중 Start가 로그를 냈다: {emitted}"
    assert m.started == [], "분석 중 Start가 다운로드를 시작했다"




def _pick_data():
    """포맷 고르기용 — v_list를 채워 _show_pick_menu가 메뉴 경로를 타게 한다."""
    return {
        "info": {"age_limit": 0, "availability": "public", "is_live": False},
        "variants": variants_from_lists([
            {"id": "137", "height": 1080, "fps": 30, "tbr": 3000,
             "vcodec": "avc1", "acodec": "mp4a", "proto": "https",
             "ext": "mp4", "label": "1080p H.264"},
        ], []),
        "yt_client": "auto",
    }


def test_pick_flow_not_shadowed_by_analyzing():
    """딥 분석(포맷 고르기)에서 analyzing 해제로 PICKING 상태가 정상 활성화."""
    m = _FakeMain()
    m.state.analysis.pick_requested = True
    m.state.analysis.pick_targets = ["https://youtu.be/abcDEFghijk"]
    m.ctrl._set_analyzing(True)

    m.on_analyze_success(_pick_data())

    assert m.ctrl.analyzing is False
    assert m.ctrl.picking is True
    assert m.get_current_app_state() == "PICKING"


def test_replace_targets_current_generation_only():
    """세대별 ID — replace가 옛 세대 카드를 덮지 않는다."""
    m = _FakeMain()
    m.state.analysis.extracted = _pick_data()
    m.state.analysis.extracted_seq = 2
    calls = []
    m.console.replace_component = lambda cid, msg, **kw: calls.append(cid) or True
    call_view(m, '_replace_analysis_stream_spec', '137', '', 'YT')
    assert calls == ["analysis-stream-spec-2"], calls


def test_duplicate_result_after_completion_is_dropped():
    """완료 후 큐잉된 중복 시그널은 stale 판정으로 폐기 — extracted_data 불변."""
    m = _FakeMain()
    m.ctrl._set_analyzing(True)
    m.on_analyze_success(_public_data())
    snapshot = m.state.analysis.extracted

    # 같은 분석의 이중 emit (유령 시그널) — analyzing이 False여야 stale로 폐기.
    m.on_analyze_success(_public_data())
    assert m.state.analysis.extracted is snapshot


def test_on_url_changed_clear_uses_controller_abandon():
    """URL 클리어 시 죽은 _abandon_analyze_worker 호출이 아니라 minint.control.controller 유기로 동작.

    - 이전: self._abandon_analyze_worker() → 정의 없음 → AttributeError
      → console.clear_status_line() 이후 로직이 실행되지 않았다.
    - 이후: ctrl._abandon_analyzer() 경유 — 워커 참조 해제 + analyzing 해제.
    """
    m = _FakeMain()
    # 진행 중이던 분석 워커 흉내 (비실행 상태) — _abandon_analyzer가 참조를 끊어야 한다.
    m.ctrl.worker_analyze = SimpleNamespace(isRunning=lambda: False)
    m.ctrl._set_analyzing(True)
    m.url_input.setText("")

    # 예외 없이 실행되어야 한다.
    m.on_url_changed()

    assert m.console.cleared == 1
    assert m.ctrl.worker_analyze is None
    assert m.ctrl.analyzing is False
    assert m.state.analysis.extracted["info"] is None
    assert m._analysis_watchdog_active is False


def test_escape_disarms_analysis_watchdog():
    m = _FakeMain()
    m.ctrl.worker_analyze = SimpleNamespace(isRunning=lambda: False)
    m.ctrl._set_analyzing(True)
    m._analysis_watchdog_active = True

    main_module.MainWindow._esc_action(m)

    assert m._analysis_watchdog_active is False
    assert m.ctrl.worker_analyze is None
    assert m.ctrl.analyzing is False


def test_refresh_skips_foreign_generation():
    """세대 혼합 방지 — 표 세대와 카드 세대가 다르면 카드 갱신 스킵."""
    m = _FakeMain()
    m.state.analysis.pick_requested = True
    m.ctrl._set_analyzing(True)
    m.on_analyze_success(_pick_data())
    ctrl = m._format_picker_controller
    assert ctrl is not None
    old_seq = getattr(ctrl, "_data_seq", 0)

    replaced = []
    orig = m.console.replace_component
    m.console.replace_component = lambda cid, msg, **kw: replaced.append(cid) or True
    try:
        # 새 세대 분석 도착 (카드만 갱신, 표는 rebuild 경로가 따로 담당)
        m.state.analysis.extracted_seq = old_seq + 1
        call_view(m, '_refresh_pick_spec')
    finally:
        m.console.replace_component = orig
    assert replaced == [], f"외래 세대가 카드를 덮었다: {replaced}"


def test_open_table_rebuilds_on_newer_generation():
    """표가 떠 있는 채 새 분석이 오면 표 데이터를 새 세대로 갈아끼운다."""
    m = _FakeMain()
    m.state.analysis.pick_requested = True
    m.ctrl._set_analyzing(True)
    m.on_analyze_success(_pick_data())
    ctrl = m._format_picker_controller
    assert [r.id for r in ctrl.video_rows] == ["137"]

    m.ctrl._set_analyzing(True)
    data2 = _pick_data()
    data2["variants"] = variants_from_lists([
        {"id": "399", "height": 1080, "fps": 30, "tbr": 740,
         "vcodec": "av01", "acodec": "none", "proto": "https",
         "ext": "mp4", "label": "1080p AV1"},
    ], [])
    m.on_analyze_success(data2)
    assert [r.id for r in ctrl.video_rows] == ["399"]
    assert getattr(ctrl, "_data_seq", None) == m.state.analysis.extracted_seq


def test_cache_hit_skipped_while_new_analysis_running(monkeypatch):
    """D1 세대 가드 — 새 분석 진행 중엔 옛 캐시로 표를 내지 않는다."""
    m = _FakeMain()
    m.state.analysis.extracted = _pick_data()
    m.base_anim_url = "https://youtu.be/abcDEFghijk"
    m.ctrl._set_analyzing(True)
    m._arm_analysis_watchdog = lambda: None
    spawns = []
    monkeypatch.setattr(
        m.ctrl, "spawn_analyzer", lambda *a, **k: spawns.append((a, k))
    )
    call_view(m, '_start_pick_flow', 'https://youtu.be/abcDEFghijk')
    assert getattr(m, "_format_picker_controller", None) is None
    assert len(spawns) == 1
    assert spawns[0][1].get("deep", False) is False


def test_live_fallback_retries_without_manifest_skip(monkeypatch):
    """경량 스킵이 라이브 포맷을 전멸시키면 스킵 풀고 1회 재시도.

    24시간 라이브(HLS/DASH only)는 skip=[hls,dash]에서 "No video formats"로
    죽는다. URL로 라이브를 미리 알 수 없으니 NO_FORMATS 실패로 판단한다.
    그 외 에러·deep 모드·2회차 실패는 그대로 올린다 (재시도 남발 금지).
    """
    from minint.workers import analyzer as analyzer_module

    calls = []

    def fake_extract(url, opts):
        skip = list(opts.get("extractor_args", {}).get("youtube", {}).get("skip", []))
        calls.append(skip)
        if "hls" in skip:
            raise Exception("ERROR: [youtube] x: No video formats found!")
        return {"id": "x", "formats": []}

    monkeypatch.setattr(analyzer_module.ytdlp_runner, "extract_info", fake_extract)
    worker = analyzer_module.AnalyzeWorker("https://youtu.be/abcDEFghijk", {})
    info = worker._extract_youtube("https://youtu.be/abcDEFghijk")

    assert info == {"id": "x", "formats": []}
    assert calls[0] == ["hls", "dash"], calls
    assert calls[1] == [], calls


def test_live_fallback_reraises_non_noformats(monkeypatch):
    """NO_FORMATS가 아니면 재시도 없이 즉시 올린다."""
    from minint.workers import analyzer as analyzer_module

    calls = []

    def fake_extract(url, opts):
        calls.append(1)
        raise Exception("ERROR: sign in to confirm you're not a bot")

    monkeypatch.setattr(analyzer_module.ytdlp_runner, "extract_info", fake_extract)
    worker = analyzer_module.AnalyzeWorker("https://youtu.be/abcDEFghijk", {})
    with pytest.raises(Exception, match="not a bot"):
        worker._extract_youtube("https://youtu.be/abcDEFghijk")
    assert len(calls) == 1, calls


def test_playlist_second_line_cases():
    """재생목록 2행 — 1행은 제목만, 시간·구성은 2행 전담."""
    from minint.core.media import format_total_duration as _format_total_duration
    from minint.ui.main_window import _playlist_second_line

    assert _format_total_duration(1092) == "18m 12s"
    assert _format_total_duration(2400) == "40m"
    assert _format_total_duration(3900) == "1h 5m"
    assert _format_total_duration(45) == "45s"
    assert _format_total_duration(None) == ""
    assert _format_total_duration(0) == ""

    full = {"tracks": 11, "lists": 0, "total_duration": 1092, "durations_known": 11}
    assert _playlist_second_line(full) == "▪ 18m 12s · 11 videos"

    mixed = {"tracks": 9, "lists": 2, "total_duration": 2400, "durations_known": 11}
    assert _playlist_second_line(mixed) == "▪ 40m · 9 videos · 2 playlists"

    partial = {"tracks": 11, "lists": 0, "total_duration": 1000, "durations_known": 9}
    assert _playlist_second_line(partial) == "▪ ≈16m 40s · 11 videos"

    nodur = {"tracks": 0, "lists": 43, "total_duration": None, "durations_known": 0}
    assert _playlist_second_line(nodur) == "▪ 43 playlists"

    legacy = {"count": 3, "count_unit": "videos"}
    assert _playlist_second_line(legacy) == "▪ 3 videos"

    assert _playlist_second_line({}) == ""

def test_terminate_abandons_without_wait_or_terminate():
    """좀비 패턴 — 대기·terminate 없이 플래그만 세우고 참조 해제."""
    from types import SimpleNamespace
    from unittest.mock import Mock

    from minint.control.controller import MediaController

    ctrl = MediaController.__new__(MediaController)
    ctrl.state = AppState()
    ctrl.state.analysis.analyzing = True
    ctrl._zombie_analyzers = []
    import threading as _th

    ctrl._worker_ref_lock = _th.RLock()
    w = SimpleNamespace(
        isRunning=lambda: True,
        result_ready=Mock(), error_occurred=Mock(),
        activity=Mock(), finished=Mock(),
        quit=Mock(), wait=Mock(return_value=True),
        terminate=Mock(side_effect=AssertionError("terminate 금지")),
    )
    for sig in (w.result_ready, w.error_occurred, w.activity, w.finished):
        sig.disconnect = Mock()
    ctrl.worker_analyze = w
    MediaController._terminate_analyzer(ctrl)
    assert w._canceled is True
    assert w.wait.called is False
    assert ctrl.worker_analyze is None
    assert ctrl._zombie_analyzers == [w]


def test_zombie_finish_does_not_clear_new_worker():
    """좀비 finished는 좀비만 회수 — 현행 워커 보존."""
    from types import SimpleNamespace

    from minint.control.controller import MediaController

    ctrl = MediaController.__new__(MediaController)
    ctrl.state = AppState()
    zombie, current = SimpleNamespace(), SimpleNamespace()
    ctrl._zombie_analyzers = [zombie]
    import threading as _th

    ctrl._worker_ref_lock = _th.RLock()
    ctrl.worker_analyze = current
    ctrl.sender = lambda: zombie
    MediaController._on_analyzer_finished(ctrl)
    assert ctrl._zombie_analyzers == []
    assert ctrl.worker_analyze is current


def test_toggle_download_chains_analysis_if_not_analyzed():
    """미분석 URL인 상태에서 Start(toggle_download) 호출 시 _start_download 대신 run_analysis 체이닝."""
    m = _FakeMain("https://youtu.be/abcDEFghijk")
    # 아직 분석되지 않음
    m.state.analysis.extracted = {"info": None, "variants": []}
    m.base_anim_url = ""
    analyzed = []
    m.run_analysis = lambda: analyzed.append(True)

    call_view(m, 'toggle_download')

    assert analyzed == [True], "미분석 URL에서 run_analysis가 체이닝되어야 한다"
    assert m.started == [], "_start_download가 실행되지 않아야 한다"


def test_toggle_download_chains_analysis_if_canceled():
    """분석 중 ESC로 취소되어 데이터가 격리된 상태에서 Start 호출 시 run_analysis 체이닝."""
    m = _FakeMain("https://youtu.be/abcDEFghijk")
    m.ctrl._set_analyzing(True)
    m._analysis_watchdog_active = True

    # ESC로 취소 실행
    main_module.MainWindow._esc_action(m)

    assert m.state.analysis.extracted == {"info": None, "variants": []}
    assert m.base_anim_url == ""
    assert m.state.analysis.failed is False

    analyzed = []
    m.run_analysis = lambda: analyzed.append(True)

    # 이 상태에서 Start (toggle_download)
    call_view(m, 'toggle_download')

    assert analyzed == [True], "취소 후 Start 시 run_analysis가 체이닝되어야 한다"
    assert m.started == [], "취소 상태에서 깡통 다운로드가 시작되면 안 된다"


def test_toggle_download_proceeds_when_analyzed():
    """분석 완료된 정상 상태에서는 _start_download로 정상 진입."""
    m = _FakeMain("https://youtu.be/abcDEFghijk")
    # 이미 분석 완료 상태
    m.state.analysis.extracted = _public_data()
    m.base_anim_url = "https://youtu.be/abcDEFghijk"
    analyzed = []
    m.run_analysis = lambda: analyzed.append(True)

    call_view(m, 'toggle_download')

    assert analyzed == [], "분석済 상태에서는 run_analysis가 다시 불리지 않는다"
    assert len(m.started) == 1, "정상적으로 다운로드가 시작되어야 한다"


def test_url_clear_isolates_extracted_data_and_base_url():
    """URL 클리어 시 extracted_data 및 base_anim_url이 격리되어 잔여물 방지."""
    m = _FakeMain("https://youtu.be/abcDEFghijk")
    m.url_input.setText("")

    m.on_url_changed()

    assert m.state.analysis.extracted == {"info": None, "variants": []}
    assert m.base_anim_url == ""



def test_clearing_input_clears_validation_underline(qapp):
    """입력 비우면 밑줄 하이라이트도 꺼진다 (프로퍼티 잔류 결함)."""
    from minint.ui.components.action_bar import ActionBarWidget

    bar = ActionBarWidget()
    bar.url_input.setText("asdfwerkzcv")
    qapp.processEvents()
    assert bar.url_input.property("validationState") == "invalid"
    bar.url_input.setText("")
    qapp.processEvents()
    assert bar.url_input.property("validationState") in (None, "")


def test_esc_never_aborts_download():
    """ESC는 다운로드 중단 안 함 — 카드 X 영역 (입력 청소만)."""
    from types import SimpleNamespace

    from minint.control.download_coordinator import DownloadCoordinator
    from minint.control.state import AppPhase

    aborted = []
    closed = []
    coord = DownloadCoordinator.__new__(DownloadCoordinator)
    coord.win = SimpleNamespace(
        _pick_active=lambda: False,
        get_current_app_state=lambda: AppPhase.RUNNING,
        abort_download=lambda: aborted.append(True),
        action_bar=SimpleNamespace(
            url_input=SimpleNamespace(
                text=lambda: "https://youtu.be/x",
                clear=lambda: None)),
    )
    coord.retrier = SimpleNamespace(
        _close_dl_batch=lambda: closed.append(True))
    coord._esc_action()
    assert aborted == []
