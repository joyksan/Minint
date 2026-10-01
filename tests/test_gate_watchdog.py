"""[v4.0.0 Phase 2 / Task 2.3] 게이트 워치독 회로 제거 계약.

[v3.13.3] B1은 "`_POTWorker._tick` 호출부 0건"이었다. 그런데 실측에서
더 근본적인 사실이 확정됐다 — `_POTWorker.run()`은 `finally`에서
`finished_signal`을 **무조건 1회** 발행한다. 즉 `pot_finished`가 반드시 온다.

그러면 `GATE_TIMEOUT_SEC`(900초) 워치독이 잡으려던 "신호가 안 오는 경우"가
존재하지 않는다. 남은 효과는 오탐뿐이다(느린 빌드 → "gate timeout — pot
abandoned"로 정상 작업을 취소).

그래서 (a) 발신점 복구가 아니라 (b) 회로 제거를 골랐다. 판정의 진실은
이벤트이고, 타이머는 그 사본이었다 — 계층 원칙에도 이쪽이 맞다.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = ROOT / "chzzktube" / "ui" / "main_window.py"


def _code_without_comments(path: Path) -> str:
    lines = []
    for line in path.read_text(encoding="utf-8").splitlines():
        lines.append(line.split("#", 1)[0])
    return "\n".join(lines)


def test_gate_watchdog_methods_are_removed():
    """게이트 워치독 진입점 3종이 코드에 남아 있지 않다."""
    code = _code_without_comments(MAIN)
    for name in ("_start_gate_watchdog", "_stop_gate_watchdog", "_on_gate_timeout"):
        assert f"def {name}" not in code, (
            f"{name}이 남아 있다 — B1/Q1 결정(b)에 따라 게이트 워치독은 제거 대상이다"
        )


def test_gate_item_removed_from_polling():
    """_poll_watchdogs가 더 이상 게이트 만료를 판정하지 않는다."""
    code = _code_without_comments(MAIN)
    start = code.index("def _poll_watchdogs")
    end = code.index("def ", start + 10)
    body = code[start:end]
    assert "gate_watchdog" not in body, "게이트 항목이 폴링에 남아 있다"
    assert "analysis_watchdog" in body, "분석 워치독은 유지되어야 한다"


def test_pot_finished_is_the_completion_truth():
    """POT 완료 판정은 pot_finished 이벤트 경로에만 있다."""
    code = _code_without_comments(MAIN)
    assert "pot_finished.connect" in code, "pot_finished 구독이 사라졌다"
    assert "gate timeout" not in code, "게이트 타임아웃 발화 문구가 남아 있다"

