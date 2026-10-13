"""A·B — 스트림 전환 후 음수 속도 / 100% 고착 (2026-10-08 실측).

[실측] 화면기록 2026-10-07 23:18:31, MrBeast 399(2GB)+251(18MB) 자동 다운로드.
카드가 `100% · -178412114.77 B/s`로 100초간 멈춰 있었다.
"""
from types import SimpleNamespace

import pytest

import minint.foundation.diagnostics.raw_log_handler as raw_log
from minint.foundation.speed_window import SpeedWindow
from minint.pipeline.progress_emitter_service import (
    _normalized_pct,
    emit_progress_tick,
)


def _ctx():
    return SimpleNamespace(
        cfg={}, current_file="", _last_pct=0.0, _prev_file=None,
        _prev_bytes=(0.0, 0.0), _done_base=0.0, _last_tick_t=0.0,
        speed_win=SpeedWindow(), is_live_hint=False,
    )


def _tick(ctx, d):
    """틱 1회 발행 → (speed, pct) 튜플."""
    sent = []
    orig = raw_log.raw
    raw_log.raw = lambda tag, ev, **k: sent.append(ev)
    try:
        emit_progress_tick(ctx, dict(d, status="downloading"))
    finally:
        raw_log.raw = orig
    return (sent[-1].speed, sent[-1].pct)


class TestSpeedNeverNegative:
    def test_speed_window_never_returns_negative(self):
        """[A] 표본 바이트가 후퇴하면 음수가 아니라 0이다.

        HLS 재시도·스트림 전환 모두 `downloaded_bytes`를 되돌린다.
        속도는 성질상 음수가 될 수 없다 — 클램프는 표시 정합성의 최후방어.
        """
        sw = SpeedWindow()
        sw.add(2_000_000_000, t=0.0)
        sw.add(18_000_000, t=5.0)
        assert sw.speed() == 0.0

    def test_stream_switch_resets_window(self, monkeypatch):
        """[A] 파일이 바뀌면 속도 윈도우를 비운다 — class docstring의 reset() 호출부."""
        ctx = _ctx()
        clock = iter([1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0,
                      11.0, 12.0, 13.0])
        monkeypatch.setattr(
            "minint.pipeline.progress_emitter_service.time.monotonic",
            lambda: next(clock))
        ctx._last_tick_t = 0.0

        _tick(ctx, {"filename": "a.f399.mp4", "downloaded_bytes": 900_000_000,
                    "total_bytes": 1_000_000_000})
        _tick(ctx, {"filename": "a.f399.mp4", "downloaded_bytes": 950_000_000,
                    "total_bytes": 1_000_000_000})
        # 오디오로 전환 — 누적바이트가 0으로 돌아간다.
        speed, _ = _tick(ctx, {"filename": "a.f251.webm",
                               "downloaded_bytes": 1_000_000,
                               "total_bytes": 18_000_000})
        assert speed == "", (
            f"스트림 전환 직후 속도가 숫자로 나왔다 — 음수 속도의 원천: {speed!r}"
        )
        assert ctx.speed_win.speed() >= 0.0


class TestPctNeverStuckAtHundred:
    def test_unknown_total_never_reports_done(self):
        """[B] 분모 불명일 때 100% 고착 금지 — 2GB가 아직 오는데 '완료'라 하지 않는다.

        실측: 오디오(18MB)가 먼저 100%를 찍고, total이 안 나오는 2GB 비디오
        스트림에서 직전값이 동결되어 100초간 100%를 가리켰다.
        """
        ctx = _ctx()
        ctx._prev_file = "a.f251.webm"
        ctx._last_pct = 100.0
        assert _normalized_pct(ctx, 0.0, 0.0, "a.f399.mp4") < 100.0

    def test_known_total_caps_at_99_midflight(self):
        """[P7 개정] 비행 중 100 확정 금지 — 100은 finished 틱이 찍는다."""
        ctx = _ctx()
        ctx._prev_file = "a.f251.webm"
        ctx._prev_bytes = (18_000_000.0, 18_000_000.0)  # 오디오가 끝난 상태
        assert _normalized_pct(ctx, 1_000_000_000.0, 1_000_000_000.0,
                               "a.f399.mp4") == 99.9

    def test_unknown_total_midstream_does_not_regress(self):
        """분모가 잠깐 사라져도 되돌아가지 않는다 (기존 단조 보장 유지)."""
        ctx = _ctx()
        ctx._prev_file = "a.f399.mp4"
        ctx._last_pct = 42.0
        assert _normalized_pct(ctx, 500.0, 0.0, "a.f399.mp4") == 42.0


@pytest.mark.parametrize("total", [0.0, None])
def test_frozen_pct_never_claims_completion(total):
    ctx = _ctx()
    ctx._last_pct = 100.0
    ctx._prev_file = "x"
    assert _normalized_pct(ctx, 0.0, total, "y") <= 99.9
