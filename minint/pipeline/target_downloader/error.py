"""target_downloader 실패 판정·에러 분류·워치독 상수 (P-1).

- 에러 마커 SSOT (봇 차단 재시도 vs 터미널 실패)
- 봇 차단 판별 (_is_retryable_bot_error)
- 품질 손실 내부 신호 (_FormatQualityLoss)
- 에러 로그 누적 발행 (_emit_error_log)
- 워치독 하트비트 간격 (_WATCHDOG_HEARTBEAT_INTERVAL)
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from minint.core.diagnostics import raw_log_handler as raw_log
from minint.core.diagnostics.error_log_handler import (
    ErrorCode,
    classify,
    classify_bot_block,
)
from minint.core.diagnostics.log_emitter_service import emit_event
from minint.core.site_detector import _dl_platform

if TYPE_CHECKING:
    from minint.pipeline.classifier_service import ClassifiedTarget

# ── 봇 차단 재시도 가능 마커 vs 터미널 에러 판별 (SSOT) ───────────────────────
# [B4] 봇블록 5문구는 `classify_bot_block` 단일 출처로 — 여기 중복 정의 금지.
_RETRYABLE_BOT_MARKERS = frozenset({
    "confirm you're not a bot",
    "not a bot",
    "sign in to confirm",
    "po token",
    "failed to extract any player response",
    "http error 403",
    "only images are available",
})

_TERMINAL_FAIL_MARKERS = frozenset({
    "private video",
    "this video is private",
    "video unavailable",
    "this video is not available",
    "has been removed",
    "account has been terminated",
    "copyright",
    "members-only",
})

# [결함 5 수리] 워치독 하트비트 발행 간격 (초)
_WATCHDOG_HEARTBEAT_INTERVAL = 5.0


class _FormatQualityLoss(Exception):
    """1차 다운로드가 성공했지만 1080p+ 분리 포맷 수급에 실패한 내부 신호.

    봇 차단과 동일하게 Layer 3(POT 서버) 승격 트리거로 취급하되,
    720p tv 클라이언트로의 타협은 없다 (v3.8.0).
    """


def _is_retryable_bot_error(err: Exception) -> bool:
    """봇 차단/JS 챌린지 계열인지 판별 — 터미널 에러는 즉시 상위로 탈출."""
    msg = str(err).lower()
    if any(term in msg for term in _TERMINAL_FAIL_MARKERS):
        return False
    # [B4] 봇블록 5문구는 단일 출처 — 나머지는 여기 마커 집합.
    if classify_bot_block(err):
        return True
    return any(bot in msg for bot in _RETRYABLE_BOT_MARKERS)


def _emit_error_log(ctx, url: str, reason: str, failed_targets: list) -> None:
    """에러 로그 기록만 수행 (즉시 TUI 발행 금지 — finalizer에서 단일 출력).

    raw 버스에도 즉시 발행하지 않고, failed_targets에만 누적한다.
    finalize 단계에서 한 번에 출력한다.

    [DL 경로 ErrorCode 배선] 예외 원문을 log_error.classify로 1회 분류해
    AnalysisError(code, detail)를 저장한다. finalizer는 err.code로만 분기한다.
    """
    # DL 경로에서는 fallback을 DOWNLOAD_FAILED로 — 분석 계층과 구분
    analyzed = classify(reason, fallback=ErrorCode.DOWNLOAD_FAILED)
    failed_targets.append((url, analyzed))


def _emit_skip_log(ctx, item: ClassifiedTarget, reason: str) -> None:
    """스킵 로그 기록 (to_tui=True — 사용자 알림 필요)."""
    raw_log.raw(
        "dl",
        emit_event("DL", "SKIP", _dl_platform(item.url), reason),
        to_tui=True,
    )
