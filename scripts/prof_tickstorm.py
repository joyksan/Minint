"""Dev-only UI tick profiler — qt-pilot eval에서 호출한다.

사용법 (pilot eval):
    __import__("sys").path.insert(0, "scripts")
    __import__("prof_tickstorm").run(win, n_members=60, ticks=200)

실제 다운로드를 하지 않고 틱→카드 렌더 경로만 측정한다.
"""
import cProfile
import io
import pstats
import time


def _log_event(i, task_id, pct):
    from minint.foundation.diagnostics.log_event import LogEvent

    return LogEvent(
        stage="DL", status="RUN", scope="YT",
        msg="downloading...", speed="12.4M/s",
        pct=float(pct), bar_frac=float(pct) / 100.0,
        is_status=True, is_progress=True,
        component_id=f"dl_task_{task_id}",
    )


def build_batch(win, n_members=60):
    from minint.core.task_model import BatchGroup, DownloadTask, TaskState
    from minint.ui.task_card_console import seed_batch_card

    batch = BatchGroup(
        title="PROF", platform="YOUTUBE", kind="playlist",
        entries=[
            {"title": f"V{i}", "url": f"https://youtu.be/p{i:08d}",
             "duration": 300}
            for i in range(n_members)
        ],
    )
    members = []
    for i in range(n_members):
        t = DownloadTask(url=f"https://youtu.be/p{i:08d}", task_id=f"pm{i}")
        t.title = f"V{i}"
        members.append(t)
        win.task_manager._tasks[t.task_id] = t
    win.task_manager._batches[batch.batch_id] = batch
    batch.member_ids = [t.task_id for t in members]
    for t in members:
        win.task_manager._batch_member[t.task_id] = batch.batch_id
    for t in members:
        t.state = TaskState.READY
    seed_batch_card(win.console, batch, members)
    return batch, members


def tick_storm(win, batch, members, ticks=200):
    """합성 멤버 틱 K회 — UI 스레드에서 동기 실행, 초당 틱 처리량 반환."""
    from minint.core.task_model import TaskState

    members[0].state = TaskState.DOWNLOADING
    t0 = time.perf_counter()
    for k in range(ticks):
        pct = float(k % 100)
        members[0].progress_pct = pct
        members[0].speed = "12.4M/s"
        win._render_concise(_log_event(k, members[0].task_id, pct), True, False)
    dt = time.perf_counter() - t0
    return {"ticks": ticks, "seconds": dt, "ms_per_tick": dt / ticks * 1000.0}


def profile_ticks(win, batch, members, ticks=100, out=None):
    """cProfile로 틱 경로 핫스팟 — 상위 25줄을 파일+반환."""
    import os
    import tempfile

    from minint.core.task_model import TaskState

    members[0].state = TaskState.DOWNLOADING
    pr = cProfile.Profile()
    pr.enable()
    for k in range(ticks):
        pct = float(k % 100)
        members[0].progress_pct = pct
        members[0].speed = "12.4M/s"
        win._render_concise(_log_event(k, members[0].task_id, pct), True, False)
    pr.disable()
    buf = io.StringIO()
    pstats.Stats(pr, stream=buf).sort_stats("cumulative").print_stats(25)
    text = buf.getvalue()
    if out is None:
        out = os.path.join(tempfile.gettempdir(), "prof_ticks.txt")
    try:
        with open(out, "w", encoding="utf-8") as f:
            f.write(text)
    except OSError:
        pass
    return text[:4000]


def reflow_cost(win, rounds=10):
    """전체 reflow 1회 비용 — 문서 블록 수와 함께."""
    t0 = time.perf_counter()
    for _ in range(rounds):
        win.console.reflow()
    dt = time.perf_counter() - t0
    return {
        "rounds": rounds,
        "seconds": dt,
        "ms_per_reflow": dt / rounds * 1000.0,
        "blocks": win.console.te.document().blockCount(),
        "buffer": len(win.console._buffer),
    }


def audit_slots(win):
    """슬롯 무결성 — component별 문서 블록 수 + 버퍼 일치 여부."""
    doc = win.console.te.document()
    by_comp = {}
    blk = doc.begin()
    while blk.isValid():
        cid = getattr(blk.userData(), "component_id", None)
        if cid:
            by_comp.setdefault(cid, []).append(blk.text()[:40])
        blk = blk.next()
    odd = {k: len(v) for k, v in by_comp.items() if len(v) != 1}
    tracked = dict(win.console._progress_lines)
    missing_idx = [k for k in tracked if k not in by_comp]
    return {
        "tracked": len(tracked),
        "in_doc": len(by_comp),
        "duplicated": odd,
        "tracked_missing_in_doc": missing_idx[:10],
        "blocks": doc.blockCount(),
        "buffer": len(win.console._buffer),
    }


def profile_buried(win, ticks=3):
    """매립 카드 갱신 프로파일 — reflow 폭풍 내역."""
    import os
    import tempfile

    from minint.ui.task_card_console import refresh_batch_card

    b1 = next(b for b in win.task_manager._batches.values()
              if b.title == "PROF")
    m = win.task_manager.batch_members(b1.batch_id)
    from minint.core.task_model import TaskState

    for t in m:
        t.state = TaskState.FINISHED
    m[0].state = TaskState.DOWNLOADING
    pr = cProfile.Profile()
    pr.enable()
    for k in range(ticks):
        m[0].progress_pct = float(k % 100)
        m[0].speed = "12.4M/s"
        refresh_batch_card(win.console, b1, m)
    pr.disable()
    buf = io.StringIO()
    pstats.Stats(pr, stream=buf).sort_stats("cumulative").print_stats(20)
    text = buf.getvalue()
    out = os.path.join(tempfile.gettempdir(), "prof_buried.txt")
    try:
        with open(out, "w", encoding="utf-8") as f:
            f.write(text)
    except OSError:
        pass
    return text[:4000]


def storm_buried(win, ticks=20):
    """매립 카드 직접 갱신 — resolution 우회, reflow 폭풍 여부 측정."""
    import time

    from minint.ui.task_card_console import refresh_batch_card

    b1 = next(b for b in win.task_manager._batches.values()
              if b.title == "PROF")
    m = win.task_manager.batch_members(b1.batch_id)
    from minint.core.task_model import TaskState

    for t in m:
        t.state = TaskState.FINISHED
    m[0].state = TaskState.DOWNLOADING
    t0 = time.perf_counter()
    for k in range(ticks):
        m[0].progress_pct = float(k % 100)
        m[0].speed = "12.4M/s"
        refresh_batch_card(win.console, b1, m)
    dt = time.perf_counter() - t0
    return {"ticks": ticks, "seconds": dt, "ms_per_tick": dt / ticks * 1000.0}


def run(win, n_members=60, ticks=200):
    """한 방 측정 — 베이스라인 숫자 묶음."""
    batch, members = build_batch(win, n_members)
    storm = tick_storm(win, batch, members, ticks)
    ref = reflow_cost(win, 5)
    return {"storm": storm, "reflow": ref}
