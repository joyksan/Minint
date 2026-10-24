"""정량 품질 지표 — 5대축 감사의 **수치 기반**.

5대축(Correctness/Readability/Architecture/Security/Performance)은 사람이
매긴 판정이다. 이 도구는 같은 대상을 **재현 가능한 수**로 측정한다.

[왜 합성 점수를 만들지 않는가]
가중치 합성은 조작 가능하고, 무엇보다 "왜 87인가"를 방어할 수 없다. 여기서
내는 것은 네 개의 원시 측정값과 그 임계 위반 건수다. 임계는
`scripts/quality_baseline.json`에 박아 두고 `tests/test_quality_metrics.py`가
**올라가면 실패**시킨다 — 개선하면 같은 커밋에서 내린다(래칫).

[5대축과의 관계]
앞의 두 지표(모듈 줄 수·함수 문장 수)는 Readability 축이 이미 판정하는
대상을 자동으로 재는 것이다. 축이 구조적으로 못 보는 것은 `dead_constants`
(참조 0회), `duplicate_functions`(같은 로직의 복제), `hotspots`(변경 이력)다.
`hotspots`는 **변경 이력 × 분기 수**로 다음 결함이 날 자리를 지목한다.
임계가 아니라 보고다 — 이력은 저장소마다 다르다.

사용:
    python scripts/quality_metrics.py          # 표
    python scripts/quality_metrics.py --json   # 기계 판독
"""
from __future__ import annotations

import ast
import json
import pathlib
import re
import subprocess
import sys
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / "minint"
# 참조 코퍼스: 코드 + 문서. 문서에 계약으로 적힌 상수는 죽은 것이 아니다
# (예: `TASK_CARD_H`는 가드레일 §77이 계약으로 못박고 있다).
DOC_DIRS = ("docs", "tasks")

# 함수 하나가 160문장을 넘으면 이름 하나로 설명할 수 없는 상태다.
# 현재 최악은 settings.py `init_ui`(152) — 선언적 레이아웃 빌더라 쪼개도
# 간접 계층만 늘어난다. 상한은 160으로 두고 래칫이 성장만 막는다.
MAX_FUNC_STATEMENTS = 160
MAX_MODULE_LINES = 1000

_BRANCH_NODES = (
    ast.If, ast.For, ast.AsyncFor, ast.While, ast.Try,
    ast.With, ast.AsyncWith, ast.BoolOp, ast.IfExp, ast.ExceptHandler,
)
_CONST_RE = re.compile(r"^_?[A-Z][A-Z0-9_]*$")


def sources() -> list[pathlib.Path]:
    return sorted(p for p in SRC.rglob("*.py") if "__pycache__" not in p.parts)


def branches(tree: ast.AST) -> int:
    return sum(1 for n in ast.walk(tree) if isinstance(n, _BRANCH_NODES))


def statements(node: ast.AST) -> int:
    return sum(
        1 for n in ast.walk(node)
        if isinstance(n, ast.stmt) and not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
    )


def duplicate_groups(trees: dict) -> list[list[tuple]]:
    """본문 AST가 같은 함수 그룹 — 이름·데코레이터·시그니처는 무시한다.

    5문장 미만은 대역/게터라 중복으로 세지 않는다. 변수명까지 바꾼 복붙은
    못 잡는다(알파-리네이밍 정규화는 오탐이 급증한다). 블록 내부 중복은
    보지 않는다 — 필요해지면 그때.
    """
    seen: dict[str, list[tuple[pathlib.Path, str]]] = {}
    for path, tree in trees.items():
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            if statements(node) < 5:
                continue
            body = ast.Module(body=node.body, type_ignores=[])
            key = ast.dump(body, annotate_fields=False, include_attributes=False)
            seen.setdefault(key, []).append((path, node.name))
    return [v for v in seen.values() if len(v) > 1]


def measure() -> dict:
    files = sources()
    texts = {p: p.read_text(encoding="utf-8") for p in files}
    trees = {p: ast.parse(texts[p]) for p in files}

    lines = {p: len(t.splitlines()) for p, t in texts.items()}
    biggest = max(lines.items(), key=lambda kv: kv[1])

    funcs = []
    for path, tree in trees.items():
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                funcs.append((statements(node), path, node.name, node.lineno))
    longest = max(funcs, key=lambda t: t[0])

    # [중복 함수] 본문 AST 비교 — 정의는 duplicate_groups() 참조.
    duplicates = duplicate_groups(trees)

    # [죽은 상수] 모듈 최상위 ALL_CAPS 대입인데 저장소 어디에서도 참조되지 않음.
    # 참조 코퍼스는 코드 + 문서를 한 번만 훑어 단어 빈도로 만든다 — 상수마다
    # 코퍼스를 다시 정규식 스캔하면 32 × 4MB가 되어 테스트가 분 단위로 늘어난다.
    # [테스트도 참조다] `tests/`를 빼면 "테스트만 쓰는 상수"를 죽은 것으로
    # 오판해 삭제한다(2026-10-24 실측: `FFMPEG_DIRNAME` 오삭제).
    corpus_parts = list(texts.values())
    for d in ("tests", "scripts"):
        base = ROOT / d
        if not base.exists():
            continue
        for p in sorted(base.rglob("*.py")):
            if "__pycache__" in p.parts:
                continue
            try:
                corpus_parts.append(p.read_text(encoding="utf-8"))
            except OSError:
                continue
    for d in DOC_DIRS:
        base = ROOT / d
        if not base.exists():
            continue
        for p in sorted(base.rglob("*.md")):
            try:
                corpus_parts.append(p.read_text(encoding="utf-8"))
            except OSError:
                continue
    words = Counter(re.findall(r"\b\w+\b", "\n".join(corpus_parts)))
    dead = []
    for path, tree in trees.items():
        for node in tree.body:
            targets = []
            if isinstance(node, ast.Assign):
                targets = [t.id for t in node.targets if isinstance(t, ast.Name)]
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                targets = [node.target.id]
            for name in targets:
                if not _CONST_RE.match(name):
                    continue
                if words[name] <= 1:  # 정의 1회뿐
                    dead.append((str(path.relative_to(ROOT)), name))

    # [핫스팟] 최근 변경 × 분기 수. 보고용이며 임계가 아니다.
    churn: Counter[str] = Counter()
    try:
        out = subprocess.run(
            ["git", "log", "--format=", "--name-only", "-300", "--", "minint"],
            cwd=ROOT, capture_output=True, text=True, check=False,
        ).stdout
        for line in out.splitlines():
            if line.endswith(".py"):
                churn[line] += 1
    except OSError:
        pass
    hotspots = sorted(
        (
            (churn.get(str(p.relative_to(ROOT)), 0) * branches(t), churn.get(str(p.relative_to(ROOT)), 0),
             branches(t), str(p.relative_to(ROOT)))
            for p, t in trees.items()
        ),
        reverse=True,
    )[:10]

    return {
        "max_module_lines": biggest[1],
        "max_module": str(biggest[0].relative_to(ROOT)),
        "max_func_statements": longest[0],
        "max_func": f"{longest[1].relative_to(ROOT)}:{longest[3]} {longest[2]}",
        "dead_constants": len(dead),
        "dead_constant_names": [f"{p}:{n}" for p, n in dead],
        "duplicate_functions": len(duplicates),
        "duplicate_function_names": [
            " == ".join(f"{p.relative_to(ROOT)}:{n}" for p, n in group)
            for group in duplicates
        ],
        "hotspots": [
            {"score": s, "churn": c, "branches": b, "module": m}
            for s, c, b, m in hotspots
        ],
    }


def violations(m: dict) -> list[str]:
    out = []
    if m["max_module_lines"] > MAX_MODULE_LINES:
        out.append(f"module >{MAX_MODULE_LINES}줄: {m['max_module']} ({m['max_module_lines']})")
    if m["max_func_statements"] > MAX_FUNC_STATEMENTS:
        out.append(
            f"function >{MAX_FUNC_STATEMENTS}문장: {m['max_func']} "
            f"({m['max_func_statements']})"
        )
    if m["dead_constants"]:
        out.append(f"죽은 상수 {m['dead_constants']}건: {m['dead_constant_names']}")
    if m["duplicate_functions"]:
        out.append(f"중복 함수 {m['duplicate_functions']}쌍: {m['duplicate_function_names']}")
    return out


def main() -> int:
    m = measure()
    if "--json" in sys.argv:
        print(json.dumps(m, ensure_ascii=False, indent=2))
    else:
        print(f"max_module_lines      {m['max_module_lines']:>6}  {m['max_module']}")
        print(f"max_func_statements   {m['max_func_statements']:>6}  {m['max_func']}")
        print(f"dead_constants        {m['dead_constants']:>6}")
        print(f"duplicate_functions   {m['duplicate_functions']:>6}")
        print("\n변경×분기 핫스팟 (보고용)")
        for h in m["hotspots"][:5]:
            print(f"  {h['score']:>5}  churn={h['churn']:<3} br={h['branches']:<4} {h['module']}")
    bad = violations(m)
    for line in bad:
        print(f"VIOLATION: {line}", file=sys.stderr)
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
