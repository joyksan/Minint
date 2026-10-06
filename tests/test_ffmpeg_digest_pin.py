"""Task 28 — ffmpeg 다이제스트 핀 (Q5 문서 대조 판정).

`latest` 리터럴은 상류 신규 빌드를 영원히 못 보고, 바이너리 문자열
(`N-…`) 비교는 무한 재수급이다. 답은 다이제스트: BtbN `checksums.sha256`
자산 해시를 record에 저장하고 stale 판정 시 대조한다.
"""
import asyncio
from unittest.mock import AsyncMock, patch

from minint.infra.provisioning.planner import Planner

BTBN_SUMS = (
    "a1b2c304d5e6f708192a3b4c5d6e7f8091a2b3c4d5e6f708192a3b4c5d6e7f80"
    "  ffmpeg-n7.1-win64-gpl.zip\n"
    "ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff"
    "  ffmpeg-n7.1-win64-gpl-shared.zip\n"
)


def _assets():
    return [
        {"name": "ffmpeg-n7.1-win64-gpl.zip", "browser_download_url": "http://fake/zip"},
        {"name": "checksums.sha256", "browser_download_url": "http://fake/sums"},
    ]


def test_btbN_checksums_filename_is_recognized():
    """`checksums.sha256`(소문자 BtbN)을 체크섬 소스로 쓴다 (Task 28a)."""
    planner = Planner.__new__(Planner)

    async def run():
        with patch.object(
            Planner, "_fetch_text", AsyncMock(return_value=BTBN_SUMS)
        ):
            return await planner._fetch_release_sha256(
                _assets(), "ffmpeg-n7.1-win64-gpl.zip"
            )

    assert asyncio.run(run()) == BTBN_SUMS.split()[0]


def test_basename_match_is_exact():
    """유사 이름(shared 변형)은 매칭하지 않는다 — 정확한 basename만."""
    planner = Planner.__new__(Planner)

    async def run():
        with patch.object(
            Planner, "_fetch_text", AsyncMock(return_value=BTBN_SUMS)
        ):
            return await planner._fetch_release_sha256(
                _assets(), "ffmpeg-n7.1-win64-gpl-shared.zip"
            )

    assert asyncio.run(run()) == "f" * 64


def test_unknown_asset_yields_none_not_a_guess():
    """목록에 없는 애셋은 None — 해시 날조 금지."""
    planner = Planner.__new__(Planner)

    async def run():
        with patch.object(
            Planner, "_fetch_text", AsyncMock(return_value=BTBN_SUMS)
        ):
            return await planner._fetch_release_sha256(_assets(), "nope.zip")

    assert asyncio.run(run()) is None
