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
import chzzktube.pipeline.live_recorder_handler as _lr
from chzzktube.core.diagnostics import raw_log_handler as raw_log
from chzzktube.infra.ytdlp.inprocess import download_error_class as _download_error_class

# 치지직
from .chzzk import _download_chzzk, _download_chzzk_live, _http_download

# 메인 디스패처
from .dispatch import download_target

# 평탄화
from .flatten import _classify_item, _flatten, _normalize_single_item, expand_targets

# yt-dlp 옵션
from .options import _format_selector, _make_ytdl_opts
from .error import (
    _FormatQualityLoss,
    _RETRYABLE_BOT_MARKERS,
    _TERMINAL_FAIL_MARKERS,
    _WATCHDOG_HEARTBEAT_INTERVAL,
    _emit_error_log,
    _is_retryable_bot_error,
)
from ._utils import (
    _chzzk_filename,
    _emit_skip_log,
    _extract_yt_id,
    _has_configured_cookies,
    _is_youtube_live_url,
)

# 유튜브 라이브
from .youtube_live import _download_youtube_live

# 유튜브 VOD
from .youtube_vod import (
    _download_vod,
    _emit_vod_success,
    _ensure_pot_server_ready,
    _max_requested_height,
    _needs_pot_promotion,
)

# [ADR-016] 예외 클래스도 인프라가 소유한다. 앱 코드가 `import yt_dlp`를 하지
# 않도록 `youtube_vod`가 직접 참조하지 않고 여기서 한 번만 노출한다.
# (테스트와 하위 모듈이 `td.YtDownloadError`로 참조하므로 이름은 유지한다.)
YtDownloadError = _download_error_class()

# ── 공개 API (기존 import 호환) ────────────────────────────────────────────
__all__ = [
    # 상수
    "_RETRYABLE_BOT_MARKERS",
    "_TERMINAL_FAIL_MARKERS",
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
    "_extract_yt_id",
    # 평탄화
    "_flatten",
    "_format_selector",
    "_has_configured_cookies",
    # 치지직
    "_http_download",
    # 유틸리티
    "_is_retryable_bot_error",
    "_is_youtube_live_url",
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