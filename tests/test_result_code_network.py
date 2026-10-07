"""R2: download 실패 코드 — 네트워크 계열 타입 매핑."""

import asyncio
import urllib.error
from pathlib import Path
from types import SimpleNamespace

from minint.infra import components_registry as comp


def test_network_error_carries_code(tmp_path, monkeypatch):
    """URLError 실패에 NETWORK 코드 동봉 (문자열 추측 없음)."""
    from minint.infra.provisioning import executor as ex_mod

    monkeypatch.setattr(
        ex_mod.raw_log, "raw", lambda tag, ev, **kw: None,
    )
    monkeypatch.setattr(ex_mod, "log_f12_net", lambda *a, **k: None)
    ex = ex_mod.Executor(base_dir=Path(str(tmp_path)))
    dl_result = SimpleNamespace(
        success=False, error="network connection failed", bytes_downloaded=0,
        exc=urllib.error.URLError("refused"),
    )
    res = asyncio.run(ex._settle_download(
        SimpleNamespace(component="ffmpeg"), dl_result,
    ))
    assert res.success is False
    assert res.code is comp.FfmpegErr.NETWORK, f"code 누락: {res}"


def test_unknown_error_leaves_code_empty(tmp_path, monkeypatch):
    """분류 불가면 None — 문자열 추측으로 메우지 않는다."""
    from minint.infra.provisioning import executor as ex_mod

    monkeypatch.setattr(
        ex_mod.raw_log, "raw", lambda tag, ev, **kw: None,
    )
    monkeypatch.setattr(ex_mod, "log_f12_net", lambda *a, **k: None)
    ex = ex_mod.Executor(base_dir=Path(str(tmp_path)))
    dl_result = SimpleNamespace(
        success=False, error="weird", bytes_downloaded=0,
        exc=RuntimeError("weird"),
    )
    res = asyncio.run(ex._settle_download(
        SimpleNamespace(component="ffmpeg"), dl_result,
    ))
    assert res.code is None
