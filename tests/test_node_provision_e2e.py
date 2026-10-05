"""Task 4 — node heal E2E (실제 파일 시스템, 네트워크 없음).

P0 재발 방지: heal이 "성공"을 보고했는데 판정이 실패하는 어긋남을
monkeypatch 인형극이 통과시켰다. 이 테스트는 배치 경로 전체를 실제로 돌린다:

  fixture zip (Windows 레이아웃: 단일 최상위 디렉터리 아래 node.exe + node_modules/)
  → file:// URL (urllib 실제 경로 — downloader 무패치)
  → Executor.provision 실실행 (extract + 정규화 + 실행 시도 + 무결성 게이트)
  → component_intact 단언

`provision_component_sync`·downloader·extract를 monkeypatch로 대체하지 않는다.
정직한 한계: 픽스처 node.exe는 임의 바이트라 실행 검증은 실패한다.
그래서 전체 성공이 아니라 **단계별 실측**을 단언한다 — 배치 산출물,
판정 일치(P0 핵심), 실행 시도가 진짜로 일어났다는 실패 근거까지.
실행 성공까지 단언하려면 진짜 실행 파일을 심어야 해서 sham이 된다.
"""
import asyncio
import hashlib
import zipfile
from pathlib import Path

from minint.infra.provisioning.executor import Executor
from minint.infra.provisioning.manifest import component_intact
from minint.infra.provisioning.planner import ProvisionPlan
from minint.infra.provisioning.resolver import MIRROR_REGISTRY


def _windows_node_zip(dest: Path) -> Path:
    """nodejs.org win-x64.zip 모양: 단일 최상위 디렉터리 아래 node.exe + node_modules/.

    node.exe는 임의 바이트다 — 실행 검증 실패가 정직한 귀결이며,
    그 실패 근거까지 단언한다 (실행 시도 은폐 금지).
    """
    top = dest.parent / "node-test-win-x64"
    (top / "node_modules" / "npm").mkdir(parents=True)
    (top / "node.exe").write_bytes(b"fake-node-binary-for-placement-test\x00" * 64)
    (top / "node_modules" / "npm" / "package.json").write_text(
        '{"name": "npm", "version": "9.9.9-test"}', encoding="utf-8",
    )
    zpath = dest.parent / "node-win-test.zip"
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(top.rglob("*")):
            if p.is_file():
                zf.write(p, p.relative_to(dest.parent).as_posix())
    return zpath


def test_node_heal_e2e_windows_layout_to_intact(tmp_path):
    zpath = _windows_node_zip(tmp_path / "dl")
    digest = hashlib.sha256(zpath.read_bytes()).hexdigest()
    install = tmp_path / "install" / "node"

    plan = ProvisionPlan(
        "node", MIRROR_REGISTRY["node"], "test-fixture", "v99.0-test",
        zpath.as_uri(), digest, install, False, "zip",
    )
    emitted = []
    executor = Executor(
        base_dir=tmp_path, log_func=lambda ev, **kw: emitted.append(ev),
    )
    # 패치 없음 — downloader(file:// 실제 urllib)부터 verifier까지 전부 실실행.
    results = asyncio.run(executor.provision([plan]))

    # 1. 정규화 배치 (Task 1): 루트 node.exe → bin/, node_modules → lib/.
    exe = install / "bin" / "node.exe"
    assert exe.is_file(), "정규화 실패: bin/node.exe 없음"
    assert (install / "lib" / "node_modules" / "npm" / "package.json").is_file()
    # 2. P0 계약: 배치 산출물에 대한 판정이 일치한다 (heal 성공 보고 ↔ 판정).
    assert component_intact("node", exe) is True
    # 3. 실행 검증은 픽스처 바이트로 실패 — 그 시도가 진짜 일어났다는 근거.
    #    (진짜 node.exe를 심지 않는 한 성공 단언은 sham이다.)
    assert len(results) == 1 and not results[0].success
    assert "verification failed" in (results[0].error or ""), (
        f"실행 단계 미도달 의심: {results[0].error!r}"
    )
    # 4. 해시 검증 배선 (T25): 올바른 digest로 다운로드가 통과했음.
    #    실패가 실행 시도의 근거(exit code 또는 OS 스폰 거부)를 싣고 있으면
    #    실행 단계가 진짜로 돌았다 (플레이스홀더 실행이 아님).
    assert any(
        s in (results[0].error or "") for s in ("exit code", "WinError", "Exec format")
    ), f"실행 근거 없음: {results[0].error!r}"
