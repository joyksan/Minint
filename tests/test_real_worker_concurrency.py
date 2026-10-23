### test_real_worker_concurrency.py - 진짜 QThread 워커 동시성 증명
"""Slice 4: TaskManager + 실제 DownloadWorker 2대가 겹쳐 돈다.

- 네트워크 경계만 스텁(`expand_targets`·`download_target`·커밋·finalize).
  스레드·브릿지·슬롯·펌프는 전부 진짜다.
- rendezvous barrier로 겹침을 결정적으로 증명한다 (운이 아니다).
- 틱은 실제 `emit_progress_tick` 경로로 태스크 슬롯에 귀속된다.
"""
from __future__ import annotations

import threading
import time
from unittest.mock import Mock, patch

from minint.control.task_manager import TaskManager
from minint.core.task_model import DownloadTask, TaskState


def _ready_tm(tmp_path, **kwargs):
    return TaskManager(cfg={"download_path": str(tmp_path)}, **kwargs)


def _ready_task(url: str, task_id: str) -> DownloadTask:
    return DownloadTask(
        url=url, task_id=task_id, platform="YOUTUBE", state=TaskState.READY
    )


def _pump_until(qapp, cond, timeout_s: float = 20.0) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        qapp.processEvents()
        if cond():
            return True
        time.sleep(0.02)
    qapp.processEvents()
    return bool(cond())


class TestRealWorkerOverlap:
    def test_two_workers_overlap_with_isolated_slots(self, qapp, tmp_path) -> None:
        from minint.pipeline import progress_emitter_service as _pe
        from minint.workers import downloader

        barrier = threading.Barrier(2, timeout=15.0)
        entered: set[str] = set()
        seen: list = []
        lock = threading.Lock()

        def fake_download_target(ctx, item, failed_targets, skip_targets):
            entered.add(ctx.task_id)
            barrier.wait(timeout=15.0)
            for done in (50.0, 100.0):
                _pe.emit_progress_tick(
                    ctx,
                    {
                        "filename": f"/tmp/{ctx.task_id}.mp4",
                        "downloaded_bytes": done,
                        "total_bytes": 100.0,
                    },
                )
                time.sleep(0.15)
            return True

        def capture(tag, ev, **kwargs):
            with lock:
                seen.append((kwargs.get("component_id"), kwargs.get("is_progress")))

        finished = []
        with (
            patch.object(downloader._td, "expand_targets", lambda c: c.targets),
            patch.object(downloader._td, "download_target", fake_download_target),
            patch.object(downloader, "_commit_to_media_library", Mock()),
            patch.object(downloader._fin, "finalize", Mock(return_value=True)),
            patch.object(downloader.raw_log, "raw", capture),
        ):
            tm = _ready_tm(tmp_path, max_concurrent=2)
            tm.all_tasks_finished.connect(lambda: finished.append(True))
            tm.add_task(_ready_task("https://youtu.be/real_0", "t0"))
            tm.add_task(_ready_task("https://youtu.be/real_1", "t1"))
            ok = _pump_until(qapp, lambda: tm.running_count == 0)
            for z in list(tm._zombies):
                try:
                    if z.isRunning():
                        z.wait(5000)
                except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
                    logger.debug("noqa: BLE001, S110 — 정리 실패 무시", exc_info=True)
                    pass

        assert ok, "워커가 시간 안에 끝나지 않았다"
        # barrier를 통과했다는 건 두 스레드가 겹쳐 살아있었다는 뜻이다
        assert entered == {"t0", "t1"}
        slots = {cid for cid, _ in seen if cid}
        assert "dl_task_t0" in slots, f"t0 슬롯 무: {sorted(slots)}"
        assert "dl_task_t1" in slots, f"t1 슬롯 무: {sorted(slots)}"
        assert tm.get_task("t0").state == TaskState.FINISHED
        assert tm.get_task("t1").state == TaskState.FINISHED
        assert finished == [True]

    def test_abort_kills_only_its_worker(self, qapp, tmp_path) -> None:
        from minint.pipeline import progress_emitter_service as _pe
        from minint.workers import downloader

        entered: dict[str, threading.Event] = {
            "t0": threading.Event(),
            "t1": threading.Event(),
        }
        seen: list = []
        lock = threading.Lock()

        def fake_download_target(ctx, item, failed_targets, skip_targets):
            entered[ctx.task_id].set()
            if ctx.task_id == "t0":
                deadline = time.monotonic() + 10.0
                while time.monotonic() < deadline:
                    if ctx.state.get("canceled"):
                        raise _pe.UserCanceledDownload()
                    time.sleep(0.05)
                return True
            for done in (50.0, 100.0):
                _pe.emit_progress_tick(
                    ctx,
                    {
                        "filename": "/tmp/t1.mp4",
                        "downloaded_bytes": done,
                        "total_bytes": 100.0,
                    },
                )
                time.sleep(0.15)
            return True

        def capture(tag, ev, **kwargs):
            with lock:
                seen.append((kwargs.get("component_id"), kwargs.get("is_progress")))

        created: dict[str, object] = {}
        real_factory = TaskManager._default_worker_factory

        def factory(*args, **kwargs):
            w = real_factory(*args, **kwargs)
            targets = kwargs.get("targets") or (args[0] if args else [])
            created[targets[0]] = w
            return w

        with (
            patch.object(downloader._td, "expand_targets", lambda c: c.targets),
            patch.object(downloader._td, "download_target", fake_download_target),
            patch.object(downloader, "_commit_to_media_library", Mock()),
            patch.object(downloader._fin, "finalize", Mock(return_value=True)),
            patch.object(downloader.raw_log, "raw", capture),
        ):
            tm = TaskManager(
                cfg={"download_path": str(tmp_path)},
                max_concurrent=2,
                worker_factory=factory,
            )
            tm.add_task(_ready_task("https://youtu.be/real_0", "t0"))
            tm.add_task(_ready_task("https://youtu.be/real_1", "t1"))
            assert _pump_until(
                qapp,
                lambda: entered["t0"].is_set() and entered["t1"].is_set(),
                timeout_s=15.0,
            ), "두 워커가 모두 진입하지 않았다"
            tm.abort_task("t0")
            ok = _pump_until(qapp, lambda: tm.running_count == 0, timeout_s=20.0)
            for w in list(created.values()):
                try:
                    if w.isRunning():
                        w.wait(5000)
                except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
                    logger.debug("noqa: BLE001, S110 — 정리 실패 무시", exc_info=True)
                    pass

        assert ok, "남은 워커가 시간 안에 끝나지 않았다"
        assert tm.get_task("t0").state == TaskState.ABORTED
        assert tm.get_task("t1").state == TaskState.FINISHED
        slots = {cid for cid, _ in seen if cid}
        assert "dl_task_t1" in slots, f"t1 틱 실종: {sorted(slots)}"
