"""A8: 단일 발행 회귀 계약 일반화 (§4.4 잔여).

T18(verify 1건)을 발행자별 카운트로 확대 + TUI 무변형 + detail 무절단.
"""

import asyncio
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

from minint.foundation.diagnostics import error_log_handler as log_error
from minint.infra.provisioning import executor as ex_mod
from minint.infra.provisioning.executor import Executor
from minint.infra.provisioning.planner import ProvisionPlan
from minint.infra.provisioning.resolver import MIRROR_REGISTRY


def _executor(tmp_path, monkeypatch):
    raw_calls, f12_calls = [], []
    monkeypatch.setattr(
        ex_mod.raw_log, "raw",
        lambda tag, ev, **kw: raw_calls.append((tag, ev, kw)),
    )
    monkeypatch.setattr(
        ex_mod, "log_f12_net", lambda *a, **k: f12_calls.append((a, k)),
    )
    return Executor(base_dir=Path(str(tmp_path))), raw_calls, f12_calls


def _run_settle(ex, plan, dl_result, extract=None):
    if extract is not None:
        ex._extract_and_install = extract
    return asyncio.run(ex._settle_download(plan, dl_result))


def test_each_publisher_emits_fail_once():
    """발행자별 카운트 — 4 실패 경로 모두 FAIL 정확히 1건 (T18 확대)."""
    import tempfile
    from unittest.mock import patch as _patch

    with tempfile.TemporaryDirectory() as td:
        base = Path(td)
        # download 실패
        ex = Executor(base_dir=base)
        with _patch.object(ex_mod.raw_log, "raw") as m:
            asyncio.run(ex._settle_download(
                SimpleNamespace(component="ffmpeg"),
                SimpleNamespace(success=False, error="boom", bytes_downloaded=0),
            ))
            assert sum(1 for c in m.call_args_list if getattr(c.args[1], "status", "") == "FAIL") == 1
        # install 실패
        ex = Executor(base_dir=base)
        with (
            _patch.object(ex_mod.raw_log, "raw") as m,
            _patch.object(ex, "_extract_and_install", return_value="no-space"),
        ):
            asyncio.run(ex._settle_download(
                SimpleNamespace(component="ffmpeg", archive_type="zip",
                                install_path="/x", expected_sha256="abc", spec=SimpleNamespace(verify_cmd="")),
                SimpleNamespace(success=True, error="", bytes_downloaded=8,
                                task=SimpleNamespace(dest="/x.zip")),
            ))
            assert sum(1 for c in m.call_args_list if getattr(c.args[1], "status", "") == "FAIL") == 1
        # verify 실패
        ex = Executor(base_dir=base)
        spec = MIRROR_REGISTRY["node"]
        plan = ProvisionPlan("node", spec, "m1", "v99", "http://fake/n",
                             "abc", base / "node", False, "zip")

        async def _stream(tasks):
            from minint.infra.provisioning.downloader import DownloadResult
            for t in tasks:
                yield DownloadResult(t, True, bytes_downloaded=8)

        ex._downloader.download_as_completed = _stream
        with (
            _patch.object(ex, "_extract_and_install", return_value=base / "i"),
            _patch("minint.infra.provisioning.verifier.Verifier.verify") as mv,
            _patch.object(ex_mod.raw_log, "raw") as m,
        ):
            mv.return_value = MagicMock(success=False, error="bad", version=None)
            asyncio.run(ex.provision([plan]))
            assert sum(1 for c in m.call_args_list if getattr(c.args[1], "status", "") == "FAIL") == 1
        # settle 크래시
        ex = Executor(base_dir=base)
        plan2 = SimpleNamespace(component="ffmpeg", download_url="http://x/y",
                                version="9", archive_type="zip", install_path="/x",
                                expected_sha256="abc", is_update=False,
                                spec=SimpleNamespace(verify_cmd=""))

        async def _stream2(tasks):
            yield SimpleNamespace(task=SimpleNamespace(component="ffmpeg", dest="/x"),
                                  success=True, error="", bytes_downloaded=8)

        async def _boom(p, d):
            raise RuntimeError("k")

        ex._downloader.download_as_completed = _stream2
        ex._settle_download = _boom
        with _patch.object(ex_mod.raw_log, "raw") as m:
            asyncio.run(ex.provision([plan2]))
            assert sum(1 for c in m.call_args_list if getattr(c.args[1], "status", "") == "FAIL") == 1


def test_tui_uses_summarize_verbatim(tmp_path, monkeypatch):
    """TUI msg는 summarize() 그대로 — 발행자가 변형하지 않는다."""
    ex, raw_calls, _f12 = _executor(tmp_path, monkeypatch)
    long_err = "x" * 200
    _run_settle(
        ex, SimpleNamespace(component="ffmpeg"),
        SimpleNamespace(success=False, error=long_err, bytes_downloaded=0),
    )
    fails = [c for c in raw_calls if getattr(c[1], "status", "") == "FAIL"]
    assert len(fails) == 1
    expected = log_error.summarize(
        f"download failed: {long_err}", fallback=log_error.ErrorCode.DOWNLOAD_FAILED,
    )
    assert fails[0][1].msg == expected, (
        f"summarize 변형: {fails[0][1].msg!r} != {expected!r}"
    )


def test_detail_has_no_55char_truncation(tmp_path, monkeypatch):
    """detail은 55자 절단 없이 원문 전체 — F12 복원 보장."""
    ex, raw_calls, _f12 = _executor(tmp_path, monkeypatch)
    long_err = "E" * 200
    _run_settle(
        ex, SimpleNamespace(component="ffmpeg"),
        SimpleNamespace(success=False, error=long_err, bytes_downloaded=0),
    )
    fails = [c for c in raw_calls if getattr(c[1], "status", "") == "FAIL"]
    assert len(fails) == 1
    assert getattr(fails[0][1], "detail", "") == long_err, (
        f"detail 절단: {len(getattr(fails[0][1], 'detail', ''))}자"
    )
