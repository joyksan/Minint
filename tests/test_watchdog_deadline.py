"""D2: heartbeat 절대 상한 — trickle 무한 연장 차단."""

from minint.infra.watchdog import LivenessWatchdog


def test_trickle_heartbeat_cannot_extend_past_deadline():
    """0.1초마다 heartbeat해도 deadline에 만료된다."""
    now = [0.0]
    wd = LivenessWatchdog(45.0, 0.0, clock=lambda: now[0], deadline_sec=90.0)
    t = 0.0
    while t < 89.0:
        t += 0.1
        now[0] = t
        wd.heartbeat()
        assert wd.check_timeout() is False, f"{t:.1f}s에 조기 만료"
    now[0] = 90.0
    wd.heartbeat()
    assert wd.check_timeout() is True, "deadline에 heartbeat 무관 만료"


def test_no_deadline_keeps_old_behavior():
    """deadline 없으면 기존 연장 동작 유지."""
    now = [0.0]
    wd = LivenessWatchdog(45.0, 0.0, clock=lambda: now[0])
    for _ in range(200):
        now[0] += 0.1
        wd.heartbeat()
        assert wd.check_timeout() is False
    now[0] += 45.1
    assert wd.check_timeout() is True


def test_reset_rearms_deadline():
    """reset(무장)은 절대 상한도 재무장한다."""
    now = [0.0]
    wd = LivenessWatchdog(45.0, 0.0, clock=lambda: now[0], deadline_sec=90.0)
    now[0] = 80.0
    wd.reset()
    now[0] = 100.0
    wd.heartbeat()
    assert wd.check_timeout() is False, "재무장 후 20초에 만료되면 안 됨"
    now[0] = 170.0
    assert wd.check_timeout() is True
