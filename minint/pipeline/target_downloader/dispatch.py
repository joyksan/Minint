##### target_downloader/dispatch.py - 다운로드 디스패처 (메인 엔트리포인트)
"""개별 항목 다운로드 — 사전 분류 스킵 및 정적 디스패치 테이블 실행."""
from minint.pipeline import progress_emitter_service as _pe
from minint.pipeline.classifier_service import ContentKind
from minint.pipeline.target_downloader.chzzk import (
    _download_chzzk,
    _download_chzzk_live,
)
from minint.pipeline.target_downloader.error import _emit_error_log
from minint.pipeline.target_downloader.youtube_live import _download_youtube_live
from minint.pipeline.target_downloader.youtube_vod import _download_vod

# ── 정적 디스패치 테이블 ───────────────────────────────────────────────────
# ContentKind -> 다운로드 함수 매핑 (확장 용이)
_DISPATCH_TABLE = {
    ContentKind.CLIP: _download_chzzk,           # CHZZK_CLIP
    ContentKind.VOD: _download_chzzk,            # CHZZK_VOD + YOUTUBE_VOD (구분은 handler 내부에서)
    ContentKind.LIVE_CHZZK: _download_chzzk_live,
    ContentKind.LIVE_YOUTUBE: _download_youtube_live,
}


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

    # 3. 디스패치 테이블에서 핸들러 조회
    handler = _DISPATCH_TABLE.get(item.kind)
    if not handler:
        _emit_error_log(ctx, item.url, f"unsupported content kind: {item.kind}", failed_targets)
        return False

    # 4. 핸들러 실행 (예외는 핸들러 내부에서 처리 후 False 반환)
    # [skip 계약] 항목마다 hook 신호 리셋 — finished 목격 + 바이트 수신 + hook 목격.
    # [실패 누적 계약] 핸들러(vod/chzzk/live)는 실패를 `ctx.failed_targets`에
    # 적재한다 — DownloadContext에 필드가 없어 여기서 주입한다 (2026-10-10 실측:
    # `ctx.failed_targets` AttributeError가 진짜 403을 가렸다).
    # dispatch 진입마다 같은 리스트를 다시 꽂으므로 항목 간 공유가 깨지지 않는다.
    try:
        ctx.failed_targets = failed_targets
    except Exception:  # noqa: BLE001, S110 — 구 ctx 호환 (위 리셋 블록과 동일)
        pass
    try:
        ctx._hook_skip_file = ""
    except Exception:  # noqa: BLE001, S110 — 구 ctx 호환
        pass
    try:
        ctx._hook_seen_any = False
    except Exception:  # noqa: BLE001, S110 — 구 ctx 호환
        pass
    try:
        ctx._downloaded_any = False
    except Exception:  # noqa: BLE001, S110 — 구 ctx 호환
        pass
    try:
        ctx._last_tmpfile = None
    except Exception:  # noqa: BLE001, S110 — 상동
        pass
    try:
        # VOD는 플랫폼으로 분기 (치지직 vs 그 외)
        #
        # [v3.13.0 BUG-20] 판정 근거를 extractor_key(추출기 플래그)로 바꾼다.
        # 이전엔 platform_tag 문자열("CHZ")을 비교했는데, 이 약어는
        # URL 도메인 테이블에서 유래해 경로에 의존했다. extractor_key는
        # yt-dlp가 직접 판별한 결과이므로 진실에 가깝다.
        # platform_tag는 info에 없을 때(추출 전) URL 폴백으로만 쓴다.
        if item.kind == ContentKind.VOD:
            if _is_chzzk(item):
                result = _download_chzzk(ctx, item.url, "vod")
            else:
                result = _download_vod(ctx, item.url)
        elif item.kind == ContentKind.CLIP:
            result = _download_chzzk(ctx, item.url, "clip")
        else:
            result = handler(ctx, item.url)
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
        from minint.core.media import cleanup_temp_files

        cleanup_temp_files(tmp)
    except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
        pass


def _is_chzzk(item) -> bool:
    """[item.metadata의 extractor_key를 SSOT로 써서 치지직인지 판정.

    [v3.13.0 BUG-20] 판정 근거 우선순위
      1. metadata['extractor_key'] — yt-dlp/커스텀 API가 준 플래그 (SSOT)
      2. platform_tag — 추출 전 단계에서의 폴백(플래그가 아직 없을 때만)

    치지직 VOD는 커스텀 API(chzzk_api)를 써야 yt-dlp 경로와 분기된다.
    """
    md = getattr(item, "metadata", None) or {}
    key = str(md.get("extractor_key") or "").strip().lower()
    if key:
        return key.startswith("chzzk")
    return str(getattr(item, "platform_tag", "")).upper() in ("CHZ", "CHZZK")