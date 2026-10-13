"""C-1/C-2 finalize 유실 — 미바인드 변수 + 실패 집계 단절."""
from types import SimpleNamespace


def test_context_has_failed_targets_field():
    from minint.pipeline.dl_context import DownloadContext

    ctx = DownloadContext(cfg={})
    assert isinstance(ctx.failed_targets, list)
    assert ctx.failed_targets == []


def test_flatten_aggregates_errors(monkeypatch):
    """전개 실패가 ctx 실패 목록에 집계된다 (일회용 [] 유실 금지)."""
    from minint.pipeline.dl_context import DownloadContext
    from minint.pipeline.target_downloader import flatten as _fl

    def _boom(ctx, url):
        raise RuntimeError("expand down")

    monkeypatch.setattr(_fl, "_flatten", _boom)
    ctx = DownloadContext(cfg={})
    ctx.targets = ["https://www.youtube.com/playlist?list=PLx"]
    expanded = _fl.expand_targets(ctx)
    assert len(expanded) == 1
    assert len(ctx.failed_targets) == 1
    assert ctx.failed_targets[0][0] == "https://www.youtube.com/playlist?list=PLx"


def test_downloader_extract_failure_still_finalizes(qapp, monkeypatch):
    """extract 실패해도 finalize가 유실되지 않는다 (UnboundLocalError 금지)."""
    import minint.pipeline.finalizer_handler as _fin
    from minint.workers.downloader import DownloadWorker

    calls = []
    monkeypatch.setattr(
        _fin, "finalize",
        lambda ctx, total, failed, success, **k: calls.append(
            (total, list(failed), success)))

    w = DownloadWorker(targets=[], cfg={}, state_dict=None)
    w.extract = lambda: (_ for _ in ()).throw(RuntimeError("extract down"))
    finished = []
    w.finished_all.connect(lambda a, b: finished.append((a, b)))
    w.run()
    qapp.processEvents()
    # 추출 실패 자체가 실패 1건으로 집계되고, finalize가 유실되지 않는다.
    assert finished == [(0, 1)]
    assert len(calls) == 1
    assert calls[0][0] == 0
    assert len(calls[0][1]) == 1


def test_attach_thumbnail_failure_no_nameerror(tmp_path):
    """썸네일 다운로드 실패해도 NameError 없이 False."""
    from minint.pipeline.live_recorder_handler import attach_audio_thumbnail

    audio = tmp_path / "a.mp3"
    audio.write_bytes(b"\x00" * 16)
    ctx = SimpleNamespace(cfg={})
    assert attach_audio_thumbnail(
        ctx, str(audio), "http://127.0.0.1:1/x.jpg") is False


def test_main_pot_reaper_import_path():
    """[C-6] main.py 좀비 회수 임포트가 실제로 해석된다."""
    import importlib

    raw_log = importlib.import_module("minint.foundation.diagnostics.raw_log_handler")
    assert callable(raw_log.raw)
    svc = importlib.import_module("minint.infra.pot_server_service")
    assert callable(svc.ensure_pot_server_terminated)


def test_sessionstate_snapshot_absorbed(qapp):
    """[C-3] SessionState 입력도 인덱싱 크래시 없이 live dict로 흡수."""
    from minint.control.controller import SessionState
    from minint.workers.downloader import DownloadWorker

    w = DownloadWorker(targets=[], cfg={},
                       state_dict=SessionState(canceled=True, skip=True))
    assert w.state["canceled"] is True
    assert w.state.get("skip") is True
    assert w.state.get("paused") is False
    ctx = w.extract()
    assert isinstance(ctx.state, dict)
    assert ctx.state["canceled"] is True


def test_own_server_cmd_match():
    """[S-7] 자사 판정 — bgutil만, 타 앱·빈값은 제외."""
    from minint.infra.pot_server_service import _is_own_server_cmd

    assert _is_own_server_cmd("/x/bgutil/server/server.js") is True
    assert _is_own_server_cmd("node /x/bgutil_server.log") is True
    assert _is_own_server_cmd("/usr/bin/python app.py") is False
    assert _is_own_server_cmd("") is False


def test_capped_read_rejects_oversize():
    """[S-8] 상한 초과 응답 거부."""
    import io

    import pytest

    from minint.core.chzzk_client import _capped_read

    assert _capped_read(io.BytesIO(b"x" * 10), 10) == b"x" * 10
    with pytest.raises(ValueError):
        _capped_read(io.BytesIO(b"x" * 11), 10)
