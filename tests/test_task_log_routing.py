"""Per-task Log 라우팅 계약 — F12와 카드 로그의 경계 (v4.0.0 Phase 6).

[계약]
- 파일 히스토리 = 전량(진행 하트비트만 제외). 사후 grep의 유일한 증거.
- F12           = 시스템 로그 + 태스크 시작/완료(lifecycle).
- 카드 로그     = 그 태스크의 상세 + 시작/완료.
- TUI           = 이 변경과 무관 (to_tui 술어 무접촉).

[왜 이 테스트가 필요한가]
태스크 상세를 F12에서 빼는 순간, 같은 술어를 쓰던 파일 히스토리에서도
같이 빠질 수 있다. 실패 모드가 "조용한 증거 소실"이라 눈으로는 안 보인다.
"""
from minint.foundation.diagnostics import log_history
from minint.foundation.diagnostics.log_event import LogEvent
from minint.foundation.diagnostics.raw_log_handler import (
    _RawDispatcher,
    task_id_from_slot,
)


def _event(**kw):
    base = {"stage": "DL", "status": "OK", "scope": "YT", "msg": "line"}
    base.update(kw)
    return LogEvent(**base)


class TestSlotDerivation:
    def test_task_slots(self):
        assert task_id_from_slot("dl_task_abc123") == "abc123"
        assert task_id_from_slot("batch_task_abc123") == "abc123"
        assert task_id_from_slot("dl_batch_b7") == "batch:b7"

    def test_non_task_slots(self):
        assert task_id_from_slot("dl_progress") is None
        assert task_id_from_slot("deps_ytdlp") is None
        assert task_id_from_slot("") is None
        assert task_id_from_slot(None) is None

    def test_raw_derives_and_explicit_wins(self):
        from minint.foundation.diagnostics import raw_log_handler as raw_log

        seen = []

        def _sub(tid, ev):
            seen.append((tid, ev.task_id))

        raw_log.subscribe_task(_sub)
        try:
            raw_log.raw("dl", _event(msg="a"), to_tui=False,
                        component_id="dl_task_t1")
            raw_log.raw("dl", _event(msg="b", task_id="explicit"),
                        to_tui=False, component_id="dl_task_t1")
            raw_log.flush(timeout=2)
        finally:
            raw_log.unsubscribe_task(_sub)
        assert ("t1", "t1") in seen
        assert ("explicit", "explicit") in seen


class TestYtLoggerBridgeSlot:
    """yt-dlp 원문의 귀속 — 슬롯이 있으면 카드로, 없으면 시스템 로그로."""

    def test_ytdlp_line_attributed_to_task(self):
        from minint.foundation.diagnostics import raw_log_handler as raw_log
        from minint.infra.ytdlp.logger_bridge import YtLoggerBridge

        f12, task = [], []

        def _f(ev, is_status=False):
            f12.append(ev)

        def _t(tid, ev):
            task.append((tid, ev.msg))

        raw_log.subscribe_full(_f)
        raw_log.subscribe_task(_t)
        try:
            YtLoggerBridge(slot_fn=lambda: "dl_task_t1").info(
                "[youtube] Extracting URL: x")
            YtLoggerBridge().info("system line")
            raw_log.flush(timeout=2)
        finally:
            raw_log.unsubscribe_full(_f)
            raw_log.unsubscribe_task(_t)

        assert ("t1", "[youtube] Extracting URL: x") in task
        assert [e.msg for e in f12] == ["system line"]

    def test_slot_fn_failure_degrades_to_system_log(self):
        from minint.foundation.diagnostics import raw_log_handler as raw_log
        from minint.infra.ytdlp.logger_bridge import YtLoggerBridge

        f12 = []

        def _f(ev, is_status=False):
            f12.append(ev)

        def _boom():
            raise RuntimeError("no ctx")

        raw_log.subscribe_full(_f)
        try:
            YtLoggerBridge(slot_fn=_boom).info("survives")
            raw_log.flush(timeout=2)
        finally:
            raw_log.unsubscribe_full(_f)
        assert [e.msg for e in f12] == ["survives"]


class TestLifecycleEmission:
    """T-L4 — 시작/완료 표식이 전역과 카드 양쪽에 남는가."""

    def test_seed_analysis_status_is_lifecycle_and_attributed(self):
        from types import SimpleNamespace

        from minint.control.analyze_coordinator import AnalyzeCoordinator
        from minint.foundation.diagnostics import raw_log_handler as raw_log

        captured = []
        win = SimpleNamespace(
            append_concise_log=lambda ev, *a, **k: captured.append(ev),
            _platform_of_url=lambda *a, **k: "YT",
            base_anim_url="",
        )
        AnalyzeCoordinator(win).seed_analysis_status(
            "https://youtu.be/abcdefghijk", task_id="t7")
        raw_log.flush(timeout=2)

        ev = captured[0]
        assert ev.task_id == "t7"
        assert ev.lifecycle is True

    def test_dl_start_is_lifecycle_and_attributed(self):
        from types import SimpleNamespace

        from minint.control.download_starter import DownloadStarter
        from minint.foundation.diagnostics import raw_log_handler as raw_log

        task_seen, f12 = [], []

        def _t(tid, ev):
            task_seen.append((tid, ev.msg, ev.lifecycle))

        def _f(ev, is_status=False):
            f12.append(ev)

        raw_log.subscribe_task(_t)
        raw_log.subscribe_full(_f)
        try:
            DownloadStarter(SimpleNamespace())._emit_dl_start(
                SimpleNamespace(task_id="t9", platform="YT", title="T"))
            raw_log.flush(timeout=2)
        finally:
            raw_log.unsubscribe_task(_t)
            raw_log.unsubscribe_full(_f)

        assert task_seen == [("t9", "download started · T", True)]
        assert [e.task_id for e in f12] == ["t9"], (
            "시작 표식이 전역 로그(F12)에서 사라졌다")


class TestDispatchRouting:
    def setup_method(self):
        self.d = _RawDispatcher()
        self.f12, self.task = [], []
        self.d.subscribe_full(lambda ev, is_status=False: self.f12.append(ev))
        self.d.subscribe_task(lambda tid, ev: self.task.append((tid, ev)))
        self.files = []
        self._orig_log = log_history.log
        log_history.log = lambda msg, level="INFO", **kw: self.files.append(msg)

    def teardown_method(self):
        log_history.log = self._orig_log
        self.d.shutdown()

    def test_system_event_goes_to_f12_and_file_only(self):
        ev = _event(msg="environment ready")
        self.d._dispatch(ev, to_tui=False)
        assert [e.msg for e in self.f12] == ["environment ready"]
        assert self.task == []
        assert any("environment ready" in f for f in self.files)

    def test_task_detail_goes_to_card_and_file_not_f12(self):
        ev = _event(msg="[youtube] Extracting URL", task_id="t1")
        self.d._dispatch(ev, to_tui=False)
        assert self.f12 == []
        assert [(tid, e.msg) for tid, e in self.task] == [
            ("t1", "[youtube] Extracting URL")]
        assert any("Extracting URL" in f for f in self.files), (
            "태스크 상세가 파일 히스토리에서 사라졌다 — 사후 증거 소실")

    def test_lifecycle_goes_everywhere(self):
        ev = _event(msg="started", task_id="t1", lifecycle=True)
        self.d._dispatch(ev, to_tui=False)
        assert [e.msg for e in self.f12] == ["started"]
        assert [(tid, e.msg) for tid, e in self.task] == [("t1", "started")]
        assert any("started" in f for f in self.files)

    def test_progress_heartbeat_reaches_no_log(self):
        ev = _event(msg="42%", task_id="t1", is_progress=True)
        self.d._dispatch(ev, to_tui=True)
        assert self.f12 == []
        assert self.task == []
        assert self.files == []

    def test_lifecycle_progress_is_still_a_lifecycle(self):
        """결론줄은 is_progress로 TUI 슬롯을 닫으면서 동시에 생애주기다."""
        ev = _event(msg="done", task_id="t1", is_progress=True, lifecycle=True)
        self.d._dispatch(ev, to_tui=True)
        assert [e.msg for e in self.f12] == ["done"]
        assert [e.msg for _, e in self.task] == ["done"]
