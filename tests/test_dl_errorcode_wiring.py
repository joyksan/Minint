"""DL 경로 ErrorCode 배선 테스트 — failed_targets가 AnalysisError를 들고 finalizer가 code로 분기."""
from types import SimpleNamespace

from minint.foundation.diagnostics.error_log_handler import (
    AnalysisError,
    ErrorCode,
    classify,
)
from minint.pipeline.finalizer_handler import finalize
from minint.pipeline.target_downloader.error import _emit_error_log


class TestDLFailedTargetsUsesAnalysisError:
    """failed_targets가 (url, AnalysisError) 튜플을 저장한다."""

    def test_emit_error_log_stores_analysiserror(self):
        """_emit_error_log가 문자열 대신 AnalysisError를 failed_targets에 넣는다."""
        ctx = SimpleNamespace()
        failed_targets = []
        url = "https://youtu.be/test"

        _emit_error_log(ctx, url, "ERROR: [youtube] sign in to confirm you're not a bot", failed_targets)

        assert len(failed_targets) == 1
        stored_url, stored_err = failed_targets[0]
        assert stored_url == url
        assert isinstance(stored_err, AnalysisError)
        assert stored_err.code == ErrorCode.BOT_CHECK
        assert "sign in to confirm you're not a bot" in stored_err.detail

    def test_emit_error_log_network_error_classified(self):
        """네트워크 에러도 올바르게 분류된다."""
        ctx = SimpleNamespace()
        failed_targets = []
        url = "https://youtu.be/test"

        _emit_error_log(ctx, url, "Connection timed out after 30 seconds", failed_targets)

        _, err = failed_targets[0]
        assert err.code == ErrorCode.NETWORK

    def test_emit_error_log_unknown_fallback(self):
        """알 수 없는 에러는 DOWNLOAD_FAILED로 분류된다."""
        ctx = SimpleNamespace()
        failed_targets = []
        url = "https://youtu.be/test"

        _emit_error_log(ctx, url, "Some completely unknown error message", failed_targets)

        _, err = failed_targets[0]
        # fallback은 DOWNLOAD_FAILED (DL 경로 기본값)
        assert err.code == ErrorCode.DOWNLOAD_FAILED


class TestFinalizerUsesErrorCode:
    """finalizer가 failed_targets의 AnalysisError.code로 분기한다."""

    def _ctx(self, failed_targets, success_count=0):
        return SimpleNamespace(
            state={"canceled": False},
            cfg={"download_path": "/tmp"},
            failed_targets=failed_targets,
            success_count=success_count,
            live_partially_saved=False,
            total_count=len(failed_targets) + success_count,
            current_item=None,
        )

    def test_finalizer_uses_analysiserror_code(self, monkeypatch):
        """finalizer가 err.code를 읽어 cause/action을 결정한다 (문자열 파싱 안 함)."""
        from minint.pipeline import finalizer_handler as fh

        # BOT_CHECK로 분류된 에러
        err = AnalysisError(ErrorCode.BOT_CHECK, "ERROR: sign in to confirm you're not a bot")
        ctx = self._ctx([("https://youtu.be/x", err)])

        seen = []
        monkeypatch.setattr(
            fh.raw_log, "raw", lambda tag, ev, **k: seen.append(ev))

        finalize(ctx, total=1, failed_targets=[("https://youtu.be/x", err)],
                 success_count=0, notify=False)

        fails = [e for e in seen if getattr(e, "status", "") == "FAIL"]
        code_events = [e for e in fails if e.msg == ErrorCode.BOT_CHECK.value]
        assert code_events, (
            "finalizer가 code로 분기하지 않았다 — 문자열 파싱 7-way로 되돌아갔다: "
            f"{[e.msg for e in fails]}"
        )
        assert code_events[0].detail == err.detail, (
            "원문 detail이 F12로 가지 않았다 — cause 정규화가 원인을 삼켰다"
        )

    def test_bot_check_precard_summary_three_part(self):
        """카드 스폰 전 규격 — '<상태>: <원인> - <팁>' 3박자."""
        err = AnalysisError(ErrorCode.BOT_CHECK, "detail")
        assert err.precard_summary() == \
            "ANALYSIS ERROR: bot check - retry shortly (F12)"
        assert err.precard_summary(retrying=True) == \
            "ANALYSIS RETRYING: bot check - starting pot server..."

    def test_finalizer_network_error_produces_correct_summary(self):
        err = AnalysisError(ErrorCode.NETWORK, "connection timeout")
        assert err.summary() == "network error (retry (F12))"

    def test_finalizer_permission_denied_produces_correct_summary(self):
        err = AnalysisError(ErrorCode.PERMISSION_DENIED, "permission denied")
        assert err.summary() == "permission denied (check folder permissions)"

    def test_finalizer_download_failed_produces_correct_summary(self):
        err = AnalysisError(ErrorCode.DOWNLOAD_FAILED, "unknown error")
        assert err.summary() == "download failed (retry (F12))"


class TestFinalizerRejectsRawStrings:
    """B3: str 유입은 계약 위반 — 7-way 분기 삭제 후 fallback이 없다."""

    def _ctx(self):
        return SimpleNamespace(
            state={"canceled": False},
            cfg={"download_path": "/tmp"},
            live_partially_saved=False,
            current_item=None,
        )

    def test_str_target_fails_contract(self):
        """failed_targets에 str이 오면 TypeError (조용히 뭉개지 않는다)."""
        import pytest

        ctx = self._ctx()
        with pytest.raises(TypeError):
            finalize(ctx, total=1,
                     failed_targets=[("https://youtu.be/x", "bot check")],
                     success_count=0, notify=False)

    def test_robot_does_not_become_bot_check(self):
        """`robot`이 옛 `"bot" in s` 분기에 걸리지 않는다 — classify 경유."""
        err = classify("robot arm calibration failed", fallback=ErrorCode.DOWNLOAD_FAILED)
        assert err.code is ErrorCode.DOWNLOAD_FAILED, (
            f"오판: robot → {err.code}"
        )


class TestClassifyDLPathFallback:
    """DL 경로에서 classify 호출 시 fallback=DOWNLOAD_FAILED가 쓰인다."""

    def test_classify_with_dl_fallback(self):
        """알 수 없는 에러는 DL 경로 fallback으로 DOWNLOAD_FAILED가 된다."""
        err = classify("completely unknown error xyz", fallback=ErrorCode.DOWNLOAD_FAILED)
        assert err.code == ErrorCode.DOWNLOAD_FAILED
        assert err.detail == "completely unknown error xyz"

    def test_classify_bot_check_detected(self):
        """봇 체크 문구가 있으면 BOT_CHECK가 된다."""
        err = classify("ERROR: sign in to confirm you're not a bot", fallback=ErrorCode.DOWNLOAD_FAILED)
        assert err.code == ErrorCode.BOT_CHECK


class TestRetryableUsesCodes:
    """R5: 재시도 판정이 코드 집합으로 — 문자열 마커 0건."""

    def test_terminal_is_not_retryable(self):
        from minint.pipeline.target_downloader.error import _is_retryable_bot_error

        for raw in (
            "This video is private",
            "Video unavailable",
            "This video has been removed",
            "Account has been terminated",
            "copyright claim",
            "members-only content",
        ):
            assert _is_retryable_bot_error(Exception(raw)) is False, raw

    def test_bot_is_retryable(self):
        from minint.pipeline.target_downloader.error import _is_retryable_bot_error

        assert _is_retryable_bot_error(
            Exception("sign in to confirm you're not a bot")) is True
        assert _is_retryable_bot_error(Exception("HTTP Error 403")) is True

    def test_403_final_line_names_code_and_action(self):
        """403 최종 줄에는 코드+액션이 들어간다 (태그 버그 연쇄 회귀).

        태그 누락 시절엔 bot 분기 진입 직후 raw()가 TypeError를 내서,
        진짜 403이 `dispatch error: raw() missing...`으로 덮이고
        최종 줄이 generic한 "download failed"가 됐다. 정상 경로에선
        "ANALYSIS ERROR: bot check - retry shortly (F12)"가 나간다.
        """
        from minint.foundation.diagnostics.error_log_handler import (
            ErrorCode,
            classify,
        )
        from minint.pipeline.target_downloader.error import (
            _is_retryable_bot_error,
        )

        err = Exception(
            "ERROR: unable to download video data: HTTP Error 403: Forbidden")
        assert _is_retryable_bot_error(err) is True
        reason = classify(f"download failed: {err}",
                          fallback=ErrorCode.DOWNLOAD_FAILED)
        assert reason.code is ErrorCode.BOT_CHECK
        assert reason.summary() == "bot check (retry shortly (F12))"

    def test_plain_error_is_not_retryable(self):
        from minint.pipeline.target_downloader.error import _is_retryable_bot_error

        assert _is_retryable_bot_error(Exception("random glitch")) is False

def test_watchdog_heartbeat_interval_single_source():
    """하트비트 간격은 config 한 곳에서만 정의된다."""
    from minint.foundation.config import WATCHDOG_HEARTBEAT_INTERVAL
    from minint.pipeline import live_recorder_handler
    from minint.sites import chzzk_downloader

    assert (
        live_recorder_handler._WATCHDOG_HEARTBEAT_INTERVAL
        == chzzk_downloader._WATCHDOG_HEARTBEAT_INTERVAL
        == WATCHDOG_HEARTBEAT_INTERVAL
        == 5.0
    )


def test_no_tagless_raw_calls():
    """`raw(tag, msg)` 첫 인자 누락 금지 — heal 7곳 TypeError 회귀.

    403이 재시도 가능으로 분류돼 heal 로그로 들어갔다가 `raw()`에 tag 없이
    호출돼 TypeError가 났고, 진짜 403이 `dispatch error: raw() missing...`으로
    덮였다. 태그 누락은 호출 시점에 터지므로 패턴으로 막는다.
    """
    import re
    from pathlib import Path

    bad = []
    for f in Path("minint").rglob("*.py"):
        if "__pycache__" in str(f):
            continue
        src = f.read_text(encoding="utf-8")
        for m in re.finditer(r"raw_log\.raw\(\n\s*emit_event\(", src):
            bad.append(f"{f}:{src[:m.start()].count(chr(10)) + 1}")
    assert not bad, f"tag-less raw() calls: {bad}"


class TestPrivateSplit:
    """[T-14] 비공개 단독 코드 — 삭제 뭉뚱그림과 분리."""

    def test_private_vs_deleted(self):
        from minint.foundation.diagnostics.error_log_handler import (
            ErrorCode,
            classify,
        )

        assert classify("ERROR: Private video").code is ErrorCode.PRIVATE_VIDEO
        assert classify("This video is private").code is ErrorCode.PRIVATE_VIDEO
        assert classify("private video unavailable").code is ErrorCode.PRIVATE_VIDEO
        assert classify("Video unavailable").code is ErrorCode.UNAVAILABLE
        assert classify("This video has been removed").code is ErrorCode.UNAVAILABLE

    def test_private_summary_and_guidance(self):
        from minint.foundation.diagnostics.error_log_handler import (
            GUIDANCE_ONLY_CODES,
            ErrorCode,
            classify,
        )

        err = classify("ERROR: Private video")
        assert err.code is ErrorCode.PRIVATE_VIDEO
        assert err.code in GUIDANCE_ONLY_CODES
        assert "private video" in err.summary()
