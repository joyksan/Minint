##### live_recorder.py - 라이브 녹화 파이프라인 (yt-dlp + ffmpeg)
"""유튜브·치지직 라이브를 ffmpeg 자식 프로세스로 녹화한다.

- yt-dlp로 포맷 URL만 추출하고, 실제 수신은 ffmpeg로 위임
- **릴레이 계측**: ffmpeg stdout(파이프) 을 Python 이 256KB 청크로 읽어
  최종 파일에 실기록하며, 그 바이트 수 = 네트워크 실수신량 → ctx.speed_win(add) 로 속도 측정
- stderr 는 별도 스레드로 상세 로그 유지
- 취소 시 kill + stdout 큐 drain (이후 'truncated' 오탐 방지)
- **출력 소유권 단일화**: FFmpeg는 stdout 파이프로만 출력, Python이 파일 소유자로서 기록
- **논블로킹 읽기**: reader 스레드 + Queue로 1초 타임아웃 폴링 → 취소/워치독 하트비트 체크 가능
"""
import os
import queue
import subprocess
import threading
import time
from contextlib import suppress

from minint.core.media import (
    format_bytes,
)
from minint.foundation.diagnostics import raw_log_handler as raw_log
from minint.foundation.diagnostics.log_emitter_service import emit_error_standard
from minint.foundation.file_utils import cleanup_temp_files
from minint.foundation.site_detector import platform_of_ctx
from minint.foundation.speed_window import format_speed
from minint.foundation.text_parser import (
    _FILENAME_STEM_BUDGET,
    fit_filename_stem,
    get_filename_template,
)
from minint.infra.ytdlp import runner_service as ytdlp_runner
from minint.pipeline.fault_interceptor import RuntimeFault, RuntimeFaultInterceptor
from minint.pipeline.progress_emitter_service import (
    batch_slot,
    dl_slot,
    emit_dl,
    emit_live_final_stats,
    log_success_info,
)

# FFmpeg stdout 읽기 청크 크기 (256KB)
_READ_CHUNK = 256 * 1024
# 진행 로그 발행 간격 (초) — 100ms마다 펄스바 1스텝 갱신 (왕복 24스텝이 약 2.4초로 유려하게 이동)
_TICK_INTERVAL = 0.1
# [결함 2 수리] 논블로킹 읽기 셀렉터 타임아웃 (초) — 네트워크 idle 시에도 부드러운 펄스 애니메이션 유지
_SELECTOR_TIMEOUT = 0.05
# [결함 5 수리] 워치독 하트비트 발행 간격 (초)
_WATCHDOG_HEARTBEAT_INTERVAL = 5.0


def _cap_live_basename(template: str, info: dict) -> str:
    """라이브 파일명 — 제목분만 바이트 예산에 맞춘다.

    빈 제목으로 한 번 포맷해 고정분(prefix·suffix·ext) 길이를 재고,
    남는 예산을 제목에 준다. 접미사([id])를 보존한다.
    """
    probe = template % {**info, "title": ""}
    from minint.pipeline.target_downloader.naming import sanitize_path_part

    title = sanitize_path_part(
        str(info.get("title") or "live"), "live")
    title = fit_filename_stem(
        title,
        max(16, _FILENAME_STEM_BUDGET - len(probe.encode("utf-8"))),
    )
    # [S-1 residual] 템플릿의 %(uploader)s·%(id)s도 원격 입력이다 —
    # title만 살균하면 uploader="../../x"가 경로를 뚫는다.
    safe = dict(info)
    safe["title"] = title
    safe["uploader"] = sanitize_path_part(
        str(info.get("uploader") or ""), "")
    safe["id"] = sanitize_path_part(str(info.get("id") or ""), "")
    return template % safe


def _live_thumb_url(info) -> str:
    """라이브 info 썸네일 — 최고 해상도 http URL, 없으면 ""."""
    try:
        cands = [t for t in ((info or {}).get("thumbnails") or [])
                 if isinstance(t, dict) and str(t.get("url") or "").startswith("http")]
        if not cands:
            return ""
        cands.sort(key=lambda t: int(t.get("width") or 0) * int(t.get("height") or 0))
        return str(cands[-1].get("url") or "")
    except Exception:  # noqa: BLE001 — 판정 실패 시 없음
        return ""


def download_youtube_live(ctx, url):
    """유튜브 라이브 — yt-dlp로 포맷 URL만 추출 후 Python이 파일을 기록한다.

    FFmpeg는 MPEG-TS를 stdout으로만 출력한다. Python이 최종 출력 파일의 유일한
    작성자가 되어 FFmpeg와 파일 소유권을 공유하지 않는다.
    """
    v_sel = str(getattr(ctx, "v_sel", None) or "").strip()
    live_fmt = f"{v_sel}+ba/b" if v_sel and v_sel != "auto" else "bv*+ba/b"
    opts = {
        "logger": ctx.logger,
        "noplaylist": True,
        "format": live_fmt,
        "skip_download": True,
        "extract_flat": False,
    }
    from minint.core.client_opts import (
        _apply_cookie_opts,
        _apply_ejs_opts,
        _apply_ffmpeg_opts,
    )
    from minint.pipeline.dl_context import (
        resolve_cookiefile,
        resolve_ffmpeg_location,
        resolve_node_path,
    )
    from minint.pipeline.target_downloader.naming import contain_in_dir

    _apply_cookie_opts(opts, ctx.cfg,
                       cookiefile=resolve_cookiefile(ctx.cfg))
    _apply_ejs_opts(opts, node_path=resolve_node_path())
    _apply_ffmpeg_opts(opts, ffmpeg_location=resolve_ffmpeg_location())

    # [ADR-016] 실행은 인프라가 소유한다 — 직접 `import yt_dlp` 금지.
    info = ytdlp_runner.extract_info(url, opts)

    if not info:
        raise RuntimeError("live info fail")

    # [A-5b] 커버 원천 보관 — audio_only+embed 시 finalize에서 첨부.
    try:
        ctx._live_thumb_url = _live_thumb_url(info)
    except Exception:  # noqa: BLE001, S110 — 보관 실패 무시
        logger.debug("noqa: BLE001, S110 — 보관 실패 무시", exc_info=True)
        pass

    stream_urls = []
    if info.get("requested_formats"):
        for rf in info["requested_formats"]:
            u = rf.get("url")
            if u:
                stream_urls.append(u)
    elif info.get("url"):
        stream_urls.append(info.get("url"))

    if not stream_urls:
        raise RuntimeError("live URL missing")

    out_file = contain_in_dir(
        ctx.cfg["download_path"],
        _cap_live_basename(get_filename_template(ctx.cfg), info),
    )

    temp_ts, _, _ = prepare_live_paths(ctx, out_file)
    from minint.infra.components_registry import ffmpeg_bin

    cmd = [ffmpeg_bin(), "-extension_picky", "0", "-y"]
    for u in stream_urls:
        cmd.extend(["-i", u])
    cmd.extend(["-c", "copy", "-f", "mpegts", "pipe:1"])
    return record_live_stream(ctx, cmd, temp_ts, log_tag="FFmpeg")


def _unique_path(path: str) -> str:
    """기존 파일과 충돌하지 않는 경로 — `name (1).ext` 접미사 방식.

    라이브 재녹화 시 이전 부분 녹화물이 `os.replace`·`"wb"`로 덮여
    사라지던 결함 대책 (사용자 확정). 존재하지 않으면 원본 그대로.
    """
    if not path or not os.path.exists(path):
        return path
    base, ext = os.path.splitext(path)
    n = 1
    while True:
        cand = f"{base} ({n}){ext}"
        if not os.path.exists(cand):
            return cand
        n += 1


#: [A-4b] 치지직 오디오 매핑 — mp3는 .mp3, 나머지는 전부 mkv.
#: 코덱은 항상 libmp3lame VBR(`-q:a 2`, VOD와 동일). m4a/webm 설정이어도
#: 치지직에선 mkv(mp3-in-mkv)로 떨어진다 — 기본값이자 유일한 대안.
#: Matroska는 MP3 정식 지원이라 무효 컨테이너가 아니다.
_LIVE_AUDIO_MP3 = ("mp3", "libmp3lame")
_LIVE_AUDIO_MKV = ("mkv", "libmp3lame")
_LIVE_AUDIO_QUALITY = "2"


def _live_audio_target(ctx):
    """오디오 전용 산출물 — ("mp3"|"mkv", "libmp3lame") 또는 None.

    chzzk 다운로더가 `ctx._live_src_acodec`을 적어둘 때만 동작한다
    (치지직 오디오 작업 표식 — 값은 정보용). 플래그가 없으면
    (유튜브 live·일반 모드) None으로 기존 mp4/mkv 경로를 그대로 탄다.
    mp3 설정이면 .mp3, 그 외(mkv/m4a/webm/기타)는 전부 mkv —
    치지직 오디오는 mp3-in-mkv 아니면 mp3 파일 둘 중 하나다.
    """
    if getattr(ctx, "_live_src_acodec", None) is None:
        return None
    if not (getattr(ctx, "cfg", None) or {}).get("audio_only"):
        return None
    key = str(ctx.cfg.get("container") or "").strip().lower()
    if key == "mp3":
        return _LIVE_AUDIO_MP3
    return _LIVE_AUDIO_MKV


def finalize_output_file(ctx, out_file):
    """산출물 확정 — 설정 컨테이너로 마무리 (VOD/클립·라이브 공용).

    오디오 전용이면 mp3 단일 후처리, 일반 mkv면 무손실 리먹스,
    그 외(mp4 등)는 그대로. `_remux_live_output` 위임용 공개 진입점.
    """
    return _remux_live_output(ctx, out_file)


def attach_audio_thumbnail(ctx, audio_path, thumb_url) -> bool:
    """오디오 산출물에 커버를 붙인다 — mp3/mkv만 (m4a/webm 스킵).

    yt-dlp EmbedThumbnail과 같은 ffmpeg 처방을 수동으로 수행한다
    (mp3 APIC / mkv attach). 치지직 경로는 yt-dlp PP를 안 타므로
    여기서 직접 한다. 썸네일 jpg는 임시 파일로 받아 쓰고 지운다.
    성공 True, 스킵·실패 False (조용 — 실패가 다운로드를 깨지 않는다).
    """
    import tempfile
    import urllib.request

    from minint.infra.os_platform import sanitized_spawn_env, spawn_kwargs
    from minint.sites.chzzk import ChzzkHandler

    if not thumb_url or not audio_path or not os.path.isfile(audio_path):
        return False
    ext = os.path.splitext(audio_path)[1].lstrip(".").lower()
    if ext not in ("mp3", "mkv"):
        return False
    # [S-5] 미수급이면 조용히 스킵 — 커버 실패가 다운로드를 깨지 않는다.
    try:
        from minint.infra.components_registry import ffmpeg_bin

        _ff = ffmpeg_bin()
    except RuntimeError:
        return False
    # [C-1] finally 참조 전 선행 초기화 — 다운로드 실패 시 미바인드 NameError 방지.
    thumb_path = ""
    staging = ""
    try:
        req = urllib.request.Request(
            str(thumb_url),
            headers={"User-Agent": "Mozilla/5.0",
                     # M2a — 핸들러 단일 출처
                     "Referer": ChzzkHandler().referer()},
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            # [S-8] 썸네일 10MB 상한 — 무제한 read 금지.
            data = resp.read(10 * 1024 * 1024 + 1)
            if len(data) > 10 * 1024 * 1024:
                return False
        if not data:
            return False
        # [S-6] 공유 tmp + 예측 형제경로 폐지 — 오디오와 동디렉토리·난수명으로.
        # os.replace 원자성은 동일 fs라 유지된다. mkstemp 기본 0600.
        _dd = os.path.dirname(os.path.abspath(audio_path)) or "."
        fd, thumb_path = tempfile.mkstemp(
            suffix=".jpg", prefix="chzzk_thumb_", dir=_dd)
        os.close(fd)
        try:
            with open(thumb_path, "wb") as f:
                f.write(data)
            fd2, staging = tempfile.mkstemp(
                suffix=f".{ext}", prefix="chzzk_cover_", dir=_dd)
            os.close(fd2)
            if ext == "mp3":
                cmd = [_ff, "-y", "-i", audio_path, "-i", thumb_path,
                       "-c", "copy", "-map", "0:0", "-map", "1:0",
                       "-write_id3v1", "1", "-id3v2_version", "3",
                       "-metadata:s:v", "title=Album cover",
                       "-metadata:s:v", "comment=Cover (front)", staging]
            else:
                # [mkv] yt-dlp 처방 그대로 — 단일 입력 + attach 경로.
                cmd = [_ff, "-y", "-i", audio_path,
                       "-c", "copy",
                       "-attach", thumb_path,
                       "-metadata:s", "mimetype=image/jpeg",
                       "-metadata:s", "filename=cover.jpg", staging]
            subprocess.run(cmd, capture_output=True, check=True,
                           timeout=120, env=sanitized_spawn_env(),
                           **spawn_kwargs())
            if not os.path.getsize(staging):
                return False
            os.replace(staging, audio_path)
            return True
        finally:
            with suppress(OSError):
                os.remove(thumb_path)
            with suppress(OSError):
                if os.path.isfile(staging) and os.path.abspath(staging) != os.path.abspath(audio_path):
                    os.remove(staging)
    except Exception:  # noqa: BLE001 — 커버 실패는 다운로드 성공 유지
        return False


def prepare_live_paths(ctx, out_file, thumb_url=None):
    """릴레이 기록용 임시 TS 및 썸네일·최종 출력 경로를 도출한다.

    [덮어쓰기 방지] 이전 녹화물(mp4/mkv) 또는 이전 temp(ts)가 잔류하면
    ` (1)`, ` (2)` 접미사를 붙여 이전 파일을 절대 덮어쓰지 않는다.

    [A-4b] 오디오 전용(chzzk, `_live_src_acodec` 보유)은 mp3 단일 —
    mp4/mkv 게이트를 타지 않는다. 플래그가 없으면(유튜브 live 등) 기존 경로.
    """
    audio_target = _live_audio_target(ctx)
    if audio_target is not None:
        container = audio_target[0]
    else:
        ext = os.path.splitext(out_file)[1].lstrip(".").lower()
        container = ext if ext in ("mp4", "mkv") else str(getattr(ctx, "cfg", {}).get("container", "mp4") if ctx else "mp4").lower()
        if container not in ("mp4", "mkv"):
            container = "mp4"
    base, _ = os.path.splitext(out_file)
    base = base.removesuffix("_temp")

    # 최종 파일이나 임시 파일 중 하나라도 있으면 다음 번호 탐색
    cand_base = base
    n = 1
    while os.path.exists(f"{cand_base}.{container}") or os.path.exists(f"{cand_base}_temp.ts"):
        cand_base = f"{base} ({n})"
        n += 1

    temp_ts = f"{cand_base}_temp.ts"
    resolved_out = f"{cand_base}.{container}"
    thumb_file = f"{cand_base}_temp_thumb.jpg" if thumb_url else None
    return temp_ts, thumb_file, resolved_out


def _remux_live_output(ctx, out_file):
    """TS를 별도 파일로 변환한 뒤 교체한다. 실패하면 원본을 보존한다.

    [A-4b] 오디오 전용(chzzk)은 mp3 단일 — `-vn` libmp3lame VBR.
    플래그 없으면 기존 `-c copy` mp4/mkv 경로 그대로다.
    """
    from minint.infra.os_platform import sanitized_spawn_env, spawn_kwargs

    if not out_file or not os.path.isfile(out_file) or not os.path.getsize(out_file):
        return None
    # [S-5] 미수급이면 원본 보존 후 None — 실패와 동일 계약.
    try:
        from minint.infra.components_registry import ffmpeg_bin

        _ff = ffmpeg_bin()
    except RuntimeError:
        return None
    audio_target = _live_audio_target(ctx)
    if audio_target is None:
        target_ext = str(ctx.cfg.get("container", "mp4") or "mp4").lower()
        if target_ext not in ("mp4", "mkv"):
            target_ext = "mp4"
        audio_cmd: list | None = None
    else:
        # [mp3/mkv 이중] 치지직 오디오는 libmp3lame VBR(`-q:a 2`, VOD와 동일).
        # mp3면 .mp3, 그 외(mkv/m4a/webm)는 mp3-in-mkv — Matroska는 MP3 정식 지원.
        target_ext, _enc = audio_target
        audio_cmd = ["-vn", "-c:a", _enc, "-q:a", "2"]
    base = os.path.splitext(out_file)[0].removesuffix("_temp")
    out_path = _unique_path(base + f".{target_ext}")
    # 기존 최종 파일과 원본 TS는 변환 성공 전까지 건드리지 않는다.
    # _unique_path로 미사용 번호를 받았으므로 replace는 덮어쓰지 않는다.
    import tempfile
    fd, staging = tempfile.mkstemp(suffix=f".{target_ext}", dir=os.path.dirname(out_file) or ".")
    os.close(fd)
    if audio_cmd is None:
        cmd = [_ff, "-y", "-i", out_file, "-c", "copy", staging]
    else:
        cmd = [_ff, "-y", "-i", out_file, *audio_cmd, staging]
    if audio_cmd is not None:
        # [변환 표시] 100% 뒤 인코딩 시간 동안 화면이 얼어붙는다 (실측) —
        # 같은 슬롯에 `merging...`을 박고 바는 100%로 둔다.
        try:
            _cv = emit_dl(status="RUN", scope=platform_of_ctx(ctx),
                           stage="LIVE",
                           msg=f"merging... ({target_ext})",
                           pct=100.0, bar_frac=1.0)
            _cv.is_continuation = True
            raw_log.raw("dl", _cv, to_tui=True,
                        component_id=dl_slot(ctx), is_progress=True)
        except Exception:  # noqa: BLE001, S110 — 표시 실패가 변환을 막지 않음
            logger.debug("noqa: BLE001, S110 — 표시 실패가 변환을 막지 않음", exc_info=True)
            pass
    try:
        subprocess.run(cmd, capture_output=True, check=True, timeout=120, env=sanitized_spawn_env(), **spawn_kwargs())
        if not os.path.getsize(staging):
            raise RuntimeError("empty remux output")
        os.replace(staging, out_path)
        if os.path.abspath(out_file) != os.path.abspath(out_path):
            os.remove(out_file)
        # [A-5b 커버] 오디오 전용 + 썸네일 ON이면 커버 첨부 (mp3/mkv만, 조용히).
        try:
            if bool((getattr(ctx, "cfg", None) or {}).get("audio_only")) and getattr(ctx, "cfg", None).get("embed_thumbnail"):
                attach_audio_thumbnail(
                    ctx, out_path, getattr(ctx, "_live_thumb_url", "") or "")
        except Exception:  # noqa: BLE001, S110 — 커버 실패 무시
            logger.debug("noqa: BLE001, S110 — 커버 실패 무시", exc_info=True)
            pass
        return out_path
    except Exception as ex:  # noqa: BLE001 — remux 실패 시 raw 버스 기록 후 None
        raw_log.raw(
            "media",
            emit_dl(status="FAIL", scope=platform_of_ctx(ctx),
                    stage="LIVE", msg=f"live remux failed — {ex}; source retained: {out_file}",
                    is_error=True),
            to_tui=False,
        )
        return None
    finally:
        with suppress(OSError):
            os.remove(staging)



def handle_stream_finish(ctx, is_live, temp_file, proc_code=0):
    """성공한 변환만 완료 처리하고, 취소/실패한 원본 녹화는 보존한다."""
    has_data = bool(temp_file and os.path.isfile(temp_file) and os.path.getsize(temp_file))
    stats = getattr(ctx, "live_session_stats", None)
    if ctx.state.get("canceled"):
        ctx.live_partially_saved = has_data
        if has_data:
            if isinstance(stats, dict):
                stats["partial_saved"] = int(stats.get("partial_saved", 0) or 0) + 1
            # [U20] 취소분도 mp4/mkv로 묶는다 — temp.ts 잔재 금지.
            # `-c copy`라 빠르고, 실패하면 기존대로 temp를 남긴다.
            saved = _remux_live_output(ctx, temp_file)
            # [4줄 계약 — 펄스 동결] 취소분 안내는 새 줄이 아니라 펄스
            # 슬롯에 — 줄 누적 방지. 바는 살리고 msg만 `user canceled`로,
            # 클릭은 부분 파일로 잇는다 (media_ref). 재시작 틱이 같은
            # 슬롯을 다시 굴린다. F12 원문(부분 경로)은 detail이 맡는다.
            try:
                _rate = ctx.speed_win.speed()
            except Exception:  # noqa: BLE001 — 속도 실패 시 0
                _rate = 0.0
            _ev = _live_abort_event(ctx, _rate)
            _ref = str(saved or temp_file)
            if _ref:
                _ev.media_ref = _ref
            raw_log.raw(
                "dl", _ev, to_tui=True,
                component_id=dl_slot(ctx), is_progress=True,
            )
            # F12 원문(부분 경로)은 별도 보관 — TUI는 슬롯 1줄이 맡는다.
            _f12_evt = emit_dl(
                status="ABORT", stage="LIVE",
                scope=platform_of_ctx(ctx),
                msg=(f"partial recording saved: {saved}"
                     if saved else
                     f"partial recording retained: {temp_file}"),
            )
            _f12_evt.detail = str(saved or temp_file)
            raw_log.raw(
                "dl",
                _f12_evt,
                to_tui=False,
            )
        elif temp_file and os.path.isfile(temp_file):
            # [빈 고아 정리] 1바이트도 못 받고 취소된 temp는 인코딩할 게
            # 없다 — 남기면 `(1)_temp.ts` 같은 0바이트가 쌓인다 (실측).
            # 내용이 있으면 위 has_data 분기가 리먹스를 시도하므로
            # 여기 오는 것은 0바이트뿐이다. 조용히 지운다 (줄 없음).
            with suppress(OSError):
                if os.path.getsize(temp_file) == 0:
                    os.remove(temp_file)
        return False
    if not has_data:
        if isinstance(stats, dict):
            stats["fail"] = int(stats.get("fail", 0) or 0) + 1
        # [P1] 카드 귀속 — 빈 녹화는 카드 reason으로. bare 줄 대신
        # 태스크 슬롯에 쏴 카드 L3가 말한다 (미매칭 epoch 폴백 유지).
        _evt = emit_dl(status="FAIL", stage="LIVE",
                       msg="empty recording (retry)", is_error=True)
        _evt.is_continuation = True
        raw_log.raw("dl", _evt, to_tui=True,
                    component_id=dl_slot(ctx), is_progress=True)
        return False
    if proc_code not in (0, None):
        if isinstance(stats, dict):
            stats["fail"] = int(stats.get("fail", 0) or 0) + 1
        # [P1] 카드 귀속 — 원문 경로(temp)는 F12로, TUI/카드는 사유만.
        _evt = emit_dl(status="FAIL", stage="LIVE",
                       msg=f"exit code {proc_code} (check F12)",
                       is_error=True)
        _evt.is_continuation = True
        raw_log.raw("dl", _evt, to_tui=True,
                    component_id=dl_slot(ctx), is_progress=True)
        _f12_evt = emit_dl(status="FAIL", stage="LIVE",
                           msg=f"exit code {proc_code}; source retained: {temp_file}",
                           is_error=True)
        raw_log.raw("dl", _f12_evt, to_tui=False)
        return False

    out_path = _remux_live_output(ctx, temp_file)
    if not out_path:
        if isinstance(stats, dict):
            stats["fail"] = int(stats.get("fail", 0) or 0) + 1
        return False
    if out_path and os.path.exists(out_path):
        if isinstance(stats, dict):
            stats["success"] = int(stats.get("success", 0) or 0) + 1
        size = os.path.getsize(out_path)
        evt = emit_dl(
            status="DONE",
            scope=platform_of_ctx(ctx),
            pct=100,
            bar_frac=1.0,
            stage="LIVE",
            msg=f"saved · {os.path.basename(out_path)} ({format_bytes(size)})",
        )
        # [P1] 저장줄은 F12로 — TUI는 카드 FINISHED가 말한다 (열기는 [/]).
        # 클릭 원자 참조는 F12 줄에 유지한다.
        evt.media_ref = str(out_path)
        raw_log.raw(
            "dl",
            evt,
            to_tui=False,
        )
        log_success_info(ctx, out_path)
    cleanup_temp_files(temp_file)
    return True



def _repair_runtime_fault(ctx, fault: RuntimeFault) -> bool:
    from minint.infra.provisioning.bridge import (
        provision_all_sync,
        provision_component_sync,
    )
    if fault.component:
        result = provision_component_sync(
            fault.component,
            log_func=None,
            force=True,
        )
        return result is None or bool(getattr(result, "success", False))
    results = provision_all_sync(log_func=None, stale_only=True)
    return bool(results) and all(
        bool(getattr(result, "success", False)) for result in results
    )


def _intercept_runtime_fault(ctx, exception: BaseException) -> bool:
    orchestrator = getattr(ctx, "dependency_orchestrator", None)
    if orchestrator is None:
        return False
    interceptor = RuntimeFaultInterceptor(
        lambda fault: orchestrator.handle_runtime_fault(
            fault,
            lambda received: _repair_runtime_fault(ctx, received),
        )
    )
    return interceptor.intercept(exception)


def _live_tick_event(ctx, fname: str, rate: float, step: int):
    """라이브 녹화 틱 — 분모 없는 진행은 바운스 바로 말한다.

    [왜 백분율이 아닌가] 라이브는 전체량이 없어 %가 거짓말이 된다.
    node 빌드 펄스바와 같은 바운스(`make_bouncing_bar`, core 단일 출처).
    `component_id`+`is_progress`로 TUI 제자리 갱신 + F12 제외 —
    100ms 틱이 부드럽게 갱신되지만 줄이 늘지 않는다.
    조판 규격: <BOUNCE_GAUGE> · <SPEED> · <MSG>
    - 선두 게이지: make_bouncing_bar (16블록)
    - 속도: _log_speed (8폭 우측 정렬)
    - 상태: 'recording' 단일 표기 (제목은 상단 1행에 이미 존재하므로 중복 배제)
    """
    from minint.foundation.diagnostics.log_emitter_service import (
        _log_speed,
        make_bouncing_bar,
    )

    bar = make_bouncing_bar(step)
    # [A2] 속도도 U-SPEED (M/s 무공백) — VOD 틱과 동일.
    speed_raw = format_speed(rate) if rate else "-"
    speed_fmt = _log_speed(speed_raw)
    # [브랜드 1회] opener 뒤의 후속줄은 블랭크.
    # speed=""로 전달하여 format_log_line의 선두 게이지 중복 조립을 방지하고 msg로 일원화
    _ev = emit_dl(
        status="RUN",
        scope=platform_of_ctx(ctx),
        speed="",
        stage="LIVE",
        msg=f"{bar} · {speed_fmt} · recording",
    )
    _ev.is_continuation = True
    return _ev


def _live_abort_event(ctx, rate: float = 0.0):
    """라이브 취소 동결 — 펄스 바는 살리고 msg만 `user canceled`로.

    [왜 pct 바가 아닌가] 라이브는 분모가 없어 %가 거짓말이다.
    VOD식 pct 동결을 쏘면 펄스 슬롯이 pct 바로 덮여
    재시작 근거(펄스)가 사라진다. 마지막 스텝의 바운스를 그대로
    두고 상태만 바꾼다 — 재시작 틱이 같은 슬롯을 다시 굴린다.
    """
    from minint.foundation.diagnostics.log_emitter_service import (
        make_bouncing_bar,
    )

    step = int(getattr(ctx, "_live_tick_step", 0) or 0)
    bar = make_bouncing_bar(step)
    _ev = emit_dl(
        status="ABORT",
        scope=platform_of_ctx(ctx),
        speed="",
        stage="LIVE",
        msg=f"{bar} · user canceled",
        is_error=True,
    )
    _ev.is_continuation = True
    return _ev


def _ffmpeg_stderr_kept(line: str) -> bool:
    """ffmpeg stderr 행의 버스 통과 여부.

    [U20] `frame=` 진행 줄·세그먼트 `Opening`·MOOV 알림은 정상 동작의
    숨소리다. 1초 1틱 펄스가 이미 같은 정보를 말하므로 버스에 올리면
    TUI·F12가 초당 수 줄씩 폭발한다 (실측: 수만 줄 frame= 홍수 + 펄스
    매몰). 진짜 이상(에러·경고·종료 사유)만 F12/파일에 남긴다.
    """
    s = str(line or "").strip()
    return not (
        s.startswith("frame=")
        or "Opening '" in s
        or "duplicated MOOV" in s
    )


def _kill_live_proc(proc, ctx, why: str) -> None:
    """릴레이 ffmpeg 강제 종료 — 트리 킬 + F12 기록 (침묵 suppress 금지).

    bare `proc.kill()` + `suppress(OSError)` 조합은 실패를 숨겨 좀비
    ffmpeg를 남겼다 (취소 후에도 터미널에서 계속 받는 실측).
    `kill_tree`(Job Object/프로세스 그룹) 후 생존 여부를 확인하고,
    살아 있으면 F12에 남긴다 — 조용히 못 죽이는 게 가장 나쁘다.
    """
    if proc is None:
        return
    try:
        exited = proc.poll() is not None
    except Exception:  # noqa: BLE001 — poll 불가면 킬 경로 계속
        exited = False
    if exited:
        return
    try:
        from minint.infra.os_platform import kill_tree

        kill_tree(proc)
    except Exception as ex:  # noqa: BLE001 — 킬 경로 자체 실패는 F12 기록
        raw_log.raw("LIVE", emit_error_standard(
            "LIVE", "LIVE", "live kill failed", f"{type(ex).__name__}: {ex}",
        ), to_tui=False)
        return
    try:
        if proc.poll() is None:
            raw_log.raw("LIVE", emit_error_standard(
                "LIVE", "LIVE", "live recorder still alive after kill",
                f"{why} — check F12/process list",
            ), to_tui=False)
    except Exception:  # noqa: BLE001, S110 — 확인 실패 무시
        logger.debug("noqa: BLE001, S110 — 확인 실패 무시", exc_info=True)
        pass


def record_live_stream(ctx, cmd, out_file, log_tag="FFmpeg", _retried=False):
    """ffmpeg 자식 프로세스 녹화 — 릴레이 계측 + stderr 로그 + 취소 처리.

    [결함 2 수리] reader 스레드 + Queue로 논블로킹 릴레이
    - Windows 파이프에서 selectors/select 미지원 문제 회피
    - 네트워크 단절 시에도 메인 루프가 1초마다 취소/워치독 체크
    [결함 5 수리] 5초마다 워치독 하트비트 호출
    """
    from minint.infra.os_platform import sanitized_spawn_env, spawn_kwargs

    try:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=False,
            env=sanitized_spawn_env(),
            **spawn_kwargs(),
        )
    except Exception as ex:
        if not _retried and _intercept_runtime_fault(ctx, ex):
            return record_live_stream(ctx, cmd, out_file, log_tag, _retried=True)
        raise

    # 컨텍스트에 프로세스 핸들 저장 (앱 종료 시 정리용)
    ctx._live_proc = proc
    # [재시작 펄스바 리셋] 새 녹화 또는 재개 시 step 0부터 다시 시작
    ctx._live_tick_step = 0

    # [결함 2 수리] stdout 읽기를 별도 스레드로 분리
    # - 메인 루프는 queue.get(timeout=1.0)으로 논블로킹
    # - reader 스레드가 블로킹 read를 담당하므로 네트워크 멈춤도 메인 UI를 막지 않음
    stdout_queue = queue.Queue()

    def _read_stdout():
        # [0% 동결 수리] `read(n)`은 파이프에서 n바이트가 찰 때까지
        # 반환하지 않는다 (BufferedReader가 n을 채우려 raw를 반복 호출).
        # 저비트레이트·시작 구간에서 256KB가 안 모이면 틱도 바이트도
        # 멈춘다 (0% 동결 실측). `read1(n)`은 가용한 만큼 즉시 돌려준다.
        # EOF 계약(b"" 종료)은 동일하다.
        _read1 = getattr(proc.stdout, "read1", None)
        try:
            while True:
                chunk = _read1(_READ_CHUNK) if callable(_read1) else proc.stdout.read(_READ_CHUNK)
                stdout_queue.put(chunk)
                if not chunk:
                    break
        except Exception as e:  # noqa: BLE001 — reader 스레드 예외는 raw 버스 기록 후 EOF
            # [Silent fallback 제거] reader 스레드 예외 로그 후 EOF sentinel 주입
            # [중복 import 제거] 모듈 전역 raw_log(21줄) 사용 — 지역 바인딩 회피
            raw_log.raw("LIVE", emit_error_standard("LIVE", "LIVE", "_read_stdout error", f"{type(e).__name__}: {e}"), to_tui=False)
            stdout_queue.put(b"")

    reader_t = threading.Thread(target=_read_stdout, daemon=True)
    reader_t.start()

    ctx.speed_win.reset()
    total_bytes = 0
    start_t = time.monotonic()
    last_tick = 0.0
    last_watchdog_heartbeat = 0.0

    def _drain_stderr():
        # stderr 는 별도 스레드로 실시간 상세 로그 유지 (버스 단일 경유)
        # [F823 수리] 종전에는 이 함수 안 243줄에서만 `import ... as raw_log`를 해
        # `raw_log`가 지역 변수로 바인딩됐다(LOAD_FAST_CHECK) → 아래 235줄 참조 시
        # 매 ffmpeg 로그마다 UnboundLocalError가 나 stderr가 통째로 유실됐다.
        # 모듈 전역 raw_log(21줄)를 그대로 쓰도록 지역 import를 제거한다.
        # [U20] TUI 홍수 차단 — stderr는 F12/파일에만. TUI는 펄스 슬롯 한 줄.
        from minint.foundation.diagnostics.log_event import LogEvent
        for raw in iter(proc.stderr.readline, b""):
            if raw:
                try:
                    text = raw.decode("utf-8", "replace").strip()
                    if not _ffmpeg_stderr_kept(text):
                        continue
                    raw_log.raw("ffmpeg",
                                LogEvent(stage="LIVE", status="RUN",
                                         scope="FFMP",
                                         msg=text,
                                      ),
                                to_tui=False,
                                )
                except Exception as e:  # noqa: BLE001 — stderr 드레인 예외는 raw 버스 기록
                    raw_log.raw("LIVE", emit_error_standard("LIVE", "LIVE", "_drain_stderr error", f"{type(e).__name__}: {e}"), to_tui=False)

    stderr_t = threading.Thread(target=_drain_stderr, daemon=True)
    stderr_t.start()

    returncode = -1
    _net_started = False
    try:
        with open(out_file, "wb") as out_f:
            while True:
                if ctx.state.get("canceled"):
                    if proc.poll() is None:
                        _kill_live_proc(proc, ctx, "user cancel")
                    break
                try:
                    chunk = stdout_queue.get(timeout=_SELECTOR_TIMEOUT)
                except queue.Empty:
                    chunk = None
                    # [결함 2 수리] 타임아웃마다 취소/워치독/프로세스 상태 체크
                    if ctx.state.get("canceled") and proc.poll() is None:
                        _kill_live_proc(proc, ctx, "user cancel (idle)")
                        break
                    # [결함 5 연동] 워치독 하트비트 (ctx에 워치독 참조가 있다면)
                    _try_watchdog_heartbeat(ctx, last_watchdog_heartbeat)
                    last_watchdog_heartbeat = time.monotonic()

                if chunk is not None:
                    if not chunk:
                        break
                    # [네트워크 수신 개시 시점 슬롯 갱신]
                    # restarting... (partial saved: 1) 상태에서 실제 데이터가 도착하면 recording (partial saved: 1)로 전환
                    if not _net_started and len(chunk) > 0:
                        _net_started = True
                        from minint.pipeline.finalizer_handler import (
                            format_live_in_progress_msg,
                        )
                        _live_msg = format_live_in_progress_msg(
                            getattr(ctx, "live_session_stats", None),
                            is_restarting=False,
                        )
                        _progress_ev = emit_dl(
                            status="RUN",
                            scope=platform_of_ctx(ctx),
                            msg=_live_msg,
                            pct=None,
                            bar_frac=None,
                        )
                        _progress_ev.is_continuation = True
                        raw_log.raw(
                            "dl",
                            _progress_ev,
                            to_tui=True,
                            component_id=batch_slot(ctx),
                            is_progress=True,
                        )
                    out_f.write(chunk)
                    total_bytes += len(chunk)
                    ctx.speed_win.add(total_bytes)

                # [부드러운 애니메이션] 네트워크 청크 수신 지연과 무관하게 100ms 주기로 부드러운 펄스 틱 발행
                now = time.monotonic()
                if now - last_tick >= _TICK_INTERVAL:
                    last_tick = now
                    rate = ctx.speed_win.speed()
                    fname = os.path.basename(out_file)
                    ctx._live_tick_step = int(getattr(ctx, "_live_tick_step", 0) or 0) + 1
                    raw_log.raw(
                        "dl",
                        _live_tick_event(ctx, fname, rate, ctx._live_tick_step),
                        to_tui=True,
                        component_id=dl_slot(ctx),
                        is_progress=True,
                    )

                # [결함 2 수리] 취소 요청 즉시 처리
                if ctx.state.get("canceled") and proc.poll() is None:
                    _kill_live_proc(proc, ctx, "user cancel (chunk)")
                    break

        ctx.speed_win.add(total_bytes)
        returncode = proc.wait()
        if returncode not in (0, None) and not ctx.state.get("canceled"):
            raise RuntimeError(f"{log_tag} process exit code {returncode}")
        # [취소 무음] 취소분 마감은 `handle_stream_finish`의 ABORT 줄이 맡는다 —
        # 여기서 DONE 통계를 내면 `live done (0.00 B)` DONE이 ABORT와 겹친다.
        if not ctx.state.get("canceled"):
            emit_live_final_stats(ctx, total_bytes, start_t)
    except Exception as ex:  # noqa: BLE001
        if proc.poll() is None:
            _kill_live_proc(proc, ctx, "error path")
        if not _retried and _intercept_runtime_fault(ctx, ex):
            return record_live_stream(ctx, cmd, out_file, log_tag, _retried=True)
        _fail = emit_dl(
            status="FAIL",
            scope=platform_of_ctx(ctx),
            stage="LIVE",
            msg=f"{log_tag} fail — {type(ex).__name__}: {ex}",
            is_error=True,
        )
        # [브랜드 1회] opener 뒤의 후속줄은 블랭크.
        _fail.is_continuation = True
        raw_log.raw(
            "dl",
            _fail,
            to_tui=True,
        )
    finally:
        reader_t.join(timeout=1.0)
        stderr_t.join(timeout=1.0)

    return handle_stream_finish(ctx, True, out_file, returncode)


def _try_watchdog_heartbeat(ctx, last_heartbeat_time):
    """컨텍스트에서 사용 가능한 워치독에 하트비트 시도 (5초 간격)."""
    now = time.monotonic()
    if now - last_heartbeat_time < _WATCHDOG_HEARTBEAT_INTERVAL:
        return
    for attr in ("_download_watchdog", "_gate_watchdog", "_live_watchdog", "_analysis_watchdog"):
        wd = getattr(ctx, attr, None)
        if wd and hasattr(wd, "heartbeat"):
            try:
                wd.heartbeat()
            except Exception as e:  # noqa: BLE001 — 개별 워치독 하트비트 실패는 raw 버스 기록
                from minint.foundation.diagnostics import raw_log_handler as raw_log
                from minint.foundation.diagnostics.log_emitter_service import (
                    emit_error_standard,
                )
                raw_log.raw("LIVE", emit_error_standard("LIVE", "LIVE", "_try_watchdog_heartbeat error", f"{type(e).__name__}: {e}"), to_tui=False)
            break
