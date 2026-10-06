"""핫픽스 회귀: 진행 중 취소 배선 + F12 tick 차단."""

from types import SimpleNamespace

from minint.pipeline import progress_emitter_service as pe


def _ctx(canceled=False):
    return SimpleNamespace(state={"canceled": canceled})


def test_hook_raises_cancel_when_flagged():
    import pytest

    with pytest.raises(pe.UserCanceledDownload):
        pe.hook(_ctx(canceled=True), {"status": "downloading", "downloaded_bytes": 1})


def test_hook_passes_through_when_not_canceled(monkeypatch):
    seen = []
    monkeypatch.setattr(
        pe, "emit_progress_tick", lambda ctx, d: seen.append(d) or None
    )
    pe.hook(
        _ctx(canceled=False),
        {"status": "downloading", "downloaded_bytes": 10},
    )
    assert len(seen) == 1


def test_try_download_reraises_cancel_without_heal(monkeypatch):
    import minint.pipeline.target_downloader.youtube_vod as vod

    def _boom(url, opts):
        raise pe.UserCanceledDownload("x")

    monkeypatch.setattr(vod, "_yt_download", _boom)
    monkeypatch.setattr(vod, "_make_ytdl_opts", lambda *a, **k: {})
    heal_calls = []
    monkeypatch.setattr(
        vod, "_heal_dependency", lambda *a, **k: heal_calls.append(1) or True
    )
    ctx = SimpleNamespace(cfg={}, logger=None, current_item=None)
    try:
        vod._try_download(ctx, "https://youtu.be/abcDEFghijk", False)
    except pe.UserCanceledDownload:
        pass
    else:
        raise AssertionError("취소가 상승하지 않음")
    assert heal_calls == [], "취소에 heal이 돎"


def test_dispatch_cancel_returns_quietly(monkeypatch):
    from minint.pipeline.target_downloader import dispatch as disp

    def _raising(ctx, url):
        raise pe.UserCanceledDownload("x")

    monkeypatch.setattr(disp, "_download_vod", _raising)
    monkeypatch.setattr(
        "minint.pipeline.target_downloader.flatten._classify_item",
        lambda ctx, item: item,
    )
    item = SimpleNamespace(
        url="https://youtu.be/abcDEFghijk",
        kind=__import__(
            "minint.pipeline.classifier_service", fromlist=["ContentKind"]
        ).ContentKind.VOD,
        metadata={"extractor_key": "youtube"},
        downloadable=True,
        capability=SimpleNamespace(requires_auth=False),
    )
    ctx = SimpleNamespace(
        current_item=item,
        logger=SimpleNamespace(reset_skip_flag=lambda: None),
        _downloaded_any=False,
        cfg={},
    )
    failed = []
    result = disp.download_target(ctx, item, failed, skip_targets=[])
    assert result == "canceled"
    assert failed == []


def test_logger_percent_tick_skips_f12():
    from minint.infra.ytdlp import logger_bridge as lb

    assert lb._PROGRESS_TICK_RE.search("[download]   4.1% of  4.04GiB at 34.38MiB/s")
    assert lb._PROGRESS_TICK_RE.search("[download] 100% of  4.62MiB in 00:00:00")
    assert not lb._PROGRESS_TICK_RE.search("[download] Destination: /x/y.mp4")
    assert not lb._PROGRESS_TICK_RE.search("[Merger] Merging formats")


def test_abort_logs_once_on_repeat_press():
    import minint.ui.main_window as main_module

    logs = []
    state = {"canceled": False}
    fake_ctrl = SimpleNamespace(
        running=True,
        state=SimpleNamespace(canceled=False),
        request_cancel=lambda: state.update(canceled=True) or setattr(
            fake_ctrl.state, "canceled", True
        ),
    )
    fake = SimpleNamespace(
        ctrl=fake_ctrl,
        append_concise_log=lambda *a, **k: logs.append(a),
    )
    main_module.MainWindow.abort_download(fake)
    main_module.MainWindow.abort_download(fake)
    assert len(logs) == 1, f"중복 취소줄: {len(logs)}"


def test_worker_state_dict_is_live_shared_object(tmp_path):
    """스냅샷 반환 금지 — ctx가 든 dict와 워커가 같은 객체를 본다."""
    from minint.workers import downloader

    worker = downloader.DownloadWorker(
        ["https://youtu.be/abcDEFghijk"], {"download_path": str(tmp_path)},
        None, "auto", "auto",
    )
    seen = worker.state
    worker._on_canceled(True)
    assert seen["canceled"] is True
    assert worker.state is seen
    worker._on_skip(True)
    assert seen["skip"] is True
