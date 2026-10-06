"""DEPS 오류 메시지 — TUI는 1줄 요약, F12는 원문 (P3-6).

[실측 — 2026-09-29 실제 앱 캡처]
    DEPS FAIL YTDL ━━━ · 100% · 7.5M/s · 35.4/35.4 MB ·
      verification failed: verification timeout
    DEPS FAIL NODE ━━━ · 100% · 41.0M/s · 47.6/47.6 MB ·
      install failed: FileNotFoundError: required file missing
      ([Errno 2] No such file or directory: '…/downloads/node')
TUI가 55자를 **3배 넘게** 초과했고, 예외 클래스·errno·절대경로가 그대로
노출됐다. HANDOVER §6.2-6이 정한 `<간결 원인> → <진행/액션>` 형식을
지키지 않았다.

[근본 — DEPS 계층이 log_error를 우회한다]
v3.13.0이 `core/log_error.py`(`ErrorCode` taxonomy · `classify()` ·
`summary()`)를 신설했지만 **분석 계층만** 쓰고 있다:
    grep classify( minint/infra/ minint/workers/
    → analyze_worker.py:447  1건뿐
즉 `ErrorCode.SETUP_FAILED` / `BUILD_FAILED` / `CHECKSUM_MISMATCH`는
**taxonomy에 있는데 DEPS 발행자가 consult하지 않는다.** 원문 예외
문자열이 그대로 TUI에 나간다.

[해법] DEPS 실패도 분류층을 거친다. F12에는 원문, TUI에는 1줄.
판정은 **발행 시점**에 한다 — TUI에 그려진 문자열을 읽지 않는다(§12-48).
"""
import pytest

from minint.core.diagnostics import error_log_handler as log_error
from minint.core.diagnostics.error_log_handler import ErrorCode
from minint.core.diagnostics.log_emitter_service import emit_error_standard
from minint.core.diagnostics.log_event import LogEvent


def _tui_text(msg: str) -> str:
    """발행된 이벤트를 TUI 1줄로 렌더링한다."""
    from minint.core.diagnostics.log_emitter_service import format_log_line

    ev = LogEvent(stage="DEPS", status="FAIL", scope="NODE", msg=msg)
    return format_log_line(
        stage=ev.stage, status=ev.status, scope=ev.scope, msg=ev.msg
    )


class TestDepsTuiStaysShort:
    """TUI는 55자 예산을 지킨다 (§6.2-3)."""

    @pytest.mark.parametrize(
        "raw",
        [
            (
                "install failed: FileNotFoundError: required file missing "
                "([Errno 2] No such file or directory: "
                "'/Users/jskim/Library/Application Support/Minint/downloads/node')"
            ),
            "verification failed: verification timeout",
            "download failed: HTTP Error 503 Service Unavailable",
        ],
    )
    def test_tui_line_within_budget(self, raw):
        line = _tui_text(log_error.summarize(raw, fallback=ErrorCode.SETUP_FAILED))
        # 컬럼 헤더 + 구분 슬롯을 뺀 MSG 구간 기준.
        # [v4.0.0][13] 헤더가 32 → 21자로 줄었으므로 MSG 시작점도 35 → 24로
        # 내려온다. 상수로 계산해 다음 헤더 폭 변경 때 어긋나지 않게 한다.
        from minint.ui.log_console import TUI_COLUMN_GAP, TUI_HEADER_CHARS

        msg_start = TUI_HEADER_CHARS + TUI_COLUMN_GAP
        msg = line[msg_start:] if len(line) > msg_start else line
        assert len(msg) <= 55, f"{len(msg)}자 — 예산 초과: {msg!r}"

    def test_errno_and_path_are_not_exposed(self):
        """예외 클래스·errno·절대경로가 TUI에 나오지 않는다."""
        line = _tui_text(
            log_error.summarize(
                "install failed: FileNotFoundError: required file missing "
                "([Errno 2] No such file or directory: "
                "'/Users/jskim/Library/Application Support/Minint/downloads/node')",
                fallback=ErrorCode.SETUP_FAILED,
            )
        )
        for leak in ("FileNotFoundError", "Errno", "/Users/", "downloads/node"):
            assert leak not in line, f"구체적 예외가 TUI에 노출됐다: {leak!r} in {line!r}"

    def test_full_error_keeps_cause_keyword(self):
        """요약해도 원인은 읽힌다 — 무조건 "error"로 뭉개지지 않는다."""
        line = _tui_text(
            log_error.summarize(
                "verification failed: verification timeout",
                fallback=ErrorCode.SETUP_FAILED,
            )
        )
        assert "timeout" in line.lower(), f"원인이 사라졌다: {line!r}"


class TestDepsErrorClassification:
    """DEPS 실패도 분류 taxonomy을 거친다."""

    def test_checksum_mismatch_is_its_own_code(self):
        """체크섬 불일치는 'setup failed'가 아니라 독립 코드다.

        사용자 액션이 다르다 — setup은 재시도, checksum은 **위조 의심**이다.
        """
        err = log_error.classify(
            "checksum mismatch: expected abc got def", fallback=ErrorCode.SETUP_FAILED
        )
        assert err.code is ErrorCode.CHECKSUM_MISMATCH

    def test_missing_file_maps_to_setup_failed(self):
        err = log_error.classify(
            "install failed: FileNotFoundError: required file missing",
            fallback=ErrorCode.SETUP_FAILED,
        )
        assert err.code is ErrorCode.SETUP_FAILED

    def test_detail_keeps_raw_text_for_f12(self):
        """F12 원문은 보존된다 — 요약으로 원문이 사라지면 안 된다."""
        raw = "install failed: FileNotFoundError: required file missing"
        err = log_error.classify(raw, fallback=ErrorCode.SETUP_FAILED)
        assert "FileNotFoundError" in err.detail, (
            f"F12에 갈 원문이 사라졌다: {err.detail!r}"
        )


class TestDepsEmissionContract:
    """발행 지점이 전용 헬퍼를 거친다."""

    def test_deps_emits_standard_helper_format(self):
        ev = emit_error_standard("DEPS", "NODE", "setup failed", "check logs (F12)")
        # [A10] msg=cause만(F12/파일), action은 spans로 TUI에만.
        assert ev.msg == "setup failed"
        assert "".join(t for t, _r in ev.spans) == "setup failed → check logs (F12)"
        assert "FileNotFoundError" not in ev.msg

    def test_raw_exception_string_is_not_tui_ready(self):
        """[회귀 가드] 원문 예외 문자열은 TUI 규격이 아니다.

        이 테스트는 "이렇게 하지 말 것"을 고정한다. DEPS 발행자가
        `f"install failed: {e}"`를 그대로 TUI에 실으면 여기서 짚어낸
        문제가 그대로 재발한다.
        """
        raw = (
            "install failed: FileNotFoundError: required file missing "
            "([Errno 2] No such file or directory: '/x/downloads/node')"
        )
        assert len(raw) > 55, "전제: 원문은 예산을 넘긴다"
        summarized = log_error.summarize(raw, fallback=ErrorCode.SETUP_FAILED)
        assert len(summarized) <= 55
