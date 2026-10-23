##### target_downloader/chzzk.py - 치지직 VOD/클립/라이브 다운로드
"""치지직 VOD/클립/라이브 직접 HTTP 스트림 다운로드."""
import logging
import os
import time
import urllib.request
from contextlib import suppress

from minint.foundation.diagnostics import raw_log_handler as raw_log
from minint.foundation.diagnostics.log_emitter_service import emit_event
from minint.foundation.speed_window import format_speed
from minint.foundation.text_parser import _FILENAME_STEM_BUDGET, fit_filename_stem
from minint.pipeline.target_downloader import error as td_error
from minint.pipeline.target_downloader.error import _emit_error_log, _emit_skip_log
from minint.pipeline.target_downloader.naming import (
    contain_in_dir,
    sanitize_path_part,
)
from minint.sites import chzzk_api
from minint.sites.chzzk_api import analyze_chzzk_clip_api, analyze_chzzk_vod_api

logger = logging.getLogger(__name__)


def _http_download(ctx, url: str, out_path: str) -> bool:
    """HTTP 스트림 직접 다운로드 — 진행 틱 + 취소 + 워치독.

    - Content-Length가 있으면 % 틱, 없으면 바운스 펄스 (DL 슬롯 제자리)
    - 매 청크 취소 확인 — ESC가 먹는다 (런어웨이 금지, 실측: VOD가
      취소 후에도 백그라운드로 계속 받아 400MB+로 자람)
    - 취소 시 부분 파일 삭제 후 UserCanceledDownload (dispatch가 ABORT 마감)
    """
    from minint.core.media import format_bytes
    from minint.foundation.diagnostics.log_emitter_service import make_bouncing_bar
    from minint.pipeline.progress_emitter_service import (
        UserCanceledDownload,
        UserPausedDownload,
        _state_msg,
        dl_slot,
    )

    def _canceled() -> bool:
        try:
            return bool(ctx.state.get("canceled"))
        except Exception:  # noqa: BLE001 — 구 ctx 호환
            return False

    def _paused() -> bool:
        try:
            state = getattr(ctx, "state", None)
            if isinstance(state, dict):
                return bool(state.get("paused"))
            return bool(getattr(state, "paused", False))
        except Exception:  # noqa: BLE001 — 구 ctx 호환
            return False

    try:
        ctx._last_tmpfile = out_path
    except Exception:  # noqa: BLE001, S110 — 구 ctx 호환
        logger.debug("noqa: BLE001, S110 — 구 ctx 호환", exc_info=True)
        pass

    from minint.sites.chzzk import ChzzkHandler

    headers = {
        "User-Agent": "Mozilla/5.0",
        "Referer": ChzzkHandler().referer(),  # M2a — 핸들러 단일 출처
    }
    # [Range 이어받기 ③] 멈췄던 파일이 있으면 그 바이트부터 달라고 요청한다.
    # 서버가 206을 주면 이어받기, 200이면 처음부터 (wb로 덮기) — 둘 다 정상.
    try:
        _offset = int(os.path.getsize(out_path)) if os.path.exists(out_path) else 0
    except OSError:
        _offset = 0
    if _offset > 0:
        headers["Range"] = f"bytes={_offset}-"
    req = urllib.request.Request(url, headers=headers)
    try:
        # [시작 전 취소 부분삭제] 위 pre-check가 던져도 아래 except가 받는다 —
        # try 안으로 넣으면 urlopen 전 raise가 cleanup 없이 새버린다.
        if _canceled():
            raise UserCanceledDownload("canceled by user")
        if _paused():
            # [일시중지] 부분 삭제 없이 중단 — 재시작이 Range로 이어받는다.
            raise UserPausedDownload("paused by user")
        with urllib.request.urlopen(req, timeout=30) as resp:
            getheader = getattr(resp, "getheader", None)
            try:
                _status = int(getattr(resp, "status", 0) or 0)
            except (TypeError, ValueError):
                _status = 0
            if not _status:
                try:
                    _status = int(resp.getcode() or 0)
                except Exception:  # noqa: BLE001 — 상태 조회 실패 시 200 취급
                    _status = 200
            # [Range 판정] 206이면 이어받기(ab), 200이면 처음부터(wb).
            # 416(범위 초과 — 이미 다 받은 파일)이면 끝난 것으로 본다.
            _resume = _offset > 0 and _status == 206
            if _status == 416 and _offset > 0:
                raw_log.log_f12_net(
                    f"[chzzk] range not satisfiable (local={_offset}B) — "
                    "already complete, treating as done")
                return True
            if _offset > 0 and _status == 200:
                raw_log.log_f12_net(
                    f"[chzzk] server ignored Range (local={_offset}B) — "
                    "restarting from 0")
            try:
                _remaining = int(getheader("Content-Length") or 0) if getheader else 0
            except (TypeError, ValueError):
                _remaining = 0
            # Content-Range: "bytes 100-999/1000" — 뒤 숫자가 전체다.
            _range_total = 0
            if _resume and getheader:
                try:
                    _cr = str(getheader("Content-Range") or "")
                    if "/" in _cr:
                        _range_total = int(_cr.rsplit("/", 1)[1].strip() or 0)
                except (TypeError, ValueError):
                    _range_total = 0
            if _resume:
                total = _range_total or (_offset + _remaining)
                received = _offset
                _mode = "ab"
                raw_log.log_f12_net(
                    f"[chzzk] resuming from {_offset}B (total={total}B)")
            else:
                total = _remaining
                received = 0
                _mode = "wb"
            with open(out_path, _mode) as f:
                last_tick = 0.0
                last_heartbeat = time.monotonic()
                fname = os.path.basename(out_path)
                step = 0
                while True:
                    if _canceled():
                        raise UserCanceledDownload("canceled by user")
                    if _paused():
                        raise UserPausedDownload("paused by user")
                    try:
                        chunk = resp.read(256 * 1024)
                    except TimeoutError:
                        # 스톨 — 취소/일시중지만 확인하고 계속 기다린다.
                        if _canceled():
                            raise UserCanceledDownload("canceled by user") from None
                        if _paused():
                            raise UserPausedDownload("paused by user") from None
                        continue
                    if not chunk:
                        break
                    f.write(chunk)
                    received += len(chunk)
                    ctx.speed_win.add(len(chunk))

                    # [결함 5 수리] 워치독 하트비트 5초 주기 — 다중 워치독 속성 순회
                    now = time.monotonic()
                    if now - last_heartbeat >= td_error._WATCHDOG_HEARTBEAT_INTERVAL:
                        last_heartbeat = now
                        for attr in ("_download_watchdog", "_gate_watchdog", "_live_watchdog", "_analysis_watchdog"):
                            wd = getattr(ctx, attr, None)
                            if wd and hasattr(wd, "heartbeat"):
                                try:
                                    wd.heartbeat()
                                except Exception:  # noqa: BLE001, S110 — 하트비트 실패는 다운로드 계속
                                    logger.debug("noqa: BLE001, S110 — 하트비트 실패는 다운로드 계속", exc_info=True)
                                    pass
                                break
                    if now - last_tick >= 0.5:
                        last_tick = now
                        try:
                            rate = ctx.speed_win.speed()
                        except Exception:  # noqa: BLE001 — 속도 실패가 수신을 막지 않음
                            rate = 0
                        # [A2] U-SPEED (M/s 무공백) — VOD 틱과 동일.
                        speed = format_speed(rate) if rate else "-"
                        if total > 0:
                            pct = min(100.0, received * 100.0 / total)
                            # [4줄 계약] 바줄 msg는 상태 본체 — YT와 동일 규격.
                            evt = emit_event("DL", "RUN", "CHZZK",
                                             _state_msg(ctx, "downloading...", fname))
                            evt.pct = pct
                            evt.bar_frac = min(pct / 100.0, 1.0)
                            evt.speed = speed
                            evt.is_status = True
                            # [브랜드 1회] 위에 분석 카드 브랜드 — 진행틱은 후속줄.
                            evt.is_continuation = True
                        else:
                            from minint.foundation.diagnostics.log_emitter_service import (
                                _log_speed,
                            )

                            # [A3] 무길이 펄스도 3토큰+상태어 — 분모가 없어 pct는
                            # 거짓말이므로 수신량을 찍는다. fname은 opener/L1이
                            # 이미 가지므로 꼬리에서 제거.
                            step += 1
                            evt = emit_event(
                                "DL", "RUN", "CHZZK",
                                f"{make_bouncing_bar(step)} · {format_bytes(received)} · {_log_speed(speed)} · downloading...")
                            evt.speed = ""
                            evt.is_status = True
                            # [브랜드 1회] 위와 동일 — 펄스틱도 후속줄.
                            evt.is_continuation = True
                        raw_log.raw(
                            "dl", evt, to_tui=True,
                            component_id=dl_slot(ctx), is_progress=True)
                # [완결 틱] 수신 완료 시 100% 확정 — 마지막 틱과 완료 사이 틈(0.5초)이나
                # Content-Length 오차로 바가 얼어붙는다 (87% 동결 실측). 성공이
                # 확정된 뒤라 추측이 아니라 마감이다. msg도 상태 본체 (YT 동일).
                try:
                    _rate = ctx.speed_win.speed()
                except Exception:  # noqa: BLE001 — 속도 실패 시 대시
                    _rate = 0
                _done = emit_event("DL", "RUN", "CHZZK",
                                   _state_msg(ctx, "done", fname))
                _done.pct = 100.0
                _done.bar_frac = 1.0
                _done.speed = format_speed(_rate) if _rate else "-"
                _done.is_status = True
                _done.is_continuation = True
                raw_log.raw(
                    "dl", _done, to_tui=True,
                    component_id=dl_slot(ctx), is_progress=True)
                return True
    except UserPausedDownload:
        # [일시중지] 부분 삭제 없이 그대로 올린다 — 이어받기용.
        raise
    except UserCanceledDownload:
        # [VOD 중단 시 부분 삭제 정책] .mp4 부분은 cleanup_temp_files
        # 대상이 아니라 여기서 직접 지운다.
        with suppress(OSError):
            os.remove(out_path)
        raise
    except Exception as ex:  # noqa: BLE001 — HTTP 다운로드 실패는 raw 버스 기록
        raw_log.raw("dl", emit_event("DL", "FAIL", "CHZZK", f"http stream error: {ex}"), to_tui=False)
        return False


def _chzzk_thumb_url(ch_info) -> str:
    """커버 원천 URL — 아는 키 순서대로, 없으면 "".

    VOD `thumbnailImageUrl`은 실측 확인. 클립·라이브 키는 미확보라
    동형 후보를 둔다 — 없어도 조용히 스킵된다 (실패 아님).
    """
    info = ch_info or {}
    for key in ("thumbnailImageUrl", "thumbnailUrl", "thumbnail",
                "liveImageUrl"):
        val = str(info.get(key) or "").strip()
        if val.startswith("http"):
            return val
    return ""


def _pick_chzzk_format(ctx, formats: list) -> dict | None:
    """VOD/클립 포맷 선택 — 선택 id 우선, 없으면 최고 화질.

    [실측] API는 최상위 `stream_url`을 절대 안 준다. 포맷별 `url`이
    진짜 스트림이다. 라이브 핸들러(아래)와 같은 선택 규칙을 쓴다.

    [A-3] 오디오 전용 모드면 오디오 선택(a_sel)이 우선 — 파생 오디오행이
    비디오행과 같은 id를 공유하므로 어느 쪽으로 골라도 같은 파일에 닿는다.
    일반 모드는 기존대로 비디오 선택 우선 (합성 1파일 수신).
    """
    usable = [f for f in (formats or []) if f.get("url")]
    if not usable:
        return None
    v_sel = str(getattr(ctx, "v_sel", None) or "").strip()
    a_sel = str(getattr(ctx, "a_sel", None) or "").strip()
    if (getattr(ctx, "cfg", None) or {}).get("audio_only"):
        selection = a_sel or v_sel or "auto"
    else:
        selection = v_sel or "auto"
    if selection and selection != "auto":
        for fmt in usable:
            if str(fmt.get("id")) == selection:
                return fmt
    if (getattr(ctx, "cfg", None) or {}).get("audio_only"):
        # [오디오 자동] 고른 게 없으면(auto) 오디오 전용 진입 우선.
        auds = [f for f in usable
                if not (f.get("height") or 0)
                and str(f.get("acodec") or "").lower() not in ("", "none")]
        if auds:
            return max(auds, key=lambda f: (f.get("bitrate") or 0))
        # [폴백 — 실측] 순수 오디오행이 없어도 오디오 트랙 있는 최고화질을
        # 받는다. 후처리(audio_only)가 `-vn libmp3lame`으로 오디오를 뽑는다.
        # muxed를 거부하고 None을 돌리면 받을 수 있는 클립이
        # "no stream url"이 된다 (gr4nlj8F1F: 720P+AAC만 존재).
        with_audio = [
            f for f in usable
            if str(f.get("acodec") or "").lower() not in ("", "none")
        ]
        if with_audio:
            return max(with_audio,
                       key=lambda f: (f.get("height") or 0,
                                      f.get("bitrate") or 0))
        return None
    return max(usable, key=lambda f: (f.get("height") or 0, f.get("bitrate") or 0))


def _download_chzzk(ctx, url: str, content_type: str) -> bool | str:
    """치지직 VOD/클립 다운로드 — API 분석 후 HTTP 스트림 직접 수신."""
    # 1. API로 메타데이터 + 스트림 URL 획득
    try:
        if content_type == "clip":
            ch_info = analyze_chzzk_clip_api(url)
        else:
            ch_info = analyze_chzzk_vod_api(url)
    except Exception as ex:  # noqa: BLE001
        _emit_error_log(ctx, url, f"api parse failed: {ex}", ctx.failed_targets)
        return False

    # 2. 포맷 URL이 없으면 스킵 — 단 /live/ URL은 라이브 판정을 한 번 더 본다.
    # [왜 핸들러에서 폴백하는가] 분류기는 URL 추측 금지 계약이 있다.
    # 여기서도 URL은 "어느 API를 한 번 더 물어볼지"만 정하고, 다운로드는
    # 라이브 API의 PROGRESS 판정이 나올 때만 간다 — 추측이 아니라 확인이다.
    fmt = _pick_chzzk_format(ctx, ch_info.get("formats"))
    if fmt is None and "/live/" in str(url or "").lower():
        try:
            return _download_chzzk_live(ctx, url)
        except RuntimeError as live_ex:
            if "offline" in str(live_ex).lower():
                _emit_skip_log(ctx, ctx.current_item, "broadcast ended")
                return "skip"
            raise
    if fmt is None:
        _emit_skip_log(ctx, ctx.current_item, "no stream url")
        return "skip"

    # 3. 출력 경로 생성 — download_path 합류 (CWD 낙하 금지).
    # [실측] 라이브 쪽은 join돼 있는데 VOD/클립만 빠져 프로젝트 폴더에
    # 파일이 떨어졌다. "completed인데 Downloads에 없음"의 범인.
    dl_dir = str((ctx.cfg or {}).get("download_path") or ".")
    os.makedirs(dl_dir, exist_ok=True)
    fmt_ext = {"ext": "mp4"}  # 치지직은 기본 mp4
    out_path = contain_in_dir(dl_dir, _chzzk_filename(ch_info, fmt_ext, ctx.cfg, content_type))

    # 4. HTTP 다운로드 실행
    if _http_download(ctx, fmt["url"], out_path):
        # [A-4b] 오디오 전용은 mp3 단일, 일반 mkv는 무손실 리먹스,
        # 일반 webm은 mkv로 (H.264 비표준). 그 외(mp4)는 그대로.
        final_path = out_path
        _cfg = ctx.cfg if isinstance(getattr(ctx, "cfg", None), dict) else {}
        _cont = str(_cfg.get("container") or "").strip().lower()
        _need_post = bool(_cfg.get("audio_only")) or _cont in ("mkv", "webm")
        if _need_post:
            try:
                ctx._live_src_acodec = fmt.get("acodec") or "unknown"
            except Exception:  # noqa: BLE001, S110 — 전달 실패 시 기존 경로
                logger.debug("noqa: BLE001, S110 — 전달 실패 시 기존 경로", exc_info=True)
                pass
            _saved_container = _cfg.get("container", None)
            try:
                # webm 일반은 mkv에 담는다. cfg는 워커 사설 deepcopy라
                # 이 블록 안에서만 유효하다 (복원 보장).
                if not _cfg.get("audio_only") and _cont == "webm":
                    _cfg["container"] = "mkv"
                import minint.pipeline.live_recorder_handler as _lr

                _remuxed = _lr.finalize_output_file(ctx, out_path)
                if _remuxed:
                    final_path = _remuxed
            except Exception:  # noqa: BLE001, S110 — 후처리 실패 시 원본 유지
                logger.debug("noqa: BLE001, S110 — 후처리 실패 시 원본 유지", exc_info=True)
                pass
            finally:
                try:
                    if _saved_container is None:
                        _cfg.pop("container", None)
                    else:
                        _cfg["container"] = _saved_container
                except Exception:  # noqa: BLE001, S110 — 복원 실패 무시
                    logger.debug("noqa: BLE001, S110 — 복원 실패 무시", exc_info=True)
                    pass
        # [4줄 계약] `completed:` 줄 폐지 — 제목 3회 노출의 범인. 클릭 원자
        # 참조는 마감이 들고(finalizer 결론줄) 가므로 열기 기능은 유지된다.
        # [커버] 오디오 전용 + 썸네일 ON이면 커버 첨부 (mp3/mkv만, 조용히).
        if bool(_cfg.get("audio_only")) and _cfg.get("embed_thumbnail"):
            try:
                import minint.pipeline.live_recorder_handler as _lr2

                _lr2.attach_audio_thumbnail(
                    ctx, final_path, _chzzk_thumb_url(ch_info))
            except Exception:  # noqa: BLE001, S110 — 커버 실패 무시
                logger.debug("noqa: BLE001, S110 — 커버 실패 무시", exc_info=True)
                pass
        try:
            ctx._last_out_path = final_path
        except Exception:  # noqa: BLE001, S110 — 보관 실패 무시
            logger.debug("noqa: BLE001, S110 — 보관 실패 무시", exc_info=True)
            pass
        return True
    else:
        _emit_error_log(ctx, url, "stream download failed", ctx.failed_targets)
        return False


def _select_chzzk_live_format(ctx, formats: list) -> dict:
    """라이브 포맷 선택 — `_pick_chzzk_format`과 같은 선택 규칙 (A-3).

    선택 id가 있으면 그 포맷, 없으면 해상도 상한 내 최고 화질.
    오디오 전용 모드면 오디오 선택(a_sel) 우선 — 파생 오디오행이 같은 id를
    공유하므로 같은 스트림에 닿는다. 후보가 비면 기존대로 RuntimeError.
    """
    selection = str(ctx.v_sel or "auto").strip()
    if (ctx.cfg or {}).get("audio_only"):
        a_sel = str(getattr(ctx, "a_sel", None) or "").strip()
        selection = a_sel or selection
    if selection and selection != "auto":
        formats = [fmt for fmt in formats if str(fmt.get("id")) == selection]
    else:
        limit = str(ctx.cfg.get("max_video_res") or "none")
        if limit.isdigit():
            formats = [fmt for fmt in formats if 0 < (fmt.get("height") or 0) <= int(limit)]
    if not formats:
        raise RuntimeError("chzzk live format unavailable")
    return max(formats, key=lambda f: (f.get("height") or 0, f.get("bitrate") or 0))


def _download_chzzk_live(ctx, url: str) -> bool:
    """치지직 API의 HLS 포맷을 FFmpeg stdout 릴레이로 녹화한다."""
    import minint.pipeline.live_recorder_handler as _lr
    import minint.pipeline.progress_emitter_service as _pe

    info = chzzk_api.analyze_chzzk_live_api(url)
    if info.get("live_status") != "PROGRESS":
        raise RuntimeError("chzzk live offline")
    formats = [fmt for fmt in info.get("formats", []) if fmt.get("url")]
    fmt = _select_chzzk_live_format(ctx, formats)
    if not ctx._meta_logged:
        _pe.emit_chzzk_header(ctx, info, fmt)
    # [A-4] 원본 오디오 코덱을 remux에 전달 — 목표와 같으면 복사, 아니면 변환.
    try:
        ctx._live_src_acodec = fmt.get("acodec")
    except Exception:  # noqa: BLE001, S110 — 전달 실패는 기존 copy 경로로
        logger.debug("noqa: BLE001, S110 — 전달 실패는 기존 copy 경로로", exc_info=True)
        pass
    out_file = contain_in_dir(ctx.cfg["download_path"], _chzzk_filename(info, fmt, ctx.cfg, "live"))
    temp_ts, _, _ = _lr.prepare_live_paths(ctx, out_file)
    from minint.infra.components_registry import ffmpeg_bin

    cmd = [ffmpeg_bin(), "-extension_picky", "0", "-y", "-i", fmt["url"]]
    if ctx.cfg.get("audio_only"):
        cmd.append("-vn")
    cmd.extend(["-c", "copy", "-f", "mpegts", "pipe:1"])
    ok = _lr.record_live_stream(ctx, cmd, temp_ts, log_tag="FFmpeg")
    if not ok and not ctx.state.get("canceled"):
        raise RuntimeError("chzzk live recording failed")
    return ok

# ── 치지직 파일명 (M2b-3 — naming.py에서 이관, 사이트 지식) ──


def _chzzk_filename(ch_info, fmt, cfg, media_kind: str = "vod"):
    """치지직 다운로드 파일명 — get_filename_template(cfg) 계약을 치지직 메타로 치환."""
    cfg = cfg or {}
    title = sanitize_path_part(
        str(ch_info.get("title") or ch_info.get("videoTitle") or "chzzk"),
        "chzzk")
    cid = sanitize_path_part(
        str(
            ch_info.get("clip_id")
            or ch_info.get("video_no")
            or ch_info.get("live_id")
            or ""
        ).strip(), "")
    chan = sanitize_path_part(
        str(ch_info.get("channel_name") or "").strip(), "")
    date = sanitize_path_part(str(ch_info.get("date") or ""), "")[:10]
    height = fmt.get("height") if isinstance(fmt, dict) else None

    prefix_map = {
        "none": "",
        "uploader": f"[{chan}] " if chan else "",
        "date_dash_uploader": f"{date} [{chan}] " if (date and chan) else "",
        "date_compact_uploader": (
            f"{date.replace('-', '')} [{chan}] " if (date and chan) else ""
        ),
        "date_dash": f"{date} " if date else "",
        "date_compact": f"{date.replace('-', '')} " if date else "",
    }
    prefix = prefix_map.get(str(cfg.get("filename_prefix", "none") or "none"), "")

    suffix = ""
    if cid:
        suffix = f" [{cid}]"
        if str(cfg.get("filename_suffix", "id") or "id") == "id_res" and height:
            suffix += f" [{height}p]"
    # 긴 제목 ENAMETOOLONG — 표시 절단과 별개로 파일명도 예산에 맞춘다.
    # 접미사([id])는 잘라내지 않고 제목분만 줄인다(동명 식별 유지).
    fixed = len((prefix + suffix).encode("utf-8"))
    title = fit_filename_stem(title, max(16, _FILENAME_STEM_BUDGET - fixed))
    # [M3b-a] 미디어별 기본 확장자 — 현행 전부 mp4 (동작 동일, M5 확장).
    return f"{prefix}{title}{suffix}.{_media_ext(media_kind)}"


# [M3b-a] 미디어별 확장자 테이블 — .mp4 고정 해제 (값은 현행 유지).
_MEDIA_DEFAULT_EXT = {"vod": "mp4", "clip": "mp4", "live": "mp4", "audio": "mp3"}


def _media_ext(kind) -> str:
    return _MEDIA_DEFAULT_EXT.get(str(kind or "").strip().lower(), "mp4")
