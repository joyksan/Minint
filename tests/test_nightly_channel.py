"""T-C12 — nightly 채널이 실제로 수급된다.

[실측 결함] `resolve`가 `spec.channel != channel`로 컴포넌트를 걸렀고 모든
스펙이 `channel="stable"`이었다. 그래서 nightly 요청은 **수급 0건**이었고,
게이트는 "할 일 없음"으로 읽어 그대로 열렸다.

채널은 스펙 속성이 아니라 **요청**이다. nightly 배포판이 있는 컴포넌트만
(현재 yt-dlp) 채널을 따르고, 나머지는 언제나 stable 산출물이다.
"""
import asyncio
from unittest.mock import AsyncMock, patch

from minint.infra.provisioning.planner import Planner
from minint.infra.provisioning.resolver import MIRROR_REGISTRY


def test_nightly_resolve_is_not_empty(tmp_path):
    """nightly 요청이 컴포넌트를 지우지 않는다 — 채널은 요청이지 필터가 아니다."""
    planner = Planner(tmp_path)
    fetched = ("2026.10.24.120000", "http://fake/p.whl", None, "pypi", "whl")

    with patch.object(
        Planner, "_fetch_latest_memoized", AsyncMock(return_value=fetched)
    ):
        plans, unresolved = asyncio.run(
            planner.resolve(stale_only=False, channel="nightly")
        )

    by_name = {p.component: p for p in plans}
    assert "ytdlp" in by_name, "nightly 수급이 0건이면 옵션이 아무 일도 하지 않는다"
    assert by_name["ytdlp"].channel == "nightly"
    # nightly 배포판이 없는 컴포넌트는 stable 산출물이다 — 기록도 stable이어야
    # 채널 전환 판정이 거짓 nightly를 보지 않는다.
    for name, plan in by_name.items():
        if name != "ytdlp":
            assert plan.channel == "stable", f"{name}이 nightly로 기록됐다"
    assert unresolved == []


def test_nightly_pypi_lookup_uses_nightly_dist(tmp_path):
    """PyPI 조회명이 채널을 따라간다 — yt-dlp ↔ yt-dlp-nightly."""
    planner = Planner(tmp_path)
    seen = []

    async def fake_json(url, **kw):
        seen.append(url)

    planner._fetch_json = fake_json
    mirror = MIRROR_REGISTRY["ytdlp"].mirrors[0]

    asyncio.run(planner._fetch_from_pypi(MIRROR_REGISTRY["ytdlp"], mirror, "nightly"))
    asyncio.run(planner._fetch_from_pypi(MIRROR_REGISTRY["ytdlp"], mirror, "stable"))

    assert seen == [
        "https://pypi.org/pypi/yt-dlp-nightly/json",
        "https://pypi.org/pypi/yt-dlp/json",
    ]


def test_channel_return_triggers_provision(tmp_path):
    """nightly → stable 복귀는 버전 비교로 잡히지 않는다.

    nightly `2026.10.24.123456`은 stable `2026.10.24`보다 수치로 크다 —
    is_stale은 False를 준다. 기록된 채널이 다르면 받아야 정합이 맞는다.
    """
    import time

    from minint.infra.provisioning.manifest import ComponentRecord, ProvisionManifest

    planner = Planner(tmp_path)
    planner.manifest = ProvisionManifest()
    planner.manifest.update_component(ComponentRecord(
        name="ytdlp",
        version="2026.10.24.123456",
        source="pypi",
        mirror="pypi",
        install_path="yt-dlp",
        verified_at=time.time(),
        verify_version="2026.10.24.123456",
        channel="nightly",
    ))

    assert planner._needs_provision(
        "ytdlp", "2026.10.24", None, channel="stable"
    ) is True, "stable 복귀가 수급되지 않으면 nightly가 영구 잔류한다"
