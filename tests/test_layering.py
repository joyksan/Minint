"""X-1 소유 역전 — control은 ui를 import하지 않는다 (AST census).

view 조작은 TaskCardEvent 버스, 데이터 조회는 core.batch_query,
picker 동기화는 win 헬퍼. 어느 경로로도 minint.ui에 닿지 않는다.
"""
import ast
from pathlib import Path


def _ui_imports(path: Path) -> list:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    bad = []
    for node in ast.walk(tree):
        mods = []
        if isinstance(node, ast.Import):
            mods = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module:
            mods = [node.module]
        for mod in mods:
            if mod == "minint.ui" or mod.startswith("minint.ui."):
                bad.append(f"{path.name}:{node.lineno} {mod}")
    return bad


def test_control_has_no_ui_imports():
    root = Path(__file__).resolve().parent.parent / "minint" / "control"
    bad = []
    for path in sorted(root.glob("*.py")):
        bad.extend(_ui_imports(path))
    assert not bad, "control→ui import 잔류:\n" + "\n".join(bad)
