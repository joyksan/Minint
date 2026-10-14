"""안1 아카이브 — sqlite 무제한 + 멱등 + 정규키."""
import minint.core.download_archive as mod
from minint.core.download_archive import DownloadArchive


def test_record_and_check(tmp_path):
    a = DownloadArchive(tmp_path / "archive.db")
    try:
        assert a.check("https://youtu.be/aaa111BBB22") is False
        a.record("https://youtu.be/aaa111BBB22")
        assert a.check("https://youtu.be/aaa111BBB22") is True
        # 혼합형 동일 영상 — 정규키라 적중.
        assert a.check("https://www.youtube.com/watch?v=aaa111BBB22") is True
    finally:
        a.close()


def test_persist_across_instances(tmp_path):
    p = tmp_path / "archive.db"
    a = DownloadArchive(p)
    try:
        a.record("https://youtu.be/aaa111BBB22")
    finally:
        a.close()
    b = DownloadArchive(p)
    try:
        assert b.check("https://youtu.be/aaa111BBB22") is True
        assert len(b) == 1
    finally:
        b.close()


def test_record_idempotent(tmp_path):
    a = DownloadArchive(tmp_path / "archive.db")
    try:
        a.record("https://youtu.be/aaa111BBB22")
        a.record("https://www.youtube.com/watch?v=aaa111BBB22")
        assert len(a) == 1
        assert a.clear() == 1
        assert a.check("https://youtu.be/aaa111BBB22") is False
    finally:
        a.close()


def test_absorb_done_records(tmp_path, monkeypatch):
    from minint.control.task_manager import TaskManager
    from minint.core.task_model import DownloadTask, TaskState

    monkeypatch.setattr(mod, "_default", DownloadArchive(tmp_path / "a.db"))
    tm = TaskManager()
    t = DownloadTask(url="https://youtu.be/aaa111BBB22", state=TaskState.QUEUED)
    tm.add_task(t, auto_start=False)
    tm.absorb_done(t.task_id)
    assert mod._default.check("https://www.youtube.com/watch?v=aaa111BBB22") is True
    mod._default.close()
    mod._default = None


def test_clear_finished_removes_only_finished(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from minint.control.task_manager import TaskManager
    from minint.core.task_model import DownloadTask, TaskState
    from minint.ui.card_action_coordinator import clear_finished

    monkeypatch.setattr(mod, "_default", DownloadArchive(tmp_path / "a.db"))
    try:
        tm = TaskManager()
        done = DownloadTask(url="https://youtu.be/aaa111BBB22",
                            state=TaskState.QUEUED)
        wait = DownloadTask(url="https://youtu.be/bbb222CCC33",
                            state=TaskState.QUEUED)
        tm.add_task(done, auto_start=False)
        tm.add_task(wait, auto_start=False)
        tm.absorb_done(done.task_id)
        n = clear_finished(SimpleNamespace(task_manager=tm))
        assert n == 1
        assert [t.task_id for t in tm.list_tasks()] == [wait.task_id]
    finally:
        mod._default.close()
        mod._default = None
