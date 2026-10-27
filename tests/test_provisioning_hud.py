"""T-C15 — 수급 진행·결과는 HUD 블록 하나에 모인다.

계약:
  - 진행(bar)은 브랜드 헤더 바로 아래 HUD 한 줄이 덮는다.
  - 완료 스탬프는 HUD **위**에 컴포넌트당 1줄 (꼬리 금지 — 꼬리는 카드 아래다).
  - 배치가 끝나면 HUD는 사라지고 스탬프만 남는다.
"""
from types import SimpleNamespace

from minint.ui.concise_render import ConciseRenderService
from minint.ui.log_console import ConciseLogConsole


def _console(qapp):
    console = ConciseLogConsole()
    console.append("Minint v4.0.0", False, False, component_id="brand-header")
    qapp.processEvents()
    return console


def _coord(console):
    from minint.control.analyze_coordinator import AnalyzeCoordinator

    coord = AnalyzeCoordinator.__new__(AnalyzeCoordinator)
    coord.win = SimpleNamespace(console=console)
    return coord


def _event(**kw):
    base = {
        "component_id": None, "is_progress": False, "status": "OK",
        "msg": "", "pct": 0.0, "speed": "", "nm": "",
    }
    base.update(kw)
    return SimpleNamespace(**base)


def test_stamps_stack_above_hud_below_brand(qapp):
    """스탬프는 브랜드 → 스탬프(도착 순) → HUD 순서로 쌓인다."""
    console = _console(qapp)
    coord = _coord(console)

    assert coord.seed_heal_hud("deps") is True
    assert coord.append_provision_stamp("yt-dlp 1.0 → 2.0", "deps_ytdlp") is True
    assert coord.append_provision_stamp("ffmpeg 7.0 → 7.1", "deps_ffmpeg") is True
    qapp.processEvents()

    lines = console.text_lines()
    assert lines[0] == "Minint v4.0.0"
    assert lines[1] == "yt-dlp 1.0 → 2.0"
    assert lines[2] == "ffmpeg 7.0 → 7.1"
    assert lines[3] == "provisioning deps…"

    # 배치 종료 — 바는 사라지고 결과만 남는다.
    assert coord.remove_heal_hud() is True
    qapp.processEvents()
    left = console.text_lines()
    assert "provisioning deps…" not in left
    assert left[1:3] == ["yt-dlp 1.0 → 2.0", "ffmpeg 7.0 → 7.1"]


def test_first_progress_seeds_hud(qapp):
    """진행 이벤트가 HUD를 **시드한다** — 분석 heal 전용이 아니다."""
    from minint.control.analyze_coordinator import AnalyzeCoordinator

    console = _console(qapp)
    win = SimpleNamespace(console=console)
    win.analyze_coord = AnalyzeCoordinator(win)
    service = ConciseRenderService(win)

    service.render_concise(_event(component_id="deps_ffmpeg", is_progress=True,
                                  pct=42.0, speed="1.0M/s", nm="1/2 MB"))
    qapp.processEvents()

    lines = console.text_lines()
    assert lines[1] == "provisioning deps…"
    assert " 42% · 1.0M/s · 1/2 MB" in lines[2]
    # 진행 줄이 꼬리에 따로 남지 않는다 — 블록 하나뿐이다.
    assert sum(1 for ln in lines if "deps_ffmpeg" in ln) == 0


def test_completion_stamp_goes_to_hud_block_not_tail(qapp):
    """완료 스탬프는 꼬리가 아니라 블록에 붙는다 (카드 아래로 밀리지 않게)."""
    from minint.control.analyze_coordinator import AnalyzeCoordinator

    console = _console(qapp)
    win = SimpleNamespace(console=console)
    win.analyze_coord = AnalyzeCoordinator(win)
    service = ConciseRenderService(win)

    # 카드가 이미 있는 런타임을 모사 — 꼬리에는 다른 줄이 쌓여 있다.
    console.append("task card line", False, False)
    service.render_concise(_event(component_id="deps_node", status="OK",
                                  msg="node v22.0.0 → v22.1.0"))
    qapp.processEvents()

    lines = console.text_lines()
    assert lines[1] == "node v22.0.0 → v22.1.0"
    assert lines[-1] == "task card line"


def test_upgrade_done_removes_hud(qapp):
    """배치 종료(upgrade_done)에 HUD 제거 — 완료 후에도 바가 남지 않는다."""
    import threading

    from minint.control.startup_coordinator import StartupCoordinator
    from minint.control.state import ProvisioningState

    coord = StartupCoordinator.__new__(StartupCoordinator)
    coord._state = ProvisioningState()
    coord._lock = threading.RLock()
    removed = []
    win = SimpleNamespace(
        analyze_coord=SimpleNamespace(remove_heal_hud=lambda: removed.append(True)),
        console=None,
        _dependency_orchestrator=SimpleNamespace(state=None, complete_repair=lambda ok: None),
        _deps_failed=[],
        _pot_prewarm_started=True,
        _stale_updates=True,
        update_ui_state=lambda: None,
    )

    coord.on_upgrade_done(win, True, "1 components provisioned", changed=1, failed=0)

    assert removed == [True], "수급 종료 후 진행 바가 남으면 '아직 받는 중'으로 읽힌다"
