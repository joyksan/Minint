"""Verify 계약 — 실행 성공만으론 수급 성공으로 보고하지 않는다.

[왜 이 테스트가 있는가]
`provision complete`는 heal이 성공했다고 말하는 유일한 신호다. 그런데
verify는 실행 파일 하나가 살아 있으면 통과하고, 판정(`component_intact`)은
별도로 도달 실패를 낸다. 그 사이가 어긋나면 heal이 성공을 보고했는데 다음
판정에서 실패 → 재수급 루프(34MB × 3회, 실측).

그래서 **두 판정을 하나의 계약으로 묶는다** — 실행과 무결성이 모두
통과해야 verify가 성공한다.

[원칙 4 — 인형극 금지]
`subprocess.run`을 mock해서 통과시키지 않는다. 임시 디렉터리에 실제
레이아웃을 세우고 실제 바이너리를 실행한다. mock은 "실행 테스트"만 흉내
낼 뿐 `component_intact`를 검증하지 못한다.
"""
import json
import shutil
import sys
from pathlib import Path

from minint.infra.provisioning.manifest import component_intact, missing_members
from minint.infra.provisioning.resolver import MIRROR_REGISTRY
from minint.infra.provisioning.verifier import Verifier

_EXE = ".exe" if sys.platform == "win32" else ""
_VERSION = "v22.20.0"


def _spec():
    """실제 레지스트리 스펙을 쓴다 — 테스트용 복제품을 만들지 않는다.

    테스트가 실제 스펙과 어긋나면 그 자체가 또 하나의 단일 진실 위반이다.
    """
    return MIRROR_REGISTRY["node"]


def _standalone_interpreter() -> "Path":
    """venv 없이 독립 실행되는 인터프리터 경로.

    [왜 base_prefix인가]
    `sys.executable`은 venv의 **launcher**라서 `pyvenv.cfg`가 없으면
    exit 106으로 죽는다(실측). 그것을 그대로 복사하면 "실행 가능한
    픽스처"가 아니라 기동 실패가 되어 테스트가 아무것도 검증하지
    않는다. `sys.base_prefix`의 인터프리터는 단독 PE라 그대로 실행된다.
    """
    name = "python.exe" if sys.platform == "win32" else "python3"
    return Path(sys.base_prefix) / name


def _runnable(path) -> None:
    """`--version`이 실제로 성공하는 실행 파일을 만든다.

    [왜 플랫폼별로 다른가]
    POSIX는 `#!/bin/sh` 스크립트면 충분하다. Windows는 PE가 필요해서
    스크립트로 흉내낼 방법이 없다 — 스크립트에 `.exe`라는 이름을 붙여도
    실행되지 않으므로, 그런 테스트는 "통과했지만 아무것도 검증하지 않은"
    인형극이 된다(원칙 4). 실제 실행 가능한 바이너리를 복사하는 게
    유일하게 정직한 선택이다.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":
        shutil.copy2(_standalone_interpreter(), path)
    else:
        path.write_text(f"#!/bin/sh\necho '{_VERSION}'\n", encoding="utf-8")
        path.chmod(0o755)


def _stage_node_layout(root, *, with_npm: bool = True):
    """설치 후 정규화 레이아웃을 실제로 만든다 (Task 1의 계약)."""
    root.mkdir(parents=True, exist_ok=True)
    binary = root / "bin" / f"node{_EXE}"
    _runnable(binary)
    if with_npm:
        pkg = root / "lib" / "node_modules" / "npm" / "package.json"
        pkg.parent.mkdir(parents=True, exist_ok=True)
        pkg.write_text(
            json.dumps({"name": "npm", "version": "10.8.2"}), encoding="utf-8"
        )
    return binary


def test_verify_fails_when_npm_missing_despite_runnable_binary(tmp_path):
    """핵심 회귀: 실행은 되지만 npm이 없으면 verify가 실패해야 한다.

    종전엔 이 상태가 `provision complete`를 출력했다. 실행 파일 하나만
    보면 멀쩡해 보이므로, 배치 오류를 검증이 잡아내지 못했다.
    """
    root = tmp_path / "node"
    binary = _stage_node_layout(root, with_npm=False)

    # 사전 조건: 실행 파일은 있고 실행은 성공한다.
    assert binary.is_file()
    assert component_intact("node", binary) is False
    assert "lib/node_modules/npm/package.json" in missing_members("node", binary)

    result = Verifier.verify(_spec(), root)

    assert result.success is False
    assert "npm" in result.error


def test_verify_succeeds_when_layout_complete(tmp_path):
    """정규화 레이아웃이 온전하면 verify가 통과한다."""
    root = tmp_path / "node"
    binary = _stage_node_layout(root, with_npm=True)

    assert component_intact("node", binary) is True

    result = Verifier.verify(_spec(), root)

    assert result.success is True, result.error
    assert result.version, "버전을 못 읽었다 — 실행 검증이 통하지 않았을 뿐이다"
    assert result.installed_path == binary


def test_verify_error_names_missing_members_not_generic_failure(tmp_path):
    """실패 근거가 진단 가능해야 한다 (원칙 4 — 조용히 넘어가지 않는다).

    판정과 진단이 같은 표를 써야 하므로, verify가 남기는 근거는
    `missing_members`가 산출한 구성원이다.
    """
    root = tmp_path / "node"
    binary = _stage_node_layout(root, with_npm=False)

    result = Verifier.verify(_spec(), root)

    missing = missing_members("node", binary)
    assert missing, "테스트 픽스처가 잘못됐다 — 결손을 만들었어야 한다"
    for member in missing:
        assert member in result.error, f"{member} 근거가 에러에 없다: {result.error}"


def test_verify_server_type_passes_on_source_layout_without_build(tmp_path):
    """AD-8: bgutil은 2단계 — 1단계(소스 배치) 완료 신호에 2단계 산출물을 요구하지 않는다.

    문서: deps_architecture.md §3.3 (1단계 success=True가 전제),
    deps_integrity_flow.md §11 S3 (빌드 미완 = WARN + 통과).
    실측 2026-10-06: 소스만 깔린 상태에서 게이트가 FAIL을 내어
    `repair failed → update failed`로 prewarm에 도달하지 못했다.

    빌드 산출물 기준 자체는 L0 판정에 남는다 — 아래 `component_intact`
    단언이 그 분리를 고정한다 (기준 유지, 위치 복원).
    """
    root = tmp_path / "bgutil-ytdlp-pot-provider"
    pkg = root / "server" / "package.json"
    pkg.parent.mkdir(parents=True, exist_ok=True)
    pkg.write_text(
        json.dumps({"name": "bgutil-ytdlp-pot-provider", "version": "2.0.1"}),
        encoding="utf-8",
    )

    result = Verifier.verify(MIRROR_REGISTRY["bgutil"], root)

    assert result.success is True, result.error
    # L0 기준은 유지: 빌드 산출물이 없으므로 intact는 False → WARN 경로
    assert component_intact("bgutil", root) is False