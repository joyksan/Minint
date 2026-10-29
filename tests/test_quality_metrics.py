"""정량 품질 지표 래칫 — 재현 가능한 수치 계약.

5대축은 사람이 매긴 판정이라 "왜 100인가"를 코드로 반증할 수 없다. 이
테스트는 `scripts/quality_metrics.py`가 낸 원시 측정값이
`scripts/quality_baseline.json`보다 **나빠지면** 실패한다.

[래칫 규칙]
- 개선하면 같은 커밋에서 기준선을 내린다. 올리는 것은 리뷰에서 근거를
  대야 하는 예외다.
- 기준선은 아래 `RECORDED`와 **정확히 같아야** 한다. 기준선만 슬쩍 올리면
  실패하므로, 완화는 두 파일을 함께 고치는 눈에 보이는 변경이 된다.
- 기준선 자체도 절대 상한(모듈 1,000줄 · 함수 160문장)을 넘을 수 없다.
"""
from __future__ import annotations

import ast
import importlib.util
import json
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
TOOL = ROOT / "scripts" / "quality_metrics.py"
BASELINE = ROOT / "scripts" / "quality_baseline.json"
METRICS = (
    "max_module_lines",
    "max_func_statements",
    "dead_constants",
    "duplicate_functions",
    "max_composed_methods",
    "forwarder_ratio",
    "private_attr_cross_layer",
    "silent_pass_count",
    "dead_modules",
    "duplicate_constants",
    "shadowed_constants",
    "prose_ratio_max",
    "private_attr_assertions",
    "source_grep_assertions",
)
CAP_METRICS = (
    "max_module_lines",
    "max_func_statements",
    "dead_constants",
    "duplicate_functions",
)
# 기준선의 사본. 여기와 JSON이 함께 움직여야 통과한다 — 이중 잠금.
RECORDED = {
    "max_module_lines": 974,
    "max_func_statements": 152,
    "dead_constants": 0,
    "duplicate_functions": 0,
    "max_composed_methods": 145,
    "forwarder_ratio": 37.9,
    "private_attr_cross_layer": 146,
    "silent_pass_count": 457,
    "dead_modules": 0,
    "duplicate_constants": 0,
    "shadowed_constants": 0,
    "prose_ratio_max": 55.8,
    "private_attr_assertions": 372,
    "source_grep_assertions": 23,
}


def _load():
    spec = importlib.util.spec_from_file_location("quality_metrics", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def tool():
    """측정은 저장소 전체 파싱이라 1회만 — 테스트 3개가 공유한다."""
    return _load()


@pytest.fixture(scope="module")
def current(tool):
    return tool.measure()


def _baseline() -> dict:
    return json.loads(BASELINE.read_text(encoding="utf-8"))


def test_current_metrics_stay_at_or_below_baseline(current):
    """측정값이 기준선을 넘으면 실패 — 5대축이 못 잡는 침식을 잡는다."""
    base = _baseline()
    worse = {
        name: (base[name], current[name])
        for name in METRICS
        if current[name] > base[name]
    }
    assert not worse, (
        f"품질 지표 후퇴: {worse} (기준선, 현재). "
        "개선이면 기준선을 내리고, 후퇴면 원인을 고친다"
    )


def test_tool_reports_no_absolute_cap_violation(tool, current):
    """절대 상한(모듈 1,000줄 · 함수 160문장) 위반도, 죽은 상수도 없다."""
    assert tool.violations(current) == []


def test_baseline_never_exceeds_absolute_caps(tool):
    """기준선을 상한 위로 올려 통과시키는 우회를 막는다."""
    base = _baseline()
    assert base["max_module_lines"] <= tool.MAX_MODULE_LINES
    assert base["max_func_statements"] <= tool.MAX_FUNC_STATEMENTS


def test_baseline_matches_recorded_double_lock():
    """기준선만 슬쩍 올려 통과시키지 못한다 — RECORDED와 함께 움직여야 한다."""
    base = _baseline()
    drifted = {k: (RECORDED[k], base[k]) for k in METRICS if base[k] != RECORDED[k]}
    assert not drifted, (
        f"기준선과 RECORDED 불일치: {drifted} (RECORDED, 기준선). "
        "완화라면 근거를 대고 둘 다 올린다"
    )


def test_duplicate_detection_ignores_function_name(tool):
    """이름만 바꾼 복붙을 잡는다 — 함수명이 키에 섞이면 영원히 0이 된다."""
    body = "    a = 1\n    b = 2\n    c = 3\n    d = 4\n    return a + b + c + d\n"
    tree = ast.parse(f"def one():\n{body}\ndef two():\n{body}")
    groups = tool.duplicate_groups({pathlib.Path("synthetic.py"): tree})
    assert len(groups) == 1, "이름만 다른 동일 본문을 놓쳤다"
    assert {name for _p, name in groups[0]} == {"one", "two"}


def test_duplicate_detection_ignores_short_and_different_bodies(tool):
    """4문장 이하 대역/게터는 세지 않고, 본문이 다르면 세지 않는다."""
    tree = ast.parse(
        "def a():\n    return 1\n"
        "def b():\n    return 1\n"
        "def c():\n    x = 1\n    y = 2\n    z = 3\n    w = 4\n    return x\n"
        "def d():\n    x = 1\n    y = 2\n    z = 3\n    w = 4\n    return x + 1\n"
    )
    assert tool.duplicate_groups({pathlib.Path("synthetic.py"): tree}) == []


def test_reporting_covers_every_cap_metric(tool):
    """절대 상한 지표가 늘었는데 위반 보고가 빠지면 조용히 통과한다."""
    bad = {
        "max_module_lines": tool.MAX_MODULE_LINES + 1,
        "max_module": "x",
        "max_func_statements": tool.MAX_FUNC_STATEMENTS + 1,
        "max_func": "y",
        "dead_constants": 1,
        "dead_constant_names": ["z"],
        "duplicate_functions": 1,
        "duplicate_function_names": ["a == b"],
    }
    assert len(tool.violations(bad)) == len(CAP_METRICS)


def test_measure_reports_every_ratchet_metric(current):
    """래칫 키가 측정에서 빠지면 KeyError가 아니라 조용한 0이 될 수 있다."""
    assert set(METRICS) <= set(current)


def test_forwarder_predicate_only_counts_single_return_call(tool):
    tree = ast.parse(
        "class C:\n"
        "    def a(self):\n"
        "        return self.foo()\n"
        "    def b(self):\n"
        "        self.foo()\n"
        "    def c(self):\n"
        "        return self.foo\n"
        "    def d(self):\n"
        "        return 1\n"
    )
    methods = [n for n in tree.body[0].body if isinstance(n, ast.FunctionDef)]
    assert [tool._is_forwarder(n) for n in methods] == [True, False, False, False]


def test_duplicate_constants_same_package_different_values(tool):
    trees = {
        pathlib.Path("pkg/a.py"): ast.parse("X = 1\n"),
        pathlib.Path("pkg/b.py"): ast.parse("X = 2\n"),
        pathlib.Path("pkg/c.py"): ast.parse("Y = 1\n"),
        pathlib.Path("pkg/d.py"): ast.parse("Y = 1\n"),
        pathlib.Path("pkg/e.py"): ast.parse("Z = 1\nZ = 2\n"),
    }
    assert tool.duplicate_constants(trees) == ["pkg:X"]


def test_shadowed_constants_requires_unreachable_first_value(tool):
    trees = {
        pathlib.Path("pkg/a.py"): ast.parse("X = 1\nX = 2\n"),
        pathlib.Path("pkg/b.py"): ast.parse("Y = 1\nprint(Y)\nY = 2\n"),
    }
    assert tool.shadowed_constants(trees) == ["pkg/a.py:X"]


def test_prose_ratio_counts_docstrings_and_full_line_comments(tool):
    text = '"""doc\nline"""\n# comment\nx = 1\n\n'
    assert tool.prose_ratio(text, ast.parse(text)) == pytest.approx(60.0)


def test_silent_pass_counts_only_bare_pass_handlers(tool):
    tree = ast.parse(
        "try:\n    x()\n"
        "except Exception:\n    pass\n"
        "for _ in range(1):\n"
        "    try:\n        x()\n"
        "    except Exception:\n        continue\n"
        "try:\n    x()\n"
        "except Exception:\n    log()\n"
    )
    assert tool.silent_pass_count({pathlib.Path("x.py"): tree}) == 1


def test_private_attr_assertions_counts_matches(tool):
    text = "def test():\n    assert obj._a == other._b\n    assert obj.a == 1\n"
    path = pathlib.Path("t.py")
    assert tool.private_attr_assertions({path: ast.parse(text)}, {path: text}) == 2


def test_source_grep_assertions_only_counts_source_reads(tool):
    text = (
        "from pathlib import Path\n"
        "def test():\n"
        "    src = Path('minint/x.py').read_text()\n"
        "    assert 'foo' in src\n"
        "    text = 'UI'\n"
        "    assert 'foo' in text\n"
    )
    path = pathlib.Path("t.py")
    assert tool.source_grep_assertions({path: ast.parse(text)}, {path: text}) == 1


def test_test_only_contract_constants_are_not_dead(current):
    """`tests/`도 참조다 — 테스트만 쓰는 계약 상수를 죽었다고 지우면 안 된다.

    2026-10-24 실측: 코퍼스에서 `tests/`를 뺀 탓에 `FFMPEG_DIRNAME`을
    오삭제했다. 그 상수는 주석에 "계약 테스트가 지킨다"고 적힌 레거시
    계약이다 — 참조가 코드가 아니라 테스트에 있을 뿐이다.
    """
    assert (
        "minint/infra/components_registry.py:FFMPEG_DIRNAME"
        not in current["dead_constant_names"]
    )
