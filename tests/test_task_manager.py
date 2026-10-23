### test_task_manager.py - TaskManager 단위 테스트
from __future__ import annotations

from types import SimpleNamespace

from PySide6.QtCore import QObject, Signal

from minint.control.task_manager import TaskManager
from minint.core.task_model import DownloadTask, TaskState


class MockWorker(QObject):
    """단위 테스트용 가짜 다운로드 워커."""

    finished_all = Signal(int, int)

    def __init__(
        self,
        targets: list,
        cfg: dict,
        canceled_signal: Signal | None = None,
        paused_signal: Signal | None = None,
        skip_signal: Signal | None = None,
        **kwargs,
    ) -> None:
        super().__init__()
        self.targets = targets
        self.cfg = cfg
        self._running = False
        self._interrupted = False
        self._live_state = {"canceled": False, "paused": False, "skip": False}

        if canceled_signal is not None:
            canceled_signal.connect(self._on_canceled)
        if paused_signal is not None:
            paused_signal.connect(self._on_paused)
        if skip_signal is not None:
            skip_signal.connect(self._on_skip)

    def _on_canceled(self, val: bool) -> None:
        self._live_state["canceled"] = bool(val)

    def _on_paused(self, val: bool) -> None:
        self._live_state["paused"] = bool(val)

    def _on_skip(self, val: bool) -> None:
        self._live_state["skip"] = bool(val)

    def isRunning(self) -> bool:
        return self._running

    def start(self) -> None:
        self._running = True

    def requestInterruption(self) -> None:
        self._interrupted = True

    def simulate_finish(self, success_count: int = 1, fail_count: int = 0) -> None:
        self._running = False
        self.finished_all.emit(success_count, fail_count)


class TestTaskManagerQueueAndConcurrency:
    """동시성 제어 및 FIFO 대기열 큐잉 검증."""

    def test_concurrency_limit_and_fifo_pumping(self) -> None:
        created_workers: list[MockWorker] = []

        def worker_factory(*args, **kwargs) -> MockWorker:
            w = MockWorker(*args, **kwargs)
            created_workers.append(w)
            return w

        tm = TaskManager(max_concurrent=2, worker_factory=worker_factory)

        tasks = [DownloadTask(url=f"https://youtu.be/test_{i}", task_id=f"t{i}") for i in range(5)]

        for t in tasks:
            tm.add_task(t)

        assert tm.running_count == 2
        assert tm.queued_count == 3
        assert tm.total_count == 5

        # t0, t1만 기동되고 t2, t3, t4는 대기 상태여야 함
        assert tm.get_task("t0").state == TaskState.DOWNLOADING
        assert tm.get_task("t1").state == TaskState.DOWNLOADING
        assert tm.get_task("t2").state == TaskState.QUEUED
        assert tm.get_task("t3").state == TaskState.QUEUED
        assert tm.get_task("t4").state == TaskState.QUEUED

        # t0 완료 시뮬레이션 -> t2가 자동으로 시작되어야 함
        w0 = created_workers[0]
        w0.simulate_finish(success_count=1, fail_count=0)

        assert tm.get_task("t0").state == TaskState.FINISHED
        assert tm.running_count == 2
        assert tm.queued_count == 2
        assert tm.get_task("t2").state == TaskState.DOWNLOADING

        # t1 완료 시뮬레이션 -> t3가 자동으로 시작되어야 함
        w1 = created_workers[1]
        w1.simulate_finish(success_count=1, fail_count=0)

        assert tm.get_task("t1").state == TaskState.FINISHED
        assert tm.running_count == 2
        assert tm.queued_count == 1
        assert tm.get_task("t3").state == TaskState.DOWNLOADING


class TestTaskManagerIsolationAndAbort:
    """개별 작업 중단(Abort) 및 격리성 검증."""

    def test_abort_running_task_isolates_others(self) -> None:
        created_workers: dict[str, MockWorker] = {}

        def worker_factory(*args, **kwargs) -> MockWorker:
            w = MockWorker(*args, **kwargs)
            targets = kwargs.get("targets") or (args[0] if args else [])
            created_workers[targets[0]] = w
            return w

        tm = TaskManager(max_concurrent=2, worker_factory=worker_factory)

        t0 = DownloadTask(url="https://youtu.be/task_0", task_id="t0")
        t1 = DownloadTask(url="https://youtu.be/task_1", task_id="t1")
        t2 = DownloadTask(url="https://youtu.be/task_2", task_id="t2")

        tm.add_task(t0)
        tm.add_task(t1)
        tm.add_task(t2)

        assert tm.running_count == 2
        assert tm.get_task("t0").state == TaskState.DOWNLOADING
        assert tm.get_task("t1").state == TaskState.DOWNLOADING
        assert tm.get_task("t2").state == TaskState.QUEUED

        w0 = created_workers["https://youtu.be/task_0"]
        w1 = created_workers["https://youtu.be/task_1"]

        # t0 abort 실행
        state_changes: list[tuple[str, TaskState]] = []
        tm.task_state_changed.connect(lambda tid, st: state_changes.append((tid, st)))

        res = tm.abort_task("t0")
        assert res is True
        assert tm.get_task("t0").state == TaskState.ABORTED

        # 격리성 검증: w0만 canceled이고 w1은 영향 없어야 함
        assert w0._live_state["canceled"] is True
        assert w0._interrupted is True
        assert w1._live_state["canceled"] is False
        assert w1._interrupted is False
        assert tm.get_task("t1").state == TaskState.DOWNLOADING

        # t0가 중단되면서 빈 슬롯에 대기열의 t2가 즉시 시작되어야 함
        assert tm.running_count == 2
        assert tm.queued_count == 0
        assert tm.get_task("t2").state == TaskState.DOWNLOADING

    def test_abort_queued_task(self) -> None:
        tm = TaskManager(max_concurrent=1, worker_factory=lambda *a, **kw: MockWorker(*a, **kw))

        t0 = DownloadTask(url="https://youtu.be/task_0", task_id="t0")
        t1 = DownloadTask(url="https://youtu.be/task_1", task_id="t1")

        tm.add_task(t0)
        tm.add_task(t1)

        assert tm.get_task("t1").state == TaskState.QUEUED
        assert "t1" in tm._queue

        res = tm.abort_task("t1")
        assert res is True
        assert tm.get_task("t1").state == TaskState.ABORTED
        assert "t1" not in tm._queue


class TestTaskManagerPauseResumeRetry:
    """일시정지, 재개, 재시도 제어 검증."""

    def test_pause_and_resume_lifecycle(self) -> None:
        created_workers: list[MockWorker] = []

        def worker_factory(*args, **kwargs) -> MockWorker:
            w = MockWorker(*args, **kwargs)
            created_workers.append(w)
            return w

        tm = TaskManager(max_concurrent=1, worker_factory=worker_factory)

        t0 = DownloadTask(url="https://youtu.be/task_0", task_id="t0")
        t1 = DownloadTask(url="https://youtu.be/task_1", task_id="t1")

        tm.add_task(t0)
        tm.add_task(t1)

        assert tm.get_task("t0").state == TaskState.DOWNLOADING
        assert tm.get_task("t1").state == TaskState.QUEUED

        # t0 pause
        assert tm.pause_task("t0") is True
        assert tm.get_task("t0").state == TaskState.PAUSED
        assert created_workers[0]._live_state["paused"] is True

        # t0가 pause되면서 슬롯이 양보되어 t1이 시작되어야 함
        assert tm.get_task("t1").state == TaskState.DOWNLOADING
        assert tm.running_count == 1

        # t0 resume -> 대기열 진입
        assert tm.resume_task("t0") is True
        assert tm.get_task("t0").state == TaskState.READY
        assert tm.queued_count == 1

        # t1 완료 시뮬레이션 -> t0가 다시 시작되어야 함
        created_workers[1].simulate_finish(1, 0)
        assert tm.get_task("t1").state == TaskState.FINISHED
        assert tm.get_task("t0").state == TaskState.DOWNLOADING

    def test_retry_failed_task(self) -> None:
        worker_ref: list[MockWorker] = []

        def worker_factory(*args, **kwargs) -> MockWorker:
            w = MockWorker(*args, **kwargs)
            worker_ref.append(w)
            return w

        tm = TaskManager(max_concurrent=1, worker_factory=worker_factory)
        t0 = DownloadTask(url="https://youtu.be/task_0", task_id="t0")
        tm.add_task(t0)

        # 실패 시뮬레이션
        worker_ref[0].simulate_finish(success_count=0, fail_count=1)
        assert tm.get_task("t0").state == TaskState.FAILED

        # 재시도
        assert tm.retry_task("t0") is True
        assert tm.get_task("t0").state == TaskState.DOWNLOADING
        assert tm.running_count == 1


class TestTaskManagerProgressAndSignals:
    """진행률 라우팅 및 완료 시그널 검증."""

    def test_progress_routing(self) -> None:
        tm = TaskManager(max_concurrent=1, worker_factory=lambda *a, **kw: MockWorker(*a, **kw))
        t0 = DownloadTask(url="https://youtu.be/task_0", task_id="t0")
        tm.add_task(t0, auto_start=False)

        received_progress: list[dict] = []
        tm.task_progress.connect(lambda tid, p: received_progress.append(p))

        tm.update_task_progress("t0", pct=45.5, speed="12.3MB/s", eta="00:15", file_name="video.mp4")

        assert len(received_progress) == 1
        payload = received_progress[0]
        assert payload["percent"] == 45.5
        assert payload["speed"] == "12.3MB/s"
        assert payload["eta"] == "00:15"
        assert payload["file_name"] == "video.mp4"
        assert t0.progress_pct == 45.5

    def test_all_tasks_finished_signal(self) -> None:
        created_workers: list[MockWorker] = []

        def worker_factory(*args, **kwargs) -> MockWorker:
            w = MockWorker(*args, **kwargs)
            created_workers.append(w)
            return w

        tm = TaskManager(max_concurrent=2, worker_factory=worker_factory)
        t0 = DownloadTask(url="https://youtu.be/task_0", task_id="t0")
        t1 = DownloadTask(url="https://youtu.be/task_1", task_id="t1")

        all_finished_called = False

        def _on_all():
            nonlocal all_finished_called
            all_finished_called = True

        tm.all_tasks_finished.connect(_on_all)

        tm.add_task(t0)
        tm.add_task(t1)

        assert not all_finished_called
        created_workers[0].simulate_finish(1, 0)
        assert not all_finished_called
        created_workers[1].simulate_finish(1, 0)
        assert all_finished_called is True


class TestTaskManagerLifecycleAndCleanup:
    """태스크 제거, 수동 기동, 셧다운 검증."""

    def test_remove_task_aborts_and_cleans_up(self) -> None:
        created_workers: list[MockWorker] = []

        def worker_factory(*args, **kwargs) -> MockWorker:
            w = MockWorker(*args, **kwargs)
            created_workers.append(w)
            return w

        tm = TaskManager(max_concurrent=1, worker_factory=worker_factory)
        t0 = DownloadTask(url="https://youtu.be/task_0", task_id="t0")
        t1 = DownloadTask(url="https://youtu.be/task_1", task_id="t1")

        removed_ids: list[str] = []
        tm.task_removed.connect(lambda tid: removed_ids.append(tid))

        tm.add_task(t0)
        tm.add_task(t1)

        assert tm.running_count == 1
        assert tm.queued_count == 1

        # 실행 중인 t0 제거
        res = tm.remove_task("t0")
        assert res is True
        assert "t0" in removed_ids
        assert tm.get_task("t0") is None
        assert created_workers[0]._live_state["canceled"] is True

        # t0 제거로 슬롯이 비어서 t1이 기동되어야 함
        assert tm.running_count == 1
        assert tm.get_task("t1").state == TaskState.DOWNLOADING

        # 대기 중이 아닌 임의의 존재하지 않는 태스크 제거 시 False
        assert tm.remove_task("nonexistent") is False

    def test_manual_start_task(self) -> None:
        created_workers: list[MockWorker] = []

        def worker_factory(*args, **kwargs) -> MockWorker:
            w = MockWorker(*args, **kwargs)
            created_workers.append(w)
            return w

        tm = TaskManager(max_concurrent=1, worker_factory=worker_factory)
        t0 = DownloadTask(url="https://youtu.be/task_0", task_id="t0")
        tm.add_task(t0, auto_start=False)

        assert tm.running_count == 0
        assert tm.queued_count == 0
        assert tm.get_task("t0").state == TaskState.QUEUED

        # 수동 기동
        assert tm.start_task("t0") is True
        assert tm.running_count == 1
        assert tm.get_task("t0").state == TaskState.DOWNLOADING

    def test_shutdown_aborts_all_active_workers(self) -> None:
        created_workers: list[MockWorker] = []

        def worker_factory(*args, **kwargs) -> MockWorker:
            w = MockWorker(*args, **kwargs)
            created_workers.append(w)
            return w

        tm = TaskManager(max_concurrent=2, worker_factory=worker_factory)
        t0 = DownloadTask(url="https://youtu.be/task_0", task_id="t0")
        t1 = DownloadTask(url="https://youtu.be/task_1", task_id="t1")
        t2 = DownloadTask(url="https://youtu.be/task_2", task_id="t2")

        tm.add_task(t0)
        tm.add_task(t1)
        tm.add_task(t2)

        assert tm.running_count == 2
        assert tm.queued_count == 1

        tm.shutdown(wait_ms=10)

        assert tm.queued_count == 0
        assert tm.running_count == 0
        assert created_workers[0]._live_state["canceled"] is True
        assert created_workers[1]._live_state["canceled"] is True
        assert tm.get_task("t0").state == TaskState.ABORTED
        assert tm.get_task("t1").state == TaskState.ABORTED


class TestBatchRegistry:
    """배치 그룹 등록·조회·멤버 역인덱스 검증."""

    def test_create_and_resolve(self) -> None:
        tm = TaskManager(max_concurrent=1)
        tm.add_task(DownloadTask(url="https://youtu.be/a", task_id="t0"), auto_start=False)
        tm.add_task(DownloadTask(url="https://youtu.be/b", task_id="t1"), auto_start=False)
        bid = tm.create_batch(["t0", "t1"], title="플리", v_id="312", a_id="234")
        batch = tm.get_batch(bid)
        assert batch.title == "플리"
        assert (batch.v_id, batch.a_id) == ("312", "234")
        assert tm.batch_of_task("t0") is batch
        assert tm.batch_of_task("nope") is None
        assert [t.task_id for t in tm.batch_members(bid)] == ["t0", "t1"]

    def test_remove_cleans_index(self) -> None:
        tm = TaskManager(max_concurrent=1)
        tm.add_task(DownloadTask(url="https://youtu.be/a", task_id="t0"), auto_start=False)
        bid = tm.create_batch(["t0", "ghost"], title="플리")
        tm.remove_task("t0")
        assert tm.batch_of_task("t0") is None
        assert [t.task_id for t in tm.batch_members(bid)] == []



class TestFinishJudgment:
    """[C-7] 완료 판정 교정 + PAUSED→READY 전이 등록."""

    def _tm_with_downloading(self):
        tm = TaskManager(max_concurrent=2)
        t = DownloadTask(url="https://youtu.be/c7judge01", task_id="tj0",
                         state=TaskState.DOWNLOADING)
        tm.add_task(t, auto_start=False)
        return tm, t

    def test_paused_to_ready_direct(self) -> None:
        t = DownloadTask(url="https://youtu.be/c7pause01",
                         state=TaskState.PAUSED)
        t.transition_to(TaskState.READY)  # 우회 없이 통과해야
        assert t.state == TaskState.READY

    def test_partial_failure_is_failed(self) -> None:
        tm, t = self._tm_with_downloading()
        tm._on_worker_finished("tj0", 1, 9)
        assert t.state == TaskState.FAILED

    def test_zero_zero_is_failed(self) -> None:
        tm, t = self._tm_with_downloading()
        tm._on_worker_finished("tj0", 0, 0)
        assert t.state == TaskState.FAILED

    def test_all_success_is_finished(self) -> None:
        tm, t = self._tm_with_downloading()
        tm._on_worker_finished("tj0", 2, 0)
        assert t.state == TaskState.FINISHED


def test_pot_gate_single_source():
    """[R-2] 게이트 판정 단일 출처 — control 별칭이 동일 함수."""
    import minint.control.analyze_coordinator as _ac
    import minint.control.download_coordinator as _dc
    from minint.core import task_model as _tm

    assert _dc._needs_pot is _tm.needs_pot
    assert _ac._needs_pot is _tm.needs_pot
    assert _tm.needs_pot is not None  # task_manager는 직접명 사용 (별칭 없음)
    import minint.ui.main_window as _mw

    assert not hasattr(_mw, "_is_same_batch")  # 사본 삭제 (유일 호출부는 coordinator)
    assert callable(_dc._is_same_batch)


def test_adopt_analysis_result_fills_and_emits():
    """[G-2a] 귀속은 상태머신 — 필드 채움·READY·adopted 방출."""
    tm = TaskManager()
    t = DownloadTask(url="https://youtu.be/aaa111BBB22", state=TaskState.ANALYZING)
    tm.add_task(t, auto_start=False)
    seen = []
    tm.analysis_adopted.connect(seen.append)
    tid = tm.adopt_analysis_result(
        "https://www.youtube.com/watch?v=aaa111BBB22",
        info={"title": "T", "uploader": "U"},
        variants=[{"id": "1"}],
        platform="YT", kind="vod")
    assert tid == t.task_id
    assert (t.title, t.author, t.platform, t.kind) == ("T", "U", "YT", "vod")
    assert t.variants == [{"id": "1"}]
    assert t.state == TaskState.READY
    assert seen == [t.task_id]
    # 미매칭은 조용히 None.
    assert tm.adopt_analysis_result("https://youtu.be/zzz999YYY00", info={}) is None


def test_same_target_contract():
    """[C-8] 매칭 단일 출처 — 홈/탭 분리 + 변형 통합."""
    from minint.core.url_normalizer import same_target

    assert same_target(
        "https://www.youtube.com/@foo",
        "https://www.youtube.com/@foo/videos") is False
    assert same_target(
        "https://youtu.be/abcDEFghijk",
        "https://www.youtube.com/watch?v=abcDEFghijk") is True
    assert same_target(
        "https://www.youtube.com/watch?v=abcDEFghijk&t=10s",
        "https://www.youtube.com/watch?v=abcDEFghijk") is True
    assert same_target("", "https://youtu.be/abcDEFghijk") is False


def test_server_warm_caches_observation(monkeypatch):
    """[W-10/P-3] 5s 내 재핑 없음 + 만료 후 재관측."""
    import time

    import minint.control.download_coordinator as _dc

    calls = []
    monkeypatch.setattr(_dc, "server_ping", lambda: calls.append(1) or True)
    _dc._LAST_PING[0] = 0.0
    assert _dc._server_warm() is True
    assert _dc._server_warm() is True
    assert len(calls) == 1
    _dc._LAST_PING[0] = time.monotonic() - 6.0
    assert _dc._server_warm() is True
    assert len(calls) == 2


class TestAbsorb:
    """[W-13/M11] 결론 흡수 전이 parity — SKIP/DONE/FAIL + miss."""

    def _tm(self):
        from minint.control.task_manager import TaskManager

        tm = TaskManager(max_concurrent=2)
        t = DownloadTask(url="https://youtu.be/absorb0001", task_id="ta0",
                         state=TaskState.DOWNLOADING)
        tm.add_task(t, auto_start=False)
        return tm, t

    def test_absorb_skip(self) -> None:
        tm, t = self._tm()
        assert tm.absorb_skip("ta0") is t
        assert t.state == TaskState.FINISHED
        assert t.skipped is True

    def test_absorb_done(self) -> None:
        tm, t = self._tm()
        assert tm.absorb_done("ta0", media_ref="/tmp/x.mp4") is t
        assert t.state == TaskState.FINISHED
        assert t.skipped is False
        assert t.file_path == "/tmp/x.mp4"

    def test_absorb_fail(self) -> None:
        tm, t = self._tm()
        assert tm.absorb_fail("ta0", msg="boom", error_code="E1") is t
        assert t.state == TaskState.FAILED
        assert t.error_msg == "boom"
        assert t.error_code == "E1"

    def test_absorb_miss_returns_none(self) -> None:
        tm, _t = self._tm()
        assert tm.absorb_skip("nope") is None
        assert tm.absorb_done("nope") is None
        assert tm.absorb_fail("nope") is None


def test_absorb_tick_progress_promotes():
    """[W-14] 틱 승격 + 제목 + 진행률."""
    from minint.control.task_manager import TaskManager

    tm = TaskManager(max_concurrent=2)
    t = DownloadTask(url="https://youtu.be/tick00001", task_id="tt0",
                     state=TaskState.QUEUED)
    tm.add_task(t, auto_start=False)
    got = tm.absorb_tick_progress("tt0", pct=10.0, title="T", speed="1M")
    assert got is not None and got[0] is t and got[1] is True
    assert t.state == TaskState.DOWNLOADING
    assert t.title == "T"
    assert tm.absorb_tick_progress("missing", pct=1.0) is None


def test_absorb_tick_conclusion_fails():
    """[W-14] 결론 실패 즉시 전이 + 원인 기록."""
    from minint.control.task_manager import TaskManager

    tm = TaskManager(max_concurrent=2)
    t = DownloadTask(url="https://youtu.be/tick00002", task_id="tt1",
                     state=TaskState.DOWNLOADING)
    tm.add_task(t, auto_start=False)
    got = tm.absorb_tick_conclusion("tt1", msg="net down",
                                    error_code="E2", is_error=True)
    assert got is t
    assert t.state == TaskState.FAILED
    assert t.error_msg == "net down"
    assert tm.absorb_tick_conclusion("missing") is None


def test_force_retry_finished_skipped_redownloads():
    """명시 R — FINISHED(스킵)도 같은 카드에서 다시 받는다."""
    from minint.control.task_manager import TaskManager
    from minint.core.task_model import DownloadTask, TaskState

    cfgs = []

    def factory(**kw):
        w = MockWorker(**kw)
        cfgs.append(kw.get("cfg", {}))
        return w

    tm = TaskManager(max_concurrent=1, worker_factory=factory)
    t0 = DownloadTask(url="https://youtu.be/task_0", task_id="t0",
                      resolution="1080p60")
    t0.state = TaskState.FINISHED
    t0.skipped = True
    tm.add_task(t0)
    assert tm.retry_task("t0") is False  # force 없으면 거부
    assert tm.retry_task("t0", force=True) is True
    t = tm.get_task("t0")
    assert t.skipped is False
    assert cfgs and cfgs[-1].get("force_redownload") is True
    assert t.force_redownload is False  # spawn 시 cfg로 이동 후 내림


def test_act_retry_analyzed_stays_in_card(qapp):
    """R(분석済み) — 토글 재진입 없이 retry_task(force)로 카드 잔류."""
    from types import SimpleNamespace

    from minint.core.task_model import DownloadTask, TaskState
    from minint.ui.card_action_coordinator import _act_start_retry

    task = DownloadTask(url="https://youtu.be/x", task_id="t9",
                        resolution="1080p60")
    task.state = TaskState.FINISHED
    calls = []
    fake_tm = SimpleNamespace(
        retry_task=lambda tid, force=False: calls.append((tid, force)) or True)
    fake_console = SimpleNamespace()
    win = SimpleNamespace(
        task_manager=fake_tm, console=fake_console,
        action_bar=SimpleNamespace(
            url_input=SimpleNamespace(setText=lambda v: (_ for _ in ()).throw(
                AssertionError("toggle path taken")))),
        toggle_download=lambda: (_ for _ in ()).throw(
            AssertionError("toggle path taken")),
    )
    _act_start_retry(win, task, "t9")
    assert calls == [("t9", True)]


def test_act_start_analyzed_uses_toggle_not_force():
    """▶(분석済み) — 태스크 직접 기동, 입력 재진입 없음."""
    from minint.core.task_model import DownloadTask, TaskState
    from minint.ui.card_action_coordinator import _act_start

    task = DownloadTask(url="https://youtu.be/x", task_id="t8",
                        resolution="1080p60")
    task.state = TaskState.READY
    calls = []
    win = SimpleNamespace(
        task_manager=SimpleNamespace(
            start_task=lambda tid: calls.append(tid) or True),
        console=SimpleNamespace(),
        action_bar=SimpleNamespace(
            url_input=SimpleNamespace(setText=lambda v: (_ for _ in ()).throw(
                AssertionError("input re-entry")))),
        toggle_download=lambda: (_ for _ in ()).throw(
            AssertionError("toggle path taken")),
    )
    _act_start(win, task, "t8")
    assert calls == ["t8"]


def test_intact_check_gates_archive_skip(tmp_path):
    """재생▶ 스킵은 온전품만 — 삭제·조각·0바이트는 통과."""
    from types import SimpleNamespace

    from minint.ui.card_action_coordinator import _intact_on_disk

    url = "https://www.youtube.com/watch?v=Rd78fHWs1j8"
    win = SimpleNamespace(cfg={"download_path": str(tmp_path)})
    assert _intact_on_disk(win, url) is False  # 빈 폴더
    (tmp_path / "title [Rd78fHWs1j8].mp4.part").write_bytes(b"x" * 10)
    assert _intact_on_disk(win, url) is False  # 조각 제외
    (tmp_path / "title [Rd78fHWs1j8].mp4").write_bytes(b"")
    assert _intact_on_disk(win, url) is False  # 0바이트 제외
    (tmp_path / "title [Rd78fHWs1j8].mp4").write_bytes(b"x" * 10)
    assert _intact_on_disk(win, url) is True  # 온전품
    win_nocfg = SimpleNamespace(cfg={})
    assert _intact_on_disk(win_nocfg, url) is True  # 판정불가→스킵 유지


def test_toggle_skips_download_for_carded_targets(qapp):
    """헤더 토글 — 카드 보유 타깃은 기동 안 함 (카드 `>`가 유일)."""
    from types import SimpleNamespace

    from minint.control.download_coordinator import DownloadCoordinator
    from minint.control.gate_state import AppState
    from minint.control.task_manager import TaskManager
    from minint.core.task_model import DownloadTask, TaskState
    from minint.ui.log_console import ConciseLogConsole
    from minint.ui.task_card_console import seed_task_card

    url = "https://www.youtube.com/watch?v=Rd78fHWs1j8"
    tm = TaskManager(max_concurrent=1)
    task = DownloadTask(url=url, task_id="tcard", resolution="1080p60")
    task.state = TaskState.READY
    # [누수 방지] auto_start=True면 실제 DownloadWorker(QThread)가 떠서
    # 진짜 yt-dlp 다운로드를 시작한다 — 이 테스트는 게이트 판정만 본다.
    # 회수되지 않은 워커 스레드가 다음 테스트와 겹치면 워커의 yt-dlp
    # 플러그인 import 중 GC가 비-메인 스레드에서 돌아 SIGSEGV.
    tm.add_task(task, auto_start=False)
    assert tm.running_count == 0  # [누수 가드] 실 DownloadWorker 미기동
    console = ConciseLogConsole()
    seed_task_card(console, task)
    started = []
    win = SimpleNamespace(
        task_manager=tm, console=console, cfg={"remove_duplicates": False},
        extracted_data={}, _analysis_failed=False,
        get_current_app_state=lambda: AppState.IDLE,
        _preflight_deps_check=lambda: True,
        _confirmed_entry_targets=lambda: None,
        action_bar=SimpleNamespace(
            url_input=SimpleNamespace(text=lambda: url)),
        _split_batch_lines=lambda raw: [raw],
        _pick_ctrl=SimpleNamespace(_split_batch_lines=lambda raw: [raw]),
        _batch_for_source_url=lambda u: None,
        enqueue_urls_to_task_manager=lambda urls: [],
        _is_url_analyzed=lambda u: True,
        _pending_download=None,
        _start_ids_for=lambda targets: ("auto", "auto"),
        _start_download=lambda *a: started.append(a),
        update_ui_state=lambda: None,
    )
    # [X-1] 카드 보유 판정은 View 주입점 — 실 로직을 대역에 바인딩한다.
    import types as _types

    from minint.ui.main_window import MainWindow

    win._all_targets_have_cards = _types.MethodType(
        MainWindow._all_targets_have_cards, win)
    coord = DownloadCoordinator.__new__(DownloadCoordinator)
    coord.win = win
    coord.toggle_download()
    assert started == []
    assert tm.running_count == 0  # [누수 가드] 게이트 통과 경로도 워커 미기동


def test_enqueue_archive_skips_collapse_to_one_line(tmp_path, monkeypatch, qapp):
    """아카이브 스킵 — TUI 줄 없음(F12만), 배치 L2·완료줄이 집계."""
    import minint.core.download_archive as mod
    from minint.control.task_manager import TaskManager
    from minint.core.download_archive import DownloadArchive
    from minint.foundation.diagnostics import raw_log_handler as raw_mod
    from minint.ui.card_action_coordinator import enqueue_urls_to_task_manager

    arch = DownloadArchive(tmp_path / "a.db")
    for vid in ("Rd78fHWs1j8", "aaa111BBB22"):
        arch.record(f"https://youtu.be/{vid}")
    monkeypatch.setattr(mod, "_default", arch)
    seen_tui, seen_f12 = [], []
    _cc = lambda ev, *a: seen_tui.append(ev)
    _fc = lambda ev, *a: seen_f12.append(ev)
    raw_mod.subscribe_concise(_cc)
    raw_mod.subscribe_full(_fc)
    try:
        d = tmp_path / "dl"
        d.mkdir()
        for vid in ("Rd78fHWs1j8", "aaa111BBB22"):
            (d / f"t [{vid}].mp4").write_bytes(b"x" * 8)
        win = SimpleNamespace(
            task_manager=TaskManager(max_concurrent=1),
            cfg={"download_path": str(d)},
            extracted_data=None, base_anim_url="",
        )
        out = enqueue_urls_to_task_manager(win, [
            "https://www.youtube.com/watch?v=Rd78fHWs1j8",
            "https://www.youtube.com/watch?v=aaa111BBB22"])
        assert out == []
        raw_mod.flush(timeout=2.0)
        qapp.processEvents()
        assert not [e for e in seen_tui
                    if "already downloaded" in str(getattr(e, "msg", e))]
        assert any("2 already downloaded (skipped)" in str(getattr(e, "msg", e))
                   for e in seen_f12)
    finally:
        raw_mod.unsubscribe_concise(_cc)
        raw_mod.unsubscribe_full(_fc)
        raw_mod.flush(timeout=0.5)
        arch.close()


def test_sync_audio_mode_updates_ready_cards(qapp):
    """오디오 토글 — READY 카드 실시간 연동 (진행분 제외)."""
    from minint.control.task_manager import TaskManager
    from minint.core.task_model import DownloadTask, TaskState
    from minint.ui.log_console import ConciseLogConsole
    from minint.ui.pick_controller import PickController
    from minint.ui.task_card_console import seed_task_card

    tm = TaskManager(max_concurrent=1)
    t = DownloadTask(url="https://youtu.be/x", task_id="t7",
                     resolution="1080p60")
    t.state = TaskState.READY
    t.info = {"audio_only": False}
    tm.add_task(t, auto_start=False)
    d = DownloadTask(url="https://youtu.be/y", task_id="t8")
    d.state = TaskState.DOWNLOADING
    d.info = {"audio_only": False}
    tm.add_task(d)
    console = ConciseLogConsole()
    seed_task_card(console, t)
    qapp.processEvents()
    win = SimpleNamespace(task_manager=tm, console=console,
                          cfg={"audio_only": True})
    pc = PickController.__new__(PickController)
    pc.win = win
    assert pc.sync_audio_mode() == 1
    assert tm.get_task("t7").info["audio_only"] is True
    assert tm.get_task("t8").info["audio_only"] is False
    assert "AUDIO ONLY" in "\n".join(console.text_lines())
