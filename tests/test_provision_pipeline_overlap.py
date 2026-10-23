"""Task 27 — 다운로드–압축 배리어 병렬화 (완료順 extract).

07:14 실측: ytdlp/bgutil 완료(09초)가 ffmpeg(190MB) 완료(21초)까지
12초 대기했다. 원인은 `download_all` gather 배리어 + 순차 extract.
완료 즉시 settle해 네트워크+디스크를 겹친다. 네트워크 없이 검증한다.
"""
import asyncio
from unittest.mock import MagicMock, patch

from minint.infra.provisioning.downloader import (
    DownloadResult,
    DownloadTask,
    ParallelDownloader,
)
from minint.infra.provisioning.executor import Executor
from minint.infra.provisioning.planner import ProvisionPlan
from minint.infra.provisioning.resolver import MIRROR_REGISTRY


def _task(name):
    return DownloadTask(component=name, url=f"http://fake/{name}", dest=f"/tmp/{name}")


def test_stream_yields_fast_first_while_all_keeps_order():
    """완료順 스트림은 빠른 것부터, download_all은 요청 순서 유지."""
    dl = ParallelDownloader(max_retries=1)

    async def fake_retry(task):
        await asyncio.sleep({"slow": 0.05, "fast": 0.0}[task.component])
        return DownloadResult(task, True, bytes_downloaded=1)

    dl._download_with_retry = fake_retry
    tasks = [_task("slow"), _task("fast")]

    streamed = asyncio.run(_collect(dl.download_as_completed(tasks)))
    assert [r.task.component for r in streamed] == ["fast", "slow"]
    ordered = asyncio.run(dl.download_all(tasks))
    assert [r.task.component for r in ordered] == ["slow", "fast"]


async def _collect(agen):
    return [r async for r in agen]


def _plan(name, tmp_path):
    spec = MIRROR_REGISTRY["ytdlp"]
    return ProvisionPlan(
        name, spec, "m1", "1.0", f"http://fake/{name}",
        "abc", tmp_path / name, False, "zip",
    )


def test_slow_first_plan_still_settles_fast_first_in_plan_order(tmp_path):
    """플랜 순서 [A(느림), B(빠름)] → 추출 순서 [B, A], 반환 순서 [A, B].

    구 배리어라면 추출도 [A, B]다. 완료順이면 B가 A 다운로드 중에
    추출·마감된다 — 이벤트 순서로 증명한다.
    """
    emitted = []
    executor = Executor(base_dir=tmp_path, log_func=lambda ev, **kw: emitted.append(ev))
    events = []
    plans = [_plan("comp_a", tmp_path), _plan("comp_b", tmp_path)]

    async def fake_stream(tasks):
        by_comp = {t.component: t for t in tasks}
        await asyncio.sleep(0.01)
        events.append(("yield", "comp_b"))
        yield DownloadResult(by_comp["comp_b"], True, bytes_downloaded=2048)
        await asyncio.sleep(0.01)
        events.append(("yield", "comp_a"))
        yield DownloadResult(by_comp["comp_a"], True, bytes_downloaded=1024)

    executor._downloader.download_as_completed = fake_stream

    async def fake_extract(plan, archive):
        events.append(("extract", plan.component))
        return tmp_path / "installed"

    with (
        patch.object(executor, "_extract_and_install", side_effect=fake_extract),
        patch("minint.infra.provisioning.verifier.Verifier.verify") as mock_v,
        patch("minint.foundation.diagnostics.raw_log_handler.raw") as mock_raw,
    ):
        mock_v.return_value = MagicMock(success=True, version="1.0")
        results = asyncio.run(executor.provision(plans))

    assert events == [
        ("yield", "comp_b"), ("extract", "comp_b"),
        ("yield", "comp_a"), ("extract", "comp_a"),
    ], f"배리어 잔존 — B가 A 대기 중에 처리되지 않았다: {events}"
    assert [r.component for r in results] == ["comp_a", "comp_b"], "반환 순서 계약 위반"
    assert all(r.success for r in results)
    oks = [
        c.args[1] for c in mock_raw.call_args_list
        if getattr(c.args[1], "status", "") == "OK"
        and str(getattr(c.args[1], "component_id", "")).startswith("deps_")
    ]
    assert {getattr(e, "component_id", "") for e in oks} == {"deps_comp_a", "deps_comp_b"}
    assert all(getattr(e, "pct", 0) == 100 for e in oks), "마감 확정 계약 위반"
    # [화석 슬롯 방지 — 12:01 첫실행 실측] 성공 마감은 TUI에 닿아야
    # 슬롯이 제자리 확정된다. F12-only면 `extracting...`이 굳는다(§30).
    ok_calls = [
        c for c in mock_raw.call_args_list
        if getattr(c.args[1], "status", "") == "OK"
        and str(getattr(c.args[1], "component_id", "")).startswith("deps_")
    ]
    assert ok_calls and all(c.kwargs.get("to_tui") is True for c in ok_calls), (
        "성공 마감이 TUI에 닿지 않는다 — 슬롯 화석화 회귀"
    )


def test_update_stamp_names_the_version_transition(tmp_path):
    """[T-C11] 갱신 스탬프는 컴포넌트당 1줄로 전이를 말한다.

    READY는 더 이상 "update N components provisioned"를 합성하지 않는다.
    수급 내역은 이 줄이 유일한 기록이므로 버전 전이가 여기 있어야 한다.
    """
    emitted = []
    executor = Executor(base_dir=tmp_path, log_func=lambda ev, **kw: emitted.append(ev))
    plan = ProvisionPlan(
        "ytdlp", MIRROR_REGISTRY["ytdlp"], "pypi", "2026.10.24",
        "http://fake/ytdlp", "abc", tmp_path / "ytdlp", True, "zip",
        previous_version="2026.10.21",
    )

    async def fake_stream(tasks):
        yield DownloadResult(tasks[0], True, bytes_downloaded=1024)

    executor._downloader.download_as_completed = fake_stream

    with (
        patch.object(executor, "_extract_and_install", return_value=tmp_path / "installed"),
        patch("minint.infra.provisioning.verifier.Verifier.verify") as mock_v,
        patch("minint.foundation.diagnostics.raw_log_handler.raw") as mock_raw,
    ):
        mock_v.return_value = MagicMock(success=True, version="2026.10.24")
        asyncio.run(executor.provision([plan]))

    stamps = [
        c.args[1].msg for c in mock_raw.call_args_list
        if getattr(c.args[1], "status", "") == "OK"
        and str(getattr(c.args[1], "component_id", "")).startswith("deps_")
        and not getattr(c.args[1], "is_progress", False)
    ]
    assert stamps == ["ytdlp 2026.10.21 → 2026.10.24"], (
        f"갱신 스탬프가 전이를 말하지 않는다: {stamps}"
    )


def test_one_failure_does_not_block_the_other(tmp_path):
    """한 컴포넌트 실패가 다른 쪽 extract·마감을 막지 않는다 (실패 격리)."""
    emitted = []
    executor = Executor(base_dir=tmp_path, log_func=lambda ev, **kw: emitted.append(ev))
    plans = [_plan("comp_bad", tmp_path), _plan("comp_good", tmp_path)]

    async def fake_stream(tasks):
        by_comp = {t.component: t for t in tasks}
        yield DownloadResult(by_comp["comp_bad"], False, error="boom")
        yield DownloadResult(by_comp["comp_good"], True, bytes_downloaded=1024)

    executor._downloader.download_as_completed = fake_stream

    with (
        patch.object(
            executor, "_extract_and_install", return_value=tmp_path / "installed"
        ),
        patch("minint.infra.provisioning.verifier.Verifier.verify") as mock_v,
    ):
        mock_v.return_value = MagicMock(success=True, version="1.0")
        results = asyncio.run(executor.provision(plans))

    by_comp = {r.component: r for r in results}
    assert not by_comp["comp_bad"].success
    assert by_comp["comp_good"].success, "실패 격리 위반 — good이 막혔다"
    assert [r.component for r in results] == ["comp_bad", "comp_good"]
