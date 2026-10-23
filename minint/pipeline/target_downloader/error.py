"""target_downloader 실패 판정·에러 분류·워치독 상수 (P-1).

- 에러 마커 SSOT (봇 차단 재시도 vs 터미널 실패)
- 봇 차단 판별 (_is_retryable_bot_error)
- 품질 손실 내부 신호 (_FormatQualityLoss)
- 에러 로그 누적 발행 (_emit_error_log)
- 워치독 하트비트 간격 (_WATCHDOG_HEARTBEAT_INTERVAL)
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from minint.foundation.diagnostics import raw_log_handler as raw_log
from minint.foundation.diagnostics.error_log_handler import (
    ErrorCode,
    classify,
)
from minint.foundation.diagnostics.log_emitter_service import emit_event
from minint.foundation.site_detector import _dl_platform

if TYPE_CHECKING:
    from minint.pipeline.classifier_service import ClassifiedTarget

# ── 봇 차단 재시도 판정 코드 집합 (R5 — 마커 집합 대체) ──────────────
# 재시도 가능: 봇 차단·포맷 없음 (POT 승격·재시도로 복구 가능).
_RETRYABLE_CODES = frozenset({
    ErrorCode.BOT_CHECK,
    ErrorCode.NO_FORMATS,
})
# 터미널: 되돌릴 수 없음 (재시도해도 바뀌지 않는다).
_TERMINAL_CODES = frozenset({
    ErrorCode.UNAVAILABLE,
    ErrorCode.PRIVATE_VIDEO,
    ErrorCode.AGE_RESTRICTED,
})


def _is_retryable_bot_error(err: Exception) -> bool:
    """봇 차단/JS 챌린지 계열인지 판별 — 터미널 에러는 즉시 상위로 탈출.

    [R5] 문자열 마커 집합 폐지 — `classify()` 1회 후 코드 집합으로 판정한다.
    """
    code = classify(str(err), fallback=ErrorCode.DOWNLOAD_FAILED).code
    if code in _TERMINAL_CODES:
        return False
    return code in _RETRYABLE_CODES


# [결함 5 수리] 워치독 하트비트 발행 간격 (초)
_WATCHDOG_HEARTBEAT_INTERVAL = 5.0


class _FormatQualityLoss(Exception):
    """1차 다운로드가 성공했지만 1080p+ 분리 포맷 수급에 실패한 내부 신호.

    봇 차단과 동일하게 Layer 3(POT 서버) 승격 트리거로 취급하되,
    720p tv 클라이언트로의 타협은 없다 (v3.8.0).
    """


def _emit_error_log(ctx, url: str, reason: str, failed_targets: list) -> None:
    """에러 로그 기록만 수행 (즉시 TUI 발행 금지 — finalizer에서 단일 출력).

    raw 버스에도 즉시 발행하지 않고, failed_targets에만 누적한다.
    finalize 단계에서 한 번에 출력한다.

    [DL 경로 ErrorCode 배선] 예외 원문을 log_error.classify로 1회 분류해
    AnalysisError(code, detail)를 저장한다. finalizer는 err.code로만 분기한다.

    [즉시 흡수] 멤버 귀속분은 카드가 멈추지 않게 즉시 FAIL 틱을 낸다 —
    TUI 흡수(조용) + F12 기록. finalizer는 중복 보고를 건너뛴다.
    귀속 불가(epoch 폴백)는 기존대로 finalizer 단일 출력.
    """
    # DL 경로에서는 fallback을 DOWNLOAD_FAILED로 — 분석 계층과 구분
    analyzed = classify(reason, fallback=ErrorCode.DOWNLOAD_FAILED)
    failed_targets.append((url, analyzed))
    try:
        from minint.pipeline.progress_emitter_service import dl_slot

        _slot = dl_slot(ctx)
    except Exception:  # noqa: BLE001 — 슬롯 실패 시 지연 보고만
        return
    if not _slot.startswith("dl_task_"):
        return
    try:
        _ev = emit_event("DL", "FAIL", _dl_platform(url), analyzed.summary(),
                         is_error=True)
        _ev.error_code = analyzed.code.value
    except Exception:  # noqa: BLE001 — 발행 실패 시 지연 보고만
        return
    try:
        _ev.detail = str(reason or "")
    except Exception:  # noqa: BLE001, S110 — detail 실패 무시
        logger.debug("noqa: BLE001, S110 — detail 실패 무시", exc_info=True)
        pass
    raw_log.raw("dl", _ev, to_tui=True, component_id=_slot, is_progress=False)
    try:
        _rep = getattr(ctx, "_reported_failed", None)
        if not isinstance(_rep, set):
            _rep = set()
            ctx._reported_failed = _rep
        if url:
            _rep.add(str(url))
    except Exception:  # noqa: BLE001, S110 — 기록 실패 무시
        logger.debug("noqa: BLE001, S110 — 기록 실패 무시", exc_info=True)
        pass


# 스킵 사유 → TUI 1줄 (원인 + 액션, 화살표·em-dash 금지).
# 라우팅 판정이 아니라 메시지 카탈로그다 (taxonomy와 같은 역할).
_SKIP_TUI = {
    "broadcast ended": "skip (broadcast ended, wait for next broadcast)",
    "age/member gated": "skip (member-only, sign in)",
    "no stream url": "skip (no stream url, retry later)",
    "image-only": "skip (images only, no video)",
}


def _emit_skip_log(ctx, item: ClassifiedTarget, reason: str) -> None:
    """스킵 로그 기록 (to_tui=True — 사용자 알림 필요)."""
    # [브랜드 1회] opener 뒤의 후속줄은 블랭크.
    msg = _SKIP_TUI.get(str(reason or ""), f"skip ({reason})" if reason else "skip")
    _ev = emit_event("DL", "SKIP", _dl_platform(item.url), msg)
    _ev.is_continuation = True
    try:
        from minint.pipeline.progress_emitter_service import dl_slot

        _slot = dl_slot(ctx)
    except Exception:  # noqa: BLE001 — 슬롯 실패 시 무슬롯 발행
        _slot = None
    raw_log.raw(
        "dl",
        _ev,
        to_tui=True,
        component_id=_slot,
        is_progress=False,
    )
