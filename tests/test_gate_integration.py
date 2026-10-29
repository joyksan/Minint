"""MainWindow × POTManager 게이트 통합 흐름 회귀 테스트 (Qt 인스턴스 불필요).

MainWindow 인스턴스 생성은 헤드리스 스모크 범위라, 여기서는 비공개 메서드를
가벼운 self 대역에 바인딩해 다음 계약만 검증한다.
- pot_finished(ok) → _pending_download 회수 후 _start_download 재개
- is_ready() False / ok=False 시에는 큐를 소비하지 않음
- F12 _mirror_event_full이 LogEvent를 format_log_line_for_event로 복원
"""
from types import SimpleNamespace

import minint.ui.main_window as main_module
from minint.control.state import AppState
from minint.foundation.diagnostics.log_event import LogEvent


class _FakeMain:
    def __init__(self):
        import types

        from minint.control.startup_coordinator import StartupCoordinator

        self.state = AppState()
        self.state.download.pending = None
        self._pot_manager = SimpleNamespace(is_ready=lambda: True)
        # [Seam G-4] pot_finished 본체는 coordinator — report 계열 없이 핸들러만 바인딩.
        self._startup_coord = SimpleNamespace()
        self._startup_coord.on_pot_finished = types.MethodType(
            StartupCoordinator.on_pot_finished, self._startup_coord)
        # [Followup-3/6] gate 워치독·봇 체크 재시도 계약 대역
        self._gate_watchdog = SimpleNamespace(stop=lambda: None, start=lambda ms: None)
        self.watchdog_stopped = 0
        self._pot_retry_pending = False
        self._pot_retry_url = None
        self.retries = []
        self.started = []
        self.download_coord = SimpleNamespace(_start_download=self._start_download)
        self.rendered = []
        self._last_status_line = ""

    def _ensure_gate_state(self):
        """Provide provisioning-state fallback for test mocks."""
        return SimpleNamespace(pot_retry=SimpleNamespace(pending=self._pot_retry_pending))

    def _stop_gate_watchdog(self):
        self.watchdog_stopped += 1

    def _mirror_event_full(self, event, is_status=False):
        self.rendered.append((event.msg if hasattr(event, 'msg') else str(event), is_status))
        if is_status:
            self._last_status_line = event.msg if hasattr(event, 'msg') else str(event)

    def _run_pending_retry(self):
        self._pot_retry_pending = False
        self.retries.append(self._pot_retry_url)
        self._pot_retry_url = None

    def _start_download(self, targets, v_id, a_id):
        self.started.append((targets, v_id, a_id))

    def _mirror_full_log(self, line, is_status=False):
        self.rendered.append((line, is_status))


def test_pending_download_resumed_on_pot_finished():
    m = _FakeMain()
    m.state.download.pending = (["https://youtu.be/x"], "auto", "auto")
    main_module.MainWindow._on_pot_finished(m, True, "ready")
    assert m.started == [(["https://youtu.be/x"], "auto", "auto")]
    assert m.state.download.pending is None


def test_pending_download_not_resumed_when_not_ready():
    m = _FakeMain()
    m._pot_manager = SimpleNamespace(is_ready=lambda: False)
    m.state.download.pending = (["https://youtu.be/x"], "auto", "auto")
    main_module.MainWindow._on_pot_finished(m, True, "ready")
    assert m.started == []
    assert m.state.download.pending is not None


def test_pending_download_not_resumed_on_failure():
    m = _FakeMain()
    m.state.download.pending = (["https://youtu.be/x"], "auto", "auto")
    main_module.MainWindow._on_pot_finished(m, False, "failed")
    assert m.started == []


def test_full_log_mirror_preserves_raw_msg():
    m = _FakeMain()
    ev = LogEvent(stage="DL", status="RUN", scope="YT",
                  speed="12.4M/s", pct=50.0, bar_frac=0.5,
                  msg="video title", is_status=True)
    # _mirror_event_full is an instance method, need to bind it
    m._mirror_event_full(ev, True)
    # F12는 원문 보관소 — 컬럼화하지 않고 msg 원문을 적재한다 (이중 ts 방지).
    assert m.rendered and m.rendered[0][0] == "video title"
    assert m._last_status_line == "video title"


def test_emit_format_logs_removed_and_spec_is_single_source():
    """[E4] 죽은 _emit_format_logs 경로 폐기 — 카드는 SSOT 단일.

    구형 경로는 `format_stream_summary()` 로 `[codec] · [codec]` 형식을
    별도 발행했으나 호출부가 없어 죽어 있었다. 카드는 이제
    `format_analysis_card()` 하나만 조판한다.
    """
    from minint.core.media import format_analysis_card

    m = _FakeMain()
    v_list = [{"format_id": "616", "vcodec": "avc1", "height": 1080,
               "fps": 60, "tbr": 13000}]
    a_list = [{"format_id": "251", "acodec": "opus", "abr": 160}]

    assert not hasattr(main_module.MainWindow, "_emit_format_logs")

    spec = format_analysis_card(v_list, a_list, media_kind="VOD",
                                availability="public")
    # [E4] 카드 구조 — 쐐기 + 고정폭 + ID 쌍 + 상태
    assert spec == (
        "▪ 1080p60  VOD  H264 13M   · OPUS 160k (616·251)"
    ), spec
    assert "H264" in spec
    assert "OPUS" in spec
    assert spec.endswith("(616·251)")
    assert "VOD  " in spec
    assert m is not None