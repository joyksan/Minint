"""U-3 PAUSED STATUS — RUN 위장 폐지 계약."""

from minint.foundation.diagnostics.log_emitter_service import (
    emit_dl,
    f12_token,
    format_log_line_for_event,
)
from minint.foundation.diagnostics.log_event import STATUSES


def test_paused_is_standard_status():
    assert "PAUSED" in STATUSES


def test_paused_flows_to_f12_and_tui():
    ev = emit_dl(status="PAUSED", scope="YT", msg="bar · paused")
    assert "PAUSE" in f12_token(ev)  # 5폭 절단 규칙
    line = format_log_line_for_event(ev)
    assert "paused" in line
