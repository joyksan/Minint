"""T-C14 — 판정 불가(UNKNOWN)는 런타임 재확인 자격이 있다.

계약:
  - 최신 버전 조회는 세션당 1회(기동)가 원칙이다.
  - 예외는 **UNKNOWN**(조회 실패) 하나 — 판정 불가 ≠ 판정 실패.
  - 재확인은 한 줄로 알리고 그냥 한다. 다운로드 중이어도 미루지 않는다
    (수급은 진행 중 다운로드를 깨지 않는다 — in-process yt_dlp / inode 유지).
"""
from types import SimpleNamespace
from unittest.mock import patch

from minint.control.analyze_coordinator import AnalyzeCoordinator
from minint.control.state import ProvisioningState


def _coord(freshness: str):
    state = ProvisioningState()
    state.set_freshness(freshness)
    calls, lines = [], []
    win = SimpleNamespace(
        _startup_coord=SimpleNamespace(
            _state=state,
            start_update_check=lambda w: calls.append(True),
        ),
        update_worker=None,
        append_concise_log=lambda ev, a, b: lines.append(ev.msg),
    )
    coord = AnalyzeCoordinator.__new__(AnalyzeCoordinator)
    coord.win = win
    return coord, calls, lines


def test_unknown_freshness_rechecks_once(qapp):
    coord, calls, lines = _coord("unknown")

    with patch("minint.infra.updater.verify_deps_integrity",
               return_value=(True, [])):
        assert coord.preflight_deps_check() is True
        assert coord.preflight_deps_check() is True

    assert len(calls) == 1, "재확인은 세션당 1회 — 판정 불가가 무한 재시도가 되면 안 된다"
    assert len(lines) == 1, "조용히 넘어가지 않는다 — 한 줄로 알린다"
    assert "rechecking" in lines[0]


def test_fresh_verdict_does_not_recheck(qapp):
    """판정이 서 있으면 네트워크를 다시 치지 않는다 (세션당 1회 원칙)."""
    coord, calls, lines = _coord("fresh")

    with patch("minint.infra.updater.verify_deps_integrity",
               return_value=(True, [])):
        assert coord.preflight_deps_check() is True

    assert calls == []
    assert lines == []


def test_recheck_skipped_while_worker_runs(qapp):
    """이미 도는 조회가 있으면 겹쳐 띄우지 않는다."""
    coord, calls, _lines = _coord("unknown")
    coord.win.update_worker = SimpleNamespace(isRunning=lambda: True)

    with patch("minint.infra.updater.verify_deps_integrity",
               return_value=(True, [])):
        assert coord.preflight_deps_check() is True

    assert calls == []
