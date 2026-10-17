"""X-1 소유 역전 — control은 ui를, core는 실행/표현 계층을 import하지 않는다 (AST census).

view 조작은 TaskCardEvent 버스, 데이터 조회는 core.batch_query,
picker 동기화는 win 헬퍼. 어느 경로로도 minint.ui에 닿지 않는다.
core는 순수 도메인 — 실행(yt-dlp·ffmpeg·프로비저닝)은 infra(L2)가 소유한다.

[왜 AST census인가] 종전 `cookies.py`가 yt-dlp 실행을 `importlib.import_module`
문자열로 당기고 있었다(L1→L2 역방향). 정적 import만 보면 빠지므로, 런타임
우회(`importlib.import_module`·`__import__`의 문자열 인자)도 함께 검사한다.
"""
import ast
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent / "minint"

_CONTROL_FORBIDDEN = ("minint.ui",)
_CORE_FORBIDDEN = (
    "minint.infra",
    "minint.control",
    "minint.pipeline",
    "minint.ui",
    "minint.workers",
)


def _imports_of(path: Path, forbidden: tuple[str, ...]) -> list[str]:
    """정적 import + 런타임 우회(importlib/__import__ 문자열)를 모두 수집."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    bad: list[str] = []
    for node in ast.walk(tree):
        mods: list[str] = []
        if isinstance(node, ast.Import):
            mods = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module:
            mods = [node.module]
        for mod in mods:
            for pref in forbidden:
                if mod == pref or mod.startswith(pref + "."):
                    bad.append(f"{path.name}:{node.lineno} {mod}")

        # 런타임 우회 — `importlib.import_module("minint.infra...")` 류.
        if isinstance(node, ast.Call):
            fn = node.func
            is_importlib = (
                isinstance(fn, ast.Attribute)
                and isinstance(fn.value, ast.Name)
                and fn.value.id == "importlib"
                and fn.attr == "import_module"
            )
            is_dunder = isinstance(fn, ast.Name) and fn.id == "__import__"
            if (is_importlib or is_dunder) and node.args:
                arg = node.args[0]
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    s = arg.value
                    for pref in forbidden:
                        if s == pref or s.startswith(pref + "."):
                            bad.append(
                                f"{path.name}:{node.lineno} "
                                f"runtime-import {s}"
                            )
    return bad


def _census(package: str, forbidden: tuple[str, ...]) -> list[str]:
    """패키지 전체(서브패키지 포함)에서 forbidden 역참조를 수집."""
    return [
        line
        for path in sorted((_ROOT / package).glob("**/*.py"))
        for line in _imports_of(path, forbidden)
    ]


def test_control_has_no_ui_imports():
    bad = _census("control", _CONTROL_FORBIDDEN)
    assert not bad, "control→ui import 잔류:\n" + "\n".join(bad)


def test_core_is_pure():
    """core는 순수 도메인 — 실행/제어/파이프라인/표현/워커 계층을 역참조하지 않는다.

    [왜] `cookies.py`가 yt-dlp 실행을 `importlib.import_module`로 당기고 있었다
    (L1→L2 역방향, 2026-10-17 `infra/ytdlp/cookies.py` 이관). 정적 import와
    런타임 우회 둘 다 검사해 재발을 막는다.
    """
    bad = _census("core", _CORE_FORBIDDEN)
    assert not bad, "core 역참조 잔류:\n" + "\n".join(bad)