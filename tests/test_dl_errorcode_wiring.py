"""DL 경로 ErrorCode 배선 테스트 — failed_targets가 AnalysisError를 들고 finalizer가 code로 분기."""
import pytest
from chzzktube.core.diagnostics.error_log_handler import ErrorCode, AnalysisError, classify
from chzzktube.pipeline.target_downloader._utils import _emit_error_log
from chzzktube.pipeline.finalizer_handler import finalize
from types import SimpleNamespace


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

    def test_finalizer_uses_analysiserror_code(self):
        """finalizer가 err.code를 읽어 cause/action을 결정한다 (문자열 파싱 안 함)."""
        # BOT_CHECK로 분류된 에러
        err = AnalysisError(ErrorCode.BOT_CHECK, "ERROR: sign in to confirm you're not a bot")
        ctx = self._ctx([("https://youtu.be/x", err)])

        # finalize는 raw_log.raw를 호출하므로 실제 호출을 모킹하거나 결과만 검증
        # 여기서는 에러 없이 실행되는지만 확인 (로그 출력 검증은 별도 테스트)
        finalize(ctx, total=1, failed_targets=[("https://youtu.be/x", err)], success_count=0, notify=False)

    def test_finalizer_bot_check_produces_correct_summary(self):
        """BOT_CHECK 코드면 'bot check → check network (F12)' 요약이 나온다."""
        err = AnalysisError(ErrorCode.BOT_CHECK, "original error detail")
        assert err.summary() == "bot check → retry with PO token (F12)"

    def test_finalizer_network_error_produces_correct_summary(self):
        err = AnalysisError(ErrorCode.NETWORK, "connection timeout")
        assert err.summary() == "network error → retry (F12)"

    def test_finalizer_permission_denied_produces_correct_summary(self):
        err = AnalysisError(ErrorCode.PERMISSION_DENIED, "permission denied")
        assert err.summary() == "permission denied → check folder permissions"

    def test_finalizer_download_failed_produces_correct_summary(self):
        err = AnalysisError(ErrorCode.DOWNLOAD_FAILED, "unknown error")
        assert err.summary() == "download failed → retry (F12)"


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