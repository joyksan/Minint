"""B4: 봇 마커 단일화 + ChecksumMismatchError 전용 예외."""


def test_bot_block_single_source():
    """양쪽이 같은 단일 함수를 본다 (C-F1/C-F5)."""
    from minint.foundation.diagnostics.error_log_handler import classify_bot_block
    from minint.workers.analyzer import AnalyzeWorker

    assert AnalyzeWorker._is_bot_block("n challenge solving failed") is True
    assert AnalyzeWorker._is_bot_block("ordinary network glitch") is False
    assert classify_bot_block("requested format is not available") is True


def test_retryable_uses_single_source():
    """재시도 판정이 단일 출처 + 터미널 제외를 유지한다."""
    from minint.pipeline.target_downloader.error import _is_retryable_bot_error

    assert _is_retryable_bot_error(Exception("the page needs to be reloaded")) is True
    assert _is_retryable_bot_error(Exception("this video is private")) is False
    assert _is_retryable_bot_error(Exception("random glitch")) is False


def test_retryable_covers_bot_block_markers():
    """단일 출처 5문구가 재시도 판정에 그대로 살아 있다 (동작 계약)."""
    from minint.foundation.diagnostics import error_log_handler as lh
    from minint.pipeline.target_downloader.error import _is_retryable_bot_error

    for m in lh._BOT_BLOCK_MARKERS:
        assert _is_retryable_bot_error(Exception(f"error: {m}")) is True, m


def test_checksum_mismatch_except_chain():
    """문구가 아니라 타입으로 판정한다 (D-F4)."""
    from minint.infra.provisioning.downloader import (
        ChecksumMismatchError,
        _format_network_error,
    )

    exc = ChecksumMismatchError("ffmpeg", "aa", "bb")
    assert isinstance(exc, ValueError), "기존 except ValueError와 호환"
    assert exc.expected == "aa" and exc.computed == "bb"
    assert "retry recommended" in _format_network_error(exc)
    # 일반 ValueError는 타지 않는다
    assert "retry recommended" not in _format_network_error(ValueError("SHA256 mismatch?"))
