"""로그 버스 및 F12 버퍼 회귀 테스트 (Qt 의존 없음).

[목적]
- minint.core.raw_log dispatcher가 bounded queue를 유지하고, 포화 시 UI mirror를 드롭하며
  overflow 요약을 한 번만 기록하는지 검증한다.
- F12 전체 로그 버퍼가 deque(maxlen=4096)로 동작해 4,096건을 초과하면
  오래된 이벤트를 제거하는지 검증한다.
"""
from unittest.mock import patch

from minint.foundation.diagnostics import log_history
from minint.foundation.diagnostics import raw_log_handler as raw_log
from minint.foundation.diagnostics.log_event import LogEvent


def test_raw_bus_overflow_is_bounded_and_summarized_once():
    """raw bus: 포화 시 UI mirror를 드롭하고 overflow 요약을 한 번만 기록."""
    dispatcher = raw_log._RawDispatcher()
    try:
        # 소비 스레드를 먼저 정지해 결정적으로 포화시킨다 —
        # dispatcher가 도중에 이벤트를 소비하면 큐가 차지 않는 타이밍 레이스 제거.
        dispatcher.shutdown()
        for index in range(raw_log.MAX_QUEUE):
            assert dispatcher.publish(
                LogEvent(
                    stage="SYS",
                    status="OK",
                    scope="test",
                    msg=f"fill-{index}",
                ),
                False,
            )

        with patch.object(log_history, "log") as history_log:
            assert not dispatcher.publish(
                LogEvent(
                    stage="SYS",
                    status="OK",
                    scope="test",
                    msg="overflow",
                ),
                False,
            )

        assert dispatcher.overflowed is True
        history_log.assert_called_once_with(
            f"[raw-log] {raw_log._HISTORY_SUMMARY}", level="WARN"
        )
    finally:
        dispatcher.shutdown()


def test_full_log_buffer_is_bounded(win):
    """F12 session buffer: 4096건을 초과하면 오래된 이벤트를 제거."""
    from minint.ui.log_mirror import mirror_full_log

    for index in range(4097):
        mirror_full_log(win, f"line-{index}", stamped=True)

    buf = win._full_log_buf
    assert buf.maxlen == 4096
    assert len(buf) == 4096
    assert buf[0] == "line-1"
    assert buf[-1] == "line-4096"


def test_threaded_publish_preserves_per_sender_order():
    """여러 스레드 발행: 각 발행자 내 순서 보존 + 유실 0건 (bounded queue 계약)."""
    import threading

    dispatcher = raw_log._RawDispatcher()
    received = []
    dispatcher.subscribe_full(lambda ev, t=None: received.append(ev.msg))
    n_threads, n_items = 4, 256

    def publish(sender):
        for i in range(n_items):
            dispatcher.publish(
                LogEvent(
                    stage="SYS", status="OK", scope="test",
                    msg=f"{sender}-{i}",
                ),
                False,
            )

    threads = [
        threading.Thread(target=publish, args=(sender,))
        for sender in range(n_threads)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    dispatcher.flush()

    assert len(received) == n_threads * n_items  # 유실 0건
    for sender in range(n_threads):
        seq = [m for m in received if m.startswith(f"{sender}-")]
        assert seq == [f"{sender}-{i}" for i in range(n_items)]  # 발행자 내 순서 보존
