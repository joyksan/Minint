"""finalizer.py - DownloadWorker의 _finalize 분할 — TUI 컬럼 포맷.

── Worker Contract ──────────────────────────────────────────────
본 모듈의 함수들이 요구하는 worker 객체의 인터페이스:
  ctx.logger           : YtLoggerBridge — raw 버스 직행 (log_full/log_concise 시그널 폐기)
  ctx.total_count      : int   — 전체 대상 수
  ctx.current_url       : str   — 현재 처리 중인 URL (실패 시 참조)
──────────────────────────────────────────────────────────────────
"""
import os

from chzzktube.core.diagnostics import raw_log_handler as raw_log
from chzzktube.core.site_detector import platform_of_ctx
from chzzktube.core.diagnostics.log_emitter_service import emit_error_standard
from chzzktube.core.diagnostics.error_log_handler import AnalysisError
from chzzktube.pipeline.progress_emitter_service import emit_dl


def finalize(ctx, total, failed_targets, success_count, skip_targets=None, *, notify=True):
    """완료 요약을 기록한다.

    워커는 notify=False로 호출하고 자체 finally에서 종료 신호를 발행한다.
    notify=True는 기존 직접 호출자의 정상 마감 통지 호환용이다.
    
    Args:
        skip_targets: List[Tuple[url, skip_reason]] - 스킵된 항목들 (선택적)
    """
    fail_count = len(failed_targets)
    skip_count = len(skip_targets) if skip_targets else 0

    if ctx.state["canceled"]:
        if ctx.live_partially_saved:
            ctx.live_partially_saved = False
        else:
            raw_log.raw(
                "dl",
                emit_dl("ABORT", scope=platform_of_ctx(ctx), msg="download canceled by user"),
                to_tui=True,
            )

    if failed_targets:
        if total > 1:
            ff_path = os.path.join(ctx.cfg["download_path"], "failed_urls.txt")
            try:
                with open(ff_path, "w", encoding="utf-8") as f:
                    # failed_targets는 (url, AnalysisError) 튜플 — url만 추출
                    f.writelines(u + "\n" for u, _ in failed_targets)
            except OSError:  # 실패 URL 목록 기록 실패는 최종 마감 로그가 대체
                pass
        # [개별 실패 라인] — ERR 컬럼 포맷으로 1건 1줄
        # [DL 경로 ErrorCode 배선] AnalysisError.code로 분기, summary()로 TUI 포맷
        for u, reason in failed_targets:
            if isinstance(reason, AnalysisError):
                # ErrorCode 기반 분기 — 문자열 파싱 제거
                summary = reason.summary()  # "<원인> → <액션>" 형식
                raw_log.raw("dl", emit_error_standard("DL", platform_of_ctx(ctx), summary, ""), to_tui=True)
            else:
                # 레거시 문자열 호환 (전환 기간용) — 기존 파싱 로직 유지
                reason_lower = str(reason).lower()
                if "bot" in reason_lower or "bot check" in reason_lower:
                    cause, action = "bot check", "check network (F12)"
                elif "network" in reason_lower or "timeout" in reason_lower or "connection" in reason_lower:
                    cause, action = "network error", "check network (F12)"
                elif "permission" in reason_lower or "denied" in reason_lower:
                    cause, action = "permission denied", "check folder permissions"
                elif "checksum" in reason_lower or "hash" in reason_lower:
                    cause, action = "checksum mismatch", "retry mirror (1/3)"
                elif "not found" in reason_lower or "404" in reason_lower:
                    cause, action = "not found", "check network (F12)"
                elif "private" in reason_lower or "member" in reason_lower or "unavailable" in reason_lower:
                    cause, action = "private", "check network (F12)"
                else:
                    cause, action = "download failed", "check logs (F12)"
                raw_log.raw("dl", emit_error_standard("DL", platform_of_ctx(ctx), cause, action), to_tui=True)

    # [결론 라인] — 상태 세분화: DONE/WARN/FAIL/SKIP
    if ctx.state["canceled"]:
        status = "ABORT"
    elif fail_count == 0 and skip_count == 0:
        status = "DONE"
    elif fail_count == 0 and skip_count > 0:
        status = "DONE"  # 모두 스킵이거나 일부 스킵+성공
    elif success_count > 0 and fail_count > 0:
        status = "WARN"  # 일부 성공 + 일부 실패
    elif success_count == 0 and fail_count > 0:
        status = "FAIL"  # 모두 실패
    else:
        status = "WARN"

    msg_parts = [f"success: {success_count}"]
    if fail_count:
        msg_parts.append(f"fail: {fail_count}")
    if skip_count:
        msg_parts.append(f"skip: {skip_count}")
    msg = "batch finished (" + ", ".join(msg_parts) + ")"

    # [P3-10] **100% 게이지는 "끝까지 성공했다"의 증거다.** 실패·중단 행에
    # 붙으면 사용자는 이 줄을 성공으로 읽는다(사용자 지적 3, 실기동 캡처):
    #     [03:03:30] DL FAIL YT ______ · 100% · batch finished (success: 0, fail: 1)
    # 게이지가 전부 빈칸인데 100%만 찍혀 있으니 모순이다. DONE일 때만 100%를
    # 주고 나머지는 pct/bar를 비워 카운트 요약만 남긴다.
    # [무회귀] DONE 경로는 pct=100/bar_frac=1.0 그대로 — 정보다.
    if status == "DONE":
        final_pct, final_frac = 100, 1.0
    else:
        final_pct, final_frac = None, None

    raw_log.raw(
        "dl",
        emit_dl(
            status=status,
            scope=platform_of_ctx(ctx),
            pct=final_pct,
            bar_frac=final_frac,
            msg=msg,
            is_error=fail_count > 0,
        ),
        to_tui=True,
    )

    if notify:
        ctx.finished_all.emit(success_count, fail_count)
    return not ctx.state["canceled"]
