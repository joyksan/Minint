"""yt-dlp 실행·수급·로그 인프라 패키지 (Facade)."""
from chzzktube.infra.ytdlp import (
    binary,
    inprocess,
    logger_bridge,
    runner_service,
)
from chzzktube.infra.ytdlp.binary import upgrade_yt_dlp, yt_dlp_path, yt_dlp_version
from chzzktube.infra.ytdlp.inprocess import (
    ProbeResult,
    bootstrap,
    cookies_from_browser,
    download_error_class,
    package_entry,
    probe,
    reset_cache,
    youtube_dl_class,
)
from chzzktube.infra.ytdlp.logger_bridge import PROGRESS_COMPONENT_ID, YtLoggerBridge
from chzzktube.infra.ytdlp.runner_service import (
    YtdlpError,
    batch_percent,
    download,
    extract_cookies,
    extract_info,
)

__all__ = [
    # Submodules
    "binary",
    "inprocess",
    "logger_bridge",
    "runner_service",
    # Runner & Exceptions
    "YtdlpError",
    "batch_percent",
    "download",
    "extract_cookies",
    "extract_info",
    # Binary
    "upgrade_yt_dlp",
    "yt_dlp_path",
    "yt_dlp_version",
    # Logger
    "PROGRESS_COMPONENT_ID",
    "YtLoggerBridge",
    # Inprocess
    "ProbeResult",
    "bootstrap",
    "cookies_from_browser",
    "download_error_class",
    "package_entry",
    "probe",
    "reset_cache",
    "youtube_dl_class",
]
