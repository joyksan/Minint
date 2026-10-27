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

# 라이브 레코더 (기존 td._lr 호환용)
import minint.pipeline.live_recorder_handler as _lr
from minint.foundation.diagnostics import raw_log_handler as raw_log
from minint.infra.ytdlp.inprocess import download_error_class as _download_error_class

# 메인 디스패처
from .dispatch import download_target
from .error import _emit_error_log

# 평탄화
from .flatten import expand_targets

# yt-dlp 옵션
from .options import _format_selector, _make_ytdl_opts

# [ADR-016] 예외 클래스도 인프라가 소유한다. 앱 코드가 `import yt_dlp`를 하지
# 않도록 `youtube_vod`가 직접 참조하지 않고 여기서 한 번만 노출한다.
# (테스트와 하위 모듈이 `td.YtDownloadError`로 참조하므로 이름은 유지한다.)
YtDownloadError = _download_error_class()

# ── 공개 API ─────────────────────────────────────────────────────────
# [M6] sites 소유물은 목록에서 삭제 — minint.sites.* 직접 참조.
__all__ = [
    "YtDownloadError",
    "_emit_error_log",
    "_format_selector",
    "_lr",
    "_make_ytdl_opts",
    "download_target",
    "expand_targets",
    "raw_log",
]
