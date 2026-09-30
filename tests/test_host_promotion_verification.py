"""macOS 격리 수급 **호스트 승격 검증 계약** (HANDOVER §32) — v3.13.4 Phase 1.

[왜 이 파일이 있는가 — 실측 결함]

`components._ensure_ffmpeg_macos`는 HANDOVER §32를 지킨다. 호스트 승격 전에
`_verify_ffmpeg(host_bin)`을 돌린다:

    if host_bin.is_file() and _verify_ffmpeg(host_bin):   # components.py

그런데 **같은 승격 로직이 `provisioning/executor.py`에 두 번째로 있고,
여기엔 검증이 없다**:

    if host_bin.is_file():            # ← 실행 검증 없음
        shutil.copy2(host_bin, dest_ffmpeg)
        return target_dest            # ← 무조건 성공으로 반환

같은 "호스트 승격"이라는 이름으로 두 지점이 서로 다른 계약을 구현한다.
강한 쪽(components)은 검증 필수, 약한 쪽(executor)은 `is_file()`만으로 통과.
**방어선 1개와 0개가 공존하는 상태는 0개보다 위험하다** — 복제·재작업
중 어느 쪽이 "진짜 규칙"인지 알 수 없게 만든다(`safe_archive.py` docstring이
동일 패턴을 지적한 것과 같은 결함).

[무엇을 고치나]

승격을 **막지 않는다.** §32가 명시적으로 허용한 계약이기 때문이다
("이미 존재하는 정상 실행 검증된 바이너리를 격리 저장소로 승격").
고치는 것은 검증 누락이다: 승격한 결과물이 실제로 실행 가능한지 확인하고,
실패하면 아카이브 산출물로 내려가게 한다. **F12에 승격 사실과 판정 근거를
남겨야** 사용자가 "왜 격리 캐시 ffmpeg 버전이 brew 것과 같지"를 추적할 수 있다.

[왜 957 passed가 이 결함을 못 잡았나]

기존 테스트는 `components` 경로만 봤다(`test_ffmpeg_archive_contract.py`).
`executor._extract_and_install`의 ffmpeg/macOS 분기에 대한 계약 테스트가
**하나도 없다** — 이것이 테스트 공백 그 자체다.
"""
import asyncio
import sys
from pathlib import Path

import pytest

from chzzktube.infra.provisioning import executor as executor_mod
from chzzktube.infra.provisioning.executor import Executor


@pytest.fixture
def ffmpeg_plan(tmp_path):
    """ffmpeg 컴포넌트 Plan — `_extract_and_install`가 컴포넌트명으로 분기한다.

    [실측으로 고친 함정] 처음엔 `url`/`sha256`/`asset_name` 필드로
    만들었다. 실제 `ProvisionPlan`은 `download_url`/`expected_sha256`를 쓰고
    `ComponentSpec`을 요구한다. dataclass는 없는 필드를 조용히 버리지 않고
    `TypeError`로 즉시 알린다 — 이 덕분에 계획이 틀렸다는 걸 RED 단계에서
    잡았다(무검증 승격 결함과 무관한 실패였음).
    """
    from chzzktube.infra.provisioning.planner import ProvisionPlan
    from chzzktube.infra.provisioning.resolver import MIRROR_REGISTRY

    return ProvisionPlan(
        component="ffmpeg",
        spec=MIRROR_REGISTRY["ffmpeg"],
        mirror_name="test",
        version="v0.0.0-test",
        download_url="https://example.invalid/ffmpeg.tar.gz",
        expected_sha256="0" * 64,
        install_path=tmp_path / "ffmpeg",
        is_update=False,
        archive_type="tar.gz",
    )


def _make_archive_with_ffmpeg(tmp_path: Path) -> Path:
    """아카이브 안에 ffmpeg/ffprobe를 넣어 둔다 (승격 실패 시 대체 경로 확인용)."""
    import tarfile

    stage = tmp_path / "stage"
    (stage / "bin").mkdir(parents=True, exist_ok=True)
    for name in ("ffmpeg", "ffprobe"):
        target = stage / "bin" / name
        target.write_bytes(b"#!/bin/sh\necho archive-ffmpeg\n")
        target.chmod(0o755)

    archive = tmp_path / "ffmpeg.tar.gz"
    with tarfile.open(archive, "w:gz") as tf:
        for name in ("ffmpeg", "ffprobe"):
            tf.add(stage / "bin" / name, arcname=f"ffmpeg/bin/{name}")
    return archive


class _HostVerifyProbe:
    """호스트 승격 검증 스텁 — 호출 경로와 판정 결과를 함께 기록한다.

    [왜 경로를 기록하는가] §32는 "**이미 존재하는 정상 실행 검증된 바이너리**"만
    승격하라고 한다. 그러려면 승격 대상이 *어느 경로*였는지 알아야 검증이
    계약에 묶인다. 호출 횟수만 세면 "호스트를 검사했다"와 "아카이브를
    검사했다"를 구분하지 못한다.
    """

    def __init__(self, verdict: bool):
        self.verdict = verdict
        self.probed: list[str] = []

    def __call__(self, path, *args, **kwargs):
        self.probed.append(str(path))
        return self.verdict


def _install_host_stub(monkeypatch, host_dir: Path):
    """호스트 후보 경로를 임시 디렉터리로 교체 (§32 승격 격리).

    [실측으로 고친 함정 — 이게 테스트 공백의 진짜 원인]
    종전 코드는 `/opt/homebrew/bin/ffmpeg`을 리터럴로 박아뒀다. 그래서
    이 개발 머신에서는 **실제 홈브루 ffmpeg가 그대로 승격**돼
    "unverified promotion"이 아니라는 위장이 되었다. 957 passed 동안
    아무도 못 본 이유가 이것이다 — 격리할 방법이 코드에 없었다.

    상수로 꺼내자 임시 경로를 주입할 수 있게 됐다.
    """
    host_ffmpeg = host_dir / "ffmpeg"
    host_probe = host_dir / "ffprobe"
    monkeypatch.setattr(
        executor_mod, "_HOST_FFMPEG_CANDIDATES",
        (host_ffmpeg,),
    )
    return host_ffmpeg, host_probe



@pytest.mark.skipif(sys.platform != "darwin", reason="macOS 호스트 승격 분기 계약")
def test_host_promotion_requires_execute_verification(monkeypatch, tmp_path, ffmpeg_plan):
    """[RED] 호스트 바이너리가 **실행 불가면 승격하지 않는다** (§32).

    [재현 결함]
    `executor._extract_and_install`는 host ffmpeg가 `is_file()`이기만 하면
    검증 없이 복사하고 `target_dest`를 반환한다(= 성공). 그래서
    `is_file()`은 참이되 `ffmpeg -version`이 dyld 실패하는 호스트 바이너리가
    격리 캐시에 **성공으로** 심어진다. 앱은 그 뒤로 모든 ffmpeg 호출이
    실패하는데 수급은 "성공"으로 기록돼 있다.

    [왜 heal에서 치명적인가]
    heal은 `ensure_ffmpeg`가 `FfmpegErr.OK`를 받아야 진행한다. 승격이 검증
    없이 성공하면 heal이 **성공을 보고**하는데 런타임은 죽는다. 조용한 실패.
    """
    archive = _make_archive_with_ffmpeg(tmp_path)

    # 호스트 바이너리: 파일은 존재하지만 **실행 불가**(손상/아키텍처 불일치)
    host_dir = tmp_path / "host"
    host_dir.mkdir(parents=True, exist_ok=True)
    host_ffmpeg, _ = _install_host_stub(monkeypatch, host_dir)
    host_ffmpeg.write_bytes(b"\xcf\xfa\xed\xfe broken host binary")
    host_ffmpeg.chmod(0o755)

    monkeypatch.setattr(executor_mod.sys, "platform", "darwin")
    monkeypatch.setattr(executor_mod, "strip_macos_quarantine", lambda p: None)

    # 검증 False(=실행 불가) — 승격이 일어나면 안 된다
    probe = _HostVerifyProbe(verdict=False)
    monkeypatch.setattr(executor_mod, "_verify_host_ffmpeg", probe, raising=False)

    ex = Executor(tmp_path)
    result = asyncio.run(ex._extract_and_install(ffmpeg_plan, archive))

    # 계약: 실행 불가한 호스트 바이너리는 승격 대상이 아니다.
    # 승격됐다면 반환된 dest에 그 바이트가 그대로 복사되어 있다.
    installed = Path(result) if not isinstance(result, str) else None
    assert installed is not None, f"설치 실패 문자열 반환: {result}"
    dest_ffmpeg = installed / "bin" / "ffmpeg"
    assert not (dest_ffmpeg.is_file() and dest_ffmpeg.read_bytes() == host_ffmpeg.read_bytes()), \
        "실행 불가한 호스트 바이너리가 승격되었다 (§32 위반)"
    # 검증은 반드시 호출되어야 한다 — 검증을 아예 안 하면 위 단언이 우연히 통과한다
    assert probe.probed, "호스트 승격 검증이 호출되지 않았다 (무검증 통과 경로)"


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS 호스트 승격 분기 계약")
def test_host_promotion_verified_is_recorded_to_f12(monkeypatch, tmp_path, ffmpeg_plan):
    """[RED] 승격이 일어나면 **검증을 통과했다는 사실**이 F12에 남는다.

    [왜 필요한가] 승격은 "앱이 시스템 PATH에 의존하지 않도록 격리 캐시로
    복사"하는 계약이다. 사용자는 격리 캐시 ffmpeg이 자신이 brew로 설치한
    것과 같은 이유를 알 수 없다. F12 기록 없이는 heal 후 "어디서 온
    바이너리인가"를 추적할 수 없다.
    """
    archive = _make_archive_with_ffmpeg(tmp_path)

    host_dir = tmp_path / "host"
    host_dir.mkdir(parents=True, exist_ok=True)
    host_ffmpeg, host_probe = _install_host_stub(monkeypatch, host_dir)
    host_ffmpeg.write_bytes(b"#!/bin/sh\necho host\n")
    host_ffmpeg.chmod(0o755)

    monkeypatch.setattr(executor_mod.sys, "platform", "darwin")
    monkeypatch.setattr(executor_mod, "strip_macos_quarantine", lambda p: None)

    records: list[str] = []
    monkeypatch.setattr(
        executor_mod, "log_f12_net",
        lambda msg, **kw: records.append(str(msg)),
    )
    # 검증 **통과** — 승격이 일어나야 한다
    monkeypatch.setattr(
        executor_mod, "_verify_host_ffmpeg", _HostVerifyProbe(verdict=True), raising=False,
    )

    ex = Executor(tmp_path)
    asyncio.run(ex._extract_and_install(ffmpeg_plan, archive))

    promoted = [r for r in records if "host" in r.lower() and "promot" in r.lower()]
    assert promoted, f"호스트 승격 사실이 F12에 기록되지 않음 (records={records})"
