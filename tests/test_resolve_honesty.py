"""T-C10 — 판정 불가를 '할 일 없음'으로 오인하지 않는다.

[실측 결함] 미러 해석이 전부 실패하면 `resolve`가 플랜 0건을 돌려줬고,
`ensure_all`은 이를 "all components up-to-date"로 발행한 뒤 빈 결과를
반환했다. `UpdateWorker`는 빈 결과를 성공으로 읽어 `deps_error_msg`를
지우고 **아무것도 설치하지 않은 채** READY를 열었다.

계약: 플랜 0건은 두 뜻을 가질 수 있으므로 `resolve`가 함께 구분해
돌려주고, 미해석 컴포넌트는 실패 결과로 환산된다.
"""
import asyncio
from unittest.mock import AsyncMock, patch

from minint.infra.provisioning.installer import ProvisioningManager
from minint.infra.provisioning.planner import Planner


def _no_mirror():
    return (None, None, None, None, None)


def test_resolve_reports_unresolved_instead_of_nothing_to_do(tmp_path):
    planner = Planner(tmp_path)
    with patch.object(
        Planner, "_fetch_latest_memoized", AsyncMock(return_value=_no_mirror())
    ):
        plans, unresolved = asyncio.run(planner.resolve())

    assert plans == []
    assert "ytdlp" in unresolved, (
        "미러 해석 실패를 빈손으로 보고하면 호출부가 '최신'으로 오인한다"
    )


def test_ensure_all_turns_unresolved_into_failure():
    emitted = []

    async def fake_resolve(self, stale_only=False, channel="stable"):
        return [], ["ffmpeg"]

    mgr = ProvisioningManager()
    with (
        patch.object(ProvisioningManager, "resolve", fake_resolve),
        patch.object(
            ProvisioningManager,
            "_emit",
            lambda self, *a, **kw: emitted.append((a, kw)),
        ),
    ):
        results = asyncio.run(mgr.ensure_all())

    assert len(results) == 1
    assert results[0].success is False
    assert results[0].error == "no mirror resolved"
    assert any(a[1] == "FAIL" for a, _kw in emitted), "실패는 FAIL로 보고돼야 한다"
    assert not any("up-to-date" in str(a) for a, _kw in emitted), (
        "미해석을 '최신'으로 발행하면 게이트가 빈손으로 열린다"
    )


def test_outdated_packages_reports_unknown_when_lookup_fails(monkeypatch):
    """[T-C11] 최신 버전 조회 실패는 '갱신 없음'이 아니다.

    종전엔 `cur and latest` 단락에서 조회 실패가 조용히 사라져 오프라인
    기동이 '최신 확인 완료'로 둔갑했다.
    """
    from minint.infra import updater

    monkeypatch.setattr(
        updater, "installed_version",
        lambda name: "2026.1.1" if name == "yt-dlp" else None,
    )
    monkeypatch.setattr(updater, "latest_version", lambda name: None)

    stale, unknown = updater.outdated_packages()

    assert stale == []
    assert unknown == ["ytdlp"], "조회 실패를 '갱신 없음'과 구분해야 한다"
