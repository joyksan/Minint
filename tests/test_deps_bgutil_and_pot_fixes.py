"""Tests for bgutil concurrent progress display, POT server creationflags fix, and duplicate log suppression."""
import asyncio
import subprocess
from pathlib import Path
from unittest.mock import MagicMock, patch

from minint.control.startup_coordinator import StartupCoordinator
from minint.foundation.diagnostics import raw_log_handler as raw_log
from minint.infra import os_platform as platform
from minint.infra.provisioning.executor import Executor
from minint.infra.provisioning.planner import ProvisionPlan
from minint.infra.provisioning.resolver import MIRROR_REGISTRY


def test_daemon_spawn_kwargs_use_no_window_false():
    """daemon_spawn_kwargs(False) must not raise KeyError and set creationflags correctly on Windows."""
    with patch.object(platform, "is_windows", return_value=True):
        kw = platform.daemon_spawn_kwargs(use_no_window=False)
        assert "creationflags" in kw
        expected_flag = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        assert kw["creationflags"] & expected_flag == expected_flag


def test_daemon_spawn_kwargs_use_no_window_true():
    """daemon_spawn_kwargs(True) on Windows includes both CREATE_NO_WINDOW and CREATE_NEW_PROCESS_GROUP."""
    with patch.object(platform, "is_windows", return_value=True):
        kw = platform.daemon_spawn_kwargs(use_no_window=True)
        assert "creationflags" in kw
        no_win = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        new_grp = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        assert kw["creationflags"] & no_win == no_win
        assert kw["creationflags"] & new_grp == new_grp


def test_startup_coordinator_no_duplicate_pot_failed(qt_application):
    """_on_pot_status('failed') emits standard error once, report_pot does not duplicate."""
    mock_pot = MagicMock()
    coord = StartupCoordinator(mock_pot)
    tui_events = []

    def mock_publish(event, to_tui):
        if to_tui:
            tui_events.append(event)
        return True

    with patch.object(raw_log._dispatcher, "publish", side_effect=mock_publish):
        # 1. pot_status_changed("failed") should emit standard error
        coord._on_pot_status("failed")
        assert len(tui_events) == 1, "pot_status_changed('failed') should emit standard error once"
        assert "server failed" in tui_events[0].msg
        # [A10] 액션은 spans로 TUI에만 — msg(F12/파일)에는 없다.
        assert "F12" not in tui_events[0].msg
        assert "F12" in "".join(t for t, _r in tui_events[0].spans)

        # 2. report_pot(False, ...) should not emit duplicate error
        coord.report_pot(False, "server failed")
        assert len(tui_events) == 1, "report_pot should not duplicate the error"


def test_executor_on_progress_handles_zero_or_negative_total():
    """_on_progress must not drop events when total <= 0 (e.g. chunked bgutil zipball)."""
    emitted = []
    executor = Executor(base_dir=Path("/tmp"), log_func=lambda ev, **kw: emitted.append(ev))

    executor._on_progress("bgutil", downloaded=1024 * 1024, total=0, speed_bps=500 * 1024)

    assert len(emitted) == 1
    ev = emitted[0]
    assert ev.component_id == "deps_bgutil"
    # [v3.13.0 P3-3 + Task 20] pct·NM은 msg 문자열이 아니라 **LogEvent 필드**다.
    # 종전엔 `_fmt_progress`가 게이지·NM을 문자열에 박아넣었는데, 그럼
    # 렌더러가 "게이지 정보가 없다"고 판단해 게이지를 새로 조립해
    # **게이지가 이중으로** 찍혔다(실측). 값은 필드로만 전달한다.
    assert ev.pct == 0, f"pct가 필드로 오지 않았다: {ev!r}"
    assert "0%" not in ev.msg, f"pct가 문자열에 박혀 있다(중복 렌더링): {ev.msg!r}"
    assert "MB" not in ev.msg, f"NM이 문자열에 박혀 있다(T20 위반): {ev.msg!r}"
    assert ev.nm == "1.0 MB", f"NM이 필드로 오지 않았다: {ev!r}"
    assert executor._active_progress["bgutil"]["downloaded_mb"] == 1.0


def test_executor_provision_emits_initial_zero_progress(tmp_path):
    """provision() must immediately emit 0% progress for all planned components before downloading."""
    emitted = []
    executor = Executor(base_dir=tmp_path, log_func=lambda ev, **kw: emitted.append(ev))

    spec_ytdlp = MIRROR_REGISTRY["ytdlp"]
    spec_bgutil = MIRROR_REGISTRY["bgutil"]
    plans = [
        ProvisionPlan("ytdlp", spec_ytdlp, "m1", "1.0", "http://fake/ytdlp", "abc", tmp_path / "ytdlp", False, "zip"),
        ProvisionPlan("bgutil", spec_bgutil, "m1", "1.0", "http://fake/bgutil", None, tmp_path / "bgutil", False, "zip"),
    ]

    async def fake_download_stream(tasks):
        # When streaming starts, initial 0% progress events should already be emitted.
        # [v3.13.0 P3-3] pct는 LogEvent **필드**다 — msg 문자열이 아니다.
        # 발행을 필드로 옮긴 이유는 게이지 이중 렌더링을 막기 위함이다.
        assert len([e for e in emitted if e.pct == 0]) == 2
        from minint.infra.provisioning.downloader import DownloadResult
        sizes = {tasks[0].component: 1024 * 1024, tasks[1].component: 2 * 1024 * 1024}
        for t in tasks:
            yield DownloadResult(t, True, bytes_downloaded=sizes[t.component])

    executor._downloader.download_as_completed = fake_download_stream
    with (
        patch.object(executor, "_extract_and_install", return_value=tmp_path / "installed"),
        patch("minint.infra.provisioning.verifier.Verifier.verify") as mock_v,
    ):
        mock_v.return_value = MagicMock(success=True, version="1.0")
        results = asyncio.run(executor.provision(plans))

    assert len(results) == 2
    assert all(r.success for r in results)


def test_log_f12_cli_two_phase_no_cmd_duplication():
    """Calling log_f12_cli(cmd) then log_f12_cli(None, output) does not duplicate $ cmd."""
    emitted = []

    def mock_raw(tag, event, **_kwargs):
        # **_kwargs absorbs optional raw() parameters (e.g. to_tui, is_status) without
        # declaring unused named parameters (avoids Pylance "not accessed" hints).
        emitted.append((tag, event))

    with patch("minint.foundation.diagnostics.raw_log_handler.raw", side_effect=mock_raw):
        raw_log.log_f12_cli("node compile.js", None, stage="POT", tag="pot-cli")
        raw_log.log_f12_cli(None, "compiled successfully", stage="POT", tag="pot-cli")

    assert len(emitted) == 2
    tag1, ev1 = emitted[0]
    tag2, ev2 = emitted[1]

    assert tag1 == "pot-cli"
    assert ev1.stage == "POT"
    assert ev1.msg == "$ node compile.js"

    assert tag2 == "pot-cli"
    assert ev2.stage == "POT"
    assert ev2.msg == "compiled successfully"
