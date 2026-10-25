"""heal_matrix.py — deps 수급 E2E 드라이버의 구조·실행 회귀 테스트."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "heal_matrix.py"


def _run(*args: str, timeout: int = 60) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=REPO,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def test_selftest_registry_is_consistent():
    """케이스/모드/엣지 그룹 레지스트리가 서로 어긋나지 않는다."""
    proc = _run("--selftest")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "selftest OK" in proc.stdout


@pytest.mark.skipif(
    os.environ.get("MININT_HEAL_E2E") != "1",
    reason="실제 deps 수급 E2E — MININT_HEAL_E2E=1일 때만 실행",
)
def test_healthy_state_does_not_refetch():
    """정상 deps에서 heal이 아무것도 다시 받지 않는다 (과잉 수급 방지)."""
    proc = _run("edge:healthy", timeout=1800)
    assert proc.returncode == 0, proc.stdout + proc.stderr
