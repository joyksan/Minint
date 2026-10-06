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


def _planner_with_record(tmp_path, monkeypatch, sha256):
    from minint.infra.provisioning.manifest import ComponentRecord
    from minint.infra.provisioning.planner import Planner

    planner = Planner(tmp_path, log_func=lambda *a, **k: None)
    planner.manifest.components["ffmpeg"] = ComponentRecord(
        name="ffmpeg", version="9.0.2", source="m", mirror="m",
        install_path="ffmpeg", verified_at=0.0, verify_version="9.0.2",
        sha256=sha256,
    )
    monkeypatch.setattr(planner.manifest, "is_stale", lambda *a, **k: False)
    monkeypatch.setattr(planner, "_is_intact", lambda name: True)
    return planner


def test_same_digest_needs_nothing(tmp_path, monkeypatch):
    """다이제스트 일치 → 수급 불필요 (루프 없음, Task 28b)."""
    planner = _planner_with_record(tmp_path, monkeypatch, "ab" * 32)
    assert planner._needs_provision("ffmpeg", "9.0.2", "ab" * 32) is False


def test_changed_digest_triggers_update(tmp_path, monkeypatch):
    """버전은 같아도 산출물이 바뀌면 받는다 (Task 28b)."""
    planner = _planner_with_record(tmp_path, monkeypatch, "ab" * 32)
    emitted = []
    monkeypatch.setattr(
        planner, "_emit", lambda *a, **k: emitted.append((a, k))
    )
    assert planner._needs_provision("ffmpeg", "9.0.2", "cd" * 32) is True
    assert any("digest changed" in str(a) for a, _ in emitted), (
        f"대조 근거 없음: {emitted}"
    )
    assert any(k.get("is_status") is True for _, k in emitted), (
        "재수급 사유가 TUI에 닿지 않는다 — visibility False 회귀"
    )


def test_missing_digest_falls_back_to_version(tmp_path, monkeypatch):
    """양쪽 해시 없으면 버전 판정 그대로 (오탐 방지, Task 28b)."""
    full = _planner_with_record(tmp_path, monkeypatch, "ab" * 32)
    assert full._needs_provision("ffmpeg", "9.0.2", None) is False
    empty = _planner_with_record(tmp_path, monkeypatch, "")
    assert empty._needs_provision("ffmpeg", "9.0.2", "cd" * 32) is False
