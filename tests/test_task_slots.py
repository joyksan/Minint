### test_task_slots.py - 태스크 귀속 진행 슬롯 배관 단위 테스트
"""Slice 2a: 틱 귀속을 URL 휴리스틱에서 task_id 슬롯으로 옮기는 배관.

- task_id가 있는 ctx는 `dl_task_{id}` / `batch_task_{id}` (epoch 무관).
- task_id가 없으면 기존 epoch 동작 100% 유지 (단일 구 경로 호환).
- DownloadWorker.extract()는 worker._task_id를 ctx로 운반한다.
- "info" 역할은 LOG_COLOR_INFO로 투영된다 (카드 버튼·상태 텍스트용).
"""
from __future__ import annotations

from types import SimpleNamespace

from PySide6.QtCore import QObject, Signal

from minint.control.task_manager import TaskManager
from minint.core.task_model import DownloadTask
from minint.pipeline import progress_emitter_service as pe
from minint.ui.log_console import _role_color
from minint.ui.theme import LOG_COLOR_INFO


class TestTaskSlots:
    def test_task_ctx_prefers_task_slot(self) -> None:
        ctx = SimpleNamespace(task_id="task_ab12cd34", cfg={"_slot_epoch": 7})
        assert pe.dl_slot(ctx) == "dl_task_task_ab12cd34"
        assert pe.batch_slot(ctx) == "batch_task_task_ab12cd34"

    def test_empty_task_id_falls_back_to_epoch(self) -> None:
        assert pe.dl_slot(SimpleNamespace(task_id="", cfg={})) == "dl_progress"
        assert pe.batch_slot(SimpleNamespace(task_id="", cfg={})) == "batch-result"
        ctx = SimpleNamespace(task_id="", cfg={"_slot_epoch": 3})
        assert pe.dl_slot(ctx) == "dl_progress#3"
        assert pe.batch_slot(ctx) == "batch-result#3"

    def test_missing_task_id_attr_falls_back_to_epoch(self) -> None:
        ctx = SimpleNamespace(cfg={})
        assert pe.dl_slot(ctx) == "dl_progress"
        assert pe.batch_slot(ctx) == "batch-result"


class TestMemberSlots:
    def test_member_url_routes_to_member_slot(self) -> None:
        ctx = SimpleNamespace(
            task_id="t_first",
            member_map={"https://youtu.be/a": "t0", "https://youtu.be/b": "t1"},
            current_url="https://youtu.be/b",
            cfg={},
        )
        assert pe.dl_slot(ctx) == "dl_task_t1"

    def test_unknown_url_falls_back_to_task_slot(self) -> None:
        ctx = SimpleNamespace(
            task_id="t_first",
            member_map={"https://youtu.be/a": "t0"},
            current_url="https://youtu.be/zzz",
            cfg={},
        )
        assert pe.dl_slot(ctx) == "dl_task_t_first"

    def test_no_task_nor_member_keeps_epoch(self) -> None:
        ctx = SimpleNamespace(task_id="", member_map={}, current_url="x", cfg={})
        assert pe.dl_slot(ctx) == "dl_progress"

    def test_batch_id_selects_batch_slot(self) -> None:
        ctx = SimpleNamespace(task_id="t0", batch_id="b7", cfg={})
        assert pe.batch_slot(ctx) == "dl_batch_b7"

    def test_batch_slot_id_parsing(self) -> None:
        from minint.ui.task_card_console import batch_id_from_slot

        assert batch_id_from_slot("dl_batch_b7") == "b7"
        assert batch_id_from_slot("card_batch_b7#l2") == "b7"
        assert batch_id_from_slot("dl_task_t0") is None
        assert batch_id_from_slot("dl_progress") is None


class TestTickTitle:
    def test_tick_carries_structured_title(self, monkeypatch) -> None:
        from unittest.mock import Mock

        import minint.foundation.diagnostics.raw_log_handler as raw_mod
        from minint.foundation.diagnostics.log_event import LogEvent
        from minint.pipeline import progress_emitter_service as pe
        from minint.pipeline.dl_context import DownloadContext

        ctx = DownloadContext(
            cfg={"download_path": "/tmp"},
            state={"canceled": False},
            speed_win=Mock(
                **{
                    "reset.return_value": None,
                    "add.return_value": None,
                    "speed.return_value": 0,
                }
            ),
        )
        seen = []
        monkeypatch.setattr(
            raw_mod, "raw", lambda tag, ev, **k: seen.append((ev, k)))
        pe.emit_progress_tick(
            ctx,
            {
                "filename": "/tmp/a.mp4",
                "downloaded_bytes": 50.0,
                "total_bytes": 100.0,
                "info_dict": {"title": "실제제목"},
            },
        )
        ticks = [
            ev
            for ev, k in seen
            if isinstance(ev, LogEvent) and k.get("component_id") == "dl_progress"
        ]
        assert ticks, "틱이 발행되지 않았다"
        assert ticks[-1].title == "실제제목"

    def test_tick_without_info_title_stays_empty(self, monkeypatch) -> None:
        from unittest.mock import Mock

        import minint.foundation.diagnostics.raw_log_handler as raw_mod
        from minint.foundation.diagnostics.log_event import LogEvent
        from minint.pipeline import progress_emitter_service as pe
        from minint.pipeline.dl_context import DownloadContext

        ctx = DownloadContext(
            cfg={"download_path": "/tmp"},
            state={"canceled": False},
            speed_win=Mock(
                **{
                    "reset.return_value": None,
                    "add.return_value": None,
                    "speed.return_value": 0,
                }
            ),
        )
        seen = []
        monkeypatch.setattr(
            raw_mod, "raw", lambda tag, ev, **k: seen.append((ev, k)))
        pe.emit_progress_tick(
            ctx,
            {"filename": "/tmp/a.mp4", "downloaded_bytes": 10.0, "total_bytes": 100.0},
        )
        ticks = [
            ev
            for ev, k in seen
            if isinstance(ev, LogEvent) and k.get("component_id") == "dl_progress"
        ]
        assert ticks, "틱이 발행되지 않았다"
        assert ticks[-1].title == ""


class TestExtractCarriesTaskId:
    def _bare_worker(self, task_id: str = "") -> object:
        from minint.workers.downloader import DownloadWorker

        w = DownloadWorker.__new__(DownloadWorker)
        w.cfg = {}
        w.v_sel = "auto"
        w.a_sel = "auto"
        w.v_spec = {}
        w.audio_desc = ""
        w.logger = None
        w.current_url = None
        w.current_file = None
        w._state_dict = None
        w._live_state = {"canceled": False, "skip": False, "paused": False}
        w._speed_win = None
        w.total_count = 0
        w.current_idx = 0
        w.is_live_hint = False
        w.live_partially_saved = False
        w.live_session_stats = None
        w.targets = []
        w.finished_all = None
        w._download_watchdog = None
        w._dependency_orchestrator = None
        w._task_id = task_id
        return w

    def test_extract_forwards_task_id(self) -> None:
        ctx = self._bare_worker("task_ab12cd34").extract()
        assert ctx.task_id == "task_ab12cd34"
        assert pe.dl_slot(ctx) == "dl_task_task_ab12cd34"

    def test_extract_without_task_id_stays_epoch(self) -> None:
        w = self._bare_worker()
        del w._task_id
        ctx = w.extract()
        assert ctx.task_id == ""
        assert pe.dl_slot(ctx) == "dl_progress"

    def test_extract_reads_task_id_from_cfg(self) -> None:
        w = self._bare_worker()
        del w._task_id
        w.cfg = {"task_id": "cfg_tid01"}
        ctx = w.extract()
        assert ctx.task_id == "cfg_tid01"
        assert pe.dl_slot(ctx) == "dl_task_cfg_tid01"

    def test_worker_attr_wins_over_cfg(self) -> None:
        w = self._bare_worker("attr_tid02")
        w.cfg = {"task_id": "cfg_tid02"}
        assert w.extract().task_id == "attr_tid02"


class MockWorker(QObject):
    finished_all = Signal(int, int)

    def __init__(self, **kwargs) -> None:
        super().__init__()
        self._running = False

    def isRunning(self) -> bool:
        return self._running

    def start(self) -> None:
        self._running = True


class TestManagerStampsTaskId:
    def test_spawned_worker_carries_task_id(self) -> None:
        tm = TaskManager(
            max_concurrent=1, worker_factory=lambda *a, **kw: MockWorker(**kw)
        )
        task = DownloadTask(url="https://youtu.be/abc", task_id="task_ab12cd34")
        tm.add_task(task)
        worker = tm._workers["task_ab12cd34"]
        assert worker._task_id == "task_ab12cd34"


class TestInfoRole:
    def test_info_maps_to_log_color_info(self) -> None:
        assert _role_color("info") == LOG_COLOR_INFO

    def test_unknown_role_fallback_unchanged(self) -> None:
        from minint.ui.theme import LOG_COLOR_VALUE

        assert _role_color("no_such_role") == LOG_COLOR_VALUE
