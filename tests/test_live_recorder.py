
"""minint.pipeline.live_recorder 파이프라인 계약 회귀 테스트.

[배경]
- prepare_live_paths가 모듈 함수로 존재하지 않아 라이브 경로 진입 시
  `_lr.prepare_live_paths` AttributeError가 터지던 결함 방지.
- record_live_stream이 handle_stream_finish를 인스턴스 메서드인 양
  호출하던 착각(worker.handle_stream_finish) 회귀 방지.
- handle_stream_finish 내부의 worker.log_success_info 오호출(DownloadContext에
  없는 메서드) → minint.pipeline.progress_emitter 모듈 함수 계약 회귀 방지.
"""
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import Mock

from minint.foundation.speed_window import SpeedWindow
from minint.infra.provisioning.orchestrator import DependencyOrchestrator
from minint.pipeline import live_recorder_handler as live_recorder
from minint.pipeline.dl_context import DownloadContext


def test_prepare_live_paths_derives_temp_and_thumb():
    temp_ts, thumb, out_file = live_recorder.prepare_live_paths(
        None, "/dl/video.mp4", "http://example.com/thumb.jpg"
    )
    assert temp_ts == "/dl/video_temp.ts"
    assert thumb == "/dl/video_temp_thumb.jpg"
    assert out_file == "/dl/video.mp4"


def test_prepare_live_paths_without_thumb():
    temp_ts, thumb, _ = live_recorder.prepare_live_paths(None, "/dl/live.mkv", None)
    assert temp_ts == "/dl/live_temp.ts"
    assert thumb is None


def test_stream_finish_is_module_function():
    """handle_stream_finish는 모듈 함수이며 callable임을 검증한다."""
    assert callable(live_recorder.handle_stream_finish)
    assert callable(live_recorder.prepare_live_paths)


def test_no_self_import_alias():
    """live_recorder 모듈 네임스페이스에 _lr 자기참조 별칭이 없음을 검증."""
    assert not hasattr(live_recorder, "_lr")


def test_stream_finish_uses_module_log_success_info(monkeypatch, tmp_path):
    """완료 시 progress_emitter의 log_success_info가 런타임에 호출되는지 검증."""
    source = tmp_path / "live_temp.ts"
    source.write_bytes(b"stream_data")
    final_out = tmp_path / "live.ts"
    final_out.write_bytes(b"final_data")

    ctx = DownloadContext(
        cfg={"download_path": str(tmp_path), "container": "ts"},
        current_url="https://chzzk.naver.com/live/123",
        speed_win=SpeedWindow(),
    )
    called_with = []
    monkeypatch.setattr(live_recorder, "_remux_live_output", lambda c, tf: str(final_out))
    monkeypatch.setattr(
        live_recorder,
        "log_success_info",
        lambda c, path: called_with.append((c, path)),
    )
    monkeypatch.setattr(live_recorder, "raw_log", Mock())

    ok = live_recorder.handle_stream_finish(ctx, True, str(source))
    assert ok is True
    assert len(called_with) == 1
    assert called_with[0][0] is ctx
    assert called_with[0][1] == str(final_out)


def test_record_live_stream_writes_stdout_to_out_file(monkeypatch, tmp_path):
    """FFmpeg stdout 릴레이 경로에서 Python만 최종 파일을 기록한다."""
    proc = Mock()
    proc.stdout = BytesIO(b"abcdef")
    proc.stderr = BytesIO(b"frame= 1\n")
    proc.poll.return_value = None
    proc.wait.return_value = 0

    finish = Mock(return_value=True)
    monkeypatch.setattr(live_recorder.subprocess, "Popen", Mock(return_value=proc))
    monkeypatch.setattr(live_recorder, "handle_stream_finish", finish)
    monkeypatch.setattr(live_recorder, "raw_log", Mock())

    out_file = tmp_path / "live.ts"
    ctx = DownloadContext(
        cfg={"download_path": str(tmp_path), "container": "mp4"},
        current_url="https://youtu.be/abcDEFghijk",
        speed_win=SpeedWindow(),
    )

    ok = live_recorder.record_live_stream(ctx, ["ffmpeg"], str(out_file))

    assert ok is True
    assert out_file.read_bytes() == b"abcdef"
    assert ctx.speed_win._last_total == 6
    proc.wait.assert_called_once()
    proc.kill.assert_not_called()
    finish.assert_called_once_with(ctx, True, str(out_file), 0)


def test_spawn_dependency_fault_repairs_and_retries_once(monkeypatch, tmp_path):
    proc = Mock()
    proc.stdout = BytesIO(b"recovered")
    proc.stderr = BytesIO(b"")
    proc.poll.return_value = None
    proc.wait.return_value = 0
    calls = 0

    def spawn(*_args, **_kwargs):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise OSError(8, "Exec format error")
        return proc

    monkeypatch.setattr(live_recorder.subprocess, "Popen", spawn)
    monkeypatch.setattr(
        "minint.infra.provisioning.bridge.provision_all_sync",
        lambda *args, **kwargs: [SimpleNamespace(success=True)],
    )
    monkeypatch.setattr(live_recorder, "handle_stream_finish", Mock(return_value=True))

    ctx = DownloadContext(
        cfg={"download_path": str(tmp_path)},
        speed_win=SpeedWindow(),
        dependency_orchestrator=DependencyOrchestrator(),
    )
    out_file = tmp_path / "live.ts"

    assert live_recorder.record_live_stream(ctx, ["ffmpeg"], str(out_file)) is True
    assert calls == 2


def test_record_live_stream_propagates_nonzero_exit(monkeypatch, tmp_path):
    """비정상 종료 코드는 FAIL 로그와 finish로 전달된다 (성공 위장 금지)."""
    proc = Mock()
    proc.stdout = BytesIO(b"x")
    proc.stderr = BytesIO(b"")
    proc.poll.return_value = None
    proc.wait.return_value = 255

    finish = Mock(wraps=live_recorder.handle_stream_finish)
    raw = Mock()
    monkeypatch.setattr(live_recorder.subprocess, "Popen", Mock(return_value=proc))
    monkeypatch.setattr(live_recorder, "handle_stream_finish", finish)
    monkeypatch.setattr(live_recorder, "raw_log", raw)

    ctx = DownloadContext(
        cfg={"download_path": str(tmp_path), "container": "mp4"},
        current_url="https://youtu.be/abcDEFghijk",
        speed_win=SpeedWindow(),
    )

    ok = live_recorder.record_live_stream(ctx, ["ffmpeg"], str(tmp_path / "live.ts"))

    assert ok is False
    assert finish.call_args.args[-1] == 255
    fail_events = [
        call.args[1]
        for call in raw.raw.call_args_list
        if len(call.args) > 1 and getattr(call.args[1], "status", "") == "FAIL"
    ]
    assert fail_events, raw.raw.call_args_list


def test_remux_failure_preserves_temporary_recording(monkeypatch, tmp_path):
    source = tmp_path / "live_temp.ts"
    source.write_bytes(b"recorded")
    ctx = DownloadContext(cfg={"container": "mp4"})
    monkeypatch.setattr(live_recorder.subprocess, "run", Mock(side_effect=OSError("ffmpeg failed")))
    monkeypatch.setattr(live_recorder, "raw_log", Mock())

    assert live_recorder.handle_stream_finish(ctx, True, str(source)) is False
    assert source.read_bytes() == b"recorded"


def test_cancel_preserves_temporary_recording(monkeypatch, tmp_path):
    source = tmp_path / "live_temp.ts"
    source.write_bytes(b"partial")
    ctx = DownloadContext(cfg={}, state={"canceled": True})
    monkeypatch.setattr(live_recorder, "raw_log", Mock())

    assert live_recorder.handle_stream_finish(ctx, True, str(source), -9) is False
    assert source.read_bytes() == b"partial"
    assert ctx.live_partially_saved is True


def test_empty_recording_is_not_success(monkeypatch, tmp_path):
    source = tmp_path / "live_temp.ts"
    source.touch()
    ctx = DownloadContext(cfg={})
    remux = Mock()
    monkeypatch.setattr(live_recorder, "_remux_live_output", remux)
    monkeypatch.setattr(live_recorder, "raw_log", Mock())

    assert live_recorder.handle_stream_finish(ctx, True, str(source)) is False
    remux.assert_not_called()

def test_real_ffmpeg_relay_and_remux(tmp_path):
    """네트워크 없이 실제 stdout → TS → MP4/MKV 컨테이너를 검사한다."""
    import json
    import shutil
    import subprocess

    import pytest

    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        pytest.skip("ffmpeg and ffprobe are required for integration test")
    for container in ("mp4", "mkv"):
        source = tmp_path / f"{container}_temp.ts"
        output = tmp_path / f"{container}.{container}"
        ctx = DownloadContext(cfg={"container": container}, speed_win=SpeedWindow())
        cmd = [ffmpeg, "-v", "error", "-f", "lavfi", "-i", "sine=frequency=440",
               "-t", "0.2", "-c:a", "aac", "-f", "mpegts", "pipe:1"]

        assert live_recorder.record_live_stream(ctx, cmd, str(source), "FFmpeg") is True
        assert not source.exists()
        assert output.stat().st_size > 0
        probe = subprocess.run(
            [ffprobe, "-v", "error", "-show_format", "-of", "json", str(output)],
            capture_output=True, text=True, check=True, timeout=5,
        )
        name = json.loads(probe.stdout)["format"]["format_name"]
        assert ("mp4" if container == "mp4" else "matroska") in name


def test_record_live_stream_nonblocking_read(monkeypatch, tmp_path):
    """FFmpeg stdout 읽기가 논블로킹 타임아웃으로 동작하여 취소 체크가 가능해야 한다."""
    import time
    from io import BytesIO
    from unittest.mock import Mock

    # 천천히 데이터를 내보내는 가짜 프로세스 (블로킹 시뮬레이션)
    class SlowStdout:
        def __init__(self, data_chunks, delay=0.5):
            self.data_chunks = data_chunks
            self.delay = delay
            self.idx = 0
            
        def read(self, n):
            if self.idx >= len(self.data_chunks):
                return b""
            # 실제 읽기 시 지연 시뮬레이션
            time.sleep(self.delay)
            chunk = self.data_chunks[self.idx]
            self.idx += 1
            return chunk

    proc = Mock()
    proc.stdout = SlowStdout([b"chunk1", b"chunk2"], delay=0.005)
    proc.stderr = BytesIO(b"frame= 1\n")
    proc.poll.return_value = None
    proc.wait.return_value = 0

    finish = Mock(return_value=True)
    monkeypatch.setattr(live_recorder.subprocess, "Popen", Mock(return_value=proc))
    monkeypatch.setattr(live_recorder, "handle_stream_finish", finish)
    monkeypatch.setattr(live_recorder, "raw_log", Mock())

    out_file = tmp_path / "live.ts"
    ctx = DownloadContext(
        cfg={"download_path": str(tmp_path), "container": "mp4"},
        current_url="https://youtu.be/abcDEFghijk",
        speed_win=SpeedWindow(),
    )

    # 취소 신호 없이 정상 완료
    ok = live_recorder.record_live_stream(ctx, ["ffmpeg"], str(out_file))
    
    assert ok is True
    assert out_file.read_bytes() == b"chunk1chunk2"
    finish.assert_called_once_with(ctx, True, str(out_file), 0)


def test_watchdog_heartbeat_throttles_and_returns_clock(monkeypatch):
    """하트비트는 간격을 지키고, 다음 호출에 넘길 기준 시각을 반환한다."""
    beats = []
    ctx = SimpleNamespace(
        _download_watchdog=SimpleNamespace(heartbeat=lambda: beats.append(1))
    )
    monkeypatch.setattr(live_recorder, "_WATCHDOG_HEARTBEAT_INTERVAL", 1.0)
    clock = iter([10.0, 10.5, 11.1])
    monkeypatch.setattr(live_recorder.time, "monotonic", lambda: next(clock))

    first = live_recorder._try_watchdog_heartbeat(ctx, 0.0)
    second = live_recorder._try_watchdog_heartbeat(ctx, first)
    third = live_recorder._try_watchdog_heartbeat(ctx, second)

    assert len(beats) == 2
    assert (first, second, third) == (10.0, 10.0, 11.1)


def test_record_live_stream_feeds_heartbeat_clock_back(monkeypatch, tmp_path):
    """릴레이 루프는 하트비트 반환값을 다음 기준 시각으로 되먹인다."""
    import queue

    proc = Mock()
    proc.stdout = BytesIO(b"")
    proc.stderr = BytesIO(b"")
    proc.poll.return_value = None
    proc.wait.return_value = 0

    monkeypatch.setattr(live_recorder.subprocess, "Popen", Mock(return_value=proc))
    monkeypatch.setattr(live_recorder, "handle_stream_finish", Mock(return_value=True))
    monkeypatch.setattr(live_recorder, "raw_log", Mock())

    seen = []

    def fake_heartbeat(ctx, last):
        seen.append(last)
        return 42.0

    monkeypatch.setattr(live_recorder, "_try_watchdog_heartbeat", fake_heartbeat)

    timeouts = {"left": 2}

    class _LocalQueue(queue.Queue):
        """이 테스트가 만든 큐만 가로챈다 — 전역 Queue.get 패치는 raw-log 스레드를 죽인다."""

        def get(self, timeout=None):
            if timeouts["left"]:
                timeouts["left"] -= 1
                raise queue.Empty
            return b""

    monkeypatch.setattr(live_recorder.queue, "Queue", _LocalQueue)

    ctx = DownloadContext(
        cfg={"download_path": str(tmp_path)},
        speed_win=SpeedWindow(),
    )
    live_recorder.record_live_stream(ctx, ["ffmpeg"], str(tmp_path / "live.ts"))

    assert seen == [0.0, 42.0]


def test_record_live_stream_cancel_during_read(monkeypatch, tmp_path):
    """읽기 도중 취소 신호가 오면 즉시 프로세스를 죽이고 빠져나와야 한다."""
    import time
    from io import BytesIO
    from unittest.mock import Mock

    # 무한히 블로킹하는 것처럼 보이는 stdout (하지만 논블로킹이면 타임아웃으로 빠져나옴)
    class BlockingStdout:
        def __init__(self, ctx):
            self.ctx = ctx
            self.read_count = 0
            
        def read(self, n):
            self.read_count += 1
            if self.read_count == 1:
                return b"first"
            # 두 번째 읽기부터는 블로킹 시뮬레이션
            time.sleep(0.005)
            # 첫 청크 이후 취소 신호를 켜 메인 루프가 kill로 빠져나오는지 검증
            self.ctx.state["canceled"] = True
            if self.read_count > 3:
                return b""
            return b"data"

    out_file = tmp_path / "live.ts"
    ctx = DownloadContext(
        cfg={"download_path": str(tmp_path), "container": "mp4"},
        current_url="https://youtu.be/abcDEFghijk",
        speed_win=SpeedWindow(),
        state={"canceled": False},
    )

    proc = Mock()
    proc.stdout = BlockingStdout(ctx)
    proc.stderr = BytesIO(b"frame= 1\n")
    proc.poll.return_value = None
    proc.wait.return_value = 0

    finish = Mock(wraps=live_recorder.handle_stream_finish)
    monkeypatch.setattr(live_recorder.subprocess, "Popen", Mock(return_value=proc))
    monkeypatch.setattr(live_recorder, "handle_stream_finish", finish)
    monkeypatch.setattr(live_recorder, "raw_log", Mock())

    ok = live_recorder.record_live_stream(ctx, ["ffmpeg"], str(out_file))

    # 취소되었으므로 False 반환 또는 부분 저장
    assert ok is False or ctx.live_partially_saved is True
    # kill이 호출되었어야 함
    proc.kill.assert_called()


def test_live_tick_carries_bounce_bar_not_percent():
    """분모 없는 라이브 진행은 바운스 바 + 속도 + recording 상태이다 (제목/파일명 중복 없음, % 없음)."""
    from minint.foundation.diagnostics.log_emitter_service import (
        format_log_line_for_event,
    )
    from minint.pipeline import live_recorder_handler as live_recorder

    ctx = SimpleNamespace(cfg={})
    evt = live_recorder._live_tick_event(ctx, "live.ts", 1024.0, 3)
    assert "━" in evt.msg and "─" in evt.msg
    assert "recording" in evt.msg
    # 단일 라이브 녹화에서 제목/파일명 중복 방지
    assert "live.ts" not in evt.msg
    assert evt.pct is None and evt.bar_frac is None
    # 속도 좌우 중복 방지: evt.speed는 빈 문자열로 일원화
    assert evt.speed == ""
    # TUI 컬럼 라인 포맷 결과에서 속도가 중복되지 않고 선두 게이지 뒤에 1회만 나오는지 검증
    line = format_log_line_for_event(evt)
    assert line.count("1.0K/s") == 1
    # 순서: <BOUNCE_GAUGE> · <SPEED> · recording
    gauge_idx = line.find("─")
    speed_idx = line.find("1.0K/s")
    rec_idx = line.find("recording")
    assert 0 <= gauge_idx < speed_idx < rec_idx


def test_live_tick_updates_slot_and_skips_f12(monkeypatch, tmp_path):
    """틱은 DL 슬롯 제자리 갱신 + F12 제외 — 줄이 늘지 않는다."""
    from io import BytesIO
    from unittest.mock import Mock

    from minint.foundation.speed_window import SpeedWindow
    from minint.pipeline import live_recorder_handler as live_recorder
    from minint.pipeline.dl_context import DownloadContext
    from minint.pipeline.progress_emitter_service import _DL_PROGRESS_ID

    proc = Mock()
    proc.stdout = BytesIO(b"y" * 300000)
    proc.stderr = BytesIO(b"")
    proc.poll.return_value = None
    proc.wait.return_value = 0
    monkeypatch.setattr(live_recorder.subprocess, "Popen", Mock(return_value=proc))
    monkeypatch.setattr(live_recorder, "handle_stream_finish", Mock(return_value=True))

    sent = []
    monkeypatch.setattr(
        live_recorder.raw_log, "raw", lambda *a, **k: sent.append((a, k)))
    # 시간을 점프시켜 틱을 강제한다.
    ticks = {"t": 1000.0}

    def _jump():
        ticks["t"] += 2.0
        return ticks["t"]

    monkeypatch.setattr(live_recorder.time, "monotonic", _jump)

    ctx = DownloadContext(
        cfg={"download_path": str(tmp_path), "container": "mp4"},
        current_url="https://chzzk.naver.com/live/abc",
        speed_win=SpeedWindow(),
    )
    out_file = tmp_path / "live.ts"
    assert live_recorder.record_live_stream(ctx, ["ffmpeg"], str(out_file)) is True

    dl_ticks = [k for (a, k) in sent if k.get("component_id") == _DL_PROGRESS_ID]
    assert dl_ticks, "DL 진행 틱이 없다"
    assert all(kw.get("is_progress") is True for kw in dl_ticks)
    assert all(kw.get("to_tui") is True for kw in dl_ticks)
    dl_msgs = [a[1].msg for (a, k) in sent if k.get("component_id") == _DL_PROGRESS_ID]
    assert all("━" in m and "recording" in m for m in dl_msgs)


def test_ffmpeg_routine_lines_dropped_from_bus():
    """frame=/Opening/MOOV는 펄스가 대신 말하므로 버스 제외."""
    from minint.pipeline import live_recorder_handler as live_recorder

    assert live_recorder._ffmpeg_stderr_kept("frame= 120 fps=119 q=-1.0") is False
    assert live_recorder._ffmpeg_stderr_kept(
        "[https @ 0x1] Opening 'https://x/y.m4v' for reading") is False
    assert live_recorder._ffmpeg_stderr_kept(
        "[mov @ 0x1] Found duplicated MOOV Atom. Skipped it") is False
    assert live_recorder._ffmpeg_stderr_kept(
        "[hls @ 0x1] Failed to open segment 3 of playlist 0") is True
    assert live_recorder._ffmpeg_stderr_kept("Press [q] to stop") is True


def test_cancel_remuxes_partial_to_container(monkeypatch, tmp_path):
    """취소분도 mp4로 — temp.ts 잔재 없이, 반환은 여전히 False(취소)."""
    import shutil
    from unittest.mock import Mock

    from minint.pipeline import live_recorder_handler as live_recorder
    from minint.pipeline.dl_context import DownloadContext

    def _fake_run(cmd, **kw):
        shutil.copy(cmd[cmd.index("-i") + 1], cmd[-1])
        return Mock(returncode=0)

    monkeypatch.setattr(live_recorder.subprocess, "run", _fake_run)
    monkeypatch.setattr(live_recorder, "raw_log", Mock())

    temp = tmp_path / "live_temp.ts"
    temp.write_bytes(b"0" * 4096)
    ctx = DownloadContext(
        cfg={"download_path": str(tmp_path), "container": "mp4"},
        current_url="https://chzzk.naver.com/live/abc",
    )
    ctx.state["canceled"] = True
    assert live_recorder.handle_stream_finish(
        ctx, True, str(temp), 0) is False
    assert ctx.live_partially_saved is True
    assert (tmp_path / "live.mp4").is_file()
    assert not temp.exists()


def test_prepare_live_paths_collision_numbering(tmp_path):
    """이전 부분 녹화물(mp4)이 존재할 때 (1), (2) 접미사로 덮어쓰기 방지."""
    from minint.pipeline import live_recorder_handler as live_recorder
    from minint.pipeline.dl_context import DownloadContext

    ctx = DownloadContext(
        cfg={"download_path": str(tmp_path), "container": "mp4"},
        current_url="https://chzzk.naver.com/live/abc",
    )
    target = tmp_path / "broadcast.mp4"

    # 1. 파일이 없을 때: 기본 경로
    temp_ts, _thumb, out_file = live_recorder.prepare_live_paths(ctx, str(target))
    assert out_file == str(tmp_path / "broadcast.mp4")
    assert temp_ts == str(tmp_path / "broadcast_temp.ts")

    # 2. broadcast.mp4 가 이미 디스크에 존재할 때: (1) 접미사
    target.write_bytes(b"previous_recording_part1")
    temp_ts1, _, out_file1 = live_recorder.prepare_live_paths(ctx, str(target))
    assert out_file1 == str(tmp_path / "broadcast (1).mp4")
    assert temp_ts1 == str(tmp_path / "broadcast (1)_temp.ts")

    # 3. broadcast (1).mp4 도 이미 존재할 때: (2) 접미사
    (tmp_path / "broadcast (1).mp4").write_bytes(b"previous_recording_part2")
    temp_ts2, _, out_file2 = live_recorder.prepare_live_paths(ctx, str(target))
    assert out_file2 == str(tmp_path / "broadcast (2).mp4")
    assert temp_ts2 == str(tmp_path / "broadcast (2)_temp.ts")


def test_live_abort_event_preserves_bounce_bar_and_clean_msg():
    """라이브 취소 시 pulse bar를 살리고 msg에 'user canceled'만 배치."""
    from types import SimpleNamespace

    from minint.pipeline import live_recorder_handler as live_recorder

    ctx = SimpleNamespace(cfg={}, _live_tick_step=5)
    evt = live_recorder._live_abort_event(ctx, rate=1500000.0)

    assert "━" in evt.msg and "─" in evt.msg
    assert evt.msg.endswith("· user canceled")
    assert evt.speed == ""
    assert evt.is_error is True
    assert evt.status == "ABORT"


def test_record_live_stream_resets_tick_step_on_start(monkeypatch, tmp_path):
    """라이브 녹화 시작/재개 시 펄스바 step이 0으로 리셋."""
    from io import BytesIO
    from unittest.mock import Mock

    from minint.pipeline import live_recorder_handler as live_recorder
    from minint.pipeline.dl_context import DownloadContext

    proc = Mock()
    proc.stdout = BytesIO(b"")
    proc.stderr = BytesIO(b"")
    proc.poll.return_value = 0
    proc.wait.return_value = 0
    monkeypatch.setattr(live_recorder.subprocess, "Popen", Mock(return_value=proc))
    monkeypatch.setattr(live_recorder, "handle_stream_finish", Mock(return_value=True))

    from minint.foundation.speed_window import SpeedWindow

    ctx = DownloadContext(
        cfg={"download_path": str(tmp_path), "container": "mp4"},
        current_url="https://chzzk.naver.com/live/abc",
        speed_win=SpeedWindow(),
    )
    ctx._live_tick_step = 15  # 이전 틱 스텝이 남아있던 상태
    out_file = tmp_path / "test.ts"
    live_recorder.record_live_stream(ctx, ["ffmpeg"], str(out_file))

    assert ctx._live_tick_step == 0


def test_format_live_session_summary():
    """사용자 확정 라이브 세션 결론 라인 규격 검증 (안 3)."""
    from minint.pipeline.finalizer_handler import format_live_session_summary

    # 1. 완주 (무중단)
    assert (
        format_live_session_summary(is_end_stream=True, success=1)
        == "end live stream (success: 1)"
    )
    # 2. 방송 종료인데 실패
    assert (
        format_live_session_summary(is_end_stream=True, fail=1)
        == "end live stream (fail: 1)"
    )
    # 3. 유저 중단 1회
    assert (
        format_live_session_summary(is_end_stream=False, partial_saved=1)
        == "done (partial saved: 1)"
    )
    # 4. 재개 후 다시 중단 (2회)
    assert (
        format_live_session_summary(is_end_stream=False, partial_saved=2)
        == "done (partial saved: 2)"
    )
    # 5. 재개 후 중단인데 실패 섞임
    assert (
        format_live_session_summary(is_end_stream=False, partial_saved=2, fail=1)
        == "done (partial saved: 2 fail: 1)"
    )
    # 6. 중단(3회) 후 재개하여 방송 종료까지 녹화
    assert (
        format_live_session_summary(is_end_stream=True, partial_saved=3, fail=1)
        == "end live stream (partial saved: 3 fail: 1)"
    )


def test_handle_stream_finish_tracks_session_stats(tmp_path, monkeypatch):
    """handle_stream_finish가 ctx.live_session_stats 딕셔너리를 정상 갱신하는지 검증."""
    import minint.pipeline.live_recorder_handler as live_recorder

    stats = {"partial_saved": 0, "fail": 0, "success": 0}
    ctx = DownloadContext(
        cfg={"download_path": str(tmp_path), "container": "mp4"},
        state={"canceled": True},
        live_session_stats=stats,
    )
    ts = tmp_path / "test_temp.ts"
    ts.write_bytes(b"data")
    monkeypatch.setattr(live_recorder, "_remux_live_output", lambda c, t: str(tmp_path / "test.mp4"))

    # 취소 + 부분 데이터 존재 -> partial_saved 1 증가
    live_recorder.handle_stream_finish(ctx, is_live=True, temp_file=str(ts))
    assert stats["partial_saved"] == 1

    # 실패 (데이터 없음) -> fail 1 증가
    empty_ts = tmp_path / "empty_temp.ts"
    ctx.state["canceled"] = False
    live_recorder.handle_stream_finish(ctx, is_live=True, temp_file=str(empty_ts))
    assert stats["fail"] == 1

    # 성공 (완주) -> success 1 증가
    valid_ts = tmp_path / "valid_temp.ts"
    valid_ts.write_bytes(b"stream_bytes")
    target_mp4 = tmp_path / "valid.mp4"
    target_mp4.write_bytes(b"mp4_bytes")
    monkeypatch.setattr(live_recorder, "_remux_live_output", lambda c, t: str(target_mp4))
    live_recorder.handle_stream_finish(ctx, is_live=True, temp_file=str(valid_ts))
    assert stats["success"] == 1


def test_format_live_in_progress_msg():
    """라이브 진행 슬롯 메시지 조판 검증 (중복 단어 배제 + 세션 통계 투영)."""
    from minint.pipeline.finalizer_handler import format_live_in_progress_msg

    # 1. 초기 상태 (통계 없음)
    assert format_live_in_progress_msg(None, is_restarting=False) == "recording"
    assert format_live_in_progress_msg({}, is_restarting=True) == "recording"
    assert format_live_in_progress_msg({"partial_saved": 0, "fail": 0}, is_restarting=True) == "recording"

    # 2. 부분저장 1회 후 재시작 시드
    assert (
        format_live_in_progress_msg({"partial_saved": 1, "fail": 0}, is_restarting=True)
        == "restarting... (partial saved: 1)"
    )

    # 3. 네트워크 수신 시작 후
    assert (
        format_live_in_progress_msg({"partial_saved": 1, "fail": 0}, is_restarting=False)
        == "recording (partial saved: 1)"
    )

    # 4. 실패 섞인 복합 상태
    complex_stats = {"partial_saved": 2, "fail": 1}
    assert (
        format_live_in_progress_msg(complex_stats, is_restarting=True)
        == "restarting... (partial saved: 2 fail: 1)"
    )
    assert (
        format_live_in_progress_msg(complex_stats, is_restarting=False)
        == "recording (partial saved: 2 fail: 1)"
    )


def test_record_live_stream_updates_conclusion_on_first_chunk(tmp_path, monkeypatch):
    """실제 청크 도착 시 결론 슬롯이 recording (partial saved: N)으로 갱신되는지 검증."""
    from io import BytesIO
    from unittest.mock import Mock

    import minint.pipeline.live_recorder_handler as live_recorder
    from minint.foundation.speed_window import SpeedWindow
    from minint.pipeline.finalizer_handler import _BATCH_RESULT_ID

    proc = Mock()
    # 첫 호출 시 데이터 반환, 두 번째 호출 시 EOF
    chunks = [b"stream_chunk_data", b""]
    proc.stdout.read1 = lambda n: chunks.pop(0) if chunks else b""
    proc.stderr = BytesIO(b"")
    proc.poll.return_value = 0
    proc.wait.return_value = 0
    monkeypatch.setattr(live_recorder.subprocess, "Popen", Mock(return_value=proc))
    monkeypatch.setattr(live_recorder, "handle_stream_finish", Mock(return_value=True))

    seen = []
    monkeypatch.setattr(live_recorder.raw_log, "raw", lambda tag, ev, **k: seen.append((ev, k)))

    ctx = DownloadContext(
        cfg={"download_path": str(tmp_path), "container": "mp4"},
        current_url="https://www.youtube.com/watch?v=live123",
        speed_win=SpeedWindow(),
        live_session_stats={"partial_saved": 1, "fail": 0},
    )
    out_file = tmp_path / "test.ts"
    live_recorder.record_live_stream(ctx, ["ffmpeg"], str(out_file))

    # _BATCH_RESULT_ID 컴포넌트로 발행된 이벤트 검증
    batch_evts = [
        ev for ev, k in seen
        if k.get("component_id") == _BATCH_RESULT_ID and k.get("is_progress")
    ]
    assert batch_evts, "첫 청크 도착 시 결론 슬롯 갱신 이벤트 없음"
    assert "recording (partial saved: 1)" in batch_evts[0].msg

