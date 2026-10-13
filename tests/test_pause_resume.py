"""일시중지-재개 — 중단점 계속 계약.

취소와 같은 중단점이지만 별도 신호로 구분한다:
- hook이 `UserPausedDownload`를 올리면 .part를 지우지 않는다.
- 바는 그 시점 %에서 `paused`로 동결한다 (중립, 빨강 아님).
- 결론은 `batch paused (...)` — 끝난 게 아니라 멈춘 것이다.
- 같은 URL Start면 같은 슬롯을 이어받는다 (was_paused 재사용).
"""
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest


def _paused_state():
    return {"canceled": False, "skip": False, "paused": True}


def test_hook_raises_paused():
    """hook paused → UserPausedDownload (바이트 흐름 무관)."""
    import minint.pipeline.progress_emitter_service as pe

    with pytest.raises(pe.UserPausedDownload):
        pe.hook(SimpleNamespace(state=_paused_state()),
                {"status": "downloading", "downloaded_bytes": 10,
                 "total_bytes": 100, "filename": "/tmp/a.mp4"})


def test_hook_cancel_wins_over_paused():
    """둘 다 set이면 취소가 이긴다 (파괴 의도 우선)."""
    import minint.pipeline.progress_emitter_service as pe

    state = {"canceled": True, "skip": False, "paused": True}
    with pytest.raises(pe.UserCanceledDownload):
        pe.hook(SimpleNamespace(state=state),
                {"status": "downloading", "downloaded_bytes": 10,
                 "total_bytes": 100, "filename": "/tmp/a.mp4"})


def test_is_paused_helper():
    """dict/객체/없음 모두 읽기 — 판정 실패는 False."""
    import minint.pipeline.progress_emitter_service as pe

    assert pe.is_paused(SimpleNamespace(state={"paused": True})) is True
    assert pe.is_paused(SimpleNamespace(state={"paused": False})) is False
    assert pe.is_paused(SimpleNamespace(state={})) is False
    assert pe.is_paused(SimpleNamespace()) is False
    assert pe.is_paused(object()) is False


def test_dispatch_paused_keeps_tmp(tmp_path):
    """dispatch paused → "paused" 반환, tmp 보존, 실패 누적 없음."""
    import minint.pipeline.target_downloader.dispatch as disp_mod
    from minint.pipeline.progress_emitter_service import UserPausedDownload

    tmp = tmp_path / "v.mp4.part"
    tmp.write_bytes(b"partial-bytes")

    def _raiser(self, ctx, item):
        ctx._last_tmpfile = str(tmp)
        raise UserPausedDownload("paused by user")

    from minint.pipeline.classifier_service import ContentKind

    item = SimpleNamespace(url="https://youtu.be/abcDEFghijk", kind=ContentKind.VOD,
                           downloadable=True)
    ctx = SimpleNamespace()
    failed_targets = []
    with patch("minint.pipeline.target_downloader.flatten._classify_item",
               lambda c, i: item), \
         patch("minint.sites.youtube.YoutubeHandler.download", _raiser):
        assert disp_mod.download_target(
            ctx, item, failed_targets, skip_targets=[]) == "paused"
    assert tmp.read_bytes() == b"partial-bytes", ".part가 지워지면 안 됨"
    assert failed_targets == []


def test_try_download_reraises_paused(monkeypatch):
    """heal·재시도가 paused를 삼키지 않는다."""
    import minint.pipeline.progress_emitter_service as pe
    import minint.pipeline.target_downloader.youtube_vod as vod_mod

    monkeypatch.setattr(vod_mod, "_make_ytdl_opts", lambda ctx, o, u: {})
    monkeypatch.setattr(
        vod_mod, "_yt_download", Mock(side_effect=pe.UserPausedDownload("p")))
    ctx = SimpleNamespace(cfg={"download_path": "/tmp"})
    with pytest.raises(pe.UserPausedDownload):
        vod_mod._try_download(ctx, "https://youtu.be/abcDEFghijk")


def test_chzzk_pause_no_delete(tmp_path):
    """치지직 pause → 부분 삭제 없이 전파 (이어받기는 Range 후속 작업)."""
    import minint.pipeline.progress_emitter_service as pe
    import minint.pipeline.target_downloader.chzzk as chzzk_mod

    out = tmp_path / "v.mp4"
    out.write_bytes(b"partial-bytes")
    ctx = SimpleNamespace(
        state={"canceled": False, "paused": True},
        speed_win=SimpleNamespace(add=lambda n: None, speed=lambda: 0.0),
    )
    # URL 자체를 가로채 네트워크 없이 pre-check까지만 간다.
    with patch.object(chzzk_mod.urllib.request, "urlopen",
                       Mock(side_effect=AssertionError("must not fetch"))):
        with pytest.raises(pe.UserPausedDownload):
            chzzk_mod._http_download(ctx, "https://example.com/v.mp4", str(out))
    assert out.read_bytes() == b"partial-bytes"


def test_finalize_paused_conclusion():
    """마감 paused — 바 동결(paused) + 결론 `batch paused`."""
    from unittest.mock import patch

    import minint.pipeline.finalizer_handler as fin_mod

    ctx = SimpleNamespace(
        state={"canceled": False, "skip": False, "paused": True},
        live_partially_saved=False,
        cfg={"download_path": "/tmp"},
        current_url="https://youtu.be/abcDEFghijk",
        finished_all=SimpleNamespace(emit=lambda *a: None),
        _last_pct=15.0,
    )
    seen = []
    with patch.object(fin_mod.raw_log, "raw") as raw_mock:
        raw_mock.side_effect = lambda tag, ev, **k: seen.append((ev, k))
        assert fin_mod.finalize(ctx, 1, [], 0, skip_targets=[],
                                notify=False) is True
    bar = [(ev, k) for ev, k in seen
           if k.get("component_id") == "dl_progress"]
    assert bar and bar[0][0].msg == "paused", bar
    assert getattr(bar[0][0], "pct", None) == 15.0
    assert getattr(bar[0][0], "is_error", False) is False
    concl = [ev for ev, k in seen if "batch paused" in (ev.msg or "")]
    assert concl and "success: 0" in concl[0].msg


def test_finalize_paused_multi_title():
    """다중이면 바에 제목을 붙인다 (구분용 — 단일 금지 규칙 유지)."""
    from unittest.mock import patch

    import minint.pipeline.finalizer_handler as fin_mod

    ctx = SimpleNamespace(
        state={"canceled": False, "skip": False, "paused": True},
        live_partially_saved=False,
        cfg={"download_path": "/tmp"},
        current_url="https://youtu.be/abcDEFghijk",
        finished_all=SimpleNamespace(emit=lambda *a: None),
        _last_pct=10.0,
        _last_title="Some Video.mp4",
        total_count=3,
    )
    seen = []
    with patch.object(fin_mod.raw_log, "raw") as raw_mock:
        raw_mock.side_effect = lambda tag, ev, **k: seen.append((ev, k))
        fin_mod.finalize(ctx, 3, [], 0, skip_targets=[], notify=False)
    bar = [(ev, k) for ev, k in seen
           if k.get("component_id") == "dl_progress"]
    assert bar and bar[0][0].msg == "Some Video.mp4 · paused", bar


def test_is_same_batch_paused_reuse():
    """같은 URL+seq+paused면 슬롯 재사용, 아니면 새 줄."""
    # [R-2] 단일 출처 — download_coordinator가 유일한 홈이다.
    from minint.control.download_coordinator import _is_same_batch

    assert _is_same_batch(("u",), (1, 2), False, False, ("u",), (1, 2),
                          True) is True
    assert _is_same_batch(("u",), (1, 2), False, False, ("v",), (1, 2),
                          True) is False
    assert _is_same_batch(("u",), (1, 2), False, False, ("u",), (1, 2)) is False


def test_request_pause_controller():
    """실행 중에만 set, IDLE에선 조용."""
    from minint.control.controller import MediaController

    ctrl = MediaController(Mock())
    ctrl.request_pause()
    assert ctrl.state.paused is False
    ctrl.begin_download()
    ctrl.request_pause()
    assert ctrl.state.paused is True
    ctrl.end_download()
    assert ctrl.state.paused is False


def test_pause_sync_killchain():
    """일시중지 킬체인 — 시그널 없이 워커 dict 즉시 반전 (취소 쌍둥이).

    취소 킬체인과 같은 이유: 바쁜 워커에 QueuedConnection이 늦게 닿는다.
    속도는 지우지 않는다 — 동결줄이 마지막 속도를 보여준다.
    """
    from minint.control.controller import MediaController

    ctrl = MediaController(Mock())
    ctrl._set_running(True)
    fake_worker = SimpleNamespace(
        _live_state={"canceled": False, "skip": False, "paused": False})
    ctrl.worker_dl = fake_worker
    ctrl.request_pause()
    assert fake_worker._live_state["paused"] is True


def test_worker_run_breaks_on_paused(qapp):
    """워커 루프가 paused에서 멈추고 다운로드를 호출하지 않는다."""
    from minint.pipeline.dl_context import DownloadContext
    from minint.workers import downloader

    worker = downloader.DownloadWorker(
        ["https://youtu.be/abcDEFghijk"],
        {"download_path": "/tmp"},
        {"canceled": False, "skip": False, "paused": True},
        "auto", "auto",
    )
    ctx = DownloadContext(
        cfg={"download_path": "/tmp"},
        state={"canceled": False, "skip": False, "paused": True},
        current_url="https://youtu.be/abcDEFghijk",
        speed_win=worker._speed_win,
    )
    seen = []
    worker.extract = Mock(return_value=ctx)
    with (
        patch.object(downloader.raw_log, "raw",
                     lambda tag, ev, **k: seen.append((ev, k))),
        patch.object(downloader._td, "expand_targets", lambda c: c.targets),
        patch.object(downloader._td, "download_target",
                     Mock(side_effect=AssertionError("must not run"))),
    ):
        worker.run()
    concl = [getattr(ev, "msg", "") or "" for ev, k in seen]
    assert not any("batch finished" in m for m in concl), seen
    assert any("batch paused" in m for m in concl), seen


def test_pause_download_freezes_slot(qapp):
    """F5 즉시 피드백 — 바 슬롯 동결(paused), 새 줄 없음, 중립색."""
    from types import SimpleNamespace
    from unittest.mock import Mock, patch

    import minint.ui.main_window as main_module
    from minint.control.download_coordinator import DownloadCoordinator

    seen = []
    ctrl = SimpleNamespace(
        running=True, state=SimpleNamespace(canceled=False),
        request_pause=Mock(), worker_dl=None,
    )
    fake = SimpleNamespace(
        ctrl=ctrl, _platform_of_url=lambda *a: "YT",
        append_concise_log=Mock(side_effect=AssertionError("새 줄 금지")),
    )
    fake.download_coord = DownloadCoordinator(fake)
    with patch.object(main_module.raw_log, "raw",
                      lambda tag, ev, **k: seen.append((ev, k))):
        main_module.MainWindow.pause_download(fake)
    assert ctrl.request_pause.called
    assert len(seen) == 1
    ev, k = seen[0]
    assert ev.msg == "paused"
    assert k.get("is_progress") is True
    assert "component_id" in k
    assert getattr(ev, "is_error", False) is False


def test_pause_download_live_falls_back_to_abort(qapp):
    """라이브는 pausable이 아니라 abort로 우회 (부분 저장 유지)."""
    from types import SimpleNamespace
    from unittest.mock import patch

    import minint.ui.main_window as main_module
    from minint.control.download_coordinator import DownloadCoordinator

    ctx = SimpleNamespace(is_live_hint=True)
    worker = SimpleNamespace(_ctx=ctx)
    ctrl = SimpleNamespace(running=True, worker_dl=worker)
    called = []
    fake = SimpleNamespace(
        ctrl=ctrl,
        abort_download=lambda: called.append(True),
        _platform_of_url=lambda *a: "YT",
    )
    fake.download_coord = DownloadCoordinator(fake)
    with patch.object(main_module.raw_log, "raw",
                      lambda tag, ev, **k: None):
        main_module.MainWindow.pause_download(fake)
    assert called == [True]
    assert getattr(fake, "_last_dl_paused", False) is False


def _resume_win(qapp, url):
    from unittest.mock import patch

    import minint.ui.main_window as main_module

    with patch.object(main_module.MainWindow, "_start_update_check",
                       lambda self: None):
        win = main_module.MainWindow()
    win._startup_completed = True
    win.action_bar.url_input.setText(url)
    return win


def test_paused_batch_shows_resume_label(qapp):
    """일시중지 배치 + 같은 URL → Start가 Resume으로 바뀐다."""
    url = "https://youtu.be/abcDEFghijk"
    win = _resume_win(qapp, url)
    try:
        win._last_dl_key = (url,)
        win._last_dl_paused = True
        win.update_ui_state()
        assert win.action_bar.btn_enter.text() == "↵ Resume"
        win.action_bar.url_input.setText("https://youtu.be/other1234567")
        win.update_ui_state()
        assert win.action_bar.btn_enter.text() == "↵ Start"
    finally:
        win.hide()
        win.deleteLater()


def test_resume_label_wins_over_retry(qapp):
    """paused+failed 겹치면 Resume 우선 (더 나중의 사용자 의도)."""
    url = "https://youtu.be/abcDEFghijk"
    win = _resume_win(qapp, url)
    try:
        win._last_dl_key = (url,)
        win._last_dl_failed = True
        win._last_dl_paused = True
        win.update_ui_state()
        assert win.action_bar.btn_enter.text() == "↵ Resume"
    finally:
        win.hide()
        win.deleteLater()


def _range_ctx():
    from types import SimpleNamespace

    return SimpleNamespace(
        state={"canceled": False, "paused": False},
        speed_win=SimpleNamespace(add=lambda n: None, speed=lambda: 0.0),
    )


def _range_resp(status, chunks, headers):
    class _Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def getheader(self, name):
            return headers.get(name)

        def getcode(self):
            return status

        def read(self, n=-1):
            return chunks.pop(0) if chunks else b""

    _r = _Resp()
    _r.status = status
    return _r


def test_chzzk_range_resume_appends(tmp_path, monkeypatch):
    """206이면 부분 뒤에 붙인다 — 중단점부터 이어받기."""
    import minint.pipeline.target_downloader.chzzk as chzzk_mod

    out = tmp_path / "v.mp4"
    out.write_bytes(b"AA")
    sent = {}

    def _fake_open(req, timeout=None):
        sent.update(dict(req.header_items()))
        return _range_resp(206, [b"BB", b""],
                           {"Content-Length": "2",
                            "Content-Range": "bytes 2-3/4"})

    monkeypatch.setattr(chzzk_mod.urllib.request, "urlopen", _fake_open)
    assert chzzk_mod._http_download(
        _range_ctx(), "https://cdn.example/v.mp4", str(out)) is True
    assert out.read_bytes() == b"AABB"
    assert sent.get("Range") == "bytes=2-"


def test_chzzk_range_ignored_restarts(tmp_path, monkeypatch):
    """200이면 Range 무시 — 처음부터 덮어쓴다 (둘 다 정상)."""
    import minint.pipeline.target_downloader.chzzk as chzzk_mod

    out = tmp_path / "v.mp4"
    out.write_bytes(b"STALE")
    sent = {}

    def _fake_open(req, timeout=None):
        sent.update(dict(req.header_items()))
        return _range_resp(200, [b"NEW", b""],
                           {"Content-Length": "3"})

    monkeypatch.setattr(chzzk_mod.urllib.request, "urlopen", _fake_open)
    assert chzzk_mod._http_download(
        _range_ctx(), "https://cdn.example/v.mp4", str(out)) is True
    assert out.read_bytes() == b"NEW"
    assert sent.get("Range") == "bytes=5-"


def test_chzzk_range_416_means_done(tmp_path, monkeypatch):
    """416이면 이미 다 받은 것 — 끝난 것으로 본다."""
    import minint.pipeline.target_downloader.chzzk as chzzk_mod

    out = tmp_path / "v.mp4"
    out.write_bytes(b"FULL")

    def _fake_open(req, timeout=None):
        return _range_resp(416, [], {})

    monkeypatch.setattr(chzzk_mod.urllib.request, "urlopen", _fake_open)
    assert chzzk_mod._http_download(
        _range_ctx(), "https://cdn.example/v.mp4", str(out)) is True
    assert out.read_bytes() == b"FULL"


def test_chzzk_first_download_sends_no_range(tmp_path, monkeypatch):
    """첫 수신엔 Range를 안 붙인다."""
    import minint.pipeline.target_downloader.chzzk as chzzk_mod

    out = tmp_path / "v.mp4"
    sent = {}

    def _fake_open(req, timeout=None):
        sent.update(dict(req.header_items()))
        return _range_resp(200, [b"DATA", b""],
                           {"Content-Length": "4"})

    monkeypatch.setattr(chzzk_mod.urllib.request, "urlopen", _fake_open)
    assert chzzk_mod._http_download(
        _range_ctx(), "https://cdn.example/v.mp4", str(out)) is True
    assert out.read_bytes() == b"DATA"
    assert "Range" not in sent
