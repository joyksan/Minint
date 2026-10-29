"""오류 경계 정책 — guard()가 삼키는 대신 기록하는지 고정한다."""
import ast
import logging
from pathlib import Path

import pytest

from minint.foundation.errors import (
    Boundary,
    guard,
    guard_counts,
    reset_guard_counts,
)


@pytest.fixture(autouse=True)
def _clean_counts():
    reset_guard_counts()
    yield
    reset_guard_counts()


def test_guard_records_and_suppresses() -> None:
    with guard(Boundary.UI_SLOT, "render card"):
        raise ValueError("boom")

    assert guard_counts() == {"ui_slot:render card": 1}


def test_guard_rethrows_when_asked() -> None:
    with pytest.raises(ValueError, match="boom"):
        with guard(Boundary.PERSISTENCE, "save", rethrow=True):
            raise ValueError("boom")

    assert guard_counts() == {"persistence:save": 1}


def test_guard_does_not_swallow_control_flow() -> None:
    with pytest.raises(KeyboardInterrupt):
        with guard(Boundary.PROCESS, "spawn"):
            raise KeyboardInterrupt


def test_guard_logs_non_ui_boundaries(caplog) -> None:
    caplog.set_level(logging.WARNING, logger="minint.guard")

    with guard(Boundary.NETWORK, "ping"):
        raise OSError("offline")

    assert "network failure in ping: OSError" in caplog.text


def test_boundary_has_four_policy_kinds() -> None:
    assert {b.value for b in Boundary} == {
        "ui_slot",
        "network",
        "process",
        "persistence",
    }


def test_no_bare_pass_in_except_handlers() -> None:
    root = Path(__file__).resolve().parents[1] / "minint"
    offenders = []
    for path in sorted(root.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.ExceptHandler):
                continue
            if len(node.body) == 1 and isinstance(node.body[0], ast.Pass):
                offenders.append(f"{path.relative_to(root)}:{node.lineno}")
    assert not offenders, "except: pass 대신 guard()/suppress()를 쓰세요: " + ", ".join(offenders)
