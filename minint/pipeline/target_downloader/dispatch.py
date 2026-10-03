##### target_downloader/dispatch.py - 다운로드 디스패처 (메인 엔트리포인트)
"""개별 항목 다운로드 — 사전 분류 스킵 및 정적 디스패치 테이블 실행."""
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
                return _download_chzzk(ctx, item.url, "vod")
            return _download_vod(ctx, item.url)
        elif item.kind == ContentKind.CLIP:
            return _download_chzzk(ctx, item.url, "clip")
        else:
            return handler(ctx, item.url)
    except Exception as ex:  # noqa: BLE001
        _emit_error_log(ctx, item.url, f"dispatch error: {ex}", failed_targets)
        return False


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