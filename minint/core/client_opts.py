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
    - audio_only=True → 오디오 코덱 추출 — 컨테이너 선택 연동 (6번).
      mp3/m4a면 FFmpegExtractAudio, webm이면 원본 유지(변환 없음),
      mkv면 무손실 리먹스(FFmpegVideoRemuxer) — ACODECS에 mkv 타깃이 없어
      여기서 변환하면 PP 에러가 난다 (A-5).
    """
    cfg = cfg or {}
    pp = opts.setdefault("postprocessors", [])

    def _has(key):
        return any(isinstance(p, dict) and p.get("key") == key for p in pp)

    if cfg.get("audio_only") and not _has("FFmpegExtractAudio"):
        codec = str(cfg.get("container") or "mp3").strip().lower()
        if codec == "webm":
            pass  # 원본 유지 — opus/webm을 굳이 재인코딩하지 않는다.
        elif codec == "mkv":
            pass  # 리먹스로 묶는다 (아래 FFmpegVideoRemuxer).
        elif codec in ("m4a", "mp4a", "aac"):
            pp.append({"key": "FFmpegExtractAudio",
                       "preferredcodec": "m4a", "preferredquality": "192"})
            # [skip] 최종 .m4a를 본다 — 소스(.webm)는 변환 후 지워져
            # final_ext 없이는 "이미 있음"을 못 맞추고 매번 다시 받는다
            # (벤더: "Expected final extension; used to detect when the
            # file was already downloaded"). 명중 시 hook 없이 skip 마감.
            opts["final_ext"] = "m4a"
        else:
            # [mp3 VBR] 고정 192k CBR을 폐지 — 음질 기반 가변 비트레이트
            # (`-q:a 2`, 투명 수준). 트랜스코딩에 고정 수를 박으면 원본
            # 비트레이트와 무관하게 천장이 생긴다 (2026-10-10 사용자 지적).
            pp.append({"key": "FFmpegExtractAudio",
                       "preferredcodec": "mp3", "preferredquality": "2"})
            # [skip] m4a와 동형 — 최종 .mp3을 본다.
            opts["final_ext"] = "mp3"

    # [A-5] mkv 오디오 — opus/AAC 둘 다 마트료시카에 담겨 무손실 리먹스.
    # 썸네일 임베드보다 먼저 와야 최종 .mkv에 박힌다.
    if (cfg.get("audio_only")
            and str(cfg.get("container") or "").strip().lower() == "mkv"
            and not _has("FFmpegVideoRemuxer")):
        pp.append({"key": "FFmpegVideoRemuxer", "preferedformat": "mkv"})
        # [skip] 리먹스 산출물 .mkv를 본다 (위와 동형).
        opts["final_ext"] = "mkv"

    if cfg.get("embed_subtitles"):
        langs = str(cfg.get("subtitle_langs") or "all").strip() or "all"
        if langs.lower() == "all":
            opts["allsubtitles"] = True
            # [live_chat 제외] JSON 자막은 변환·임베드가 불가라서 받아도
            # 버려진다 — 받지도 않는다 (문서화된 ['all', '-live_chat'] 패턴).
            opts["subtitleslangs"] = ["all", "-live_chat"]
        else:
            opts["subtitleslangs"] = [s.strip() for s in langs.split(",") if s.strip()]
        opts["writesubtitles"] = True
        if not _has("FFmpegSubtitlesConvertor"):
            pp.append({"key": "FFmpegSubtitlesConvertor", "format": "srt"})
        if not _has("FFmpegEmbedSubtitle"):
            pp.append({"key": "FFmpegEmbedSubtitle", "already_have_subtitle": False})

    # [순서 — 업스트림과 동일] Metadata를 먼저, 썸네일을 마지막에.
    # 반대로 하면 Metadata(`m4a`는 `-vn`)가 방금 박은 커버를 지운다 (4종 실측).
    # yt-dlp 본체도 FFmpegMetadata → EmbedThumbnail 순서다.
    if cfg.get("embed_chapters", True) and not _has("FFmpegMetadata"):
        pp.append({"key": "FFmpegMetadata", "add_chapters": True, "add_metadata": True})

    # [A-5 실측] writethumbnail 없으면 썸네일 파일이 디스크에 없어 PP가
    # "no thumbnails on disk"로 무음 스킵한다. 임베드 후 잔류 파일은
    # PP가 지운다(already_have_thumbnail=False) — 남지 않는다.
    # [4종 실측] webm 산출물(`.webm`)은 PP 미지원이라 예외로 다운로드를
    # 깨뜨린다 — 썸네일 주입 자체를 생략한다 (스킵, 실패 아님).
    webm_ok = not (cfg.get("audio_only")
                   and str(cfg.get("container") or "").strip().lower() == "webm")
    if cfg.get("embed_thumbnail") and not _has("EmbedThumbnail") and webm_ok:
        opts["writethumbnail"] = True
        pp.append({"key": "EmbedThumbnail", "already_have_thumbnail": False})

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


def _apply_cookie_opts(opts, cfg):
    """브라우저 쿠키 설정을 ydl_opts에 반영 (4곳 중복 제거 공통 헬퍼)."""
    browser = cfg.get("browser_cookie", "none")
    if browser not in ["none", "auto", "cookie_file"]:
        # [핀고정 스냅샷] browser dir newest-pickup은 컴포넌트 데코이 DB를
        # 고를 때가 있어(39행) age 인증이 깨진다. 핀고정 추출→cookies.txt를
        # 먼저 시도하고, 실패해야 레거시 browser 모드로 떨어진다.
        try:
            from minint.infra.ytdlp.pinned_cookies import snapshot_pinned_cookies

            snap = snapshot_pinned_cookies(browser)
        except Exception:  # noqa: BLE001 — 스냅샷 실패는 레거시
            snap = None
        if snap is not None:
            from minint.infra.ytdlp.pinned_cookies import snapshot_path

            opts["cookiefile"] = snapshot_path()
            return opts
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
