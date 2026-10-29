"""핫픽스 회귀: 진행 중 취소 배선 + F12 tick 차단."""

from types import SimpleNamespace

from minint.control.state import AppState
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
    import minint.sites.youtube_vod as vod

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
        vod._try_download(ctx, "https://youtu.be/abcDEFghijk")
    except pe.UserCanceledDownload:
        pass
    else:
        raise AssertionError("취소가 상승하지 않음")
    assert heal_calls == [], "취소에 heal이 돎"


def test_dispatch_cancel_returns_quietly(monkeypatch):
    from minint.pipeline.target_downloader import dispatch as disp

    def _raising(self, ctx, item):
        raise pe.UserCanceledDownload("x")

    monkeypatch.setattr(
        "minint.sites.youtube.YoutubeHandler.download", _raising)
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
    """[P7 개정] 취소 피드백은 바 슬롯 1회 — 새 줄 없음, 연타 무음."""
    import minint.ui.main_window as main_module
    from minint.control.download_coordinator import DownloadCoordinator

    state = {"canceled": False}
    fake_ctrl = SimpleNamespace(
        running=True,
        canceled=False,
        request_cancel=lambda: state.update(canceled=True) or setattr(
            fake_ctrl, "canceled", True
        ),
    )
    fake = SimpleNamespace(
        ctrl=fake_ctrl,
        state=AppState(),
        _platform_of_url=lambda *a: "YT",
        append_concise_log=lambda *a, **k: (_ for _ in ()).throw(
            AssertionError("새 줄 금지")),
    )
    fake.download_coord = DownloadCoordinator(fake)
    seen = []
    orig = main_module.raw_log.raw
    main_module.raw_log.raw = lambda *a, **k: seen.append((a, k))
    try:
        main_module.MainWindow.abort_download(fake)
        main_module.MainWindow.abort_download(fake)
    finally:
        main_module.raw_log.raw = orig
    slots = [k for _, k in seen if k.get("is_progress")]
    assert len(slots) == 1, f"슬롯 1회여야: {len(slots)}"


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


def _canceled_ctx(tmp_path, live=False):
    from minint.pipeline.target_downloader import dispatch as disp

    part = tmp_path / "title.f394.mp4.part"
    part.write_bytes(b"x" * 16)
    return disp, SimpleNamespace(
        current_item=None,
        logger=SimpleNamespace(reset_skip_flag=lambda: None),
        _downloaded_any=False,
        _last_tmpfile=None,
        is_live_hint=live,
        cfg={},
    ), part


def _raise_after_tick(ctx, part):
    from minint.pipeline import progress_emitter_service as pe

    ctx._last_tmpfile = str(part)  # hook 틱 시뮬레이션
    raise pe.UserCanceledDownload("x")


def test_cancel_cleans_part_files(monkeypatch, tmp_path):
    """취소 시 VOD 임시 파일 삭제 — live는 제외."""

    def _raising(self, ctx, item, _part=tmp_path / "title.f394.mp4.part"):
        _raise_after_tick(ctx, _part)

    monkeypatch.setattr(
        "minint.sites.youtube.YoutubeHandler.download", _raising)
    monkeypatch.setattr(
        "minint.pipeline.target_downloader.flatten._classify_item",
        lambda ctx, item: item,
    )
    from minint.pipeline.classifier_service import ContentKind

    item = SimpleNamespace(
        url="https://youtu.be/abcDEFghijk", kind=ContentKind.VOD,
        metadata={"extractor_key": "youtube"}, downloadable=True,
        capability=SimpleNamespace(requires_auth=False),
    )
    disp_mod, ctx, _part = _canceled_ctx(tmp_path)
    assert disp_mod.download_target(ctx, item, [], skip_targets=[]) == "canceled"
    assert list(tmp_path.iterdir()) == [], "part 파일 잔류"


def test_cancel_cleans_part_with_bracketed_title(monkeypatch, tmp_path):
    """[D — 실측 2026-10-08] 제목에 대괄호가 있어도 취소가 .part를 지운다.

    `test_cancel_cleans_part_files`는 제목이 `title.f394.mp4.part`여서
    통과했다. 실측에서 남은 파일은 제목이 `[26.10.01] … [xfjwwR_SNYM]` —
    glob이 그 `[…]`를 문자 클래스로 읽어 0건이 나왔다. **취소만 실패하고
    조용했던** 경로라 기존 테스트가 못 잡았다. 같은 배선을 그대로 쓴다.
    """

    part = tmp_path / "[26.10.01] 고인물을 이갈게...즈] [xfjwwR_SNYM].f399.mp4.part"
    part.write_bytes(b"x" * 16)

    def _raising(self, ctx, item, _part=part):
        _raise_after_tick(ctx, _part)

    monkeypatch.setattr(
        "minint.sites.youtube.YoutubeHandler.download", _raising)
    monkeypatch.setattr(
        "minint.pipeline.target_downloader.flatten._classify_item",
        lambda ctx, item: item,
    )
    from minint.pipeline.classifier_service import ContentKind

    item = SimpleNamespace(
        url="https://youtu.be/abcDEFghijk", kind=ContentKind.VOD,
        metadata={"extractor_key": "youtube"}, downloadable=True,
        capability=SimpleNamespace(requires_auth=False),
    )
    disp_mod, ctx, _p = _canceled_ctx(tmp_path)
    assert disp_mod.download_target(ctx, item, [], skip_targets=[]) == "canceled"
    assert not part.exists(), (
        f"대괄호 제목에서 part 잔류: {list(tmp_path.iterdir())}"
    )


def test_cancel_keeps_live_partials(monkeypatch, tmp_path):
    """라이브는 중단 시점 병합 저장 정책 — 정리 대상 아님."""

    def _raising(self, ctx, item):
        raise pe.UserCanceledDownload("x")

    monkeypatch.setattr(
        "minint.sites.youtube.YoutubeHandler.download", _raising)
    monkeypatch.setattr(
        "minint.pipeline.target_downloader.flatten._classify_item",
        lambda ctx, item: item,
    )
    from minint.pipeline.classifier_service import ContentKind

    item = SimpleNamespace(
        url="https://youtu.be/abcDEFghijk", kind=ContentKind.VOD,
        metadata={"extractor_key": "youtube"}, downloadable=True,
        capability=SimpleNamespace(requires_auth=False),
    )
    disp_mod, ctx, _part = _canceled_ctx(tmp_path, live=True)
    assert disp_mod.download_target(ctx, item, [], skip_targets=[]) == "canceled"
    assert len(list(tmp_path.iterdir())) == 1


def test_finalize_cancel_emits_no_abort_line():
    """취소 동결은 멱등 — finalizer가 슬롯에 보증해도 새 줄은 안 난다.

    [4줄 계약] abort_download 즉시 피드백이 먼저 갔으면 같은 슬롯 덮기,
    못 갔으면 여기서 보증한다. 어느 쪽도 줄을 늘리지 않는다.
    """
    from unittest.mock import patch

    import minint.pipeline.finalizer_handler as fin_mod
    seen = []
    ctx = SimpleNamespace(
        state={"canceled": True, "skip": False},
        live_partially_saved=False,
        cfg={"download_path": "/tmp"},
        current_url="https://youtu.be/abcDEFghijk",
        finished_all=SimpleNamespace(emit=lambda *a: None),
    )

    with patch.object(fin_mod.raw_log, "raw") as raw_mock:
        raw_mock.side_effect = lambda tag, ev, **k: seen.append((ev, k))
        fin_mod.finalize(ctx, 1, [], 0, skip_targets=[], notify=False)
    # 슬롯 갱신만 — plain append(새 줄) 없음.
    assert all(k.get("component_id") for _, k in seen), seen
    msgs = [getattr(e, "msg", "") for e, _ in seen]
    assert any("user canceled" in m for m in msgs), msgs
    assert any("batch done" in m for m in msgs)


def test_cancel_sync_killchain():
    """킬체인 동기화 — 신호 배달 없이 워커 flag 즉시 반전 + 속도 소거.

    바쁜 워커(QThread 블로킹)에 QueuedConnection은 닿지 않아 "빨간 바 +
    저장 계속"이 됐다. _set_canceled가 dict에 직접 써서 hook이 다음 틱에
    본다. 이벤트를 펌핑하지 않으므로 동기성이 증명된다.
    """
    from unittest.mock import Mock

    import pytest

    from minint.control.controller import MediaController
    from minint.control.state import AppState

    ctrl = MediaController(Mock(), AppState())
    ctrl._set_running(True)
    fake_ctx = SimpleNamespace(_last_speed="2.78 MB/s")
    fake_worker = SimpleNamespace(
        _live_state={"canceled": False, "skip": False}, _ctx=fake_ctx)
    ctrl.worker_dl = fake_worker
    ctrl.request_cancel()
    assert fake_worker._live_state["canceled"] is True
    assert fake_ctx._last_speed == ""
    with pytest.raises(pe.UserCanceledDownload):
        pe.hook(SimpleNamespace(state=fake_worker._live_state),
                {"status": "downloading", "downloaded_bytes": 1})


def test_pp_gate_counts_cancel_not_success(monkeypatch):
    """PP 게이트 — 후처리 window 취소는 성공 집계 금지, 기록도 없다."""
    from unittest.mock import patch

    import minint.pipeline.progress_emitter_service as pe_mod
    import minint.sites.youtube_vod as vod

    ctx = SimpleNamespace(state={"canceled": True}, _pp_last_file=None)
    with patch.object(pe_mod.raw_log, "raw") as raw_mock:
        pe.pp_hook(ctx, {"status": "finished",
                         "info_dict": {"filepath": "/tmp/x.mp3"}})
    raw_mock.assert_not_called()
    assert ctx._pp_last_file is None

    monkeypatch.setattr(vod, "_try_download",
                        lambda ctx, url: (True, {"title": "t", "id": "x"}))
    item = SimpleNamespace(capability=SimpleNamespace(requires_auth=False))
    ctx2 = SimpleNamespace(state={"canceled": True}, cfg={},
                           current_item=item)
    assert vod._download_vod(ctx2, "https://youtu.be/abcDEFghijk") == "canceled"
