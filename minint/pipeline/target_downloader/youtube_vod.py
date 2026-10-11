##### target_downloader/youtube_vod.py - 유튜브 VOD 다운로드 (yt-dlp)
"""YouTube VOD 다운로드 — 순정 위임 + PO 토큰 주입.

[v3.13.0] 앱 레벨 클라이언트 회전(`_QUALITY_CLIENT_CHAIN`)을 폐기했다.
클라이언트 선택·폴백은 전부 yt-dlp 순정에게 맡긴다. 앱이 클라이언트를
지정하면 그 지정이 순정 폴백 체인을 덮어써 순정의 능력을 방해한다.
"""
import os
import time

from minint.core.diagnostics import raw_log_handler as raw_log
from minint.core.diagnostics.log_emitter_service import (
    emit_error_standard,
    emit_event,
)

# [ADR-020] 자가치유 진단은 F12 원문 창고로 — heal이 왜 돌았는지
# 사용자가 그대로 볼 수 있어야 한다. "왜 다시 받네요"를 답할 수 있어야 한다.
from minint.core.diagnostics.raw_log_handler import log_f12_net

# [ADR-016] yt_dlp를 직접 import하지 않는다. 실행은 인프라가 소유한다 —
# 앱 코드가 `YoutubeDL`을 직접 부르면 그 지점마다 판정·실행 분기가 생기고,
# venv의 yt_dlp를 집어삼킬 여지가 생긴다(ADR-007의 3중 중복 부활).
from minint.infra.provisioning.orchestrator import DependencyOrchestrator
from minint.infra.ytdlp.inprocess import download as _yt_download
from minint.pipeline import progress_emitter_service as _pe
from minint.pipeline.fault_interceptor import RuntimeFault, RuntimeFaultInterceptor
from minint.pipeline.target_downloader.error import (
    _emit_error_log,
    _emit_skip_log,
    _FormatQualityLoss,
    _is_retryable_bot_error,
)
from minint.pipeline.target_downloader.options import (
    _download_subdir,
    _format_selector,
    _has_configured_cookies,
    _make_ytdl_opts,
    _merge_container_for,
)


def _current_folder(ctx) -> str | None:
    """현 다운로드 폴더 — 기록·파일명 판정 공용 (경로 gate 기준)."""
    try:
        base = str((getattr(ctx, "cfg", None) or {}).get("download_path") or "")
        if not base:
            return None
        sub = str(_download_subdir(ctx) or "")
        return os.path.join(base, sub) if sub else base
    except Exception:  # noqa: BLE001 — 판정 실패 시 없음
        return None


def _same_folder(folder: str | None, path: str) -> bool:
    """기록 파일이 현 폴더 안에 있는가 — 경로 변경 시 재수급한다."""
    try:
        if not folder or not path:
            return False
        return os.path.normcase(os.path.abspath(
            os.path.dirname(path))) == os.path.normcase(os.path.abspath(folder))
    except Exception:  # noqa: BLE001 — 판정 실패 시 다름 취급
        return False


def _already_have(ctx, url: str) -> str | None:
    """오프라인 스킵 판정 — 기록 우선, 파일명 폴백 (네트워크 제로).

    기록 gate: 같은 URL·ID의 레코드 + 파일 실존(0바이트·삭제 제외) +
    설정 지문 일치 + 현 폴더 일치. 하나라도 어긋나면 재수급한다 —
    설정 변경·경로 변경·파일 삭제/손상은 다시 받는다.
    지문 없는 구 레코드는 파일명 폴백으로 넘긴다 (현 폴더만 본다).
    기록이 없으면 파일명(`[id].ext`) 폴백 — 외부 반입분 커버.
    자막·메타 사이드카는 별도 판정이 필요 없다: 같은 설정으로 받은
    완품은 임베드분이 내부에, live_chat 등은 디스크에 그대로이므로
    "같은 파일 있음"이 곧 "부를 것 없음"이다.
    """
    try:
        from minint.core import media_library
        from minint.core.url_normalizer import youtube_video_id

        vid = str(youtube_video_id(url or "") or "")
        if not vid:
            return None
        rec = media_library.find_record(url=url, video_id=vid)
        if rec is not None:
            try:
                _ok_file = bool(rec.file_path) and os.path.isfile(
                    rec.file_path) and os.path.getsize(rec.file_path) > 0
            except OSError:
                _ok_file = False
            if _ok_file:
                try:
                    _want = media_library.fetch_fingerprint(
                        getattr(ctx, "cfg", None))
                except Exception:  # noqa: BLE001 — 지문 실패 시 미검증 취급
                    _want = ""
                if _want and rec.sub_fingerprint:
                    # 지문 있음 — 설정·경로까지 확정 지어야 스킵이다.
                    if rec.sub_fingerprint == _want and _same_folder(
                            _current_folder(ctx), rec.file_path):
                        return rec.file_path
                    if rec.sub_fingerprint != _want:
                        return None
                # 지문 없음(구 레코드)·폴더 변경분은 파일명 폴백이 가린다.
    except Exception:  # noqa: BLE001, S110 — 기록 실패 시 폴백 계속
        pass
    return _already_have_final(ctx, url)


def _already_have_final(ctx, url: str) -> str | None:
    """완성 파일 선확보 — 네트워크 제로 스킵 판정 (봇 노출 감축).

    스킵 1건마다 웹페이지+player API+m3u8+토큰+썸네일이 나갔다 (실측:
    50 스킵에 약 250 요청 — 차단 자초). 최종 산출물(`[id].ext`,
    0바이트 제외)이 디스크에 있으면 yt-dlp을 호출하지 않는다.
    조각(`.f123.`, `.part`)은 최종이 아니라 제외한다. 설정 변경
    (컨테이너 교체)은 기존 yt-dlp `nooverwrites`와 같은 계약이다 —
    파일 지우면 다시 받는다. 오디오 전용은 확장자 변칙이 있어 제외
    (기존 경로 유지).
    """
    try:
        if bool((getattr(ctx, "cfg", None) or {}).get("audio_only")):
            return None
        from minint.core.url_normalizer import youtube_video_id

        vid = str(youtube_video_id(url or "") or "")
        if not vid:
            return None
        ext = str(_merge_container_for(ctx) or "").strip().lower()
        if not ext:
            return None
        base = str((getattr(ctx, "cfg", None) or {}).get("download_path") or "")
        if not base:
            return None
        sub = str(_download_subdir(ctx) or "")
        folder = os.path.join(base, sub) if sub else base
        if not os.path.isdir(folder):
            return None
        tail = f"[{vid}].{ext}"
        for name in os.listdir(folder):
            try:
                if not name.endswith(tail):
                    continue
                path = os.path.join(folder, name)
                if os.path.isfile(path) and os.path.getsize(path) > 0:
                    return path
            except OSError:
                continue
    except Exception:  # noqa: BLE001, S110 — 판정 실패 시 다운로드 계속
        pass
    return None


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
    import minint.pipeline.progress_emitter_service as _pe
    from minint.infra.po_client import server_ping

    def _alive():
        return bool(server_ping())

    if _alive():
        return True

    def _log(msg):
        # [A] TUI 침묵 — POT 내부 진단(기동/대기/마감)은 F12 전용이다.
        # TUI용 "starting..."은 main_window gate 경로(gated일 때만)가 맡는다.
        from minint.core.diagnostics.log_event import LogEvent

        if isinstance(msg, LogEvent):
            raw_log.raw("dl", msg, to_tui=False)
            return
        raw_log.raw(
            "dl",
            _pe.emit_event("DL", "RUN", "POT", str(msg)[:80]),
            to_tui=False,
        )

    def _heartbeat():
        wd = getattr(ctx, "_download_watchdog", None)
        if wd is not None:
            try:
                wd.heartbeat()
            except Exception:  # noqa: BLE001, S110 — 워치독 하트비트 실패는 무시 (POT 준비 계속)
                pass

    try:
        from minint.infra.pot_server_service import (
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
    proc = _spawn_existing(log_full_func=_log)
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


def _pot_alive() -> bool:
    """POT 서버 생존 여부 — 반응형 승격의 중복 기동 방지용 (판정 없음)."""
    try:
        from minint.infra.po_client import server_ping

        return bool(server_ping())
    except Exception:  # noqa: BLE001 — 핑 실패는 미기동으로 (PO 없이 진행)
        return False


def _emit_vod_success(ctx, info: dict) -> None:
    """VOD 다운로드 성공 로그 — 제목/포맷/파일 크기 (결과 1줄, 단독)."""
    from minint.core.media import format_bytes

    title = info.get("title", "unknown")
    fmt = _format_selector(ctx) if hasattr(ctx, "v_spec") else "best"
    size = getattr(ctx, "_pp_final_size", 0) or 0
    size_txt = f" ({format_bytes(size)})" if size else ""
    # [P6] 개별 제목줄은 F12로 — TUI는 배치 결과 1줄로 갱신한다.
    # 단일 다운로드도 결론줄이 남으므로 TUI 정보 손실 없음.
    raw_log.raw(
        "dl",
        emit_event("DL", "OK", "YT", f"{title} [{fmt}]{size_txt}"),
        to_tui=False,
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


def _provision_log_func():
    """`ProvisioningManager` 이벤트를 버스로 통과시키는 어댑터.

    [왜 래퍼가 필요한가]
    `ProvisioningManager`는 `LogEvent` **객체**를 준다. 그대로
    `raw_log.raw()`에 넘겨야 `is_progress`/`component_id`가 보존되어
    TUI 브리지가 제자리 덮어쓰기를 한다. 문자열로 뭉개면 진행률 바가
    사라진다 — `update_worker._do_upgrade`가 이미 쓰는 패턴과 같다.
    """
    def _emit(evt, **kwargs):
        # [A9] to_tui 강제 금지 — evt 속성대로 dispatcher가 자동 판정한다.
        # 종전 `to_tui=True`는 audit_only evt까지 TUI에 강제했다 (V2 "과노출 소지").
        # 현 evt는 전부 TUI 의도라 결과는 동일하고, 판정 단일화가 이득이다.
        raw_log.raw(
            "provisioning",
            evt,
            is_status=kwargs.get("is_status", getattr(evt, "is_status", False)),
            is_error=kwargs.get("is_error", getattr(evt, "is_error", False)),
            component_id=kwargs.get(
                "component_id", getattr(evt, "component_id", None)
            ),
            is_progress=kwargs.get(
                "is_progress", getattr(evt, "is_progress", False)
            ),
        )
    return _emit


def _provision_sync(label: str, component: str | None) -> bool:
    """`bridge`의 동기 수급 헬퍼를 호출하고 heal 성공 여부를 판정.

    [왜 `bridge`를 쓰는가 — 이미 있는 경로를 재사용한다]
    이벤트 루프 중첩(`RuntimeError`)과 전역 `provisioning_lock`을
    처리하는 책임은 `bridge`에 있다. 여기서 `asyncio.run`을 직접 부르면
    `UpdateWorker`의 수급과 **경합**해 `downloads/<component>`를 서로
    덮어쓴다(실측 기록이 `manager.ensure_all` 주석에 있다).

    [None을 성공으로 보는 이유]
    `provision_component_sync`는 "수급 대상 없음( 이미 최신)"일 때
    `None`을 돌려준다. 결함은 이미 사라졌다는 뜻이므로 heal **성공**이다.
    0바이트 ffmpeg은 manifest상 설치됨으로 보여 resolve가 스킵할 수
    있는데, 그래도 결함은 없는 상태이므로 성공으로 친다.

    Returns: heal이 성공적으로 끝났으면 True.
    """
    def _heal_tui(evt):
        """heal 줄 — F12로만. TUI는 카드가 말한다 (P1 귀속)."""
        try:
            evt.is_continuation = True
        except Exception:  # noqa: BLE001, S110 — 플래그 실패 무시
            pass
        raw_log.raw("dl", evt, to_tui=False)

    try:
        if component:
            from minint.infra.provisioning.bridge import provision_component_sync

            result = provision_component_sync(
                component=component, log_func=_provision_log_func(), force=True
            )
        else:
            from minint.infra.provisioning.bridge import provision_all_sync

            result = provision_all_sync(
                log_func=_provision_log_func(), stale_only=True
            )
    except Exception as e:  # noqa: BLE001 — heal 실패는 진단만 남기고 계속
        log_f12_net(
            f"[heal] {label} provisioning raised: {type(e).__name__}: {e}",
            is_error=True,
        )
        _heal_tui(emit_error_standard("DL", "HEAL", f"{label} heal failed", ""))
        return False

    # 단일 컴포넌트: None = 이미 최신 = 복구됨
    if result is None:
        _heal_tui(emit_event("DL", "OK", "HEAL", f"{label} already intact"))
        return True
    # 전체 수급: 결과 리스트
    if isinstance(result, list):
        ok = [r for r in result if getattr(r, "success", False)]
        for r in result:
            log_f12_net(
                f"[heal] {getattr(r, 'component', '?')}: "
                f"success={getattr(r, 'success', None)} err={getattr(r, 'error', None)}"
            )
        if not ok:
            log_f12_net("[heal] all provisioning returned no success", is_error=True)
            _heal_tui(emit_error_standard("DL", "HEAL", "all provisioning failed", ""))
            return False
        _heal_tui(emit_event("DL", "OK", "HEAL", f"provisioning ready ({len(ok)})"))
        return True
    # 단일 ProvisionResult
    if not getattr(result, "success", False):
        log_f12_net(
            f"[heal] {label} failed: {getattr(result, 'error', '?')}", is_error=True
        )
        _heal_tui(emit_error_standard("DL", "HEAL", f"{label} heal failed", ""))
        return False
    _heal_tui(emit_event("DL", "OK", "HEAL", f"{label} ready"))
    return True


def _heal_dependency(
    ex: BaseException,
    ctx=None,
    orchestrator: DependencyOrchestrator | None = None,
) -> bool:
    """Route a confirmed dependency fault through the central repair lifecycle."""
    lifecycle = (
        orchestrator
        or getattr(ctx, "dependency_orchestrator", None)
        or DependencyOrchestrator()
    )

    def _repair(fault: RuntimeFault) -> bool:
        return _provision_sync(
            fault.component or "all components",
            fault.component or None,
        )

    interceptor = RuntimeFaultInterceptor(
        lambda fault: lifecycle.handle_runtime_fault(fault, _repair)
    )
    return interceptor.intercept(ex)


def _is_name_too_long(ex: BaseException) -> bool:
    """파일명 초과 판정 — errno(36 Linux·63 macOS) 또는 원문 문구.

    yt-dlp은 기본 trim을 안 한다(실측: 120자 한글 → 373B 그대로 실패).
    trim_file_name은 문자 단위라 CJK 바이트 초과를 못 막는다.
    """
    seen, cur = 0, ex
    while isinstance(cur, BaseException) and seen < 5:
        if isinstance(cur, OSError) and cur.errno in (36, 63):
            return True
        cur = cur.__cause__ or cur.__context__
        seen += 1
    return "file name too long" in str(ex).lower()


def _short_name_opts(ctx, opts: dict) -> dict:
    """짧은 이름 재시도 옵션 — 50자면 4B 이모지 꽉 채워도 220B 미만이다.

    정상 경로는 손대지 않는다. 초과로 실패한 건에만 쓰는 폴백 템플릿이다.
    """
    safe = dict(opts)
    from minint.pipeline.target_downloader.options import (
        _download_subdir,
        _index_prefix,
    )

    safe["outtmpl"] = os.path.join(
        ctx.cfg.get("download_path", ""),
        _download_subdir(ctx),
        _index_prefix(ctx) + "%(title).50s [%(id)s].%(ext)s",
    )
    return safe


def _try_download(ctx, url: str) -> tuple[bool, dict | None]:
    """다운로드 1회 시도 — 클라이언트 지정 없이 순정 위임.

    [v3.13.0 순정 위임] 예전엔 `_QUALITY_CLIENT_CHAIN`("web" → "web_safari"
    → "ios" → "tv")을 순회하며 봇 차단 시 다음 클라이언트로 넘어갔다.
    그건 yt-dlp 순정이 이미 하는 일의 모사였다. 순정은 `_DEFAULT_CLIENTS`
    (visionos → web_embedded → tv_downgraded → …)로 스스로 폴백하고 EJS
    JS 챌린지 솔버까지 함께 돌린다. 앱이 클라이언트를 지정하면 그 지정이
    **순정 폴백을 덮어써** 순정의 능력을 방해한다.

    그래서 호출은 1회, 클라 지정 없이 순정에 맡긴다.

    [자가치유 + 1회 재시도 — ADR-020]
    의존성 결함(0바이트 ffmpeg 등)으로 실패하면 heal을 1회 거친 뒤
    **딱 한 번만** 다시 시도한다. 두 번 이상 돌지 않는 이유는:
    heal이 실패한 상태에서 재시도는 같은 실패를 반복할 뿐이고, 그 동안
    사용자는 다운로드가 진행되는 줄 알고 기다린다. 재시도 1회가 실패하면
    원래 예외를 그대로 올려 상위(안내/스킵)가 원인을 보여준다.
    """
    opts = _make_ytdl_opts(ctx, {}, url)

    try:
        return True, _yt_download(url, opts)
    except _pe.UserCanceledDownload:
        raise
    except _pe.UserPausedDownload:
        # [일시중지] heal·재시도 우회 — 취소와 동일하게 그대로 올린다.
        raise
    except Exception as ex:  # noqa: BLE001
        # [긴 제목] 파일명만 길다 — 내용은 정상. heal 대상이 아니므로
        # heal 전에 짧은 이름으로 1회 재시도하고 끝낸다(ADR-020 1회 한계).
        if _is_name_too_long(ex):
            log_f12_net("[name] too long — retrying once with short template")
            try:
                return True, _yt_download(url, _short_name_opts(ctx, opts))
            except _pe.UserPausedDownload:
                raise
            except Exception as retry_ex:  # noqa: BLE001
                return False, retry_ex
        # [DownloadError도 이 한 갈래로 온다]
        # 종전엔 `except _download_error_class()`와 `except Exception` 두
        # 갈래를 뒀다. 그런데 heal+재시도 로직이 **정확히 복제**되어
        # 0바이트 ffmpeg 경로가 어느 갈래에 들어가는지 판단할 수 없었다.
        # `DownloadError`는 `Exception`의 부분집합이므로 한 갈래로 충분하고,
        # 0바이트 ffmpeg은 yt-dlp이 감싸기 **전에** OSError로 새어 나온다.
        if not _heal_dependency(ex, ctx):
            return False, ex
        log_f12_net("[heal] retrying download once after dependency heal")
        try:
            return True, _yt_download(url, opts)
        except _pe.UserPausedDownload:
            raise
        except Exception as retry_ex:  # noqa: BLE001 — 1회 한계
            log_f12_net(
                f"[heal] retry failed: {type(retry_ex).__name__}: {retry_ex}",
                is_error=True,
            )
            return False, retry_ex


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

    # 1b. 완성 파일 선확보 — 네트워크 없이 스킵 (봇 노출 감축).
    # yt-dlp에 맡기면 추출 5연타 뒤에야 "already downloaded"가 난다.
    # 기록 gate가 설정 지문까지 맞추므로 자막·메타 사이드카도 커버된다.
    try:
        _have = _already_have(ctx, url)
    except Exception:  # noqa: BLE001 — 판정 실패 시 다운로드 계속
        _have = None
    if _have:
        raw_log.raw(
            "dl",
            emit_event("DL", "SKIP", "YT", "skip - already downloaded"),
            to_tui=True,
            component_id=_pe.dl_slot(ctx),
            is_progress=False,
        )
        return "skip"

    # 2. 단일 호출 (클라이언트 지정 없음 — 순정 체인이 스스로 폴백한다)
    #    [F3] 주입은 플러그인이 하지만 서버는 필요할 때만 띄운다 (C).
    #    토큰 필요 판단은 yt-dlp POT 프레임워크의 몫이다 — 앱이 미리
    #    띄우면 public 영상도 매번 10초를 낸다(실측). gated 영상은
    #    main_window gate가 분석 info로 미리 띄우고, 여기는 봇 차단
    #    실패 후 반응형으로만 띄운다. 플러그인은 GET/POST만 하고
    #    띄우지 않는다(ADR-008).
    # [R1] 병합 여부 명시 — hook finished 조각 판정의 유일한 근거.
    # 입력 구조로 직접 판정한다 (audio_only면 단일, 아니면 병합).
    # 자신이 만든 selector 문자열 재매칭 금지 (R6).
    try:
        ctx._merge_expected = not bool(ctx.cfg.get("audio_only"))
    except Exception:  # noqa: BLE001, S110 — 구 ctx 호환
        pass
    success, result = _try_download(ctx, url)

    if not success:
        _err = result if isinstance(result, Exception) else Exception(str(result))
        # [C] 반응형 승격 — 첫 시도가 봇 차단으로 깨지고 서버가 내려가
        # 있으면 기동 후 딱 1회 재시도한다. public 정상분은 여기를 안 탄다.
        if (
            _is_retryable_bot_error(_err)
            and not _pot_alive()
            and _ensure_pot_server_ready(ctx)
        ):
            success, result = _try_download(ctx, url)

    if success:
        info = result
        # [PP 게이트] 바이트·후처리 완료 후 취소 — 성공 집계 금지.
        # hook이 못 본 window(최종 청크 후·PP 중)다. 파일은 남아도
        # 결론은 ABORT로 빨간 바와 일치시킨다 (무력화감 해소).
        if _pe.is_canceled(ctx):
            return "canceled"
        # [skip 계약] hook finished + 바이트 수신 없음 + 파일 실존 = 전체 스킵.
        # 성공 줄 없이 "skip". 부분 수신(일부만 스킵)은 성공이다.
        # [B7/D-F5] 로거 문자열 목격 대신 hook dict 신호로 판정한다.
        skip_file = getattr(ctx, "_hook_skip_file", "") or ""
        skipped = bool(skip_file) and not getattr(ctx, "_downloaded_any", False)
        if skipped:
            import os as _os

            if _os.path.isfile(skip_file):
                raw_log.raw(
                    "dl",
                    emit_event("DL", "SKIP", "YT",
                               f"skip - exists ({_os.path.basename(skip_file)})"),
                    to_tui=True,
                    component_id=_pe.dl_slot(ctx),
                    is_progress=False,
                )
                return "skip"
        if not skipped and not getattr(ctx, "_downloaded_any", False) \
                and not getattr(ctx, "_hook_seen_any", False):
            # [병합-레벨 스킵] 최종 산출물이 이미 있으면 yt-dlp이 로거 한 줄
            # ("has already been downloaded")만 내고 hook을 쏘지 않는다
            # (YoutubeDL.py existing_video_file 경로). 성공+무hook+무바이트면
            # 받은 게 없으므로 스킵이다 — success:1 둔갑 방지 (실측).
            raw_log.raw(
                "dl",
                emit_event("DL", "SKIP", "YT", "skip - already downloaded"),
                to_tui=True,
                component_id=_pe.dl_slot(ctx),
                is_progress=False,
            )
            return "skip"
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
        "dl",
        emit_event("DL", "WARN", "YT", "bot blocked — fallback exhausted"),
        to_tui=False,
    )
    _emit_error_log(ctx, url, f"download failed: {err}", ctx.failed_targets)
    return False
