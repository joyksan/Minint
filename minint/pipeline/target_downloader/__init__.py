##### target_downloader/__init__.py - 패키지 공개 API 재내보내기
"""DownloadWorker의 다운로드 실행부 분할 모듈 패키지.

- expand_targets : 재생목록/채널 URL을 개별 동영상 URL로 평탄화
- download_target : 개별 URL을 타입별로 분기해 실제 다운로드
  chzzk(clip/vod) → 직접 HTTP 스트림, youtube VOD → yt-dlp,
  youtube live → _download_youtube_live(yt-dlp + ffmpeg 릴레이)

하위 모듈:
- utils: 공통 상수/유틸리티/에러 분류
- options: yt-dlp 옵션 빌더
- flatten: 재생목록/채널 평탄화
- chzzk: 치지직 VOD/클립/라이브 다운로드
- youtube_vod: 유튜브 VOD 다운로드 (yt-dlp)
- youtube_live: 유튜브 라이브 다운로드
- dispatch: 메인 디스패처 (download_target)
"""

# 공통 유틸리티/상수
# [P3-15b] `import yt_dlp` 제거 — 실행은 `infra.ytdlp_runner`가
# `MIRROR_REGISTRY`의 바이너리를 직접 호출한다(패키지 임베드 금지, ADR-007).
# 이 모듈은 yt_dlp를 **호출하지 않는다** — 좌표 계산·분류만 한다.

# 라이브 레코더 (기존 td._lr 호환용)
import minint.pipeline.live_recorder_handler as _lr
from minint.foundation.diagnostics import raw_log_handler as raw_log
from minint.infra.ytdlp.inprocess import download_error_class as _download_error_class

# [M2b-3] sites 소유 모듈은 지연 적재 (PEP 562) — eager import는
# sites→td→sites 순환을 만든다 (test_heal_wiring 실측). td 진입·sites
# 진입 어느 쪽이 먼저여도 성립한다. M6에서 shim과 함께 정리.
_LAZY_ATTRS = {
    "_download_chzzk": "chzzk_downloader",
    "_download_chzzk_live": "chzzk_downloader",
    "_http_download": "chzzk_downloader",
    "_chzzk_filename": "chzzk_downloader",
    "_download_youtube_live": "youtube_live",
    "_download_vod": "youtube_vod",
    "_emit_vod_success": "youtube_vod",
    "_ensure_pot_server_ready": "youtube_vod",
    "_max_requested_height": "youtube_vod",
    "_needs_pot_promotion": "youtube_vod",
}
_LAZY_SUBMODULES = {
    "youtube_vod": "youtube_vod",
    "youtube_live": "youtube_live",
    "chzzk": "chzzk_downloader",
}


def __getattr__(name: str):
    import importlib
    import sys

    if name in _LAZY_SUBMODULES:
        mod = importlib.import_module(f"minint.sites.{_LAZY_SUBMODULES[name]}")
        sys.modules[f"{__name__}.{name}"] = mod
        return mod
    if name in _LAZY_ATTRS:
        mod = importlib.import_module(f"minint.sites.{_LAZY_ATTRS[name]}")
        return getattr(mod, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

# 메인 디스패처
from .dispatch import download_target
from .error import (
    _emit_error_log,
    _emit_skip_log,
    _FormatQualityLoss,
    _is_retryable_bot_error,
)

# 평탄화
from .flatten import _classify_item, _flatten, _normalize_single_item, expand_targets

# yt-dlp 옵션
from .options import _format_selector, _has_configured_cookies, _make_ytdl_opts

# [ADR-016] 예외 클래스도 인프라가 소유한다. 앱 코드가 `import yt_dlp`를 하지
# 않도록 `youtube_vod`가 직접 참조하지 않고 여기서 한 번만 노출한다.
# (테스트와 하위 모듈이 `td.YtDownloadError`로 참조하므로 이름은 유지한다.)
YtDownloadError = _download_error_class()

# ── 공개 API (기존 import 호환) ────────────────────────────────────────────
__all__ = [
    # 상수
    "_WATCHDOG_HEARTBEAT_INTERVAL",
    "YtDownloadError",
    # 예외
    "_FormatQualityLoss",
    "_chzzk_filename",
    "_classify_item",
    "_download_chzzk",
    "_download_chzzk_live",
    # 유튜브 VOD
    "_download_vod",
    # 유튜브 라이브
    "_download_youtube_live",
    "_emit_error_log",
    "_emit_skip_log",
    "_emit_vod_success",
    "_ensure_pot_server_ready",
    # 평탄화
    "_flatten",
    "_format_selector",
    "_has_configured_cookies",
    # 치지직
    "_http_download",
    # 유틸리티
    "_is_retryable_bot_error",
    "_lr",
    # 옵션
    "_make_ytdl_opts",
    "_max_requested_height",
    "_needs_pot_promotion",
    "_normalize_single_item",
    # 디스패처
    "download_target",
    "expand_targets",
    "raw_log",
    # 모듈
    # [P3-15b] "yt_dlp" 제거 — 더 이상 임포트하지 않는다.
    # 이 이름에 의존하던 호출부는 패키지 임베드에 매여 있었다는 뜻이다.
]