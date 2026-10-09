"""finalizer.py - DownloadWorker의 _finalize 분할 — TUI 컬럼 포맷.

── Worker Contract ──────────────────────────────────────────────
본 모듈의 함수들이 요구하는 worker 객체의 인터페이스:
  ctx.logger           : YtLoggerBridge — raw 버스 직행 (log_full/log_concise 시그널 폐기)
  ctx.total_count      : int   — 전체 대상 수
  ctx.current_url       : str   — 현재 처리 중인 URL (실패 시 참조)
──────────────────────────────────────────────────────────────────
"""
import os

from minint.core.diagnostics import raw_log_handler as raw_log
from minint.core.diagnostics.error_log_handler import AnalysisError
from minint.core.diagnostics.log_event import LogEvent
from minint.core.site_detector import platform_of_ctx
from minint.pipeline.progress_emitter_service import (
    _BATCH_RESULT_ID,
    _DL_PROGRESS_ID,
    emit_dl,
)


def finalize(ctx, total, failed_targets, success_count, skip_targets=None, *, notify=True):
    """완료 요약을 기록한다.

    워커는 notify=False로 호출하고 자체 finally에서 종료 신호를 발행한다.
    notify=True는 기존 직접 호출자의 정상 마감 통지 호환용이다.
    
    Args:
        skip_targets: List[Tuple[url, skip_reason]] - 스킵된 항목들 (선택적)
    """
    fail_count = len(failed_targets)
    skip_count = len(skip_targets) if skip_targets else 0

    if ctx.state["canceled"] and ctx.live_partially_saved:
        ctx.live_partially_saved = False
    # [중복 취소줄 제거] 즉시 피드백 줄은 abort_download가 이미 냈다.
    # 여기는 플래그 정리 + 아래 batch 결론만 남긴다.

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
        # [B3] 레거시 문자열 7-way 분기 삭제 — `"bot" in s`는 `robot`·URL에 오판했다.
        # failed_targets는 (url, AnalysisError) 강제. str 유입은 계약 위반이다.
        for u, reason in failed_targets:
            if not isinstance(reason, AnalysisError):
                raise TypeError(
                    "failed_targets must be (url, AnalysisError), "
                    f"got {type(reason).__name__}"
                )
            # ErrorCode 기반 분기 — 문자열 파싱 제거
            # [C3] TUI=summary, F12=detail 단일 발행 — summary만 보내면 원문 증발.
            # emit_error_standard(summary, "")는 cause 정규화로 액션을 버리고
            # detail=""이라 F12에 코드만 남았다 (실측: 404 원문 58자 소실).
            summary = reason.summary()  # "<원인> → <액션>" 형식 (F12 기록용)
            raw_log.raw(
                "dl",
                LogEvent(
                    stage="DL", status="FAIL",
                    scope=platform_of_ctx(ctx),
                    msg=summary, detail=reason.detail,
                    is_error=True,
                ),
                to_tui=False,
            )

    # 결론: 취소→ABORT, 실패 있음→FAIL, 그 외→DONE.
    if ctx.state["canceled"]:
        status = "ABORT"
    elif fail_count > 0:
        status = "FAIL"  # 일부 성공+실패 / 모두 실패
    else:
        status = "DONE"

    msg_parts = [f"success: {success_count}"]
    if fail_count:
        msg_parts.append(f"fail: {fail_count}")
    if skip_count:
        msg_parts.append(f"skip: {skip_count}")
    msg = "batch finished (" + ", ".join(msg_parts) + ")"
    if fail_count:
        # [P8] 개별 실패줄 강등분 안내 승계 — 결론 1줄이 유일한 표면.
        msg += " → retry (F12)"

    # [P3-10 수정 — 결론 줄에 게이지 없음] DONE 포함 모든 마감 요약은
    # 카운트만 남긴다. 진행 바는 진행 슬롯(TUI HUD)의 것이지 결론 행의 것이 아니다.
    final_pct, final_frac = None, None

    # [슬롯 닫기] 실패·취소만 바 슬롯을 조용히 제거한다.
    # 성공(VOD 100%)은 유지 — 진행줄이 완료 증거로 남는다 (4줄 batch).
    # close_slot 이벤트는 TUI 줄 없이 슬롯만 지우고 F12에도 안 쌓인다(is_progress).
    # 라이브 펄스(is_live_hint)는 확정선이 별도이므로 기존대로 닫는다.
    retain_bar = (
        status == "DONE" and not getattr(ctx, "is_live_hint", False)
    )
    if not retain_bar:
        close_ev = emit_dl(status="OK", scope=platform_of_ctx(ctx), msg="")
        close_ev.close_slot = True
        raw_log.raw(
            "dl", close_ev, to_tui=True,
            component_id=_DL_PROGRESS_ID, is_progress=True,
        )
    # [P6] 배치 결과 슬롯도 닫는다 — 결론줄이 마감을 맡는다.
    close_batch = emit_dl(status="OK", scope=platform_of_ctx(ctx), msg="")
    close_batch.close_slot = True
    raw_log.raw(
        "dl", close_batch, to_tui=True,
        component_id=_BATCH_RESULT_ID, is_progress=True,
    )

    # [P6 — 단일 결론도 TUI로] 개별 제목줄이 F12로 내려갔으므로 결론이
    # 유일한 마감 줄이다. "3연타" 우려는 개별줄 강등으로 해소済.
    # [브랜드 1회] opener 뒤의 후속줄은 블랭크.
    _concl = emit_dl(
        status=status,
        scope=platform_of_ctx(ctx),
        pct=final_pct,
        bar_frac=final_frac,
        msg=msg,
        is_error=fail_count > 0,
    )
    _concl.is_continuation = True
    raw_log.raw(
        "dl",
        _concl,
        to_tui=True,
    )

    if notify:
        ctx.finished_all.emit(success_count, fail_count)
    return not ctx.state["canceled"]
