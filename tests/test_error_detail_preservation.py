"""emit_error_standard가 예외 원문을 detail 필드에 보존하는지 검증 (TDD)."""

from minint.foundation.diagnostics.log_emitter_service import emit_error_standard
from minint.foundation.diagnostics.log_event import LogEvent


class TestErrorDetailPreservation:
    """P3-17: 원문 소실 방지 — 진단 가능성의 최하선."""

    def test_emit_error_standard_preserves_raw_exception_in_detail(self):
        """비표준 action(=진짜 예외 원문)은 detail에 그대로 보존돼야 한다."""
        real_error = (
            "ERROR: [youtube] HWQz19cO2JQ: unable to write metadata: "
            "[Errno 22] Invalid argument"
        )
        ev = emit_error_standard("DL", "youtube", "download failed", real_error)

        # TUI용 msg는 정규화된 요약
        assert "download failed" in ev.msg
        # F12용 detail은 원문 전문 보존
        assert ev.detail == real_error, f"원문 보존 실패: {ev.detail!r}"

    def test_emit_error_standard_standard_action_still_works(self):
        """표준 액션 키워드는 정규화돼야 하고 detail은 비워야 한다."""
        ev = emit_error_standard("DL", "youtube", "network error", "retry mirror (1/3)")

        assert "network error" in ev.msg
        # [A10] 액션은 spans로 TUI에만 — msg(F12/파일)에는 없다.
        assert "retry mirror (1/3)" not in ev.msg
        assert "retry mirror (1/3)" in "".join(t for t, _r in ev.spans)
        assert ev.detail == "", "표준 액션이면 detail 비워야 함"

    def test_emit_error_warn_also_preserves_detail(self):
        """emit_error_warn도 동일하게 detail 보존."""
        from minint.foundation.diagnostics.log_emitter_service import emit_error_warn
        real_error = "Permission denied: /path/to/file"
        ev = emit_error_warn("DL", "ffmpeg", "permission denied", real_error)

        assert "permission denied" in ev.msg
        assert ev.detail == real_error

    def test_logevent_has_detail_field(self):
        """LogEvent에 detail 필드가 존재한다 (회귀 방지)."""
        ev = LogEvent(msg="test", detail="original error")
        assert hasattr(ev, "detail")
        assert ev.detail == "original error"