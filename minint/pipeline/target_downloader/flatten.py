##### target_downloader/flatten.py - 재생목록/채널 평탄화
"""재생목록/채널 URL을 개별 동영상 ClassifiedTarget 리스트로 평탄화."""
# [P3-15b] `import yt_dlp` 제거 — `infra.ytdlp_runner.extract_info`로 전환.
# `extract_flat=True` → `--flat-playlist` (opts_to_args가 번역).
import re

from minint.core.client_opts import (
    _apply_cookie_opts,
    _apply_ejs_opts,
    _apply_light_analysis_opts,
)
from minint.infra.ytdlp import runner_service as ytdlp_runner
from minint.pipeline.classifier_service import ClassifiedTarget, ItemClassifier
from minint.pipeline.target_downloader.options import _has_configured_cookies


def _normalize_youtube_channel_url(url):
    """채널 URL 평탄화(expand_targets)에 적합한 형태로 정규화 (core.playlist에서 이관, 유일 호출처).

    - `/@handle`      → `/@handle/videos`  (채널 탭 평탄화 기준 탭으로 이동)
    - `/c/...` `/channel/...` → 상위 목록 접미 제거 후 `/videos` 부착
    - 일반 watch/playlist URL은 그대로 반환
    """
    if not url:
        return url
    u = url.strip()
    u_lower = u.lower()
    if "youtube.com" not in u_lower and "youtu.be" not in u_lower:
        return u

    # 채널 계열만 대상 — 일반 동영상/재생목록은 그대로
    if re.search(r"playlist\?list=", u_lower):
        return u
    if "/watch" in u_lower or "/shorts/" in u_lower or "youtu.be/" in u_lower:
        return u
    if "/live/" in u_lower:
        return u

    # 이미 /videos|streams|playlists|shorts|featured|about 탭이면 그대로
    if re.search(r"/(videos|streams|playlists|shorts|featured|about|releases|live|community|membership|podcasts)/?$", u_lower):
        return u

    # /@handle 또는 /channel/UC... — 뒤의 탭 잔여물 제거 후 /videos
    m = re.match(r"(https?://(?:www\.)?youtube\.com/(?:@[^/?#]+|channel/[^/?#]+))", u)
    if m:
        return m.group(1).rstrip("/") + "/videos"

    # 기타 (music.youtube 등) — 그대로
    return u


def _flatten(ctx, url: str) -> list[ClassifiedTarget]:
    """yt-dlp extract_flat 기반 재생목록/채널 평탄화.

    [원칙 준수]
    - 어설픈 하드코딩 dict 날조 금지: entries의 원시 메타를 ItemClassifier에 그대로 위임.
    """
    opts = {
        "logger": ctx.logger,
        "extract_flat": True,
        "skip_download": True,
        "noplaylist": False,
        "socket_timeout": 30,
    }
    from minint.pipeline.dl_context import (
        _site_cookie_domains,
        resolve_cookiefile,
        resolve_node_path,
    )

    _apply_cookie_opts(opts, ctx.cfg,
                       cookiefile=resolve_cookiefile(
                           ctx.cfg, _site_cookie_domains(ctx)))
    # 클라이언트 지정 없음 — yt-dlp 순정이 고른다.
    _apply_light_analysis_opts(opts)
    _apply_ejs_opts(opts, node_path=resolve_node_path())

    # [P3-15b] `with YoutubeDL(opts) as ydl: ydl.extract_info(url, download=False)`
    # → 바이너리 subprocess 한 번. `with`는 yt_dlp 리소스 정리뿐이었는데
    # subprocess는 프로세스가 끝나면 스스로 정리된다. 평탄화 로직(아래)은
    # 손대지 않는다 — `extract_flat=True` → `--flat-playlist`로 번역된다.
    info = ytdlp_runner.extract_info(url, opts)
    entries = (info or {}).get("entries") or []
    # [ENTRY-6] 폴더 감싸기용 출처 기록 — 제목·순번·전체 수.
    # 단일 선택도 폴더 (예측가능 원칙). metadata dict 운반이라 계약 불변.
    pl_title = str((info or {}).get("title") or "").strip()

    targets: list[ClassifiedTarget] = []

    for n, e in enumerate(entries, 1):
        if not e:
            continue
        # yt-dlp flat 추출 시 url 또는 webpage_url 필드 참조
        target_url = e.get("url") or e.get("webpage_url")
        if not target_url:
            continue

        # YouTube ID만 떨어진 경우 정규 URL로 복원
        if not target_url.startswith("http"):
            target_url = f"https://www.youtube.com/watch?v={target_url}"

        # 1단계 ItemClassifier에 위임하여 TriState(None) 메타데이터 보존 객체 생성
        classified = ItemClassifier.classify(target_url, raw_info=e)
        if pl_title:
            try:
                meta = getattr(classified, "metadata", None)
                if isinstance(meta, dict):
                    meta["playlist"] = {
                        "url": url,
                        "title": pl_title,
                        "index": n,
                        "count": len(entries),
                    }
            except Exception:  # noqa: BLE001, S110 — 기록 실패 무시
                logger.debug("noqa: BLE001, S110 — 기록 실패 무시", exc_info=True)
                pass
        targets.append(classified)

    return targets


def _classify_item(ctx, raw_target: ClassifiedTarget | str | dict) -> ClassifiedTarget:
    """원시 대상을 ClassifiedTarget으로 승격 — 다운로드 가능성/인증 요구 검증 포함."""
    if isinstance(raw_target, ClassifiedTarget):
        item = raw_target
    elif isinstance(raw_target, str):
        item = ItemClassifier.classify(raw_target, raw_info=None)
    elif isinstance(raw_target, dict):
        # dict 형태로 들어온 경우 (레거시 호환)
        item = ItemClassifier.classify(raw_target.get("url", ""), raw_info=raw_target)
    else:
        raise TypeError(f"지원하지 않는 대상 타입: {type(raw_target)}")

    # 1. 다운로드 불가 (이미지 전용 등) 조기 반환
    if not item.downloadable:
        return item

    # 2. 인증 요구사항 교차 검증 (도메인 정책 vs 현재 런타임 cfg)
    if item.capability.requires_auth and not _has_configured_cookies(ctx.cfg):
        return ClassifiedTarget(
            url=item.url,
            title=item.title,
            kind=item.kind,
            capability=item.capability,
            platform_tag=item.platform_tag,
            site=getattr(item, "site", ""),
            downloadable=False,
            needs_pot=item.needs_pot,
            skip_reason="age/member gated",
            metadata=item.metadata,
        )

    return item


def _normalize_single_item(url: str) -> ClassifiedTarget:
    """단일 영상 URL을 ClassifiedTarget으로 정규화 (메타는 다운로드 단계에서 채움)."""
    return ItemClassifier.classify(url, raw_info=None)


def expand_targets(ctx) -> list[ClassifiedTarget]:
    """재생목록/채널 URL을 개별 동영상 항목 객체로 펼친다.

    반환: List[ClassifiedTarget] - 파이프라인 전체가 공유하는 단일 계약
    """
    from minint.core.content_type import detect_content_type
    from minint.pipeline.target_downloader.error import _emit_error_log

    expanded: list[ClassifiedTarget] = []
    for raw in ctx.targets:
        # [P5 fix] 확정 분류 객체는 그대로 통과 — 메타(플리 출처) 보존.
        if isinstance(raw, ClassifiedTarget):
            expanded.append(raw)
            continue
        url = raw
        try:
            urls: list[ClassifiedTarget] | None = None
            kind = detect_content_type(url)
            if kind == "playlist":
                urls = _flatten(ctx, url)
            elif kind == "channel":
                # [B8/C-F11] 1차 판정으로 통합 — URL 재검사 2차 분기 폐지.
                urls = _flatten(ctx, _normalize_youtube_channel_url(url))

            if urls:
                # _flatten이 이미 List[ClassifiedTarget] 반환
                expanded.extend(urls)
            else:
                # 단일 영상 - 정규화 팩토리를 통해 즉시 승격
                expanded.append(_normalize_single_item(url))
        except Exception as ex:  # noqa: BLE001
            # [v3.8.1] 즉시 TUI 발행 금지 — finalizer에서 단일 출력
            # [C-2] 전개 실패도 ctx 실패 목록에 집계한다 — 일회용 []에 버리면
            # 성공으로 둔갑한다. 필드 없는 구 ctx면 기존대로 버린다.
            try:
                _ft = getattr(ctx, "failed_targets", None)
                if not isinstance(_ft, list):
                    _ft = []
                    ctx.failed_targets = _ft
            except Exception:  # noqa: BLE001 — 집계 실패 시 버림(기존)
                _ft = []
            _emit_error_log(ctx, url, str(ex), failed_targets=_ft)
            expanded.append(_normalize_single_item(url))

    # [배치 폴더] worker_cfg.playlist(배치명/출처)가 있으면 플리 출처 없는
    # 항목에 일괄 부여한다 — 배치 멤버 직접 다운로드도 폴더로 간다.
    # flatten 자체 출처(_flatten 기록분)는 유지한다 (먼저 온 게 주인).
    # [2단] playlist_map(멤버별)이 있으면 URL로 먼저 맞춘다.
    try:
        _cfg = getattr(ctx, "cfg", None) or {}
        _pl = _cfg.get("playlist") or {}
        _pl_title = str(_pl.get("title") or "").strip()
        _pl_url = str(_pl.get("url") or "").strip()
        _pmap = _cfg.get("playlist_map") or {}
        if not isinstance(_pmap, dict):
            _pmap = {}
    except Exception:  # noqa: BLE001 — 조회 실패 시 부여 없음
        _pl_title, _pl_url, _pmap = "", "", {}
    if (_pl_title or _pl_url or _pmap) and expanded:
        try:
            from minint.core.url_normalizer import youtube_video_id as _vid
        except Exception:  # noqa: BLE001 — 임포트 실패 시 정확일치만
            _vid = None
        _vid_index: dict[str, dict] = {}
        if _vid is not None:
            for _k, _m in _pmap.items():
                try:
                    _v = _vid(str(_k or ""))
                except Exception:  # noqa: BLE001 — ID 실패 무시
                    _v = ""
                if _v and isinstance(_m, dict):
                    _vid_index.setdefault(_v, _m)
        for _item in expanded:
            try:
                _meta = getattr(_item, "metadata", None)
                if not isinstance(_meta, dict) or _meta.get("playlist"):
                    continue
                _iu = str(getattr(_item, "url", "") or "")
                _hit = _pmap.get(_iu) if _iu else None
                if not isinstance(_hit, dict) and _vid is not None and _iu:
                    try:
                        _hit = _vid_index.get(_vid(_iu) or "")
                    except Exception:  # noqa: BLE001 — ID 실패 무시
                        _hit = None
                if isinstance(_hit, dict) and (_hit.get("title") or _hit.get("url")):
                    _meta["playlist"] = {
                        "title": str(_hit.get("title") or ""),
                        "url": str(_hit.get("url") or ""),
                    }
                    _pg = _hit.get("page")
                    if isinstance(_pg, dict) and str(_pg.get("title") or ""):
                        _meta["playlist"]["page"] = {
                            "title": str(_pg.get("title") or "")}
                    continue
                if _pl_title or _pl_url:
                    _meta["playlist"] = {"title": _pl_title, "url": _pl_url}
            except Exception:  # noqa: BLE001, S110 — 항목 실패 무시
                logger.debug("noqa: BLE001, S110 — 항목 실패 무시", exc_info=True)
                pass

    return expanded