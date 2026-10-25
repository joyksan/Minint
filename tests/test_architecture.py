"""아키텍처 경계 — import 방향·사문 모듈·조립 표면을 고정한다.

`tests/test_quality_metrics.py`는 수치 래칫을 잠그고, 이 파일은 그 수치가
가리키는 **구조적 사실**을 직접 단언한다. 지표가 우연히 같은 값으로
유지되면서 경계가 무너지는 경우를 막는다.
"""
from __future__ import annotations

import ast
import importlib.util
import pathlib
from collections import defaultdict

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / "minint"
TOOL = ROOT / "scripts" / "quality_metrics.py"

# 목표 의존 방향(플랜 §2.1): ui → control → core → foundation,
# infra/sites/pipeline은 경계 어댑터. 아래는 현재 위반이 없는 경계만 잠근다.
FORBIDDEN_EDGES = {
    "control": {"ui"},
    "foundation": {
        "core", "infra", "media", "pipeline", "sites", "control", "ui",
        "workers", "cards", "entry",
    },
    "core": {
        "infra", "media", "pipeline", "sites", "control", "ui", "workers",
        "cards", "entry",
    },
    "infra": {
        "media", "pipeline", "sites", "control", "ui", "workers", "cards",
        "entry",
    },
    "media": {"control", "ui", "workers", "cards", "entry"},
    "pipeline": {"control", "ui", "workers", "cards", "entry"},
    "sites": {"control", "ui", "workers", "cards", "entry"},
    "workers": {"control", "ui", "cards", "entry"},
    "cards": {"control", "ui", "workers", "entry"},
}

# P1에서 하나씩 삭제할 때 이 집합에서도 함께 지운다 — 교체된 사문이
# 같은 개수로 숨는 것을 막기 위해 이름까지 고정한다.
KNOWN_DEAD_MODULES = {
    "minint.infra.provisioning.channel_transition",
    "minint.media.fetch",
    "minint.ui.card_rows",
    "minint.ui.tui_grid",
}


@pytest.fixture(scope="module")
def tool():
    spec = importlib.util.spec_from_file_location("quality_metrics", TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _module_name(path: pathlib.Path) -> str:
    rel = path.relative_to(ROOT).with_suffix("")
    parts = list(rel.parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def _import_targets(path: pathlib.Path, tree: ast.AST) -> list[str]:
    caller = _module_name(path)
    package = caller if path.name == "__init__.py" else caller.rsplit(".", 1)[0]
    targets: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            targets.extend(alias.name for alias in node.names)
            continue
        if not isinstance(node, ast.ImportFrom):
            continue
        base = node.module or ""
        if node.level:
            parts = package.split(".") if package else []
            up = node.level - 1
            if up:
                parts = parts[:-up] if up <= len(parts) else []
            base = ".".join([*parts, base] if base else parts)
        if base.startswith("minint"):
            targets.append(base)
            targets.extend(f"{base}.{alias.name}" for alias in node.names)
    return targets


def _package_edges() -> dict[str, set[str]]:
    edges: dict[str, set[str]] = defaultdict(set)
    for path in SRC.rglob("*.py"):
        if "__pycache__" in path.parts:
            continue
        caller = _module_name(path)
        parts = caller.split(".")
        caller_pkg = parts[1] if len(parts) > 1 else caller
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for target in _import_targets(path, tree):
            target_parts = target.split(".")
            if len(target_parts) < 2 or target_parts[0] != "minint":
                continue
            if target_parts[1] != caller_pkg:
                edges[caller_pkg].add(target_parts[1])
    return edges


def test_import_direction_never_crosses_forbidden_layers():
    edges = _package_edges()
    violations = {
        source: sorted(targets & FORBIDDEN_EDGES.get(source, set()))
        for source, targets in edges.items()
        if targets & FORBIDDEN_EDGES.get(source, set())
    }
    assert not violations, f"금지된 계층 import: {violations}"


def test_control_never_imports_ui():
    """제어 계층은 Qt를 몰라야 한다 — P2 상태/포트 추출의 전제."""
    assert "ui" not in _package_edges().get("control", set())


def test_dead_modules_are_exactly_the_known_set(tool):
    assert set(tool.dead_modules()) == KNOWN_DEAD_MODULES


def test_composition_surface_does_not_grow(tool):
    """MainWindow 표면과 위임 비율이 늘면 P2 추출이 후퇴한 것이다."""
    trees = {
        path: ast.parse(path.read_text(encoding="utf-8"))
        for path in tool.sources()
    }
    forwarders, total = tool.forwarder_counts(trees)
    assert tool.composed_methods() <= 150
    assert total <= 150
    assert forwarders <= 58
