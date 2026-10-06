"""Task 25 — sha256 전달 계약 (07:14 실측).

planner가 SHASUMS에서 회수한 해시가 executor에서 누락돼
전 컴포넌트 검증이 조용히 스킵됐다 (`hasher=None` → UNVERIFIED).
plan → DownloadTask 전달 + mismatch 실패 닫힘을 단언한다.
"""
import asyncio
import hashlib
from unittest.mock import MagicMock, patch

from minint.infra.provisioning.downloader import ParallelDownloader
from minint.infra.provisioning.executor import Executor
from minint.infra.provisioning.planner import ProvisionPlan
from minint.infra.provisioning.resolver import MIRROR_REGISTRY


def _plan(name, sha256, tmp_path):
    spec = MIRROR_REGISTRY[name]
    return ProvisionPlan(
        name, spec, "m1", "1.0", f"http://fake/{name}",
        sha256, tmp_path / name, False, "zip",
    )


def test_executor_forwards_plan_sha256_to_download_task(tmp_path):
    """plan.expected_sha256이 DownloadTask에 그대로 실린다 (전달 계약)."""
    emitted = []
    executor = Executor(base_dir=tmp_path, log_func=lambda ev, **kw: emitted.append(ev))
    want = "ab" * 32
    plans = [_plan("node", want, tmp_path), _plan("ytdlp", None, tmp_path)]

    captured = []

    async def fake_download_stream(tasks):
        captured.extend(tasks)
        from minint.infra.provisioning.downloader import DownloadResult
        for t in tasks:
            yield DownloadResult(t, True, bytes_downloaded=1024)

    executor._downloader.download_as_completed = fake_download_stream
    with (
        patch.object(executor, "_extract_and_install", return_value=tmp_path / "installed"),
        patch("minint.infra.provisioning.verifier.Verifier.verify") as mock_v,
    ):
        mock_v.return_value = MagicMock(success=True, version="1.0")
        results = asyncio.run(executor.provision(plans))

    assert all(r.success for r in results)
    by_comp = {t.component: t for t in captured}
    assert by_comp["node"].expected_sha256 == want, "해시 누락 — 검증 스킵 회귀"
    assert by_comp["ytdlp"].expected_sha256 is None, "없는 해시를 날조 금지"


def test_downloader_rejects_sha256_mismatch(tmp_path):
    """해시 불일치는 다운로드 실패로 닫힌다 (조용한 통과 금지)."""
    payload = b"hello-minint" * 1000
    src = tmp_path / "pkg.zip"
    src.write_bytes(payload)
    good = hashlib.sha256(payload).hexdigest()

    dl = ParallelDownloader(max_retries=1)
    url = src.as_uri()

    from minint.infra.provisioning.downloader import DownloadTask
    dest_ok = tmp_path / "ok.bin"
    ok = asyncio.run(dl.download_all([
        DownloadTask(component="c1", url=url, dest=dest_ok, expected_sha256=good),
    ]))[0]
    assert ok.success and ok.sha256 == good
    assert dest_ok.read_bytes() == payload

    dest_bad = tmp_path / "bad.bin"
    bad = asyncio.run(dl.download_all([
        DownloadTask(component="c2", url=url, dest=dest_bad, expected_sha256="0" * 64),
    ]))[0]
    assert not bad.success, "mismatch가 성공으로 닫힘"
    assert "SHA256" in (bad.error or ""), f"원인 은폐: {bad.error!r}"
    assert not dest_bad.exists(), "깨진 파일 잔존 금지"
