"""라이브 릴레이 — 펄스 틱 발행 + 취소 시 프로세스 사망.

[실측] TUI 0% 동결 + ESC 무반응 + 취소 후 터미널에서 ffmpeg 지속 수신.
원인 2종: (1) bare `proc.kill()` + suppress 조합이 실패를 숨겨 좀비를
남김 → `kill_tree` + 생존 확인 + F12 기록으로 교체. (2) 틱 미발행
의심 — 가짜 프로듀서로 루프→발행을 직접 증명한다.
"""

import sys
import threading

from minint.foundation.speed_window import SpeedWindow
from minint.pipeline.dl_context import DownloadContext


def _ctx(tmp_path, state=None):
    # [주의] state는 복사 없이 그대로 전달 — 복사하면 취소 플래그가
    # 워커에 안 보인다 (§50 스냅샷 함정, 본 테스트가 검증하는 바로 그것).
    return DownloadContext(
        cfg={"download_path": str(tmp_path), "container": "mp4"},
        state=state if state is not None else {"canceled": False, "skip": False},
        current_url="https://www.youtube.com/watch?v=LeggELm-EYc",
        speed_win=SpeedWindow(),
    )


def _producer(total_chunks, chunk_kb=64, sleep_s=0.05):
    prog = (
        "import sys, time; w = sys.stdout.buffer; "
        f"[ (w.write(b'y' * {chunk_kb * 1024}), w.flush(), "
        f"time.sleep({sleep_s})) for _ in range({total_chunks}) ]"
    )
    return [sys.executable, "-c", prog]


def test_relay_emits_pulse_ticks_and_file(monkeypatch, tmp_path):
    """가짜 릴레이 — 바운스 틱 발행 + 파일 기록 무결성."""
    import minint.pipeline.live_recorder_handler as lr

    monkeypatch.setattr(lr, "_LIVE_TICK_INTERVAL", 0.05)
    # 테스트 환경에 ffmpeg 없음 — 리먹스 성공으로 간주 (릴레이 본질과 무관).
    monkeypatch.setattr(lr, "_remux_live_output", lambda ctx, p: p)
    seen = []
    monkeypatch.setattr(
        lr.raw_log, "raw", lambda tag, ev, **k: seen.append((ev, k)))
    ctx = _ctx(tmp_path)
    out = str(tmp_path / "live_temp.ts")
    ok = lr.record_live_stream(ctx, _producer(8), out, log_tag="Fake")
    assert ok is True  # 리먹스 통과(모킹) ⟹ 바이트가 흘렀다 (빈 파일이면 False)
    ticks = [(ev, k) for ev, k in seen
             if k.get("component_id") == "dl_progress"
             and k.get("is_progress")]
    assert ticks, "펄스 틱 0건 — TUI 0% 동결 재현"
    assert any("recording" in (getattr(ev, "msg", "") or "")
               for ev, _ in ticks)


def test_cancel_kills_relay_process(monkeypatch, tmp_path):
    """취소 — 루프 탈출 + 프로세스 사망 + ABORT (좀비 금지)."""
    import minint.pipeline.live_recorder_handler as lr

    monkeypatch.setattr(lr, "_LIVE_TICK_INTERVAL", 0.05)
    seen = []
    monkeypatch.setattr(
        lr.raw_log, "raw", lambda tag, ev, **k: seen.append((ev, k)))
    state = {"canceled": False, "skip": False}
    ctx = _ctx(tmp_path, state)
    out = str(tmp_path / "live_temp.ts")
    # 선행 청크 3개를 먼저 흘려 has_data를 확정한 뒤 취소한다 —
    # 타이밍에 따라 빈 파일 취소(조용한 종료)로 빠지지 않게.
    threading.Timer(1.5, lambda: state.__setitem__("canceled", True)).start()
    ok = lr.record_live_stream(
        ctx, _producer(3, sleep_s=20), out, log_tag="Fake")
    assert ok is False
    proc = getattr(ctx, "_live_proc", None)
    assert proc is not None and proc.poll() is not None, \
        "ffmpeg 좀비 — 취소 후에도 생존"
    assert any(getattr(ev, "status", "") == "ABORT" for ev, _ in seen)


def test_bounce_tick_composes_without_brand():
    """펄스 틱 합성 — 바운스+문구 유지, TAG 블랭크 (브랜드 1회)."""
    import tempfile
    from types import SimpleNamespace

    import minint.pipeline.live_recorder_handler as lr
    from minint.foundation.diagnostics.log_emitter_service import (
        format_log_line_for_event,
        make_bouncing_bar,
    )

    assert "━" in make_bouncing_bar(3)
    fake = SimpleNamespace(cfg={"download_path": tempfile.gettempdir()},
                           current_url="https://youtu.be/x")
    ev = lr._live_tick_event(fake, "f.ts", 1024.0, 3)
    assert ev.is_continuation is True
    line = format_log_line_for_event(ev)
    assert line[:8].strip() == "", repr(line)
    assert "recording" in line, repr(line)


def test_live_abort_freezes_pulse_slot(tmp_path):
    """라이브 취소 — 펄스 슬롯 동결 (pct 바 덮기 금지) + 부분 파일 보존."""
    from types import SimpleNamespace
    from unittest.mock import patch

    import minint.pipeline.live_recorder_handler as lr

    part = tmp_path / "live_temp.ts"
    part.write_bytes(b"y" * 100)
    ctx = SimpleNamespace(
        state={"canceled": True, "skip": False},
        cfg={"download_path": str(tmp_path), "container": "mp4"},
        current_url="https://www.youtube.com/watch?v=x",
        speed_win=SimpleNamespace(speed=lambda: 0.0),
        _live_tick_step=5,
        live_partially_saved=False,
    )
    seen = []
    with (
        patch.object(lr.raw_log, "raw",
                     lambda tag, ev, **k: seen.append((ev, k))),
        patch.object(lr, "_remux_live_output", lambda c, p: None),
    ):
        assert lr.handle_stream_finish(ctx, True, str(part)) is False
    slot = [(ev, k) for ev, k in seen
            if k.get("component_id") == "dl_progress" and k.get("is_progress")]
    assert slot, "펄스 슬롯 동결 없음"
    ev = slot[0][0]
    assert getattr(ev, "status", "") == "ABORT"
    assert "user canceled" in (ev.msg or "")
    # pct 바가 끼면 펄스가 죽는다 — 바운스여야 한다.
    assert getattr(ev, "pct", None) is None, ev.pct
    assert "━" in (ev.msg or ""), ev.msg
    # 부분 파일은 그대로 (삭제·덮기 없음).
    assert part.exists()


def test_remux_never_overwrites_previous(tmp_path, monkeypatch):
    """재녹화 덮어쓰기 방지 — 기존 최종물이 있으면 (1) 접미사."""
    import minint.pipeline.live_recorder_handler as lr
    from minint.foundation.speed_window import SpeedWindow
    from minint.pipeline.dl_context import DownloadContext

    first = tmp_path / "live.mp4"
    first.write_bytes(b"first")
    src = tmp_path / "live_temp.ts"
    src.write_bytes(b"second-src")
    ctx = DownloadContext(
        cfg={"download_path": str(tmp_path), "container": "mp4"},
        state={"canceled": False, "skip": False},
        current_url="https://www.youtube.com/watch?v=x",
        speed_win=SpeedWindow(),
    )
    import shutil

    if shutil.which("ffmpeg") is None:
        # ffmpeg 없으면 경로 배정만 검증 (고유화 로직).
        assert lr._unique_path(str(first)) == str(tmp_path / "live (1).mp4")
        temp = lr.prepare_live_paths(ctx, str(first))[0]
        assert temp == str(tmp_path / "live_temp.ts")
        return
    # 가짜 ffmpeg 성공 — staging에 바이트를 채워 replace까지 통과시킨다.
    from types import SimpleNamespace

    def _fake_run(cmd, **kw):
        with open(cmd[-1], "wb") as f:
            f.write(b"remuxed")
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(lr.subprocess, "run", _fake_run)
    out = lr._remux_live_output(ctx, str(src))
    assert out is not None and out != str(first)
    assert "(1)" in out, out
    assert first.read_bytes() == b"first", "이전 녹화물 덮어씀"


def test_unique_path_assigns_suffix(tmp_path):
    """_unique_path — 존재할 때만 (1)(2) 번호."""
    import minint.pipeline.live_recorder_handler as lr

    p = tmp_path / "a.mp4"
    assert lr._unique_path(str(p)) == str(p)
    p.write_bytes(b"x")
    assert lr._unique_path(str(p)) == str(tmp_path / "a (1).mp4")
    (tmp_path / "a (1).mp4").write_bytes(b"x")
    assert lr._unique_path(str(p)) == str(tmp_path / "a (2).mp4")


def test_canceled_empty_temp_removed(tmp_path):
    """취소 시 0바이트 temp는 인코딩할 게 없으니 조용히 삭제 (고아 방지)."""
    from types import SimpleNamespace
    from unittest.mock import patch

    import minint.pipeline.live_recorder_handler as lr

    empty = tmp_path / "live (1)_temp.ts"
    empty.write_bytes(b"")
    ctx = SimpleNamespace(
        state={"canceled": True, "skip": False},
        cfg={"download_path": str(tmp_path), "container": "mp4"},
        current_url="https://www.youtube.com/watch?v=x",
        speed_win=SimpleNamespace(speed=lambda: 0.0),
        _live_tick_step=5,
        live_partially_saved=False,
    )
    seen = []
    with patch.object(lr.raw_log, "raw",
                       lambda tag, ev, **k: seen.append((ev, k))):
        assert lr.handle_stream_finish(ctx, True, str(empty)) is False
    assert not empty.exists(), "0바이트 고아 잔류"
    assert seen == [], "빈 취소에 줄 없음"
