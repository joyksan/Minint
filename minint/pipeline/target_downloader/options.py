##### target_downloader/options.py - yt-dlp 옵션 빌더
"""yt-dlp 다운로드 옵션 생성 — 포맷 선택/병합/쿠키/PO 토큰 주입."""
import functools
import os

import minint.pipeline.progress_emitter_service as _pe
from minint.core.client_opts import (
    _apply_cookie_opts,
    _apply_ejs_opts,
    _apply_ffmpeg_opts,
    _apply_post_opts,
    _concurrent_fragments,
)
from minint.foundation.text_parser import get_filename_template
from minint.media.container import (
    FALLBACK_CONTAINER,
    container_supports,
)


def _format_selector(ctx):
    """yt-dlp format 선택 문자열 — 자동(해상도 제한 내 최고)/포맷 직접 고르기 대응.

    [D-FMT 결정 (b)] VOD 기본 경로는 "bv*+ba/b" — 결합 단일 포맷으로 폴백한다.
    PO 토큰 주입 실패 시 360p SABR 강제전환처럼 분리 스트림이 없는 경우가
    실재하고, 그 실패는 PO 채널에서 이미 명시 발행되므로 /b 수신은 은폐가
    아니다. 못 받는 것보다 고지된 degraded 수신이 낫다.
    """
    if ctx.cfg.get("audio_only"):
        # [A-2] 고른 오디오가 있으면 그것을 받는다 — 목록이 장식이 아니다.
        # 없으면(auto) 기존 bestaudio/best. 비디오는 받지 않으므로 v_sel을 보지 않는다.
        a_id = str(ctx.a_sel or "").strip()
        if a_id and a_id != "auto":
            return a_id
        return "bestaudio/best"

    v_id = str(ctx.v_sel or "").strip()
    a_id = str(ctx.a_sel or "").strip()
    if v_id and v_id != "auto":
        if a_id and a_id != "auto":
            return f"{v_id}+{a_id}"
        return f"{v_id}+bestaudio"

    res = str(ctx.cfg.get("max_video_res") or "none").strip()
    if res.isdigit():
        return f"bv*[height<={res}]+ba"
    # [D-FMT (b)] 결합 단일 포맷 폴백 복원 — PO 실패 360p SABR 등 수신용
    return "bv*+ba/b"


# ── 병합 컨테이너 결정 (P3-17) ────────────────────────────────────────────
# [왜 여기서 결정하는가 — 실기동 2026-09-30]
# 순정 yt-dlp가 616(vp9, tbr 4039) + 251-2(opus, ext=webm)를 골랐는데,
# `merge_output_format: "mp4"`가 **한쪽의 ext=mp4만 보고** mp4로 병합했다.
# 결과: format=mp4 | video=vp9 | audio=opus → 대다수 플레이어 재생 불가.
# (ffprobe 실측. 파일 크기는 정상이라 "실패"로 보이지도 않았다.)
#
# [왜 사전 결정인가] 컨테이너는 병합 **직전**에 정해지는데, 그때는 이미
# 파일을 다 받았다. 사후에 "아 이건 mp4에 못 담는다"를 알면 다시 받아야 한다.
# → 선택 단계에서 "이 컨테이너가 못 담을 조합을 고를 수 있는가"를 먼저
# 보고, 위험하면 애초에 **mkv를 지시**한다. 포맷 선택은 여전히 순정에게
# 맡긴다(bv*+ba). 앱은 컨테이너만 맞춘다.
#
# [사용자 확정] "vp9면 mkv병합해. webm 은 웹전용 품질이니까 별도로 두고.
# (그렇다고 mkv안되면 webm 폴백 이런거도 넣지말고)"
# [R6] 셀렉터 문자열 재매칭 폐지 — `_merge_container_for`가 입력 구조로 직접 판정한다.


def _merge_container_for(ctx) -> str:
    """사용자 설정 컨테이너 — **비호환 조합이 가능하면 mkv로 열어둔다.**

    [판정이 아니라 규칙이다] 여기서 yt-dlp가 무엇을 고를지는 아직 모른다
    (다운로드 전). 그래서 "이 컨테이너가 못 담을 조합이 **올 수 있는가**"
    를 묻는다. `bv*+ba`는 VP9/AV1/Opus를 고를 수 있으므로 mp4·webm
    요청이면 미리 mkv를 지시한다. 순정 위임을 깨지 않으면서 산출물을
    재생 가능한 것으로 만든다.
    """
    pref = str(ctx.cfg.get("container") or "mp4").strip().lower()
    if pref == FALLBACK_CONTAINER:
        return pref  # mkv는 전 코덱을 담는다. 열 필요가 없다.
    if ctx.cfg.get("audio_only"):
        # 오디오 전용은 컨테이너 제약이 사실상 없다(audio_only 경로는
        # bestaudio/best만 고른다). 여기서 막으면 필요 이상으로 깎인다.
        return pref
    # [R6] 자신이 만든 selector 문자열 재매칭 금지 — 입력 구조로 직접 판정한다.
    # `v_id="xbv"` 같은 ID가 `"bv" in sel`에 걸리던 오판을 구조적으로 해소한다.
    v_id = str(ctx.v_sel or "").strip()
    res = str(ctx.cfg.get("max_video_res") or "none").strip()
    vp9_may_appear = (
        (not v_id) or v_id == "auto"
        or v_id in ("bv", "best") or v_id.startswith("bv*")
        or res.isdigit()
    )
    if vp9_may_appear and not container_supports(("vp9", "opus"), pref):
        return FALLBACK_CONTAINER
    return pref


def _download_subdir(ctx) -> str:
    """플리/페이지 폴더명 — 세션당 출처별 1회 확정 후 캐시 (결정 13).

    동명 폴더는 그대로 재사용한다 — `(1)`, `(2)` 접미 없음.
    pause 후 재시도가 새 폴더를 파면 .part 이어받기·완성 스킵이
    동작하지 않던 결함 수정. 출처 없으면 "" (평시 경로).
    """
    from minint.pipeline.target_downloader.naming import playlist_folder_name

    item = getattr(ctx, "current_item", None)
    meta = getattr(item, "metadata", None) or {}
    pl = meta.get("playlist") or {}
    title = str(pl.get("title") or "").strip()
    if not title:
        return ""
    # [T2] 페이지/플리 2단 — page 없으면 단일 (비-ENTRY 경로 불변).
    names = []
    pg = pl.get("page") or {}
    if isinstance(pg, dict):
        page = str(pg.get("title") or "").strip()
        if page:
            names.append(playlist_folder_name(page))
    names.append(playlist_folder_name(title))
    subdir = os.path.join(*names)
    key = str(pl.get("url") or title)
    try:
        cache = ctx.folder_cache
    except AttributeError:
        cache = {}
    if key not in cache:
        cache[key] = subdir
        try:
            ctx.folder_cache = cache
        except Exception:  # noqa: BLE001, S110 — 캐시 저장 실패 무시
            logger.debug("noqa: BLE001, S110 — 캐시 저장 실패 무시", exc_info=True)
            pass
    return cache[key]


def _index_prefix(ctx) -> str:
    """플리 순서 prefix — 설정 on + 플리 항목일 때만 (결정: 기본 off)."""
    if not ((getattr(ctx, "cfg", None) or {}).get("playlist_index_prefix")):
        return ""
    item = getattr(ctx, "current_item", None)
    meta = getattr(item, "metadata", None) or {}
    pl = meta.get("playlist") or {}
    if not pl:
        return ""
    from minint.pipeline.target_downloader.naming import playlist_index_prefix

    return playlist_index_prefix(pl.get("index"), pl.get("count"))


def _make_ytdl_opts(ctx, fmt, url):
    """yt-dlp 다운로드 옵션 — outtmpl/훅/병합/쿠키.

    [v3.13.0 순정 위임] 클라이언트 강제 인자를 제거했다. 클라이언트를
    지정하면 yt-dlp 순정의 폴백 체인(`_DEFAULT_CLIENTS`)이 덮어써져
    순정이 못 고르는 상황을 앱이 못 고르게 된다. 지정하지 않으면 순정이
    visionos → web_embedded → tv_downgraded → … 순으로 스스로 폴백한다.

    [F3] PO 토큰 직접 주입 폐지 — 필요 시점은 yt-dlp의 POT 프레임워크가
    판단해 수급 플러그인에 요청한다(ADR-008). `inject_pot` 파라미터 삭제.
    """
    opts = {
        "logger": ctx.logger,
        "noplaylist": True,
        "progress_hooks": [functools.partial(_pe.hook, ctx)],
        "postprocessor_hooks": [functools.partial(_pe.pp_hook, ctx)],
        "outtmpl": os.path.join(
            ctx.cfg.get("download_path", ""),
            _download_subdir(ctx),
            _index_prefix(ctx) + get_filename_template(cfg=ctx.cfg),
        ),
        "format": _format_selector(ctx),
        # [LANG] best-audio 원본 추적 — `lang` 소트가 기본 순서에 있으나
        # 명시해 정책으로 고정한다. video는 무언어 동률이라 순서 불변.
        "format_sort": ["lang"],
        # [P3-17] 컨테이너는 "코덱이 따라가는 것"이다 — 병합 직전에
        # 정해지므로 사후에 못 바꿔, 선택 단계에서 미리 연다.
        "merge_output_format": _merge_container_for(ctx),
        "socket_timeout": 30,
        # [skip 계약] 완성 파일이 있으면 내려받지 않는다 — yt-dlp이
        # "has already been downloaded"를 내면 브리지가 skip 줄을 발행하고,
        # _download_vod가 바이트 수신 없음을 확인해 "skip"으로 마감한다.
        # 부분(.part) 재개·재시도에는 영향 없다.
        # 명시 R 재시도(force_redownload)는 덮어쓴다.
        "nooverwrites": not bool(ctx.cfg.get("force_redownload", False)),
        "retries": ctx.cfg.get("retries", 10),
        "fragment_retries": ctx.cfg.get("fragment_retries", 10),
        "concurrent_fragment_downloads": _concurrent_fragments(ctx.cfg),
    }

    from minint.pipeline.dl_context import (
        _site_cookie_domains,
        resolve_cookiefile,
        resolve_ffmpeg_location,
        resolve_node_path,
    )

    _apply_cookie_opts(opts, ctx.cfg,
                       cookiefile=resolve_cookiefile(
                           ctx.cfg, _site_cookie_domains(ctx)))
    # 클라이언트 지정 없음 — yt-dlp 순정 체인이 고른다.
    _apply_ffmpeg_opts(opts, ffmpeg_location=resolve_ffmpeg_location())
    _apply_post_opts(opts, ctx.cfg)
    _apply_ejs_opts(opts, node_path=resolve_node_path())

    return opts


def _has_configured_cookies(cfg: dict) -> bool:
    """현재 설정에서 쿠키가 구성되어 있는지 확인."""
    # [D-COOKIE-KEY] 본가 키가 정본 — 분가 `cookies`/`cookies_file`는
    # 기본값·UI 기록처가 없어 실제로 동작한 적 없으므로 폐기.
    browser = (cfg or {}).get("browser_cookie", "none")
    if browser not in ("none", "auto", "cookie_file"):
        return True
    return browser == "cookie_file" and bool(
        os.path.exists((cfg or {}).get("cookie_file_path", ""))
    )