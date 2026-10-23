##### target_downloader/dispatch.py - 다운로드 디스패처 (메인 엔트리포인트)
"""개별 항목 다운로드 — registry 핸들러 위임 (M1)."""
from minint.pipeline import progress_emitter_service as _pe
from minint.pipeline.classifier_service import ContentKind
from minint.pipeline.target_downloader.error import _emit_error_log


def download_target(ctx, item, failed_targets, skip_targets=None) -> bool | str:
    """개별 항목 다운로드 — 사전 분류 스킵 및 정적 디스패치 테이블 실행.

    Args:
        ctx: DownloadContext (logger, cfg, speed_win, classifier, current_item 등 포함)
        item: ClassifiedTarget 또는 dict/str (내부에서 _classify_item으로 승격)
        failed_targets: list[(url, reason)] — 실패 항목 누적용
        skip_targets: list[(url, reason)] — 스킵 항목 누적용 (None이면 무시)

    Returns:
        True  - 다운로드 성공
        "skip" - 스킵 (연령 제한, 라이브 미지원 등)
        False - 다운로드 실패 (에러 로그는 이미 기록됨)
    """
    from minint.pipeline.target_downloader.error import _emit_skip_log
    from minint.pipeline.target_downloader.flatten import _classify_item
    from minint.sites.registry import resolve as _resolve_site

    # 1. ClassifiedTarget으로 승격 (이미 승격된 경우 통과)
    item = _classify_item(ctx, item)
    ctx.current_item = item

    # 2. 다운로드 불가 사전 필터링
    if not item.downloadable:
        reason = item.skip_reason or "undownloadable"
        _emit_skip_log(ctx, item, reason)
        if skip_targets is not None:
            skip_targets.append((item.url, reason))
        return "skip"

    # 3. 사이트 핸들러 조회 (M1 — 테이블·_is_chzzk 삭제, registry 단일 출처)
    md = getattr(item, "metadata", None) or {}
    handler = _resolve_site(item.url, md.get("extractor_key") or md.get("ie_key"))
    if item.kind not in (ContentKind.VOD, ContentKind.CLIP, ContentKind.LIVE):
        _emit_error_log(ctx, item.url, f"unsupported content kind: {item.kind}", failed_targets)
        return False

    # 4. 핸들러 실행 (예외는 핸들러 내부에서 처리 후 False 반환)
    # [skip 계약] 항목마다 hook 신호 리셋 — finished 목격 + 바이트 수신 + hook 목격.
    # [실패 누적 계약] 핸들러(vod/chzzk/live)는 실패를 `ctx.failed_targets`에
    # 적재한다 — 정식 dataclass 필드다 (C-2). dispatch 진입마다 같은 리스트를
    # 다시 꽂으므로 항목 간 공유가 깨지지 않는다.
    # (구 동적 주입은 필드 선언으로 대체 — 2026-10-10 실측 AttributeError 종결)
    try:
        ctx.failed_targets = failed_targets
    except Exception:  # noqa: BLE001, S110 — 구 ctx 호환 (위 리셋 블록과 동일)
        logger.debug("noqa: BLE001, S110 — 구 ctx 호환 (위 리셋 블록과 동일)", exc_info=True)
        pass
    try:
        ctx._hook_skip_file = ""
    except Exception:  # noqa: BLE001, S110 — 구 ctx 호환
        logger.debug("noqa: BLE001, S110 — 구 ctx 호환", exc_info=True)
        pass
    try:
        ctx._hook_seen_any = False
    except Exception:  # noqa: BLE001, S110 — 구 ctx 호환
        logger.debug("noqa: BLE001, S110 — 구 ctx 호환", exc_info=True)
        pass
    try:
        ctx._downloaded_any = False
    except Exception:  # noqa: BLE001, S110 — 구 ctx 호환
        logger.debug("noqa: BLE001, S110 — 구 ctx 호환", exc_info=True)
        pass
    try:
        ctx._last_tmpfile = None
    except Exception:  # noqa: BLE001, S110 — 상동
        logger.debug("noqa: BLE001, S110 — 상동", exc_info=True)
        pass
    try:
        result = handler.download(ctx, item)
        # [skip 계약] 핸들러가 "skip"을 반환하면 여기서 집계한다.
        # 기존엔 사전 필터 스킵만 집계돼 연령게이트·스트림없음 스킵이
        # skip:0으로 유실됐다. skip 줄 자체는 핸들러가 이미 발행함.
        if result == "skip" and skip_targets is not None:
            skip_targets.append((item.url, "skipped"))
        if result == "canceled":
            _cleanup_canceled_tmp(ctx)
        return result
    except _pe.UserCanceledDownload:
        # [취소 배선] hook 틱에서 올라온 중단은 실패가 아니다 — 조용히 전파.
        # 실패 누적·재시도 없이 워커 루프가 ABORT로 마감한다.
        _cleanup_canceled_tmp(ctx)
        return "canceled"
    except _pe.UserPausedDownload:
        # [일시중지 배선] 취소와 같은 탈출이지만 정리하지 않는다 —
        # .part·조각이 남아 있어야 재시작이 중단점에서 이어받는다.
        # 실패 누적·재시도 없이 워커 루프가 PAUSED로 마감한다.
        return "paused"
    except Exception as ex:  # noqa: BLE001
        _emit_error_log(ctx, item.url, f"dispatch error: {ex}", failed_targets)
        return False


def _cleanup_canceled_tmp(ctx) -> None:
    """취소 시 VOD 임시 파일(.part·조각) 삭제.

    라이브는 중단 시점까지 병합 저장 정책이므로 손대지 않는다 (is_live_hint).
    레거시에도 없던 배선 — VOD 취소가 .part를 남기던 결함 수정.
    """
    if getattr(ctx, "is_live_hint", False):
        return
    tmp = getattr(ctx, "_last_tmpfile", None)
    if not tmp:
        return
    try:
        from minint.foundation.file_utils import cleanup_temp_files

        cleanup_temp_files(tmp)
    except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
        logger.debug("noqa: BLE001, S110 — 정리 실패 무시", exc_info=True)
        pass