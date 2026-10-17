"""A1: executor 다운로드 실패 단일 발행 — FAIL 1건 + detail 원문."""

import asyncio
from pathlib import Path
from types import SimpleNamespace

from minint.infra.provisioning import executor as ex_mod


def test_settle_download_failure_single_emit(tmp_path, monkeypatch):
    raw_calls = []
    f12_calls = []
    monkeypatch.setattr(
        ex_mod.raw_log, "raw",
        lambda tag, ev, **kw: raw_calls.append((tag, ev, kw)),
    )
    monkeypatch.setattr(
        ex_mod, "log_f12_net", lambda *a, **k: f12_calls.append((a, k)),
    )
    ex = ex_mod.Executor(base_dir=Path(str(tmp_path)))
    plan = SimpleNamespace(component="ffmpeg", expected_sha256="abc")
    dl_result = SimpleNamespace(success=False, error="boom-403", bytes_downloaded=0)
    res = asyncio.run(ex._settle_download(plan, dl_result))
    assert res.success is False
    fails = [c for c in raw_calls if getattr(c[1], "status", "") == "FAIL"]
    assert len(fails) == 1, f"FAIL 발행 {len(fails)}건"
    assert getattr(fails[0][1], "detail", "") == "boom-403"
    assert not any(
        "download failed for ffmpeg" in str(a[0][0]) for a in f12_calls
    ), "동일 사건 log_f12_net 병행 잔류"


def test_settle_install_failure_single_emit(tmp_path, monkeypatch):
    raw_calls = []
    f12_calls = []
    monkeypatch.setattr(
        ex_mod.raw_log, "raw",
        lambda tag, ev, **kw: raw_calls.append((tag, ev, kw)),
    )
    monkeypatch.setattr(
        ex_mod, "log_f12_net", lambda *a, **k: f12_calls.append((a, k)),
    )
    ex = ex_mod.Executor(base_dir=Path(str(tmp_path)))
    plan = SimpleNamespace(
        component="ffmpeg", archive_type="zip",
        install_path="/tmp/x", expected_sha256="abc", spec=SimpleNamespace(verify_cmd=""),
    )
    dl_result = SimpleNamespace(
        success=True, error="", bytes_downloaded=10,
        task=SimpleNamespace(dest="/tmp/x.zip"),
    )
    monkeypatch.setattr(
        ex, "_extract_and_install",
        lambda plan, dest: asyncio.sleep(0, result="no-disk-space"),
    )
    res = asyncio.run(ex._settle_download(plan, dl_result))
    assert res.success is False
    fails = [c for c in raw_calls if getattr(c[1], "status", "") == "FAIL"]
    assert len(fails) == 1, f"FAIL 발행 {len(fails)}건"
    assert getattr(fails[0][1], "detail", "") == "no-disk-space"
    assert not any(
        "install failed for ffmpeg" in str(a[0][0]) for a in f12_calls
    ), "동일 사건 log_f12_net 병행 잔류"


def test_provision_crash_single_emit(tmp_path, monkeypatch):
    """A3: provision settle 크래시 단일 발행 — FAIL 1건 + detail 원문."""
    raw_calls = []
    f12_calls = []
    monkeypatch.setattr(
        ex_mod.raw_log, "raw",
        lambda tag, ev, **kw: raw_calls.append((tag, ev, kw)),
    )
    monkeypatch.setattr(
        ex_mod, "log_f12_net", lambda *a, **k: f12_calls.append((a, k)),
    )
    ex = ex_mod.Executor(base_dir=Path(str(tmp_path)))
    plan = SimpleNamespace(
        component="ffmpeg", download_url="http://x/y.zip",
        version="9.0.2", archive_type="zip", install_path="/tmp/x",
        expected_sha256="abc", is_update=False,
        spec=SimpleNamespace(verify_cmd=""),
    )

    async def fake_stream(tasks):
        yield SimpleNamespace(
            task=SimpleNamespace(component="ffmpeg", dest="/tmp/x.zip"),
            success=True, error="", bytes_downloaded=10,
        )

    async def boom(plan, dl_result):
        raise RuntimeError("settle-boom")

    monkeypatch.setattr(ex._downloader, "download_as_completed", fake_stream)
    monkeypatch.setattr(ex, "_settle_download", boom)
    results = asyncio.run(ex.provision([plan]))
    assert results[0].success is False
    fails = [c for c in raw_calls if getattr(c[1], "status", "") == "FAIL"]
    assert len(fails) == 1, f"FAIL 발행 {len(fails)}건"
    assert "RuntimeError: settle-boom" in getattr(fails[0][1], "detail", "")
    assert not any(
        "settle crashed for ffmpeg" in str(a[0][0]) for a in f12_calls
    ), "동일 사건 log_f12_net 병행 잔류"
