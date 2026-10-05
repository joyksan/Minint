"""Task 3 — 미러 스킵 근거 기록 (시도 순서·근거 공백 해소).

예외 없이 빈 결과를 낸 미러는 다음 미러로 조용히 넘어가
"왜 건너뛰었는지"가 F12에 남지 않았다. 스킵 1회 = 로그 1줄을 단언한다.
"""
import asyncio
from unittest.mock import AsyncMock, patch

from minint.infra.provisioning.planner import Planner
from minint.infra.provisioning.resolver import ComponentSpec, ComponentType, Mirror


def _spec():
    return ComponentSpec(
        name="t",
        type=ComponentType.BINARY,
        mirrors=(
            Mirror("github_a", "http://fake/a", priority=0),
            Mirror("github_b", "http://fake/b", priority=1),
        ),
        verify_cmd=(),
        install_rel_path="x",
    )


def test_empty_mirror_result_logs_skip_grounds():
    """빈 결과 미러는 근거를 남기고 다음으로 넘어간다."""
    lines = []
    planner = Planner.__new__(Planner)
    good = ("1.0", "http://fake/pkg", None, "github_b", "zip")

    async def run():
        with (
            patch.object(
                Planner, "_fetch_from_github",
                AsyncMock(side_effect=[(None,) * 5, good]),
            ),
            patch(
                "minint.infra.provisioning.planner.log_f12_net",
                side_effect=lambda msg, **kw: lines.append(msg),
            ),
        ):
            return await planner._fetch_latest(_spec())

    result = asyncio.run(run())
    assert result == good
    assert any("github_a" in m and "trying next" in m for m in lines), (
        f"스킵 근거 없음: {lines}"
    )
    assert any("resolved t" in m and "github_b" in m for m in lines)
