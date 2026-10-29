"""finalizer.py - DownloadWorker의 _finalize 분할 — TUI 컬럼 포맷.

── Worker Contract ──────────────────────────────────────────────
본 모듈의 함수들이 요구하는 worker 객체의 인터페이스:
  ctx.logger           : YtLoggerBridge — raw 버스 직행 (log_full/log_concise 시그널 폐기)
  ctx.total_count      : int   — 전체 대상 수
  ctx.current_url       : str   — 현재 처리 중인 URL (실패 시 참조)
──────────────────────────────────────────────────────────────────
"""

import os
import re

from minint.foundation.diagnostics import raw_log_handler as raw_log
from minint.foundation.diagnostics.log_emitter_service import display_width
from minint.foundation.diagnostics.log_event import LogEvent
from minint.foundation.errors import Boundary, guard
from minint.foundation.site_detector import platform_of_ctx
from minint.foundation.text_parser import cap_title
from minint.pipeline.progress_emitter_service import (
    _BATCH_RESULT_ID,
    batch_slot,
    dl_slot,
    emit_dl,
)

__all__ = ["_BATCH_RESULT_ID"]


_HTTP_STATUS_RE = re.compile(r"HTTP Error (\d{3})")


def _http_status_of(reason) -> str:
    """실패 원문의 HTTP 상태 코드 — 소스 불문(yt-dlp·chzzk urllib 공통).

    `AnalysisError.detail`은 원문 보존이라 `HTTP Error 403: Forbidden`
    형태가 그대로 있다. 코드는 측정값이지 추측이 아니라 슬롯에 그대로 둔다.
    """
    try:
        m = _HTTP_STATUS_RE.search(str(getattr(reason, "detail", "") or ""))
    except Exception:  # noqa: BLE001 — 판정 실패는 코드 없음으로
        return ""
    return m.group(1) if m else ""


def _all_http_status(failed_targets) -> str:
    """실패 전부가 HTTP 상태 에러면 첫 코드, 아니면 "".

    결론의 `→ retry (F12)` 생략 여부와 슬롯 문구가 이것 하나로 갈린다 —
    섞여 있으면 기존 동작을 유지한다.
    """
    codes = []
    for _u, reason in failed_targets or []:
        code = _http_status_of(reason)
        if not code:
            return ""
        codes.append(code)
    return codes[0] if codes else ""


def _single_yt_id(ctx, total) -> str:
    """단독 유튜브 다운로드의 영상 ID — 결론줄 접두용. 아니면 "".

    단독(total==1)일 때만 URL에서 뽑는다. 플레이리스트·채널·치지직은
    제외한다 (일단 유튜브만). ID 추출은 `url_normalizer.youtube_video_id`
    단일 출처 — 여기서 정규식을 복제하지 않는다.
    """
    try:
        if int(total or 0) != 1:
            return ""
    except (TypeError, ValueError):
        return ""
    from minint.core.url_normalizer import youtube_video_id

    url = str(getattr(ctx, "current_url", "") or "")
    if not url:
        item = getattr(ctx, "current_item", None)
        url = str(getattr(item, "url", "") or "")
    if not url:
        targets = getattr(ctx, "targets", None) or []
        first = targets[0] if targets else ""
        url = str(getattr(first, "url", first) or "")
    return youtube_video_id(url)


def format_live_stats_suffix(stats: dict | None) -> str:
    """라이브 세션 진행 중 통계 접미사 포맷.

    - 통계가 없거나 0건: ""
    - 1건 이상: " (partial saved: 1)", " (partial saved: 2 fail: 1)", " (fail: 1)" 등
    """
    if not stats or not isinstance(stats, dict):
        return ""
    parts = []
    partial_saved = int(stats.get("partial_saved", 0) or 0)
    fail = int(stats.get("fail", 0) or 0)
    if partial_saved > 0:
        parts.append(f"partial saved: {partial_saved}")
    if fail > 0:
        parts.append(f"fail: {fail}")
    if not parts:
        return ""
    return f" ({' '.join(parts)})"


def format_live_in_progress_msg(stats: dict | None, is_restarting: bool = False) -> str:
    """라이브 진행 슬롯 메시지 조판.

    - 첫 시작 (또는 stats 없음): 'recording'
    - 재시작 직후: 'restarting... (partial saved: 1)'
    - 데이터 수신 중: 'recording (partial saved: 1)'
    """
    suffix = format_live_stats_suffix(stats)
    if is_restarting and suffix:
        return f"restarting...{suffix}"
    if suffix:
        return f"recording{suffix}"
    return "recording"


def format_live_session_summary(
    is_end_stream: bool,
    partial_saved: int = 0,
    fail: int = 0,
    success: int = 0,
) -> str:
    """라이브 세션 결론 라인 조판.

    - 스트림 종료 완주: 'end live stream'
    - 유저 중단 / 일반 완료: 'done'
    - 통계 포맷:
      - 부분저장/실패가 없는 정상 완주: (success: 1)
      - 부분저장/실패가 있는 경우: (partial saved: N, fail: M)
    """
    prefix = "end live stream" if is_end_stream else "done"
    parts = []
    if partial_saved > 0:
        parts.append(f"partial saved: {partial_saved}")
    if fail > 0:
        parts.append(f"fail: {fail}")
    if not parts:
        parts.append(f"success: {max(success, 1)}")

    return f"{prefix} ({' '.join(parts)})"


def _with_title(ctx, title, state: str) -> tuple[str, str]:
    """제목 부착 결론 — 멀티면 제목을 붙인다 (R-5b).

    (원문, TUI 캡) 쌍 반환 — msg는 원문(F12/파일), tui_msg는 캡(TUI).
    단일이면 제목 없이 state만 (쌍 동일).
    """
    from minint.pipeline.progress_emitter_service import (
        _is_multi as _pe_is_multi,
    )

    if title and _pe_is_multi(ctx):
        # [E-1] 결론 내용 예산 84 (96 - 태그헤드 12) — 초과분 ….
        short = f"{cap_title(title, 84 - display_width(f' · {state}'))} · {state}"
        return f"{title} · {state}", short
    return state, state


def _report_failed_targets(ctx, total, failed_targets) -> None:
    """실패 기록 (R-5b) — failed_urls.txt + 미보고분 F12 1줄씩."""
    from minint.foundation.diagnostics.error_log_handler import AnalysisError

    if ctx.state["canceled"] and ctx.live_partially_saved:
        ctx.live_partially_saved = False
    # [중복 취소줄 제거] 즉시 피드백 줄은 abort_download가 이미 냈다.
    # 여기는 플래그 정리 + 아래 batch 결론만 남긴다.

    if failed_targets:
        if total > 1:
            ff_path = os.path.join(ctx.cfg["download_path"], "failed_urls.txt")
            try:
                with open(ff_path, "w", encoding="utf-8") as f:
                    # failed_targets는 (url, AnalysisError) 튜플 — url만 추출
                    f.writelines(u + "\n" for u, _ in failed_targets)
            except OSError:  # 실패 URL 목록 기록 실패는 최종 마감 로그가 대체
                pass
        try:
            _already = set(getattr(ctx, "_reported_failed", None) or set())
        except Exception:  # noqa: BLE001 — 조회 실패 시 전량 보고
            _already = set()
        # [개별 실패 라인] — ERR 컬럼 포맷으로 1건 1줄
        # [DL 경로 ErrorCode 배선] AnalysisError.code로 분기, summary()로 TUI 포맷
        # [B3] 레거시 문자열 7-way 분기 삭제 — `"bot" in s`는 `robot`·URL에 오판했다.
        # failed_targets는 (url, AnalysisError) 강제. str 유입은 계약 위반이다.
        for u, reason in failed_targets:
            if not isinstance(reason, AnalysisError):
                raise TypeError(
                    "failed_targets must be (url, AnalysisError), "
                    f"got {type(reason).__name__}"
                )
            # 즉시 FAIL 틱에서 F12에 이미 보고됨 — 중복 줄 금지 (개수는 유지).
            if u in _already:
                continue
            # ErrorCode 기반 분기 — 문자열 파싱 제거
            # [C3] TUI=summary, F12=detail 단일 발행 — summary만 보내면 원문 증발.
            # emit_error_standard(summary, "")는 cause 정규화로 액션을 버리고
            # detail=""이라 F12에 코드만 남았다 (실측: 404 원문 58자 소실).
            # [D8] F12 msg는 장식 없는 원인 코드 — TUI 요약과 분리.
            raw_log.raw(
                "dl",
                LogEvent(
                    stage="DL", status="FAIL",
                    scope=platform_of_ctx(ctx),
                    msg=reason.code.value, detail=reason.detail,
                    is_error=True,
                ),
                to_tui=False,
            )


def _snapshot_bar_state(ctx) -> dict:
    """바 스냅샷 (R-5b) — 동결 %·속도·제목·라이브 여부."""
    try:
        _last_pct = float(getattr(ctx, "_last_pct", 0.0) or 0.0)
    except Exception:  # noqa: BLE001 — 기록 실패 시 0으로 동결
        _last_pct = 0.0
    _last_pct = max(0.0, min(_last_pct, 100.0))
    try:
        _speed = str(getattr(ctx, "_last_speed", "") or "")
    except Exception:  # noqa: BLE001 — 속도 실패 시 빈칸
        _speed = ""
    try:
        _title = str(getattr(ctx, "_last_title", "") or "")
    except Exception:  # noqa: BLE001 — 제목 실패 시 상태만
        _title = ""
    # [라이브 분기] 분모 없는 펄스 슬롯에 pct 동결을 쏘면 펄스가
    # pct 바로 덮여 재시작 근거가 사라진다 — 바운스를 살리고 msg만 바꾼다.
    # _live_tick_step 기본값이 0이므로 유무가 아니라 양수·힌트로 본다.
    try:
        _live_steps = int(getattr(ctx, "_live_tick_step", 0) or 0)
    except Exception:  # noqa: BLE001 — 판정 실패 시 VOD로
        _live_steps = 0
    return {
        "pct": _last_pct,
        "frac": _last_pct / 100.0,
        "speed": _speed,
        "title": _title,
        "live": bool(
            getattr(ctx, "is_live_hint", False) or _live_steps > 0),
    }


def _freeze_terminal_slot(ctx, snap, failed_targets, fail_count,
                            skip_targets, success_count, http_code) -> None:
    """터미널 슬롯 동결 (R-5b) — 취소/일시중지/실패/스킵 4분기.

    바는 그 시점 %에 멈추고 msg만 상태를 말한다. 성공이면 finished 틱이
    이미 슬롯에 있어 손대지 않는다.
    """
    _last_pct = snap["pct"]
    _frac = snap["frac"]
    _speed = snap["speed"]
    _title = snap["title"]
    _is_live = snap["live"]
    try:
        _st = ctx.state
        _paused = bool(_st.get("paused")
                       if isinstance(_st, dict)
                       else getattr(_st, "paused", False))
    except Exception:  # noqa: BLE001 — 판정 실패 시 일시중지 아님
        _paused = False
    if ctx.state["canceled"]:
        # [취소 동결] 즉시 피드백(abort_download)이 이미 같은 슬롯을
        # 갱신했으면 멱등 덮기, 없으면 여기서 보증한다.
        if _is_live:
            from minint.pipeline.live_recorder_handler import (
                _live_abort_event,
            )

            try:
                _rate = ctx.speed_win.speed()
            except Exception:  # noqa: BLE001 — 속도 실패 시 0
                _rate = 0.0
            _ab = _live_abort_event(ctx, _rate)
        else:
            _wt_full, _wt_tui = _with_title(ctx, _title, "user canceled")
            _ab = emit_dl(
                status="ABORT",
                scope=platform_of_ctx(ctx),
                msg=_wt_full, tui_msg=_wt_tui,
                speed=_speed,
                pct=_last_pct,
                bar_frac=_frac,
                is_status=True,
                is_error=True,
            )
            _ab.is_continuation = True
        raw_log.raw(
            "dl", _ab, to_tui=True,
            component_id=dl_slot(ctx), is_progress=True,
        )
    elif _paused:
        # [일시중지 동결] 취소와 같은 자리지만 중립으로 멈춘다 — .part가
        # 남아 있어 재시작이 중단점에서 이어받는다. live+paused는 UI에서
        # abort로 우회하므로 올 수 없지만, 와도 펄스를 살린다 (안전측).
        if _is_live:
            from minint.foundation.diagnostics.log_emitter_service import (
                _log_speed,
                make_bouncing_bar,
            )

            _step = int(getattr(ctx, "_live_tick_step", 0) or 0)
            _bar = make_bouncing_bar(_step)
            try:
                _rate = ctx.speed_win.speed()
            except Exception:  # noqa: BLE001 — 속도 실패 시 0
                _rate = 0.0
            from minint.core.media import format_bytes as _fb

            _spd = _log_speed(f"{_fb(_rate)}/s" if _rate else "-")
            _pz = emit_dl(
                status="PAUSED",
                scope=platform_of_ctx(ctx),
                speed="",
                stage="LIVE",
                msg=f"{_bar} · {_spd} · paused",
                is_status=True,
            )
            _pz.is_continuation = True
        else:
            _wt_full, _wt_tui = _with_title(ctx, _title, "paused")
            _pz = emit_dl(
                status="PAUSED",
                scope=platform_of_ctx(ctx),
                msg=_wt_full, tui_msg=_wt_tui,
                speed=_speed,
                pct=_last_pct,
                bar_frac=_frac,
                is_status=True,
            )
            _pz.is_continuation = True
        raw_log.raw(
            "dl", _pz, to_tui=True,
            component_id=dl_slot(ctx), is_progress=True,
        )
    elif fail_count > 0:
        # [에러 동결] 바는 그 시점 %에 멈추고 msg가 에러를 말한다
        # (403·WinError 10060 등). F12 원문은 위 FAIL줄이 맡는다.
        # [HTTP 상태 우선] 전부가 HTTP 에러면 `http error NNN (check F12)` —
        # 추측 요약(봇 차단 등)보다 측정값이 정직하다.
        if http_code:
            _summary = f"http error {http_code} (check F12)"
        else:
            try:
                _summary = failed_targets[0][1].summary()
            except Exception:  # noqa: BLE001 — 요약 실패 시 상태만
                _summary = "error"
        if _is_live:
            from minint.foundation.diagnostics.log_emitter_service import (
                _log_speed,
                make_bouncing_bar,
            )

            _step = int(getattr(ctx, "_live_tick_step", 0) or 0)
            _bar = make_bouncing_bar(_step)
            try:
                _rate = ctx.speed_win.speed()
            except Exception:  # noqa: BLE001 — 속도 실패 시 0
                _rate = 0.0
            from minint.core.media import format_bytes as _fb

            _spd = _log_speed(f"{_fb(_rate)}/s" if _rate else "-")
            _er = emit_dl(
                status="FAIL",
                scope=platform_of_ctx(ctx),
                speed="",
                stage="LIVE",
                msg=f"{_bar} · {_spd} · {_summary}",
                is_status=True,
                is_error=True,
            )
            _er.is_continuation = True
        else:
            _wt_full, _wt_tui = _with_title(ctx, _title, _summary)
            _er = emit_dl(
                status="FAIL",
                scope=platform_of_ctx(ctx),
                msg=_wt_full, tui_msg=_wt_tui,
                speed=_speed,
                pct=_last_pct,
                bar_frac=_frac,
                is_status=True,
                is_error=True,
            )
            _er.is_continuation = True
        raw_log.raw(
            "dl", _er, to_tui=True,
            component_id=dl_slot(ctx), is_progress=True,
        )
    elif (skip_targets and success_count == 0 and not _is_live):
        # [스킵 동결] 전부 스킵이면 바도 스킵 상태를 말한다. 0% 시드 그대로
        # "downloading..."이 남으면 받은 것도 없는데 진행 중인 것처럼 보인다.
        # 일부 성공+스킵은 마지막 틱이 말하고 결론이 셈한다 (덮지 않음).
        _sk = emit_dl(
            status="SKIP",
            scope=platform_of_ctx(ctx),
            msg="skip (already downloaded)",
            speed=_speed,
            pct=_last_pct,
            bar_frac=_frac,
            is_status=True,
        )
        _sk.is_continuation = True
        raw_log.raw(
            "dl", _sk, to_tui=True,
            component_id=dl_slot(ctx), is_progress=True,
        )

def finalize(ctx, total, failed_targets, success_count, skip_targets=None, *, notify=True):
    """완료 요약을 기록한다.

    워커는 notify=False로 호출하고 자체 finally에서 종료 신호를 발행한다.
    notify=True는 기존 직접 호출자의 정상 마감 통지 호환용이다.
    
    Args:
        skip_targets: List[Tuple[url, skip_reason]] - 스킵된 항목들 (선택적)
    """
    fail_count = len(failed_targets)
    skip_count = len(skip_targets) if skip_targets else 0

    _report_failed_targets(ctx, total, failed_targets)

    # 결론: 취소→ABORT, 일시중지→RUN(중립 동결), 실패 있음→FAIL, 그 외→DONE.
    # 취소가 set이면 취소가 이긴다 (파괴 의도 우선 — hook과 동일).
    if ctx.state["canceled"]:
        status = "ABORT"
        _paused = False
    else:
        try:
            _st = ctx.state
            _paused = bool(_st.get("paused")
                           if isinstance(_st, dict)
                           else getattr(_st, "paused", False))
        except Exception:  # noqa: BLE001 — 판정 실패 시 일시중지 아님
            _paused = False
        if _paused:
            status = "RUN"
        elif fail_count > 0:
            status = "FAIL"  # 일부 성공+실패 / 모두 실패
        else:
            status = "DONE"

    msg_parts = [f"success: {success_count}"]
    if fail_count:
        msg_parts.append(f"fail: {fail_count}")
    if skip_count:
        msg_parts.append(f"skip: {skip_count}")
    # [HTTP 상태 우선] 실패 전부가 HTTP 상태 에러면 코드는 사실이므로 그대로
    # 보여준다. `→ retry (F12)`는 붙이지 않는다 — 재시도 버튼이 없어 URL
    # 재입력이 유일한데 결론에 붙이면 있는 버튼처럼 읽힌다 (사용자 지적).
    # 슬롯 쪽은 HTTP면 `(Error NNN · check F12)`, 아니면 원인 요약이 F12를
    # 가리킨다 — 결론 중복 안내가 필요 없다.
    _http_code = _all_http_status(failed_targets) if fail_count else ""
    # [일시중지 결론] 끝난 게 아니라 멈춘 것이므로 "done"이 아니라
    # "paused"라고 말한다. 재시작이 같은 슬롯을 덮어 진짜 결론으로 바꾼다.
    _concl_head = "batch paused" if _paused else "batch done"
    msg = _concl_head + " (" + ", ".join(msg_parts) + ")"
    _ytid = _single_yt_id(ctx, total)
    if _ytid:
        # [단독 ID] 제목에 없는 식별자를 결론에 — F12 대조용.
        # dot이 아니라 대괄호: 하우스 ID 토큰(`(401·251)`·`[401+251]`) 어휘.
        # dot은 구간 구분자라 식별자로 읽히지 않는다.
        msg = f"[{_ytid}] {msg}"

    # [4줄 계약 — 바 유지] 진행 바는 어떤 경우에도 사라지지 않는다.
    # 취소여도 그 시점 %에서 멈추고 msg만 상태를 말한다. 재시작은 같은
    # 슬롯을 0부터 다시 갱신하므로 살려두어야 한다 (사용자 확정).
    # close_slot 제거 — 다음 시드가 옛 줄을 고치던 회귀와 반대로,
    # 제거하면 재시작 근거(동결 바)가 사라진다. 유지는 곧 재사용이다.
    snap = _snapshot_bar_state(ctx)
    _last_pct = snap["pct"]
    _frac = snap["frac"]
    _speed = snap["speed"]
    _title = snap["title"]
    _is_live = snap["live"]

    _freeze_terminal_slot(ctx, snap, failed_targets, fail_count,
                          skip_targets, success_count, _http_code)
    # 성공이면 finished 틱(100% done/merging…)이 이미 슬롯에 있다 — 손대지 않는다.

    # [P6 — 단일 결론도 TUI로] 개별 제목줄이 F12로 내려갔으므로 결론이
    # 유일한 마감 줄이다. "3연타" 우려는 개별줄 강등으로 해소済.
    # [브랜드 1회] opener 뒤의 후속줄은 블랭크.
    # [4줄 계약 — 결론 슬롯] batch done도 슬롯으로 내서 재시작 때
    # 다시 갱신한다. is_progress=True라 _update_progress_line 경로로
    # 제자리 갱신되며 사라지지 않는다 (성공 마감 제거 금지).
    # [라이브 결론 특화] 단일 라이브는 batch 문구 대신 live 스트림 세션 통계(partial saved / fail / success) 적용
    if _is_live and total == 1:
        stats = getattr(ctx, "live_session_stats", None) or {}
        partial_saved = int(stats.get("partial_saved", 0) or 0)
        if getattr(ctx, "live_partially_saved", False) and partial_saved == 0:
            partial_saved = 1
        live_fail = int(stats.get("fail", 0) or 0)
        if fail_count > 0 and live_fail == 0:
            live_fail = fail_count
        live_success = int(stats.get("success", 0) or 0)
        is_end_stream = not bool(ctx.state.get("canceled"))

        msg = format_live_session_summary(
            is_end_stream=is_end_stream,
            partial_saved=partial_saved,
            fail=live_fail,
            success=live_success,
        )

    _concl = emit_dl(
        status=status,
        scope=platform_of_ctx(ctx),
        msg=msg,
        is_error=fail_count > 0,
    )
    _concl.is_continuation = True
    # [Per-task Log] 결론 = 이 태스크의 완료 표식. 진행물이라 F12가 원래
    # 안 받지만, lifecycle은 예외로 전역에도 남긴다 — "끝났다"는 사실은
    # 전역 로그의 몫이다. TUI 경로는 무접촉(is_progress 유지).
    _concl.lifecycle = True
    # [B2] 클릭 원자 참조 — 치지직 `completed:` 줄 폐지로 여기로 이관.
    # 다운로드가 남긴 최종 경로가 있으면 결론줄 클릭이 파일을 연다.
    with guard(Boundary.PROCESS, "finalizer_handler.finalize:522"):
        _ref = getattr(ctx, "_last_out_path", None)
        if _ref:
            _concl.media_ref = str(_ref)
    raw_log.raw(
        "dl",
        _concl,
        to_tui=True,
        component_id=batch_slot(ctx),
        is_progress=True,
    )

    if notify:
        ctx.finished_all.emit(success_count, fail_count)
    return not ctx.state["canceled"]
