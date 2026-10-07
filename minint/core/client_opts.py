##### downloader_helpers/client_opts.py - yt-dlp 옵션 빌더
"""yt-dlp 옵션에 player_client/쿠키 설정을 주입하는 순수 헬퍼."""
import os


def _apply_ffmpeg_opts(opts):
    """ffmpeg 경로를 ydl_opts에 반영 (Windows/macOS/Linux 호환).

    [v3.8.0 격리] 시스템 PATH 탐색(shutil.which) 금지 — 앱 전용 캐시
    (writable_base()/ffmpeg)에서 수급된 바이너리만 단일 참조한다.

    [경계 정규화 v3.12.8] ffmpeg_exe()는 Path를 반환한다(Path.exists() 판정이
    필요하므로). 그런데 yt-dlp `ydl_opts`는 ffmpeg_location을 str로 가정하고
    내부에서 `.decode()`를 호출한다 — Path를 그대로 주입하면
    `'PosixPath' object has no attribute 'decode'`로 죽는다.

    **외부 라이브러리 경계에서는 항상 str로 정규화한다.** 앱 전용 resolver의
    반환 타입(Path)이 외부 계약(str)으로 변환되는 유일한 지점이다.
    """
    # 이미 ffmpeg_location이 설정되어 있으면 스킵
    if "ffmpeg_location" in opts:
        return opts
    try:
        import importlib
        components_registry = importlib.import_module("minint.infra.components_registry")
        ffmpeg_path = components_registry.ffmpeg_exe()
    except Exception as e:  # noqa: BLE001 — ffmpeg 해석 실패는 미설치로 (옵션 미주입)
        from minint.core.diagnostics import raw_log_handler as raw_log
        raw_log.raw("opts", f"ffmpeg resolver failed: {type(e).__name__}", is_error=True, to_tui=False)
        ffmpeg_path = None
    if ffmpeg_path:
        # [중요] Path → str 정규화. yt-dlp opts는 str 계약이다.
        opts["ffmpeg_location"] = str(ffmpeg_path)
    return opts


def _apply_post_opts(opts, cfg):
    """ffmpeg 후처리(postprocessors)를 cfg 가변 설정에 fit.

    [fit 규칙] 모든 후처리는 cfg 키가 유일한 스위치다. 하드코딩 금지.
    - embed_subtitles=True → writesubtitles + SRT 자동변환 병합
    - embed_thumbnail=True → 커버 썸네일 병합
    - embed_chapters(기본 True) → 챕터/메타데이터 병합
    - subtitle_langs: "all"이면 allsubtitles, 아니면 subtitleslangs 목록
    """
    cfg = cfg or {}
    pp = opts.setdefault("postprocessors", [])

    def _has(key):
        return any(isinstance(p, dict) and p.get("key") == key for p in pp)

    if cfg.get("embed_subtitles"):
        langs = str(cfg.get("subtitle_langs") or "all").strip() or "all"
        if langs.lower() == "all":
            opts["allsubtitles"] = True
        else:
            opts["subtitleslangs"] = [s.strip() for s in langs.split(",") if s.strip()]
        opts["writesubtitles"] = True
        if not _has("FFmpegSubtitlesConvertor"):
            pp.append({"key": "FFmpegSubtitlesConvertor", "format": "srt"})
        if not _has("FFmpegEmbedSubtitle"):
            pp.append({"key": "FFmpegEmbedSubtitle", "already_have_subtitle": False})

    if cfg.get("embed_thumbnail") and not _has("EmbedThumbnail"):
        pp.append({"key": "EmbedThumbnail", "already_have_thumbnail": False})

    if cfg.get("embed_chapters", True) and not _has("FFmpegMetadata"):
        pp.append({"key": "FFmpegMetadata", "add_chapters": True, "add_metadata": True})

    return opts


def _concurrent_fragments(cfg):
    """병렬 조각 수 — fast_download on이면 cfg 값(기본 4), off면 1(순차)."""
    if not (cfg or {}).get("fast_download"):
        return 1
    try:
        n = int((cfg or {}).get("concurrent_fragments", 4) or 4)
    except (TypeError, ValueError):
        n = 4
    return max(1, min(n, 16))


def _apply_client_opts(opts, cfg):
    """유튜브 player_client 지정 — **호출하지 않는다**(순정 위임).

    [v3.13.0 폐기] 이 헬퍼는 남아 있어도 아무도 호출해서는 안 된다.
    client를 지정하면 yt-dlp 순정의 폴백 체인(`_DEFAULT_CLIENTS`)이
    덮어써져, 순정이 못 고르는 상황을 앱이 못 고르게 된다. 순정은
    visionos → web_embedded → tv_downgraded → web_safari → mweb 순으로
    스스로 폴백하고 EJS JS 챌린지 솔버까지 함께 돌린다. 그 판단을 앱이
    대신할 이유가 없다 — yt-dlp가 YouTube 구조를 더 잘 안다.

    [남겨 두는 이유] 삭제는 호출부 대역이 많아 계약 테스트가 먼저 죽는다.
    호출이 0건인 상태를 테스트가 단언하게 해, 회귀를 구조적으로 막는다.
    """
    return opts


def _apply_cookie_opts(opts, cfg):
    """브라우저 쿠키 설정을 ydl_opts에 반영 (4곳 중복 제거 공통 헬퍼)."""
    browser = cfg.get("browser_cookie", "none")
    if browser not in ["none", "auto", "cookie_file"]:
        opts["cookiesfrombrowser"] = (browser,)
    elif browser == "cookie_file" and os.path.exists(cfg.get("cookie_file_path", "")):
        opts["cookiefile"] = cfg["cookie_file_path"]
    return opts


def _apply_ejs_opts(opts):
    """YouTube JS 챌린지(n-sig) 솔버 실행 환경 구성.

    1) js_runtimes: node 명시 주입 — [근본 수정] yt-dlp의 기본 JS 런타임은
       'deno'뿐이고 PATH 탐색으로만 node를 찾는다. 이 앱은 node를
       writable_base()/node(포터블)에 자체 수급하므로 PATH에 없고,
       결과적으로 n-challenge solving이 실패해 web 계열 포맷이 증발했다
       ("No video formats found" → 회전 실패로 이어짐). node_exe()로
       탐색한 실행 파일을 js_runtimes={'node': {'path': ...}}로 명시 주입해
       해결한다. node가 없으면 기본값(deno) 유지.
    2) remote_components: ejs:github 허용 — GitHub에서 챌린지 솔버 스크립트
       자동 수급(yt-dlp-ejs PyPI 패키지 미설치 환경에서 필수).
    """
    try:
        import importlib
        node_provider_service = importlib.import_module("minint.infra.node_provider_service")
        node = node_provider_service.node_exe()
        if node:
            opts.setdefault("js_runtimes", {})
            if "node" not in opts["js_runtimes"]:
                # [경계 정규화 v3.12.8] node_exe()는 Path를 반환한다.
                # yt-dlp는 js_runtimes[...]['path']를 str로 가정하고
                # 내부에서 .decode()를 호출한다 — Path를 그대로 주입하면
                # 'PosixPath' object has no attribute 'decode'로 죽는다.
                # ffmpeg_location과 동일한 경계 규칙: 외부 opts는 항상 str.
                opts["js_runtimes"]["node"] = {"path": str(node)}
    except Exception:  # noqa: BLE001, S110 — 탐색 실패 시 기본(deno) 폴백
        pass
    if "remote_components" not in opts:
        opts["remote_components"] = []
    if "ejs:github" not in opts["remote_components"]:
        opts["remote_components"].append("ejs:github")
    return opts


def _apply_light_analysis_opts(opts):
    """[경량 분석] YouTube HLS/DASH 매니페스트 열거 생략 — 분석 스톨 차단.

    yt-dlp youtube 추출기는 web 붕괴 시 tv/visionos 등 HLS 계열 클라이언트로
    폴백하며, 이때 'Downloading m3u8 information' 단계에서 매니페스트 전체
    변형을 내려받는다. 이 요청은 googlevideo 셔드 지연/스로틀 환경에서
    멈춰 분석이 'analyzing...'에 영원히 갇히는 원인이 된다.

    분석은 채널명/제목/포맷 개수 등 기본 정보만 필요하므로 매니페스트를
    열거하지 않고 플레이어 응답의 직접 URL 포맷만 취한다. 실제 데이터 수급
    (매니페스트 재열거 + JS 챌린지/PO 토큰 우회)은 DownloadWorker의 무거운
    경로가 담당한다 — 가벼운 동작(살펴보기)과 무거운 동작(내려받기) 분리.
    """
    ea = opts.setdefault("extractor_args", {}).setdefault("youtube", {})
    skip = ea.setdefault("skip", [])
    for manifest in ("hls", "dash"):
        if manifest not in skip:
            skip.append(manifest)
    return opts


def _apply_pot_opts(opts, video_id, client="web_embedded"):
    """bgutil 독립 서버에서 PO 토큰을 직접 패칭해 extractor_args로 주입.

    [변경] 기존 Python 플러그인(yt_dlp_plugins/getpot_bgutil) 자동 주입을
    제거하고, 앱이 bgutil HTTP 서버에 POST /get_pot를 직접 호출해
    `youtube:po_token=CLIENT.gvs+TOKEN` 형태로 명시 전달한다.
    - 플러그인 제거 → 토큰 생성이 블랙박스가 아니라 앱이 완전히 제어
    - 서버 미기동 시 기존 빌드가 있으면 즉시 온디맨드 스폰하여 연령제한 풀포맷 확보
    - 연령제한(web_creator) 및 일반(web/web_embedded) 클라이언트 모두에 GVS 토큰 공급
    - [결함 2 수리] visitorData 함께 주입 → 세션 바인딩 유지
    """
    if not video_id:
        return opts
    import importlib
    po_client = importlib.import_module("minint.infra.po_client")
    # 서버 미기동 시 빌드 산출물이 있으면 온디맨드 스폰
    if not po_client.probe_server().reachable:
        try:
            pot_server_service = importlib.import_module("minint.infra.pot_server_service")
            if pot_server_service.built_server_js():
                pot_server_service._spawn_existing()
        except Exception:  # noqa: BLE001, S110 — 온디맨드 스폰 실패 시 토큰 조회 계속 진행 (best-effort)
            pass

    token, visitor_data = po_client.fetch_po_token(video_id)
    if not token:
        return opts
    ea = opts.setdefault("extractor_args", {}).setdefault("youtube", {})
    # po_token은 list[str] — web, web_creator, web_embedded 다중 클라이언트 지원
    targets = {client, "web", "web_creator"}
    for c in targets:
        ea.setdefault("po_token", []).append(f"{c}.gvs+{token}")
        ea.setdefault("po_token", []).append(f"{c}+{token}")
    # [결함 2 수리] visitor_data 주입 — 세션 바인딩으로 403 방지
    if visitor_data:
        ea.setdefault("visitor_data", []).append(visitor_data)
    return opts


def _dedupe_by_label(formats):
    """표시 라벨이 동일한 포맷은 대표 1개만 남긴다 (라이브 HLS 중복 제거).

    [B8/B-F5] dedupe 키는 구조 필드 — 표시 문자열(`label`)을 키로 쓰면
    ID만 다른 variant가 조용히 소실되고, 라벨 포맷 변경이 dedupe를 바꾼다.
    label은 렌더 전용으로 강등한다.
    """
    seen, unique = set(), []
    for fmt in formats:
        key = (
            str(fmt.get("id") or ""),
            fmt.get("height") or 0,
            fmt.get("tbr") or fmt.get("abr") or 0,
            str(fmt.get("vcodec") or fmt.get("acodec") or ""),
        )
        if key not in seen:
            seen.add(key)
            unique.append(fmt)
    return unique
