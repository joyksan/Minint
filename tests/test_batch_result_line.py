"""P6 — 배치 결과 1줄 (개별 제목줄 강등 + 슬롯 갱신 + 마감)."""
from types import SimpleNamespace
from unittest.mock import Mock, patch


def test_vod_success_goes_to_f12_only():
    """개별 제목줄 TUI 강등 — F12 원문은 유지."""
    import minint.sites.youtube_vod as vod_mod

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
        "▪ 0/3 downloading... (0 success 0 fail)",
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
    """마감 — 바 유지 + 결론은 batch-result 슬롯으로 (4줄 계약).

    [4줄 계약] 진행 바는 어떤 경우에도 사라지지 않고, 결론도 슬롯이라
    재시작 때 다시 갱신한다. close_slot 제거 정책.
    """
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
    assert not [1 for c, _ in by_cid if c], "4줄 계약 — close_slot 금지"
    conclusions = [(e.msg, k.get("to_tui"), k.get("component_id"),
                    k.get("is_progress")) for e, k in seen
                   if "batch done" in (e.msg or "")]
    assert conclusions and conclusions[0][1] is True, "단일 결론 TUI 미표시"
    assert conclusions[0][2] == "batch-result", "결론 슬롯화 없음"
    assert conclusions[0][3] is True, "결론 슬롯 미추적 — 재시작 갱신 불가"


def test_finalize_closes_bar_on_success():
    """성공 마감도 바를 유지한다 — 4줄 계약 (제거 금지).

    [4줄 계약] 바는 어떤 경우에도 사라지지 않는다. 재시작은 같은 슬롯을
    0부터 다시 갱신한다. close_slot은 메커니즘으로만 남고 finalize는 안 쓴다.
    """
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
    dl_close = [k for e, k in seen
                if k.get("component_id") == "dl_progress"
                and getattr(e, "close_slot", False)]
    assert len(dl_close) == 0, "4줄 계약 — 성공 바 제거 금지"


def test_closed_slot_does_not_capture_next_seed(qapp):
    """닫힌 슬롯은 다음 시드를 못 낚는다 — 작업별 바 격리 (콘솔 실측).

    시드 → 닫기 → 시드 순서로 돌려 옛 줄이 사라지고 새 줄이
    끝에 생기는지 본다.
    """
    from minint.foundation.diagnostics.log_event import LogEvent
    from minint.ui import log_mirror as lm
    from minint.ui.log_console import ConciseLogConsole

    console = ConciseLogConsole()
    fake = SimpleNamespace(console=console)

    def _tick(msg):
        lm.render_concise(fake, LogEvent(
            stage="DL", status="RUN", scope="YT", msg=msg,
            component_id="dl_progress", is_progress=True), False)

    def _close():
        closer = LogEvent(stage="DL", status="OK", scope="YT", msg="")
        closer.close_slot = True
        closer.component_id = "dl_progress"
        lm.render_concise(fake, closer, False)

    _tick("50%")
    assert len(console._buffer) == 1
    _close()
    assert len(console._buffer) == 0
    _tick("0%")
    assert len(console._buffer) == 1
    assert "0%" in console._buffer[0]["msg"], console._buffer[0]["msg"]


def test_finalize_closes_bar_on_failure_and_live():
    """실패·취소는 바를 동결한다 — 그 시점 % 유지 + msg가 상태 (4줄 계약)."""
    import minint.pipeline.finalizer_handler as fin_mod
    from minint.foundation.diagnostics.error_log_handler import (
        AnalysisError,
        ErrorCode,
    )

    def _ctx(**kw):
        base = {
            "state": {"canceled": False, "skip": False},
            "live_partially_saved": False,
            "cfg": {"download_path": "/tmp"},
            "current_url": "https://youtu.be/abcDEFghijk",
            "finished_all": SimpleNamespace(emit=lambda *a: None),
            "_last_pct": 15.0,
            "_last_speed": "7.20 MB/s",
            "_last_title": "Some Video.mp4",
        }
        base.update(kw)
        return SimpleNamespace(**base)

    def _dl_events(ctx, total, failed, canceled=False):
        seen = []
        ctx.state = {"canceled": canceled, "skip": False}
        with patch.object(fin_mod.raw_log, "raw") as raw_mock:
            raw_mock.side_effect = lambda tag, ev, **k: seen.append((ev, k))
            fin_mod.finalize(ctx, total, failed, 0, skip_targets=[],
                             notify=False)
        return seen

    failed = [("https://youtu.be/abcDEFghijk",
               AnalysisError(ErrorCode.DOWNLOAD_FAILED, "boom"))]
    seen = _dl_events(_ctx(), 1, failed)
    # close 없음 + 바 동결 (15% 유지, 에러 msg)
    assert not any(getattr(e, "close_slot", False) for e, _ in seen), \
        "4줄 계약 — close_slot 금지"
    frozen = [(e, k) for e, k in seen
              if k.get("component_id") == "dl_progress"
              and k.get("is_progress")]
    assert frozen, "실패 바 동결 없음"
    assert getattr(frozen[0][0], "pct", None) == 15.0, "에러 시점 % 미보존"
    # 라이브 취소도 동결 + user canceled
    seen_live = _dl_events(_ctx(is_live_hint=True), 1, [], canceled=True)
    live_frozen = [(e, k) for e, k in seen_live
                   if k.get("component_id") == "dl_progress"
                   and k.get("is_progress")]
    assert live_frozen, "취소 바 동결 없음"
    assert "user canceled" in (live_frozen[0][0].msg or ""), \
        live_frozen[0][0].msg


def _tick_ctx():
    from minint.pipeline.dl_context import DownloadContext

    ctx = DownloadContext(
        cfg={"download_path": "/tmp"},
        state={"canceled": False, "skip": False},
    )
    ctx.current_idx = 1
    return ctx


def test_pct_resets_per_target():
    """P7 — 타겟 전환 시 0부터 (배치 누적 폐기)."""
    import minint.pipeline.progress_emitter_service as pe

    ctx = _tick_ctx()
    assert pe._normalized_pct(ctx, 90.0, 100.0, "a.mp4") == 90.0
    ctx.current_idx = 2
    assert pe._normalized_pct(ctx, 10.0, 100.0, "b.mp4") == 10.0


def test_pct_monotonic_within_target_and_unknown_cap():
    """P7 — 타겟 내 후퇴 없음 + 분모 불명 99.9 상한."""
    import minint.pipeline.progress_emitter_service as pe

    ctx = _tick_ctx()
    assert pe._normalized_pct(ctx, 50.0, 100.0, "a.mp4") == 50.0
    ctx._last_pct = 50.0  # 틱이 기록하는 값 (함수 자체는 기록 안 함)
    assert pe._normalized_pct(ctx, 10.0, 100.0, "a.mp4") == 50.0
    ctx2 = _tick_ctx()
    assert pe._normalized_pct(ctx2, 100.0, 0, "a.mp4") == 0.0
    ctx2._last_pct = 99.9
    assert pe._normalized_pct(ctx2, 50.0, 0, "a.mp4") == 99.9


def test_finished_tick_hits_100(monkeypatch):
    """P7 — finished에서 확정 100 틱."""
    import minint.pipeline.progress_emitter_service as pe

    ctx = _tick_ctx()
    seen = []
    monkeypatch.setattr(
        pe.raw_log, "raw", lambda tag, ev, **k: seen.append((ev, k)))
    pe.hook(ctx, {"status": "finished", "filename": "/tmp/a.mp4",
                  "downloaded_bytes": 100})
    hundreds = [(ev, k) for ev, k in seen
                if getattr(ev, "pct", None) == 100.0]
    assert hundreds, "100 확정 틱 없음"
    assert hundreds[0][1].get("component_id") == pe._DL_PROGRESS_ID


def test_tick_msg_has_basename(monkeypatch):
    """P7/4줄 — 단일이면 상태만, 다중이면 제목+상태."""
    import minint.pipeline.progress_emitter_service as pe

    def _run(total):
        ctx = _tick_ctx()
        ctx.total_count = total
        ctx.speed_win = SimpleNamespace(add=lambda *a: None,
                                        reset=lambda: None,
                                        speed=lambda: 0)
        seen = []
        monkeypatch.setattr(
            pe.raw_log, "raw", lambda tag, ev, **k: seen.append((ev, k)))
        pe.emit_progress_tick(ctx, {"downloaded_bytes": 50.0,
                                    "total_bytes": 100.0,
                                    "filename": "/tmp/Some Video.mp4"})
        return [e.msg for e, k in seen if hasattr(e, "msg")]

    assert _run(1) == ["downloading..."], _run(1)
    multi = _run(3)
    assert multi and multi[0] == "Some Video.mp4 · downloading...", multi


def test_tick_speed_uses_single_truth(monkeypatch):
    """U-SPEED — 틱 속도는 format_speed 단일 규격 (M/s 무공백)."""
    import time

    import minint.pipeline.progress_emitter_service as pe
    from minint.foundation.speed_window import SpeedWindow, format_speed

    ctx = _tick_ctx()
    ctx.speed_win = SpeedWindow()
    clock = {"t": 1000.0}

    def _tick_time():
        clock["t"] += 0.5
        return clock["t"]

    monkeypatch.setattr(time, "monotonic", _tick_time)
    seen = []
    monkeypatch.setattr(
        pe.raw_log, "raw", lambda tag, ev, **k: seen.append((ev, k)))
    base = {"total_bytes": 100_000_000, "filename": "v.mp4", "info_dict": {}}
    for done in (10_000_000, 30_000_000):
        ctx._last_tick_t = 0.0
        pe.emit_progress_tick(ctx, {**base, "downloaded_bytes": float(done)})
    ticks = [ev for ev, k in seen
             if hasattr(ev, "speed") and ev.speed]
    assert ticks, seen
    last = ticks[-1]
    assert last.speed == format_speed(ctx.speed_win.speed())
    assert " " not in last.speed
    assert last.speed.endswith("M/s")


def test_success_info_demoted_to_f12(monkeypatch, tmp_path):
    """P6 — 개별 완료줄 F12로 (TUI는 결과 슬롯)."""
    import minint.pipeline.progress_emitter_service as pe

    f = tmp_path / "a.mp4"
    f.write_bytes(b"x" * 10)
    ctx = _tick_ctx()
    seen = []
    monkeypatch.setattr(
        pe.raw_log, "raw", lambda tag, ev, **k: seen.append((ev, k)))
    pe.log_success_info(ctx, str(f), is_intermediate=False)
    assert seen and seen[0][1].get("to_tui") is False
    assert "a.mp4" in seen[0][0].msg


def test_slot_update_stores_media_ref(qapp):
    """P6 — 결과 슬롯 클릭-열기 (최신 파일)."""
    from PySide6.QtWidgets import QTextEdit

    from minint.ui.log_console import ConciseLogConsole

    te = QTextEdit()
    te.resize(800, 600)
    te.show()
    console = ConciseLogConsole(te)
    console.append("slot", False, False, None, True,
                   component_id="batch-result", is_progress=True,
                   media_ref="/tmp/latest.mp4")
    console.append("slot2", False, False, None, True,
                   component_id="batch-result", is_progress=True,
                   media_ref="/tmp/latest.mp4")
    hits = [e for e in console._buffer if e.get("component_id") == "batch-result"]
    assert len(hits) == 1
    assert hits[0].get("media_ref") == "/tmp/latest.mp4"


def test_tick_interval_agile():
    """E-2 — TUI 발행 1Hz (ingestion은 매 콜백, 바 기민성은 카드 틱이 담당)."""
    import minint.pipeline.progress_emitter_service as pe

    assert pe._TICK_INTERVAL == 1.0


def test_advance_resets_bar_slot():
    """P7 — 파일 전환 즉시 바 0 리셋 (전 파일 100 dwell 제거)."""
    from unittest.mock import Mock, patch

    from minint.workers import downloader

    worker = downloader.DownloadWorker(
        ["https://youtu.be/a", "https://youtu.be/b"],
        {"download_path": "/tmp"},
        {"canceled": False, "skip": False}, "auto", "auto",
    )
    from minint.pipeline.dl_context import DownloadContext

    ctx = DownloadContext(
        cfg={"download_path": "/tmp"},
        state={"canceled": False, "skip": False},
    )
    ctx.targets = list(worker.targets)
    worker.extract = Mock(return_value=ctx)
    seen = []
    with (
        patch.object(downloader.raw_log, "raw",
                     lambda tag, ev, **k: seen.append((ev, k))),
        patch.object(downloader._td, "expand_targets", lambda c: c.targets),
        patch.object(downloader._td, "download_target", Mock(return_value=True)),
        patch.object(downloader._fin, "finalize", Mock(return_value=True)),
    ):
        worker.run()
    import minint.pipeline.progress_emitter_service as pe

    resets = [(ev, k) for ev, k in seen
              if k.get("component_id") == pe._DL_PROGRESS_ID
              and getattr(ev, "pct", None) == 0.0]
    assert len(resets) == 2, f"파일당 리셋 1건씩: {len(resets)}"


def test_finished_tick_merging_or_title(monkeypatch):
    """P7/4줄 — 병합이면 merging…, 아니면 done. 제목은 다중일 때만."""
    import minint.pipeline.progress_emitter_service as pe

    def run_finished(ctx):
        seen = []
        monkeypatch.setattr(
            pe.raw_log, "raw", lambda tag, ev, **k: seen.append((ev, k)))
        pe.hook(ctx, {"status": "finished", "filename": "/tmp/a.mp4",
                      "downloaded_bytes": 10})
        hundreds = [(ev, k) for ev, k in seen
                    if getattr(ev, "pct", None) == 100.0
                    and k.get("component_id") == pe._DL_PROGRESS_ID]
        return hundreds

    from types import SimpleNamespace

    ctx = SimpleNamespace(
        current_file="", _downloaded_any=True, _merge_expected=True,
        current_url="https://youtu.be/a", total_count=1,
        speed_win=SimpleNamespace(add=lambda *a: None),
    )
    assert run_finished(ctx)[0][0].msg == "merging..."
    ctx2 = SimpleNamespace(
        current_file="", _downloaded_any=True, _merge_expected=False,
        current_url="https://youtu.be/a", _last_title="Final Name.mp4",
        total_count=1,
        speed_win=SimpleNamespace(add=lambda *a: None),
    )
    assert run_finished(ctx2)[0][0].msg == "done"
    ctx3 = SimpleNamespace(
        current_file="", _downloaded_any=True, _merge_expected=False,
        current_url="https://youtu.be/a", _last_title="Final Name.mp4",
        total_count=3,
        speed_win=SimpleNamespace(add=lambda *a: None),
    )
    assert run_finished(ctx3)[0][0].msg == "Final Name.mp4 · done"


def test_abort_updates_bar_slot_not_new_line(qapp):
    """P7/4줄 — 취소는 바 슬롯 동결 (게이지 유지 + user canceled)."""
    from types import SimpleNamespace
    from unittest.mock import Mock, patch

    import minint.ui.main_window as main_module

    seen = []
    ctrl = SimpleNamespace(
        running=True, state=SimpleNamespace(canceled=False),
        request_cancel=Mock(), worker_dl=None,
    )
    fake = SimpleNamespace(
        ctrl=ctrl, _platform_of_url=lambda *a: "YT",
        append_concise_log=Mock(side_effect=AssertionError("새 줄 금지")),
    )
    from minint.control.download_coordinator import DownloadCoordinator

    fake.download_coord = DownloadCoordinator(fake)
    with patch.object(main_module.raw_log, "raw",
                      lambda tag, ev, **k: seen.append((ev, k))):
        main_module.MainWindow.abort_download(fake)
    assert ctrl.request_cancel.called
    assert len(seen) == 1
    ev, k = seen[0]
    assert ev.msg == "user canceled"
    assert k.get("is_progress") is True
    assert "component_id" in k
    # [4줄 계약] 게이지 동결 — pct/bar가 있어야 바가 사라지지 않는다.
    assert getattr(ev, "pct", None) is not None
    assert getattr(ev, "bar_frac", None) is not None


def test_slot_ids_epoch():
    """슬롯 세대 ID — 0세대는 기본 ID, N세대는 `#N` 접미.

    [세대 분리] 새 배치는 새 ID를 파서 옛 바를 제자리에서 덮지 못한다.
    cfg 없는 구 ctx·Mock은 0세대로 (기본 ID, 하위 호환).
    """
    from types import SimpleNamespace

    import minint.pipeline.progress_emitter_service as pe

    assert pe.dl_slot(SimpleNamespace(cfg={})) == "dl_progress"
    assert pe.batch_slot(SimpleNamespace(cfg={})) == "batch-result"
    assert pe.dl_slot(SimpleNamespace()) == "dl_progress"
    assert pe.dl_slot(SimpleNamespace(cfg=None)) == "dl_progress"
    gen = SimpleNamespace(cfg={"download_path": "/tmp", "_slot_epoch": 2})
    assert pe.dl_slot(gen) == "dl_progress#2"
    assert pe.batch_slot(gen) == "batch-result#2"
    assert pe.dl_slot_for_epoch(0) == "dl_progress"
    assert pe.batch_slot_for_epoch(3) == "batch-result#3"


def test_hook_marks_seen_any(monkeypatch):
    """hook 목격 플래그 — finished 무바이트(파트 스킵형)에서도 선다."""
    import minint.pipeline.progress_emitter_service as pe
    from minint.pipeline.dl_context import DownloadContext

    ctx = DownloadContext(
        cfg={"download_path": "/tmp"},
        state={"canceled": False, "skip": False},
    )
    assert ctx._hook_seen_any is False
    seen = []
    monkeypatch.setattr(
        pe.raw_log, "raw", lambda tag, ev, **k: seen.append((ev, k)))
    # yt-dlp nooverwrites 파트 스킵 실측형 (downloaded_bytes 키 없음).
    pe.hook(ctx, {"status": "finished", "filename": "/tmp/a.mp4",
                  "total_bytes": 100})
    assert ctx._hook_seen_any is True
    assert ctx._hook_skip_file == "/tmp/a.mp4"


def test_merge_level_skip_without_hooks(monkeypatch, tmp_path):
    """병합-레벨 스킵 — hook 0건+무바이트 성공은 skip (success 둔갑 방지).

    최종 산출물이 있으면 yt-dlp이 로거 한 줄만 내고 hook을 안 쏜다
    (YoutubeDL.py existing_video_file 경로, 실측). TUI는
    `batch done (success: 0, skip: 1)`이어야지 success:1이 아니다.
    """
    from types import SimpleNamespace

    import minint.sites.youtube_vod as vod_mod

    f = tmp_path / "v.mp4"
    f.write_bytes(b"x")
    ctx = SimpleNamespace(
        current_item=SimpleNamespace(
            url="https://youtu.be/abcDEFghijk",
            capability=SimpleNamespace(requires_auth=False)),
        cfg={"download_path": str(tmp_path)},
        current_url="https://youtu.be/abcDEFghijk",
        _hook_skip_file="",
        _downloaded_any=False,
        _hook_seen_any=False,
    )
    seen = []
    monkeypatch.setattr(
        vod_mod.raw_log, "raw", lambda tag, ev, **k: seen.append((ev, k)))
    monkeypatch.setattr(
        vod_mod, "_try_download",
        lambda ctx, url: (True, {"title": "t", "formats": []}))
    assert vod_mod._download_vod(ctx, "https://youtu.be/abcDEFghijk") == "skip"
    assert any("skip - already downloaded" in (getattr(ev, "msg", "") or "")
               for ev, _ in seen)


def test_finalize_pure_skip_freezes_bar(monkeypatch):
    """전부 스킵 — 바도 스킵 상태를 말하고 결론이 셈한다."""
    from types import SimpleNamespace

    import minint.pipeline.finalizer_handler as fin_mod

    ctx = SimpleNamespace(
        state={"canceled": False, "skip": False},
        live_partially_saved=False,
        cfg={"download_path": "/tmp"},
        current_url="https://youtu.be/abcDEFghijk",
        finished_all=SimpleNamespace(emit=lambda *a: None),
        _last_pct=0.0,
    )
    seen = []
    monkeypatch.setattr(
        fin_mod.raw_log, "raw", lambda tag, ev, **k: seen.append((ev, k)))
    fin_mod.finalize(ctx, 1, [], 0,
                     skip_targets=[("https://youtu.be/abcDEFghijk", "skipped")],
                     notify=False)
    by_cid = {(k.get("component_id")): (ev, k) for ev, k in seen
              if k.get("component_id")}
    assert "dl_progress" in by_cid
    assert "skip" in (by_cid["dl_progress"][0].msg or "")
    concl = [ev for ev, k in seen if "batch done" in (ev.msg or "")]
    assert concl and "skip: 1" in concl[0].msg, [e.msg for e in concl]
    assert "success: 0" in concl[0].msg


def test_finalize_live_success_not_skip(monkeypatch):
    """라이브 정상 종료는 스킵으로 오인하지 않는다 (릴레이는 hook을 안 쓴다)."""
    from types import SimpleNamespace

    import minint.pipeline.finalizer_handler as fin_mod

    ctx = SimpleNamespace(
        state={"canceled": False, "skip": False},
        live_partially_saved=False,
        cfg={"download_path": "/tmp"},
        current_url="https://youtu.be/abcDEFghijk",
        finished_all=SimpleNamespace(emit=lambda *a: None),
        is_live_hint=True,
        _last_pct=0.0,
    )
    seen = []
    monkeypatch.setattr(
        fin_mod.raw_log, "raw", lambda tag, ev, **k: seen.append((ev, k)))
    fin_mod.finalize(ctx, 1, [], 1, skip_targets=[], notify=False)
    assert not [ev for ev, k in seen
                if k.get("component_id") == "dl_progress"
                and "skip" in (getattr(ev, "msg", "") or "")]


class TestSingleYtId:
    """[단독 ID] 단독 유튜브 결론줄에 `[id]` 접두 — F12 대조용 (dot이 아닌 대괄호)."""

    def _msgs(self, url, total, failed=None, ok=1):
        from types import SimpleNamespace
        from unittest.mock import patch

        import minint.pipeline.finalizer_handler as fin_mod

        seen = []
        ctx = SimpleNamespace(
            state={"canceled": False, "skip": False},
            live_partially_saved=False,
            cfg={"download_path": "/tmp"},
            current_url=url,
            finished_all=SimpleNamespace(emit=lambda *a: None),
        )
        with patch.object(fin_mod.raw_log, "raw") as raw_mock:
            raw_mock.side_effect = lambda tag, ev, **k: seen.append((ev, k))
            fin_mod.finalize(ctx, total, failed or [], ok,
                             skip_targets=[], notify=False)
        return [e.msg for e, k in seen if "batch done" in (e.msg or "")]

    def test_single_youtube_prefixes_id(self):
        msgs = self._msgs("https://www.youtube.com/watch?v=kW4nifkpgFY", 1)
        assert msgs == ["[kW4nifkpgFY] batch done (success: 1)"], msgs

    def test_short_url_form(self):
        msgs = self._msgs("https://youtu.be/kW4nifkpgFY", 1)
        assert msgs == ["[kW4nifkpgFY] batch done (success: 1)"], msgs

    def test_multi_target_has_no_prefix(self):
        msgs = self._msgs(
            "https://www.youtube.com/watch?v=kW4nifkpgFY", 3, ok=3)
        assert msgs == ["batch done (success: 3)"], msgs

    def test_non_youtube_has_no_prefix(self):
        msgs = self._msgs("https://chzzk.naver.com/video/12345", 1)
        assert msgs == ["batch done (success: 1)"], msgs

    def test_fail_keeps_prefix_and_retry(self):
        from minint.foundation.diagnostics.error_log_handler import (
            AnalysisError,
            ErrorCode,
        )

        msgs = self._msgs(
            "https://youtu.be/kW4nifkpgFY", 1,
            [("https://youtu.be/kW4nifkpgFY",
              AnalysisError(ErrorCode.DOWNLOAD_FAILED, "boom"))], ok=0)
        assert msgs == [
            "[kW4nifkpgFY] batch done (success: 0, fail: 1)"
        ], msgs


def _fail_msgs(url, reasons, total=1, ok=0):
    from types import SimpleNamespace
    from unittest.mock import patch

    import minint.pipeline.finalizer_handler as fin_mod

    seen = []
    ctx = SimpleNamespace(
        state={"canceled": False, "skip": False},
        live_partially_saved=False,
        cfg={"download_path": "/tmp"},
        current_url=url,
        finished_all=SimpleNamespace(emit=lambda *a: None),
    )
    with patch.object(fin_mod.raw_log, "raw") as raw_mock:
        raw_mock.side_effect = lambda tag, ev, **k: seen.append((ev, k))
        fin_mod.finalize(ctx, total, reasons, ok, skip_targets=[], notify=False)
    slot = [e.msg for e, k in seen
            if k.get("component_id") == "dl_progress"]
    concl = [e.msg for e, k in seen if "batch done" in (e.msg or "")]
    return slot, concl


class TestHttpStatusDisplay:
    """[HTTP 상태 우선] 전부가 HTTP 에러면 코드 직시 + 결론 suffix 생략."""

    def test_ytdlp_403_inline(self):
        from minint.foundation.diagnostics.error_log_handler import (
            AnalysisError,
            ErrorCode,
        )

        slot, concl = _fail_msgs(
            "https://youtu.be/kW4nifkpgFY",
            [("https://youtu.be/kW4nifkpgFY",
              AnalysisError(ErrorCode.DOWNLOAD_FAILED,
                            "ERROR: unable to download video data: "
                            "HTTP Error 403: Forbidden"))])
        assert slot == ["http error 403 (check F12)"], slot
        assert concl == ["[kW4nifkpgFY] batch done (success: 0, fail: 1)"], concl

    def test_chzzk_503_inline(self):
        from minint.foundation.diagnostics.error_log_handler import (
            AnalysisError,
            ErrorCode,
        )

        slot, concl = _fail_msgs(
            "https://chzzk.naver.com/video/1",
            [("https://chzzk.naver.com/video/1",
              AnalysisError(ErrorCode.DOWNLOAD_FAILED,
                            "http stream error: HTTP Error 503: "
                            "Service Unavailable"))])
        assert slot == ["http error 503 (check F12)"], slot
        assert concl == ["batch done (success: 0, fail: 1)"], concl

    def test_mixed_keeps_retry_suffix(self):
        from minint.foundation.diagnostics.error_log_handler import (
            AnalysisError,
            ErrorCode,
        )

        _slot, concl = _fail_msgs(
            "https://youtu.be/kW4nifkpgFY",
            [("https://youtu.be/kW4nifkpgFY",
              AnalysisError(ErrorCode.DOWNLOAD_FAILED,
                            "HTTP Error 404: Not Found")),
             ("https://youtu.be/kW4nifkpgFY",
              AnalysisError(ErrorCode.DOWNLOAD_FAILED, "boom"))],
            total=2)
        assert concl == ["batch done (success: 0, fail: 2)"], concl

    def test_non_http_unchanged(self):
        from minint.foundation.diagnostics.error_log_handler import (
            AnalysisError,
            ErrorCode,
        )

        slot, concl = _fail_msgs(
            "https://youtu.be/kW4nifkpgFY",
            [("https://youtu.be/kW4nifkpgFY",
              AnalysisError(ErrorCode.DOWNLOAD_FAILED, "boom"))])
        assert slot == ["download failed (retry (F12))"], slot
        assert concl == ["[kW4nifkpgFY] batch done (success: 0, fail: 1)"], concl


class TestSameBatch:
    """`_is_same_batch` — 슬롯 재사용 판정 단일 출처."""

    def test_abort_resume_reuses(self):
        from minint.core.task_model import _is_same_batch

        assert _is_same_batch(("u",), (1, 2), True, False, ("u",), (1, 2)) is True

    def test_failed_retry_reuses(self):
        from minint.core.task_model import _is_same_batch

        assert _is_same_batch(("u",), (1, 2), False, True, ("u",), (1, 2)) is True

    def test_success_skip_partial_open_new(self):
        from minint.core.task_model import _is_same_batch

        assert _is_same_batch(("u",), (1, 2), False, False, ("u",), (1, 2)) is False

    def test_key_or_seq_change_opens_new(self):
        from minint.core.task_model import _is_same_batch

        assert _is_same_batch(("u",), (1, 2), False, True, ("v",), (1, 2)) is False
        assert _is_same_batch(("u",), (1, 2), True, False, ("u",), (1, 3)) is False
        assert _is_same_batch(None, None, True, True, ("u",), (1, 2)) is False


class TestBatchCloseAndRetry:
    """ESC 닫기 + 실패-열림 + Retry 라벨 (MainWindow)."""

    def _win(self, qapp, url):
        from minint.ui.main_window import MainWindow

        win = MainWindow()
        win._startup_completed = True
        win.action_bar.url_input.setText(url)
        return win

    def test_esc_clears_input_and_closes_batch(self, qapp):
        win = self._win(qapp, "https://youtu.be/abcDEFghijk")
        try:
            win._last_dl_key = ("https://youtu.be/abcDEFghijk",)
            win._last_dl_failed = True
            assert win.get_current_app_state().value == "IDLE"
            win._esc_action()
            assert win.action_bar.url_input.text() == ""
            assert win._last_dl_key is None
            assert win._last_dl_failed is False
        finally:
            win.deleteLater()
            qapp.processEvents()

    def test_failed_batch_shows_retry_label(self, qapp):
        win = self._win(qapp, "https://youtu.be/abcDEFghijk")
        try:
            win._last_dl_key = ("https://youtu.be/abcDEFghijk",)
            win._last_dl_failed = True
            win.update_ui_state()
            assert win.action_bar.btn_enter.text() == "\u21b5 Retry"
            win.action_bar.url_input.setText("https://youtu.be/other1234567")
            win.update_ui_state()
            assert win.action_bar.btn_enter.text() == "\u21b5 Start"
        finally:
            win.deleteLater()
            qapp.processEvents()

    def test_finished_marks_failed_open(self, qapp):
        """fail이 하나라도 있으면 열림 (부분성공 포함)."""
        win = self._win(qapp, "https://youtu.be/abcDEFghijk")
        try:
            win.on_download_finished(0, 1)
            assert win._last_dl_failed is True
            win.on_download_finished(1, 0)
            assert win._last_dl_failed is False
            win.on_download_finished(1, 1)
            assert win._last_dl_failed is True
        finally:
            win.deleteLater()
            qapp.processEvents()

    def test_finished_success_closes_batch_and_clears_input(self, qapp):
        url = "https://youtu.be/abcDEFghijk"
        win = self._win(qapp, url)
        try:
            win._last_dl_key = (url,)
            win._last_dl_seq = (1, 1)
            win.on_download_finished(1, 0)
            assert win._last_dl_key is None
            assert win._last_dl_seq is None
            assert win.action_bar.url_input.text() == ""
        finally:
            win.deleteLater()
            qapp.processEvents()

    def test_finished_skip_only_closes_batch(self, qapp):
        url = "https://youtu.be/abcDEFghijk"
        win = self._win(qapp, url)
        try:
            win._last_dl_key = (url,)
            win._last_dl_seq = (1, 1)
            win.on_download_finished(0, 0)
            assert win._last_dl_key is None
            assert win.action_bar.url_input.text() == ""
        finally:
            win.deleteLater()
            qapp.processEvents()

    def test_finished_partial_failure_stays_open(self, qapp):
        url = "https://youtu.be/abcDEFghijk"
        win = self._win(qapp, url)
        try:
            win._last_dl_key = (url,)
            win._last_dl_seq = (1, 1)
            win.on_download_finished(1, 1)
            assert win._last_dl_key == (url,)
            assert win._last_dl_failed is True
            assert win.action_bar.url_input.text() == url
        finally:
            win.deleteLater()
            qapp.processEvents()

    def test_finished_cancel_stays_open(self, qapp):
        url = "https://youtu.be/abcDEFghijk"
        win = self._win(qapp, url)
        try:
            win._last_dl_key = (url,)
            win._last_dl_seq = (1, 1)
            win._last_dl_aborted = True
            win.on_download_finished(0, 0)
            assert win._last_dl_key == (url,)
            assert win.action_bar.url_input.text() == url
        finally:
            win.deleteLater()
            qapp.processEvents()

    def test_finished_paused_with_partial_success_stays_open(self, qapp):
        """일시중지 뒤 부분성공도 닫히지 않는다 — Resume이 살아야 한다."""
        url = "https://youtu.be/abcDEFghijk"
        win = self._win(qapp, url)
        try:
            win._last_dl_key = (url,)
            win._last_dl_seq = (1, 1)
            win._last_dl_paused = True
            win.on_download_finished(1, 0)
            assert win._last_dl_key == (url,)
            assert win.action_bar.url_input.text() == url
        finally:
            win.deleteLater()
            qapp.processEvents()


class TestConclusionMediaRef:
    """[B2] 결론줄 클릭이 파일을 연다 — `completed:` 줄 폐지분 이관."""

    def test_ref_attached_when_present(self):
        from types import SimpleNamespace
        from unittest.mock import patch

        import minint.pipeline.finalizer_handler as fin_mod

        seen = []
        ctx = SimpleNamespace(
            state={"canceled": False, "skip": False},
            live_partially_saved=False,
            cfg={"download_path": "/tmp"},
            current_url="https://chzzk.naver.com/video/1",
            finished_all=SimpleNamespace(emit=lambda *a: None),
            _last_out_path="/tmp/a.mp3",
        )
        with patch.object(fin_mod.raw_log, "raw") as raw_mock:
            raw_mock.side_effect = lambda tag, ev, **k: seen.append((ev, k))
            fin_mod.finalize(ctx, 1, [], 1, skip_targets=[], notify=False)
        concl = [e for e, k in seen if "batch done" in (e.msg or "")]
        assert concl and getattr(concl[0], "media_ref", None) == "/tmp/a.mp3"

    def test_no_ref_without_path(self):
        from types import SimpleNamespace
        from unittest.mock import patch

        import minint.pipeline.finalizer_handler as fin_mod

        seen = []
        ctx = SimpleNamespace(
            state={"canceled": False, "skip": False},
            live_partially_saved=False,
            cfg={"download_path": "/tmp"},
            current_url="https://youtu.be/x",
            finished_all=SimpleNamespace(emit=lambda *a: None),
        )
        with patch.object(fin_mod.raw_log, "raw") as raw_mock:
            raw_mock.side_effect = lambda tag, ev, **k: seen.append((ev, k))
            fin_mod.finalize(ctx, 1, [], 1, skip_targets=[], notify=False)
        concl = [e for e, k in seen if "batch done" in (e.msg or "")]
        assert concl and getattr(concl[0], "media_ref", None) is None


def test_small_file_delta_gate_emits_within_second(monkeypatch):
    """소용량 — 1초 안에 5pct 넘기면 조기 발행 (0→100 점프 방지)."""
    import time

    import minint.pipeline.progress_emitter_service as pe

    ctx = _tick_ctx()
    ctx.speed_win = SimpleNamespace(add=lambda *a: None,
                                    reset=lambda: None,
                                    speed=lambda: 0)
    clock = {"t": 2000.0}

    def _tick_time():
        clock["t"] += 0.05
        return clock["t"]

    monkeypatch.setattr(time, "monotonic", _tick_time)
    seen = []
    monkeypatch.setattr(
        pe.raw_log, "raw", lambda tag, ev, **k: seen.append((ev, k)))
    base = {"total_bytes": 18_000_000, "filename": "small.mp4"}
    for done in (1_000_000, 5_000_000, 10_000_000, 15_000_000):
        pe.emit_progress_tick(ctx, {**base, "downloaded_bytes": float(done)})
    # 1Hz 게이트만이면 1건 — 델타 게이트로 3건 이상.
    assert len(seen) >= 3, len(seen)
