"""진행률(component_id / is_progress) 페이로드 누수 회귀 테스트."""
from types import SimpleNamespace

import pytest

from minint.foundation.diagnostics import raw_log_handler as raw_log
from minint.foundation.diagnostics.log_emitter_service import emit_component
from minint.foundation.diagnostics.log_event import LogEvent


def test_retired_slot_ticks_dropped_from_tui():
    """R3 부활금지 — 은퇴 epoch 틱·결론은 TUI에 새 줄을 내지 않는다."""
    from minint.ui import log_mirror as lm

    class _Console:
        def __init__(self):
            self.appended = []

        def append(self, *a, **k):
            self.appended.append((a, k))

    def _ev(cid):
        return LogEvent(stage="DL", status="RUN", scope="YT", msg="x",
                        component_id=cid, is_progress=True)

    cur = SimpleNamespace(console=_Console(), _dl_epoch=3)
    lm.render_concise(cur, _ev("dl_progress#1"))
    lm.render_concise(cur, _ev("batch-result#2"))
    assert cur.console.appended == []
    # 현 세대·미래·다른 슬롯·미상은 통과.
    lm.render_concise(cur, _ev("dl_progress#3"))
    lm.render_concise(cur, _ev("analysis-stream-spec-2"))
    assert len(cur.console.appended) == 2
    unknown = SimpleNamespace(console=_Console())
    lm.render_concise(unknown, _ev("dl_progress#1"))
    assert len(unknown.console.appended) == 1


def _subscribe(collector, kind="concise"):
    if kind == "concise":
        raw_log.subscribe_concise(collector)
        subs = raw_log._dispatcher._concise_subs
    else:
        raw_log.subscribe_full(collector)
        subs = raw_log._dispatcher._full_subs
    yield collector
    with raw_log._dispatcher._lock:
        if collector in subs:
            subs.remove(collector)
    raw_log.flush(timeout=0.5)


@pytest.fixture
def concise_collector():
    evs = []
    collector = lambda ev, is_status, is_error: evs.append(ev)
    raw_log.subscribe_concise(collector)
    try:
        yield evs
    finally:
        with raw_log._dispatcher._lock:
            if collector in raw_log._dispatcher._concise_subs:
                raw_log._dispatcher._concise_subs.remove(collector)
        raw_log.flush(timeout=0.5)


@pytest.fixture
def full_collector():
    evs = []
    collector = lambda ev, is_status: evs.append(ev)
    raw_log.subscribe_full(collector)
    try:
        yield evs
    finally:
        with raw_log._dispatcher._lock:
            if collector in raw_log._dispatcher._full_subs:
                raw_log._dispatcher._full_subs.remove(collector)
        raw_log.flush(timeout=0.5)
def test_raw_log_excludes_progress_from_f12(concise_collector, full_collector):
    """[v3.12.7 계약 변경] 진행률은 TUI 전용 — F12(원문 창고)에는 없다.

    [배경] 이전 계약은 "F12에도 진행 틱이 쌓인다"였다. 하지만 F12의 존재 이유는
    CLI/Network **원문**을 담는 것이지 0.15초 간격 바 갱신이 아니다.
    병렬 수급 중엔 4개 컴포넌트 바가 섞여 어느 것인지 알 수 없어
    오히려 판독을 가렸다. 진행률은 TUI에서 component_id로 제자리 갱신되므로
    F12에서 잃는 정보는 없다.
    """
    concise, full = concise_collector, full_collector
    ev = LogEvent(stage="DEPS", status="RUN", scope="ffmpeg", msg="10%",
                  is_status=True, is_progress=True, component_id="deps_ffmpeg")
    raw_log.raw("deps", ev, is_status=True, is_progress=True,
                to_tui=True, component_id="deps_ffmpeg")
    raw_log.flush(timeout=1.0)

    # TUI에는 전달된다 (진행률의 원래 목적지)
    assert concise[-1].component_id == "deps_ffmpeg"
    assert concise[-1].is_progress is True
    # F12에는 전달되지 않는다 (원문 창고 유지) — 공유 버스 잔여분은 is_progress로 가린다.
    assert not any(getattr(e, "is_progress", False) for e in full), f"F12에 진행 틱이 올라왔다: {full}"


def test_raw_log_keeps_non_progress_in_f12(concise_collector, full_collector):
    """[v3.12.7] 반대로 is_progress=False(완료/실패)는 F12에 남는다.

    "ytdlp installed" 같은 완료 라인은 F12 원문 이력의 일부다.
    """
    _concise, full = concise_collector, full_collector
    ev = LogEvent(stage="DEPS", status="OK", scope="ytdlp",
                  msg="ytdlp installed", is_status=False, is_progress=False,
                  component_id="deps_ytdlp")
    raw_log.raw("deps", ev, to_tui=True, component_id="deps_ytdlp")
    raw_log.flush(timeout=1.0)

    assert full, "완료 라인이 F12에서 사라졌다 — 원문 이력 판손"
    assert full[-1].msg == "ytdlp installed"
    assert full[-1].is_progress is False



def test_raw_log_normal_event_has_no_component(concise_collector):
    evs = concise_collector
    raw_log.raw("sys", "plain message", to_tui=True)
    raw_log.flush(timeout=1.0)
    assert evs[-1].component_id is None
    assert evs[-1].is_progress is False
def test_log_console_updates_progress_line_by_component_id():
    from PySide6.QtWidgets import QTextEdit

    from minint.ui.log_console import ConciseLogConsole
    console = ConciseLogConsole(QTextEdit())
    console.append("ffmpeg 10%", component_id="deps_ffmpeg", is_progress=True)
    console.append("ffmpeg 50%", component_id="deps_ffmpeg", is_progress=True)
    console.append("node 30%", component_id="deps_node", is_progress=True)
    progress = [e for e in console._buffer if e["is_progress"]]
    assert len(progress) == 2
    assert "deps_ffmpeg" in console._progress_lines
    assert "deps_node" in console._progress_lines


def test_log_console_finalizes_progress_line():
    """완료(is_progress=False) 시 진행 라인은 히스토리로 남고 중복되지 않는다."""
    from PySide6.QtWidgets import QTextEdit

    from minint.ui.log_console import ConciseLogConsole
    console = ConciseLogConsole(QTextEdit())
    console.append("ffmpeg 10%", component_id="deps_ffmpeg", is_progress=True)
    console.append("ffmpeg 50%", component_id="deps_ffmpeg", is_progress=True)
    # 진행 라인이 갱신형으로 1개 블록만 유지
    assert len([e for e in console._buffer if e["is_progress"] and e["component_id"] == "deps_ffmpeg"]) == 1
    console.append("ffmpeg completed -> 9.0.2", component_id="deps_ffmpeg", is_progress=False)
    assert "deps_ffmpeg" not in console._progress_lines
    # 히스토리: 완료 메시지가 남아있고 is_progress=False로 잠겨있다.
    completed = [e for e in console._buffer
                 if e["component_id"] == "deps_ffmpeg" and "completed" in e["msg"]]
    assert len(completed) == 1
    assert completed[0]["is_progress"] is False
    # 펜싱: 아직 is_progress=True 라인은 남아 있으면 안 된다.
    assert [e for e in console._buffer if e["is_progress"] and e["component_id"] == "deps_ffmpeg"] == []
def test_verbose_log_window_f12_updates_by_component_id():
    """F12 append-only — component_id가 있어도 제자리 교체하지 않는다."""
    from minint.ui.dialogs import VerboseLogWindow
    win = VerboseLogWindow()
    win.append("ffmpeg 10%", is_status=True, component_id="deps_ffmpeg")
    win.append("ffmpeg 50%", is_status=True, component_id="deps_ffmpeg")
    lines = [l for l in win.te.toPlainText().splitlines() if l]
    assert lines == ["ffmpeg 10%", "ffmpeg 50%"]


def test_verbose_log_window_set_content_resets_component_blocks():
    from minint.ui.dialogs import VerboseLogWindow
    win = VerboseLogWindow()
    win.append("ffmpeg 10%", is_status=True, component_id="deps_ffmpeg")
    win.set_content("plain history")
    win.append("ffmpeg 50%", is_status=True, component_id="deps_ffmpeg")
    assert win.te.toPlainText().splitlines() == ["plain history", "ffmpeg 50%"]


def test_provisioning_manager_emits_component_id_on_progress():
    import asyncio

    from minint.infra.provisioning.installer import ProvisioningManager

    captured = {}

    def fake_log(msg, is_status=False, is_error=False,
                 component_id=None, is_progress=False):
        captured["kwargs"] = {"is_status": is_status, "is_error": is_error,
                                 "component_id": component_id, "is_progress": is_progress}

    mgr = ProvisioningManager(log_func=fake_log)
    asyncio.run(mgr._on_progress("ffmpeg", 50, 100, 1024.0, 10.0))
    assert captured["kwargs"]["component_id"] == "deps_ffmpeg"
    assert captured["kwargs"]["is_progress"] is True
def test_update_worker_passes_component_id_is_progress_to_raw_log(concise_collector):
    """[v3.12.7] UpdateWorker가 진행 플래그를 TUI로 중계하는지 (F12 제외).

    진행률은 TUI 전용이므로 concise 구독자로 검증한다.
    """
    evs = concise_collector
    from minint.workers.updater import UpdateWorker

    worker = UpdateWorker.__new__(UpdateWorker)
    worker._tick = lambda ev: None
    worker._had_action = lambda tui_line: None
    ev = LogEvent(stage="DEPS", status="RUN", scope="ffmpeg", msg="10%",
                  is_status=True, is_progress=True, component_id="deps_ffmpeg")
    worker._provision_cb(ev, is_status=True, is_error=False,
                         component_id="deps_ffmpeg", is_progress=True)
    raw_log.flush(timeout=1.0)
    assert evs[-1].component_id == "deps_ffmpeg"
    assert evs[-1].is_progress is True


def test_main_window_render_concise_finalizes_progress_line():
    from minint.ui.main_window import MainWindow

    w = MainWindow.__new__(MainWindow)
    buffer = [{"msg": "ffmpeg 10%", "is_status": True, "is_error": False,
               "fg_color": None, "no_wrap": False, "component_id": "deps_ffmpeg",
               "is_progress": True}]
    progress_lines = {"deps_ffmpeg": 0}
    refilled = []
    appended = []
    w.console = SimpleNamespace(
        _buffer=buffer, _progress_lines=progress_lines,
        reflow=lambda: refilled.append("reflow"),
        append=lambda *a, **k: appended.append((a, k)),
    )
    final = LogEvent(stage="DEPS", status="OK", scope="ffmpeg",
                     msg="completed -> 9.0.2", is_status=True, is_progress=False,
                     component_id="deps_ffmpeg")
    MainWindow._render_concise(w, final, is_status=True, is_error=False)
    assert "deps_ffmpeg" not in progress_lines
    assert buffer[0]["is_progress"] is False
    assert refilled == ["reflow"]
    assert appended == []


def test_console_clear_component_removes_tracked_slot():
    """성공 마감 후 슬롯은 화면·버퍼에서 사라진다 (잔류 금지)."""
    from PySide6.QtWidgets import QTextEdit

    from minint.ui.log_console import ConciseLogConsole
    console = ConciseLogConsole(QTextEdit())
    console.append("ffmpeg 10%", component_id="deps_ffmpeg", is_progress=True)
    assert "deps_ffmpeg" in console._progress_lines
    assert console.clear_component("deps_ffmpeg") is True
    assert "deps_ffmpeg" not in console._progress_lines
    assert [e for e in console._buffer if e.get("component_id") == "deps_ffmpeg"] == []
    assert console.clear_component("deps_ffmpeg") is False
    assert console.clear_component("never-tracked") is False


def test_render_concise_clears_ok_close_but_finalizes_fail():
    """OK 마감은 제거, FAIL 마감은 확정(화면에 남김)."""
    from types import SimpleNamespace as _NS

    from PySide6.QtWidgets import QTextEdit

    from minint.ui import log_mirror
    from minint.ui.log_console import ConciseLogConsole

    view = _NS(console=ConciseLogConsole(QTextEdit()))
    view.console.append("ffmpeg 10%", component_id="deps_ffmpeg", is_progress=True)
    ok_ev = LogEvent(stage="DEPS", status="OK", scope="ffmpeg",
                     msg="ffmpeg installed", is_status=True, is_progress=False,
                     component_id="deps_ffmpeg")
    log_mirror.render_concise(view, ok_ev, is_status=True, is_error=False)
    assert [e for e in view.console._buffer
            if e.get("component_id") == "deps_ffmpeg"] == [], "성공 슬롯 잔류"

    view.console.append("node 10%", component_id="deps_node", is_progress=True)
    fail_ev = LogEvent(stage="DEPS", status="FAIL", scope="node",
                       msg="download failed", is_status=False, is_error=True,
                       component_id="deps_node")
    log_mirror.render_concise(view, fail_ev, is_status=False, is_error=True)
    kept = [e for e in view.console._buffer
            if e.get("component_id") == "deps_node"]
    assert len(kept) == 1 and kept[0]["is_error"] is True, "실패 줄이 사라졌다"


def test_no_progress_lines_in_f12_at_all():
    """[v3.12.7 계약 변경] 진행 틱은 F12에 전혀 쌓이지 않는다.

    이전 계약은 "F12에서 중복 없이 1줄"이었다. 이제는 아예 0줄이다 —
    병렬 수급 중 4개 컴포넌트의 바가 섞여 판독을 가렸고, F12는 원문 창고
    (CLI/Network)라는 목적이 더 강하기 때문이다.
    """
    full = []
    fn = lambda ev, is_status: full.append(ev)
    raw_log.subscribe_full(fn)
    raw_log.flush(timeout=0.5)
    try:
        for pct in (25, 50, 75, 100):
            raw_log.raw("f12", emit_component("DEPS", "RUN", "ffmpeg", msg=f"{pct}% bar"),
                        is_status=True, is_progress=True, to_tui=True,
                        component_id="deps_ffmpeg")
        raw_log.flush(timeout=1.0)
        assert not any(getattr(e, "is_progress", False) for e in full), f"F12에 진행 틱이 {len(full)}줄 쌓였다"
    finally:
        with raw_log._dispatcher._lock:
            if fn in raw_log._dispatcher._full_subs:
                raw_log._dispatcher._full_subs.remove(fn)
        raw_log.flush(timeout=0.5)


def test_f12_buffer_snapshot_replaces_progress_ticks():
    """F12 append-only (§5-33 개정): 창고는 덮어쓰지 않는다.

    [개정 사유 — 실측] 상태줄 제자리 교체가 찍힌 줄을 지웠다
    (analyzing...가 분석 카드 결과줄을 먹음). Single-Line In-Place는
    TUI concise가 전담, F12 버퍼·다이얼로그는 전량 적재한다.
    """
    from minint.foundation.diagnostics.log_event import LogEvent
    from minint.ui.main_window import MainWindow

    class FakeWin:
        def __init__(self):
            self.appended = []
        def append(self, msg, is_status=False, component_id=None, **kw):
            self.appended.append((msg, is_status, component_id))
        def isVisible(self):
            return True

    class FakeMainWindow:
        from collections import deque
        from typing import ClassVar
        _full_log_buf: ClassVar = deque(maxlen=4096)

    FakeMainWindow._mirror_full_log = MainWindow._mirror_full_log

    events = []
    for pct in (25, 50, 75, 100):
        ev = LogEvent(stage="DEPS", status="RUN", scope="ffmpeg", msg=f"{pct}%",
                      is_status=True, is_progress=True, component_id="deps_ffmpeg")
        events.append(ev)

    # 직접 미러 4개 → 버퍼도 4개 적재 (치환 금지).
    m = FakeMainWindow()
    for ev in events:
        FakeMainWindow._mirror_full_log(
            m, ev.msg, is_status=True, component_id="deps_ffmpeg"
        )

    assert len(m._full_log_buf) == 4
    assert "100%" in m._full_log_buf[-1]

    # F12 창이 보일 때 진행 메시지도 그대로 전달된다.
    win = FakeWin()
    FakeMainWindow.verbose_win = win
    for ev in events:
        FakeMainWindow._mirror_full_log(
            FakeMainWindow(), ev.msg, is_status=True, component_id="deps_ffmpeg"
        )
    assert len(win.appended) == 4
    assert win.appended[-1][2] == "deps_ffmpeg"
    assert all(a[1] is True for a in win.appended)  # is_status 진행 틱


def test_f12_archive_keeps_status_followed_lines():
    """분석 시퀀스 실측 재현 — analyzing...가 결과줄을 먹지 않는다."""
    from minint.ui.main_window import MainWindow

    class FakeMainWindow:
        from collections import deque
        from typing import ClassVar
        _full_log_buf: ClassVar = deque(maxlen=4096)

    FakeMainWindow._mirror_full_log = MainWindow._mirror_full_log

    m = FakeMainWindow()
    seq = [
        ("analyzing...", True, None),
        ("[c] · title", True, None),
        ("▪ 720p CLIP", False, "analysis-stream-spec-3"),
        ("analyzing...", True, None),
    ]
    for msg, st, cid in seq:
        FakeMainWindow._mirror_full_log(m, msg, is_status=st, component_id=cid)
    bodies = [b.split("] ", 1)[-1] for b in m._full_log_buf]
    assert bodies == [s[0] for s in seq]


def test_f12_full_history_excludes_progress_ticks():
    """[v3.12.7 계약 변경] full_events ring도 진행 틱을 담지 않는다.

    [변경 전] "전량 보존은 dispatcher full_events ring이 담당"이었다.
    [변경 후] 진행 틱은 TUI 전용이므로 ring에도 들어가지 않는다.
    원문(CLI/Network)만 담는다.
    """
    from minint.foundation.diagnostics import raw_log_handler as raw_log
    from minint.foundation.diagnostics.log_emitter_service import emit_component

    seen = []
    fn = lambda ev, is_status: seen.append(ev)
    raw_log.subscribe_full(fn)
    try:
        for pct in (25, 50, 75, 100):
            raw_log.raw("f12", emit_component("DEPS", "RUN", "ffmpeg", msg=f"{pct}% bar"),
                        is_status=True, is_progress=True, to_tui=True,
                        component_id="deps_ffmpeg")
        raw_log.flush(timeout=1.0)
        progress_in_f12 = [
            e for e in seen if getattr(e, "is_progress", False)
        ]
        assert progress_in_f12 == [], (
            f"F12 구독자에 진행 틱이 {len(progress_in_f12)}건 전달됐다"
        )
    finally:
        with raw_log._dispatcher._lock:
            if fn in raw_log._dispatcher._full_subs:
                raw_log._dispatcher._full_subs.remove(fn)
        raw_log.flush(timeout=0.5)


