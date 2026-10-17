"""X-1 소유 역전 — control은 ui를, core는 infra/ui를 import하지 않는다 (AST census).

view 조작은 TaskCardEvent 버스, 데이터 조회는 core.batch_query,
picker 동기화는 win 헬퍼. 어느 경로로도 minint.ui에 닿지 않는다.
core는 순수 도메인 — 실행(yt-dlp·ffmpeg·프로비저닝)은 infra(L2)가 소유한다.
"""
import ast
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent / "minint"


def _imports_of(path: Path, prefix: str) -> list:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    bad = []
    for node in ast.walk(tree):
        mods = []
        if isinstance(node, ast.Import):
            mods = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module:
            mods = [node.module]
        for mod in mods:
            if mod == prefix or mod.startswith(prefix + "."):
                bad.append(f"{path.name}:{node.lineno} {mod}")
    return bad


def _census(package: str, prefix: str) -> list:
    """패키지 전체(서브패키지 포함)에서 prefix 역참조를 수집."""
    return [
        line
        for path in sorted((_ROOT / package).glob("**/*.py"))
        for line in _imports_of(path, prefix)
    ]


def test_control_has_no_ui_imports():
    bad = _census("control", "minint.ui")
    assert not bad, "control→ui import 잔류:\n" + "\n".join(bad)


def test_core_is_pure():
    """core는 순수 도메인 — 실행 계층(infra)·표현 계층(ui)을 역참조하지 않는다.

    [왜] `cookies.py`가 yt-dlp 실행을 core 안에서 importlib으로 당기고 있었다
    (L1→L2 역방향). 2026-10-17 `infra/ytdlp/cookies.py`로 이관 — 재발 방지.
    """
    bad = _census("core", "minint.infra") + _census("core", "minint.ui")
    assert not bad, "core 역참조 잔류:\n" + "\n".join(bad)
