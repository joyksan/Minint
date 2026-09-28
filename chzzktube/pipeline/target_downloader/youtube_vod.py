##### target_downloader/youtube_vod.py - 유튜브 VOD 다운로드 (yt-dlp)
"""YouTube VOD 다운로드 — 순정 위임 + PO 토큰 주입.

[v3.13.0] 앱 레벨 클라이언트 회전(`_QUALITY_CLIENT_CHAIN`)을 폐기했다.
클라이언트 선택·폴백은 전부 yt-dlp 순정에게 맡긴다. 앱이 클라이언트를
지정하면 그 지정이 순정 폴백 체인을 덮어써 순정의 능력을 방해한다.
"""
import time

import yt_dlp

# yt_dlp.utils가 없을 수 있으므로 안전하게 참조
try:
    YtDownloadError = yt_dlp.utils.DownloadError
except AttributeError:
    # 네임스페이스 패키지 형태에서는 직접 import 시도
    try:
        from yt_dlp.utils import DownloadError as YtDownloadError
    except ImportError:
        class YtDownloadError(Exception):
            pass

from chzzktube.core import raw_log
from chzzktube.core.log_emitter import emit_event
from chzzktube.pipeline.target_downloader.options import (
    _format_selector,
    _make_ytdl_opts,
)
from chzzktube.pipeline.target_downloader.utils import (
    _emit_error_log,
    _emit_skip_log,
    _FormatQualityLoss,
    _has_configured_cookies,
    _is_retryable_bot_error,
)


def _ensure_pot_server_ready(ctx, timeout=60.0) -> bool:
    """[Layer 3] POT 서버 준비 — 워커 스레드 안전 (v3.8.0).

    [근본 수리] v3.7.2는 `POTManager.instance()`를 호출했지만 그런 API는
    존재하지 않았다(잠재 AttributeError — POT 경로 전체가 즉사). 게다가
    POTManager는 뷰가 소유한 QObject라 워커 스레드에서 접근하는 것 자체가
    스레드 경계 위반이다. 여기서는 L0(po_client.server_ping)과 L1
    (pot_server의 순수 스폰/빌드 헬퍼)만 호출해 동일 목적을 달성한다 —
    모두 Qt 무의존 순수 인프라라 백그라운드 스레드에서 안전하다.

    절차: /ping 생존 확인 → 빌드 존재 시 스폰 → (없으면) 프리웜 락 하에
    스테이징 빌드 → 스폰 → 포트 준비까지 폴링.

    Returns:
        True  : 서버가 /ping에 응답 (PO 토큰 패칭 가능)
        False : 미준비/타임아웃 — 호출부는 PO 없이 진행 여부를 판단한다
    """
    import chzzktube.pipeline.progress_emitter as _pe
    from chzzktube.infra.po_client import server_ping

    def _alive():
        return bool(server_ping())

    if _alive():
        return True

    def _log(msg):
        raw_log.raw(
            "dl",
            _pe.emit_event("DL", "RUN", "POT", str(msg)[:80]),
            to_tui=True,
        )

    def _heartbeat():
        wd = getattr(ctx, "_download_watchdog", None)
        if wd is not None:
            try:
                wd.heartbeat()
            except Exception:  # noqa: BLE001, S110 — 워치독 하트비트 실패는 무시 (POT 준비 계속)
                pass

    try:
        from chzzktube.infra.pot_server import (
            _spawn_existing,
            acquire_prewarm_lock,
            built_server_js,
            ensure_node_server,
            release_prewarm_lock,
        )
    except Exception as ex:  # noqa: BLE001 — 인프라 import 실패 시 PO 없이 진행
        _log(f"pot infra unavailable ({type(ex).__name__})")
        return False

    _log("starting POT server...")

    if not built_server_js():
        # 빌드 부재 — 프리웜 락 하에 1회 스테이징 후 스폰 재시도.
        fd = acquire_prewarm_lock(timeout=0, log_func=_log)
        if fd is None:
            _log("pot build busy — skipped")
            return False
        try:
            ensure_node_server(log_func=_log)
        finally:
            release_prewarm_lock(fd)

    # 스폰 또는 기존 프로세스 재사용
    proc = _spawn_existing(log_func=_log)
    if proc is None:
        _log("pot spawn failed")
        return False

    # /ping 준비까지 폴링
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if _alive():
            _log("pot server ready")
            return True
        _heartbeat()
        time.sleep(0.5)

    _log("pot server timeout")
    return False


def _emit_vod_success(ctx, info: dict) -> None:
    """VOD 다운로드 성공 로그 — 제목/포맷/파일 크기."""
    title = info.get("title", "unknown")
    fmt = _format_selector(ctx) if hasattr(ctx, "v_spec") else "best"
    raw_log.raw(
        emit_event("DL", "OK", "YT", f"{title} [{fmt}]", url=ctx.current_url),
        to_tui=True,
    )


def _max_requested_height(info: dict) -> int:
    """요청된 최대 해상도 높이 반환 (포맷 선택 검증용)."""
    v_spec = info.get("v_spec") or {}
    return v_spec.get("height") or 0


def _needs_pot_promotion(ctx, info: dict) -> bool:
    """1차 다운로드 성공했지만 고화질(1080p+) 분리 포맷 누락 시 POT 승격 필요 여부."""
    requested = _max_requested_height(info)
    if requested < 1080:
        return False

    # 실제 획득한 포맷 확인
    formats = info.get("formats") or []
    has_high = any(
        f.get("height", 0) >= 1080 and f.get("vcodec") != "none"
        for f in formats
    )
    return not has_high


def _try_download(ctx, url: str, inject_pot: bool) -> tuple[bool, dict | None]:
    """다운로드 1회 시도 — 클라이언트 지정 없이 순정 위임.

    [v3.13.0 순정 위임] 예전엔 `_QUALITY_CLIENT_CHAIN`("web" → "web_safari"
    → "ios" → "tv")을 순회하며 봇 차단 시 다음 클라이언트로 넘어갔다.
    그건 yt-dlp 순정이 이미 하는 일의 모사였다. 순정은 `_DEFAULT_CLIENTS`
    (visionos → web_embedded → tv_downgraded → …)로 스스로 폴백하고 EJS
    JS 챌린지 솔버까지 함께 돌린다. 앱이 클라이언트를 지정하면 그 지정이
    **순정 폴백을 덮어써** 순정의 능력을 방해한다(`_apply_client_opts`의
    forced 분기).

    그래서 호출은 1회, 클라 지정 없이 순정에 맡긴다.
    """
    opts = _make_ytdl_opts(ctx, {}, url, inject_pot=inject_pot)

    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True)
            return True, info
    except yt_dlp.utils.DownloadError as ex:
        return False, ex
    except Exception as ex:  # noqa: BLE001
        return False, ex


def _download_vod(ctx, url: str) -> bool | str:
    """YouTube VOD 다운로드 — 순정 위임 단일 호출 + PO 토큰 승격.

    반환:
        True  - 성공
        "skip" - 스킵 (연령 제한 등)
        False - 실패 (상위에서 재시도/에러 처리)
    """
    # 1. 연령 제한 등 스킵 사전 확인
    item = ctx.current_item
    if item.capability.requires_auth and not _has_configured_cookies(ctx.cfg):
        _emit_skip_log(ctx, item, "age/member gated")
        return "skip"

    # 2. 단일 호출 (클라이언트 지정 없음 — 순정 체인이 스스로 폴백한다)
    #    POT 토큰은 web 계열에서만 의미가 있으므로 순정 호출 **앞단**에
    #    서버를 준비시켜 주되, 클라이언트를 강제하지는 않는다.
    inject_pot = _ensure_pot_server_ready(ctx)
    success, result = _try_download(ctx, url, inject_pot)

    if success:
        info = result
        # 고화질(1080p+) 누락 시 POT 승격 — 회전과 무관한 별개 계층이다.
        # 여기서 '품질 부족'을 봇 차단으로 오인하지 않고 다른 신호로 올린다.
        if _needs_pot_promotion(ctx, info):
            raise _FormatQualityLoss("1080p+ 분리 포맷 누락 — POT 재시도 필요")
        _emit_vod_success(ctx, info)
        return True

    err = result if isinstance(result, Exception) else Exception(str(result))

    # 2.5 터미널 에러(비공개/삭제/불량 포맷)는 **즉시 전파**한다.
    #     봇 차단과 달리 되돌릴 수 없는 요청이므로, 여기서 흡수하면
    #     "다운로드 실패"라는 덜 정확한 원인이 사용자에게 보인다.
    if not _is_retryable_bot_error(err):
        raise err

    # 3. 봇 차단도 그대로 상위로 올린다. 클라이언트를 바꿔 재시도하지 않는다 —
    #    순정이 이미 내부 폴백을 시도했고 그것도 실패한 것이다. 여기서 한 번 더
    #    돌면 같은 실패를 반복할 뿐이라, 원인이 상위(POT 승격/안내)에 닿아야 한다.
    raw_log.raw(
        emit_event("DL", "WARN", "YT", "봇 차단 — 순정 폴백 소진"),
        to_tui=False,
    )
    _emit_error_log(ctx, url, f"다운로드 실패: {err}", ctx.failed_targets)
    return False
