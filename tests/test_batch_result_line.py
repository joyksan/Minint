"""P6 — 배치 결과 1줄 (개별 제목줄 강등 + 슬롯 갱신 + 마감)."""
from types import SimpleNamespace
from unittest.mock import Mock, patch


def test_vod_success_goes_to_f12_only():
    """개별 제목줄 TUI 강등 — F12 원문은 유지."""
    import minint.pipeline.target_downloader.youtube_vod as vod_mod

    seen = []
    ctx = SimpleNamespace(cfg={"download_path": "/tmp"})
    with patch.object(
        vod_mod.raw_log, "raw",
        lambda tag, ev, **k: seen.append((ev, k.get("to_tui"))),
    ):
        vod_mod._emit_vod_success(ctx, {"title": "Some Title"})
    assert len(seen) == 1
    ev, to_tui = seen[0]
    assert to_tui is False
    assert "Some Title" in ev.msg


def test_worker_emits_batch_slot_per_item():
    """3타겟 — 항목마다 `▪ n/3 downloading...` 슬롯 갱신."""
    from minint.workers import downloader

    worker = downloader.DownloadWorker(
        ["https://youtu.be/a", "https://youtu.be/b", "https://youtu.be/c"],
        {"download_path": "/tmp"},
        {"canceled": False, "skip": False}, "auto", "auto",
    )
    seen = []
    from minint.pipeline.dl_context import DownloadContext

    ctx = DownloadContext(
        cfg={"download_path": "/tmp"},
        state={"canceled": False, "skip": False},
    )
    ctx.targets = list(worker.targets)
    worker.extract = Mock(return_value=ctx)
    with (
        patch.object(downloader.raw_log, "raw",
                     lambda tag, ev, **k: seen.append((ev, k))),
        patch.object(downloader._td, "expand_targets", lambda c: c.targets),
        patch.object(downloader._td, "download_target",
                     Mock(side_effect=[True, "skip", True])),
        patch.object(downloader._fin, "finalize", Mock(return_value=True)),
    ):
        worker.run()
    slots = [(ev.msg, k.get("component_id"), k.get("is_progress"))
             for ev, k in seen
             if k.get("component_id") == "batch-result"]
    assert [m for m, _, _ in slots] == [
        "▪ 1/3 downloading... (1 success 0 fail)",
        "▪ 2/3 downloading... (1 success 0 fail)",
        "▪ 3/3 downloading... (2 success 0 fail)",
    ], slots
    assert all(p is True for _, _, p in slots)


def test_worker_skips_slot_for_single():
    """단일 타겟 — 슬롯 없이 결론줄이 맡는다."""
    from minint.workers import downloader

    worker = downloader.DownloadWorker(
        ["https://youtu.be/a"],
        {"download_path": "/tmp"},
        {"canceled": False, "skip": False}, "auto", "auto",
    )
    seen = []
    from minint.pipeline.dl_context import DownloadContext

    ctx = DownloadContext(
        cfg={"download_path": "/tmp"},
        state={"canceled": False, "skip": False},
    )
    ctx.targets = list(worker.targets)
    worker.extract = Mock(return_value=ctx)
    with (
        patch.object(downloader.raw_log, "raw",
                     lambda tag, ev, **k: seen.append((ev, k))),
        patch.object(downloader._td, "expand_targets", lambda c: c.targets),
        patch.object(downloader._td, "download_target", Mock(return_value=True)),
        patch.object(downloader._fin, "finalize", Mock(return_value=True)),
    ):
        worker.run()
    assert not [1 for _, k in seen if k.get("component_id") == "batch-result"]


def test_finalize_closes_slot_and_shows_single_conclusion():
    """마감 — 결과 슬롯 닫기 + 단일 결론도 TUI."""
    import minint.pipeline.finalizer_handler as fin_mod

    seen = []
    ctx = SimpleNamespace(
        state={"canceled": False, "skip": False},
        live_partially_saved=False,
        cfg={"download_path": "/tmp"},
        current_url="https://youtu.be/abcDEFghijk",
        finished_all=SimpleNamespace(emit=lambda *a: None),
    )
    with patch.object(fin_mod.raw_log, "raw") as raw_mock:
        raw_mock.side_effect = lambda tag, ev, **k: seen.append((ev, k))
        fin_mod.finalize(ctx, 1, [], 1, skip_targets=[], notify=False)
    by_cid = [(getattr(e, "close_slot", False), k.get("component_id"))
              for e, k in seen]
    assert (True, "batch-result") in by_cid, "결과 슬롯 닫기 없음"
    conclusions = [(e.msg, k.get("to_tui")) for e, k in seen
                   if "batch finished" in (e.msg or "")]
    assert conclusions and conclusions[0][1] is True, "단일 결론 TUI 미표시"
