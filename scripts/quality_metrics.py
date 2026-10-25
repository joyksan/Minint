"""정량 품질 지표 — 5대축 감사의 **수치 기반**.

5대축(Correctness/Readability/Architecture/Security/Performance)은 사람이
매긴 판정이다. 이 도구는 같은 대상을 **재현 가능한 수**로 측정한다.

[왜 합성 점수를 만들지 않는가]
가중치 합성은 조작 가능하고, 무엇보다 "왜 87인가"를 방어할 수 없다. 여기서
내는 것은 원시 측정값과 그 임계 위반 건수다. 임계는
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
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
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
_PRIVATE_WIN_RE = re.compile(r"\bwin\._[a-z]")
_SOURCE_NAME_RE = re.compile(r"^(src|source|.*_src|.*_source|csrc|msrc)$")
_ENTRY_POINTS = frozenset({"minint.__main__", "minint.app", "minint.entry"})
TESTS = ROOT / "tests"
CONTROL = SRC / "control"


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


def _module_name(path: pathlib.Path) -> str:
    rel = path.relative_to(ROOT).with_suffix("")
    parts = list(rel.parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def _rel(path: pathlib.Path) -> str:
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def _is_forwarder(node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    """본문이 단일 `return <호출>`인 위임 메서드."""
    body = node.body
    if (
        body
        and isinstance(body[0], ast.Expr)
        and isinstance(body[0].value, ast.Constant)
        and isinstance(body[0].value.value, str)
    ):
        body = body[1:]
    return (
        len(body) == 1
        and isinstance(body[0], ast.Return)
        and isinstance(body[0].value, ast.Call)
    )


def composed_methods() -> int:
    """`MainWindow` MRO가 실제로 노출하는 minint 호출 가능 멤버 수."""
    from minint.ui.main_window import MainWindow

    count = 0
    for name in dir(MainWindow):
        attr = getattr(MainWindow, name, None)
        module = getattr(attr, "__module__", "") or ""
        if callable(attr) and module.startswith("minint."):
            count += 1
    return count


def forwarder_counts(trees: dict[pathlib.Path, ast.AST]) -> tuple[int, int]:
    """MainWindow를 구성하는 클래스들의 (위임 메서드, 전체 메서드)."""
    from minint.ui.main_window import MainWindow

    forwarders = total = 0
    for cls in MainWindow.__mro__:
        module = getattr(cls, "__module__", "") or ""
        if not module.startswith("minint."):
            continue
        tree = trees.get(ROOT / (module.replace(".", "/") + ".py"))
        if tree is None:
            continue
        classdef = next(
            (
                node for node in tree.body
                if isinstance(node, ast.ClassDef) and node.name == cls.__name__
            ),
            None,
        )
        if classdef is None:
            continue
        for node in classdef.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                total += 1
                forwarders += int(_is_forwarder(node))
    return forwarders, total


def private_attr_cross_layer() -> int:
    return sum(
        len(_PRIVATE_WIN_RE.findall(path.read_text(encoding="utf-8")))
        for path in CONTROL.rglob("*.py")
    )


def silent_pass_count(trees: dict[pathlib.Path, ast.AST]) -> int:
    return sum(
        1
        for tree in trees.values()
        for node in ast.walk(tree)
        if isinstance(node, ast.ExceptHandler)
        and len(node.body) == 1
        and isinstance(node.body[0], ast.Pass)
    )


def dead_modules() -> list[str]:
    """minint 안에서 어떤 모듈도 import하지 않는 모듈 (엔트리·패키지 제외)."""
    files = [path for path in sources() if path.name != "__init__.py"]
    mods = {_module_name(path): path for path in files}
    importers: dict[str, set[str]] = {name: set() for name in mods}
    scan = list(sources()) + [ROOT / "main.py"]
    for path in scan:
        if not path.exists():
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        caller = _module_name(path)
        package = caller if path.name == "__init__.py" else caller.rsplit(".", 1)[0]
        for node in ast.walk(tree):
            targets: list[str] = []
            if isinstance(node, ast.Import):
                targets = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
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
            for target in targets:
                if target in importers and target != caller:
                    importers[target].add(caller)
    return sorted(
        name
        for name in mods
        if name not in _ENTRY_POINTS and not importers[name]
    )


def _module_constants(
    tree: ast.AST,
) -> list[tuple[str, ast.Assign | ast.AnnAssign, ast.expr]]:
    out = []
    for node in tree.body:
        if isinstance(node, ast.Assign):
            targets = [t.id for t in node.targets if isinstance(t, ast.Name)]
            value = node.value
        elif (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.value is not None
        ):
            targets = [node.target.id]
            value = node.value
        else:
            continue
        for name in targets:
            if _CONST_RE.match(name):
                out.append((name, node, value))
    return out


def duplicate_constants(trees: dict[pathlib.Path, ast.AST]) -> list[str]:
    """같은 패키지의 다른 모듈에서 같은 이름·다른 값으로 정의된 상수."""
    groups: dict[tuple[pathlib.Path, str], list[tuple[pathlib.Path, str]]] = {}
    for path, tree in trees.items():
        for name, _node, value in _module_constants(tree):
            groups.setdefault((path.parent, name), []).append(
                (path, ast.unparse(value))
            )
    out = []
    for (package, name), items in groups.items():
        if len({path for path, _ in items}) < 2:
            continue
        if len({value for _, value in items}) > 1:
            out.append(f"{_rel(package)}:{name}")
    return sorted(out)


def shadowed_constants(trees: dict[pathlib.Path, ast.AST]) -> list[str]:
    """같은 모듈에서 두 번 대입되어 첫 값이 도달 불가한 상수."""
    out = []
    for path, tree in trees.items():
        assigns: dict[str, list[ast.Assign | ast.AnnAssign]] = {}
        for name, node, _value in _module_constants(tree):
            assigns.setdefault(name, []).append(node)
        loads: dict[str, list[int]] = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                loads.setdefault(node.id, []).append(node.lineno)
        for name, nodes in assigns.items():
            if len(nodes) < 2:
                continue
            first, second = nodes[0], nodes[1]
            reachable = any(
                first.end_lineno < line < second.lineno
                for line in loads.get(name, ())
            )
            if not reachable:
                out.append(f"{_rel(path)}:{name}")
    return sorted(out)


def _docstring_lines(tree: ast.AST) -> set[int]:
    lines: set[int] = set()
    for node in ast.walk(tree):
        if not isinstance(
            node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
        ):
            continue
        if (
            node.body
            and isinstance(node.body[0], ast.Expr)
            and isinstance(node.body[0].value, ast.Constant)
            and isinstance(node.body[0].value.value, str)
        ):
            doc = node.body[0]
            lines.update(range(doc.lineno, (doc.end_lineno or doc.lineno) + 1))
    return lines


def prose_ratio(text: str, tree: ast.AST) -> float:
    """(독스트링 줄 + 전체 주석 줄) / 파일 전체 줄 — 백분율."""
    lines = text.splitlines()
    if not lines:
        return 0.0
    doc = _docstring_lines(tree)
    comments = {
        number
        for number, line in enumerate(lines, 1)
        if line.strip().startswith("#")
    }
    return 100.0 * len(doc | comments) / len(lines)


def max_prose_ratio(
    trees: dict[pathlib.Path, ast.AST],
    texts: dict[pathlib.Path, str],
) -> tuple[float, str]:
    worst = (0.0, "")
    for path, tree in trees.items():
        ratio = prose_ratio(texts[path], tree)
        if ratio > worst[0]:
            worst = (ratio, _rel(path))
    return worst


def private_attr_assertions(
    test_trees: dict[pathlib.Path, ast.AST],
    _test_texts: dict[pathlib.Path, str],
) -> int:
    """`assert` 안에서 실제로 읽는 단일 밑줄 비공개 속성 수.

    소스 문자열 안의 `._x`는 세지 않는다 — 그건 소스 grep이지
    테스트가 객체의 비공개 면에 결합한 것이 아니다.
    """
    total = 0
    for tree in test_trees.values():
        for node in ast.walk(tree):
            if not isinstance(node, ast.Assert):
                continue
            for child in ast.walk(node.test):
                if (
                    isinstance(child, ast.Attribute)
                    and child.attr.startswith("_")
                    and not child.attr.startswith("__")
                    and child.attr[1:2].islower()
                ):
                    total += 1
    return total


def source_grep_assertions(
    test_trees: dict[pathlib.Path, ast.AST],
    test_texts: dict[pathlib.Path, str],
) -> int:
    """소스 파일을 읽어 문자열 포함을 단언하는 테스트 수.

    `src`/`source` 계열 변수에 `read_text()`/`getsource()` 결과를 담고
    그 변수를 단언에 쓰는 패턴만 센다. UI 텍스트 단언은 세지 않는다.
    """
    total = 0
    for path, tree in test_trees.items():
        text = test_texts[path]
        source_names: set[str] = set()
        for node in ast.walk(tree):
            if not isinstance(node, ast.Assign):
                continue
            value = ast.get_source_segment(text, node.value) or ""
            if "read_text(" not in value and "getsource(" not in value:
                continue
            for target in node.targets:
                if isinstance(target, ast.Name) and _SOURCE_NAME_RE.match(target.id):
                    source_names.add(target.id)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Assert):
                continue
            segment = ast.get_source_segment(text, node) or ""
            hit = "getsource(" in segment or any(
                isinstance(child, ast.Name) and child.id in source_names
                for child in ast.walk(node.test)
            )
            total += int(hit)
    return total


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

    # [새 래칫] 구조·테스트 위생 — 정의는 각 헬퍼의 독스트링 참조.
    forwarders, composed_total = forwarder_counts(trees)
    dead_mods = dead_modules()
    duplicate_consts = duplicate_constants(trees)
    shadowed_consts = shadowed_constants(trees)
    silent = silent_pass_count(trees)
    prose, prose_file = max_prose_ratio(trees, texts)
    test_files = sorted(
        p for p in TESTS.rglob("*.py") if "__pycache__" not in p.parts
    )
    test_texts = {p: p.read_text(encoding="utf-8") for p in test_files}
    test_trees = {p: ast.parse(test_texts[p]) for p in test_files}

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
        "max_composed_methods": composed_methods(),
        "forwarder_ratio": round(100.0 * forwarders / composed_total, 1)
        if composed_total else 0.0,
        "forwarder_count": forwarders,
        "composed_method_count": composed_total,
        "private_attr_cross_layer": private_attr_cross_layer(),
        "silent_pass_count": silent,
        "dead_modules": len(dead_mods),
        "dead_module_names": dead_mods,
        "duplicate_constants": len(duplicate_consts),
        "duplicate_constant_names": duplicate_consts,
        "shadowed_constants": len(shadowed_consts),
        "shadowed_constant_names": shadowed_consts,
        "prose_ratio_max": round(prose, 1),
        "prose_ratio_file": prose_file,
        "private_attr_assertions": private_attr_assertions(test_trees, test_texts),
        "source_grep_assertions": source_grep_assertions(test_trees, test_texts),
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
        print(f"max_composed_methods  {m['max_composed_methods']:>6}  {m['composed_method_count']} methods")
        print(f"forwarder_ratio       {m['forwarder_ratio']:>6.1f}%  {m['forwarder_count']}/{m['composed_method_count']}")
        print(f"private_attr_cross    {m['private_attr_cross_layer']:>6}")
        print(f"silent_pass_count     {m['silent_pass_count']:>6}")
        print(f"dead_modules          {m['dead_modules']:>6}")
        print(f"duplicate_constants   {m['duplicate_constants']:>6}")
        print(f"shadowed_constants    {m['shadowed_constants']:>6}")
        print(f"prose_ratio_max       {m['prose_ratio_max']:>6.1f}%  {m['prose_ratio_file']}")
        print(f"private_attr_asserts  {m['private_attr_assertions']:>6}")
        print(f"source_grep_asserts   {m['source_grep_assertions']:>6}")
        print("\n변경×분기 핫스팟 (보고용)")
        for h in m["hotspots"][:5]:
            print(f"  {h['score']:>5}  churn={h['churn']:<3} br={h['branches']:<4} {h['module']}")
    bad = violations(m)
    for line in bad:
        print(f"VIOLATION: {line}", file=sys.stderr)
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
