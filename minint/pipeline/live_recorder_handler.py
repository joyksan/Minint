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

from minint.core.diagnostics import raw_log_handler as raw_log
from minint.core.diagnostics.log_emitter_service import emit_error_standard
from minint.core.media import (
    cleanup_temp_files,
    format_bytes,
)
from minint.core.site_detector import platform_of_ctx
from minint.core.text_parser import (
    _FILENAME_STEM_BUDGET,
    fit_filename_stem,
    get_filename_template,
)
from minint.infra.ytdlp import runner_service as ytdlp_runner
from minint.pipeline.fault_interceptor import RuntimeFault, RuntimeFaultInterceptor
from minint.pipeline.progress_emitter_service import (
    _DL_PROGRESS_ID,
    emit_dl,
    emit_live_final_stats,
    log_success_info,
)

# FFmpeg stdout 읽기 청크 크기 (256KB)
_READ_CHUNK = 256 * 1024
# 진행 로그 발행 간격 (초)
_TICK_INTERVAL = 1.0
# [결함 2 수리] 논블로킹 읽기 셀렉터 타임아웃 (초) — 취소/워치독 체크 주기
_SELECTOR_TIMEOUT = 1.0
# [결함 5 수리] 워치독 하트비트 발행 간격 (초)
_WATCHDOG_HEARTBEAT_INTERVAL = 5.0


def _cap_live_basename(template: str, info: dict) -> str:
    """라이브 파일명 — 제목분만 바이트 예산에 맞춘다.

    빈 제목으로 한 번 포맷해 고정분(prefix·suffix·ext) 길이를 재고,
    남는 예산을 제목에 준다. 접미사([id])를 보존한다.
    """
    probe = template % {**info, "title": ""}
    title = fit_filename_stem(
        str(info.get("title") or "live"),
        max(16, _FILENAME_STEM_BUDGET - len(probe.encode("utf-8"))),
    )
    return template % {**info, "title": title}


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

    _apply_cookie_opts(opts, ctx.cfg)
    _apply_ejs_opts(opts)
    _apply_ffmpeg_opts(opts)

    # [ADR-016] 실행은 인프라가 소유한다 — 직접 `import yt_dlp` 금지.
    info = ytdlp_runner.extract_info(url, opts)

    if not info:
        raise RuntimeError("live info fail")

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

    out_file = os.path.join(
        ctx.cfg["download_path"],
        _cap_live_basename(get_filename_template(ctx.cfg), info),
    )

    temp_ts, _, _ = prepare_live_paths(ctx, out_file)
    cmd = ["ffmpeg", "-extension_picky", "0", "-y"]
    for u in stream_urls:
        cmd.extend(["-i", u])
    cmd.extend(["-c", "copy", "-f", "mpegts", "pipe:1"])
    return record_live_stream(ctx, cmd, temp_ts, log_tag="FFmpeg")


def prepare_live_paths(ctx, out_file, thumb_url=None):
    """릴레이 기록용 임시 TS 및 썸네일·최종 출력 경로를 도출한다."""
    base, _ = os.path.splitext(out_file)
    temp_ts = f"{base}_temp.ts"
    thumb_file = f"{base}_temp_thumb.jpg" if thumb_url else None
    return temp_ts, thumb_file, out_file


def _remux_live_output(ctx, out_file):
    """TS를 별도 파일로 변환한 뒤 교체한다. 실패하면 원본을 보존한다."""
    from minint.infra.os_platform import spawn_kwargs

    if not out_file or not os.path.isfile(out_file) or not os.path.getsize(out_file):
        return None
    target_ext = str(ctx.cfg.get("container", "mp4") or "mp4").lower()
    if target_ext not in ("mp4", "mkv"):
        target_ext = "mp4"
    base = os.path.splitext(out_file)[0].removesuffix("_temp")
    out_path = base + f".{target_ext}"
    # 기존 최종 파일과 원본 TS는 변환 성공 전까지 건드리지 않는다.
    import tempfile
    fd, staging = tempfile.mkstemp(suffix=f".{target_ext}", dir=os.path.dirname(out_file) or ".")
    os.close(fd)
    cmd = ["ffmpeg", "-y", "-i", out_file, "-c", "copy", staging]
    try:
        subprocess.run(cmd, capture_output=True, check=True, timeout=120, **spawn_kwargs())
        if not os.path.getsize(staging):
            raise RuntimeError("empty remux output")
        os.replace(staging, out_path)
        if os.path.abspath(out_file) != os.path.abspath(out_path):
            os.remove(out_file)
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
    if ctx.state.get("canceled"):
        ctx.live_partially_saved = has_data
        if has_data:
            # [U20] 취소분도 mp4/mkv로 묶는다 — temp.ts 잔재 금지.
            # `-c copy`라 빠르고, 실패하면 기존대로 temp를 남긴다.
            saved = _remux_live_output(ctx, temp_file)
            if saved:
                evt = emit_dl(status="ABORT", stage="LIVE",
                              msg=f"partial recording saved: {saved}")
                evt.media_ref = str(saved)
                # [브랜드 1회] opener 뒤의 후속줄은 블랭크.
                evt.is_continuation = True
                raw_log.raw("dl", evt, to_tui=True)
            else:
                _evt = emit_dl(status="ABORT", stage="LIVE",
                               msg=f"partial recording retained: {temp_file}")
                # [브랜드 1회] opener 뒤의 후속줄은 블랭크.
                _evt.is_continuation = True
                raw_log.raw("dl", _evt, to_tui=True)
        return False
    if not has_data:
        _evt = emit_dl(status="FAIL", stage="LIVE",
                       msg="empty or missing recording", is_error=True)
        # [브랜드 1회] opener 뒤의 후속줄은 블랭크.
        _evt.is_continuation = True
        raw_log.raw("dl", _evt, to_tui=True)
        return False
    if proc_code not in (0, None):
        _evt = emit_dl(status="FAIL", stage="LIVE",
                       msg=f"exit code {proc_code}; source retained: {temp_file}",
                       is_error=True)
        # [브랜드 1회] opener 뒤의 후속줄은 블랭크.
        _evt.is_continuation = True
        raw_log.raw("dl", _evt, to_tui=True)
        return False

    out_path = _remux_live_output(ctx, temp_file)
    if not out_path:
        return False
    if out_path and os.path.exists(out_path):
        size = os.path.getsize(out_path)
        evt = emit_dl(
            status="DONE",
            scope=platform_of_ctx(ctx),
            pct=100,
            bar_frac=1.0,
            stage="LIVE",
            msg=f"saved · {os.path.basename(out_path)} ({format_bytes(size)})",
        )
        # [B2] 클릭 원자 참조.
        evt.media_ref = str(out_path)
        # [브랜드 1회] opener 뒤의 후속줄은 블랭크.
        evt.is_continuation = True
        raw_log.raw(
            "dl",
            evt,
            to_tui=True,
        )
        log_success_info(ctx, out_path)
    cleanup_temp_files(temp_file)
    return True


_READ_CHUNK = 256 * 1024
_TICK_INTERVAL = 1.0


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
    1초 틱이 수천 줄 쌓이던 구 경로와 달리 줄이 늘지 않는다.
    """
    from minint.core.diagnostics.log_emitter_service import make_bouncing_bar

    bar = make_bouncing_bar(step)
    speed = f"{format_bytes(rate)}/s" if rate else "-"
    # [브랜드 1회] opener 뒤의 후속줄은 블랭크.
    _ev = emit_dl(
        status="RUN",
        scope=platform_of_ctx(ctx),
        speed=speed,
        stage="LIVE",
        msg=f"{bar} · {speed} · recording · {fname}",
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


def record_live_stream(ctx, cmd, out_file, log_tag="FFmpeg", _retried=False):
    """ffmpeg 자식 프로세스 녹화 — 릴레이 계측 + stderr 로그 + 취소 처리.

    [결함 2 수리] reader 스레드 + Queue로 논블로킹 릴레이
    - Windows 파이프에서 selectors/select 미지원 문제 회피
    - 네트워크 단절 시에도 메인 루프가 1초마다 취소/워치독 체크
    [결함 5 수리] 5초마다 워치독 하트비트 호출
    """
    from minint.infra.os_platform import spawn_kwargs

    try:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=False,
            **spawn_kwargs(),
        )
    except Exception as ex:
        if not _retried and _intercept_runtime_fault(ctx, ex):
            return record_live_stream(ctx, cmd, out_file, log_tag, _retried=True)
        raise

    # 컨텍스트에 프로세스 핸들 저장 (앱 종료 시 정리용)
    ctx._live_proc = proc

    # [결함 2 수리] stdout 읽기를 별도 스레드로 분리
    # - 메인 루프는 queue.get(timeout=1.0)으로 논블로킹
    # - reader 스레드가 블로킹 read를 담당하므로 네트워크 멈춤도 메인 UI를 막지 않음
    stdout_queue = queue.Queue()
    def _read_stdout():
        try:
            while True:
                chunk = proc.stdout.read(_READ_CHUNK)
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
        from minint.core.diagnostics.log_event import LogEvent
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
    try:
        with open(out_file, "wb") as out_f:
            while True:
                if ctx.state.get("canceled"):
                    if proc.poll() is None:
                        with suppress(ProcessLookupError, OSError):
                            proc.kill()
                    break
                try:
                    chunk = stdout_queue.get(timeout=_SELECTOR_TIMEOUT)
                except queue.Empty:
                    # [결함 2 수리] 1초 타임아웃마다 취소/워치독/프로세스 상태 체크
                    if ctx.state.get("canceled") and proc.poll() is None:
                        with suppress(ProcessLookupError, OSError):
                            proc.kill()
                        break
                    # [결함 5 연동] 워치독 하트비트 (ctx에 워치독 참조가 있다면)
                    _try_watchdog_heartbeat(ctx, last_watchdog_heartbeat)
                    last_watchdog_heartbeat = time.monotonic()
                    continue

                if not chunk:
                    break
                out_f.write(chunk)
                total_bytes += len(chunk)
                ctx.speed_win.add(total_bytes)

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
                        component_id=_DL_PROGRESS_ID,
                        is_progress=True,
                    )

                # [결함 2 수리] 취소 요청 즉시 처리
                if ctx.state.get("canceled") and proc.poll() is None:
                    with suppress(ProcessLookupError, OSError):
                        proc.kill()
                    break

        ctx.speed_win.add(total_bytes)
        returncode = proc.wait()
        if returncode not in (0, None) and not ctx.state.get("canceled"):
            raise RuntimeError(f"{log_tag} process exit code {returncode}")
        emit_live_final_stats(ctx, total_bytes, start_t)
    except Exception as ex:  # noqa: BLE001
        if proc.poll() is None:
            with suppress(ProcessLookupError, OSError):
                proc.kill()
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
                from minint.core.diagnostics import raw_log_handler as raw_log
                from minint.core.diagnostics.log_emitter_service import (
                    emit_error_standard,
                )
                raw_log.raw("LIVE", emit_error_standard("LIVE", "LIVE", "_try_watchdog_heartbeat error", f"{type(e).__name__}: {e}"), to_tui=False)
            break
