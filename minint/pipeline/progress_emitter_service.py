##### progress_emitter.py - DownloadWorker 진행률/헤더 emit 파이프라인
"""다운로드 진행률·완료·헤더 로그의 단일 출처.

- VOD 진행 틱: yt-dlp hook → `ctx.speed_win`(10초 이동평균) → 1초 스로틀 컬럼 라인
- 라이브 틱·마감: 릴레이 파이프 계수 → 동일 컬럼 규격 (용량 rjust(9) / 속도 rjust(11))
- 헤더(다운로드/라이브/치지직): 제목·포맷 트리 조판, 통합 포맷은 오디오 가지 미표기
- media.cli_format_desc 가 포맷 표기의 단일 출처.

── Worker Contract ──────────────────────────────────────────────
본 모듈의 함수들이 요구하는 worker 객체의 인터페이스:
  worker.logger           : YtLoggerBridge — raw 버스 직행 (log_full/log_concise 시그널 폐기)
  worker.cfg              : dict  — download_path, container 등 설정
  worker.v_spec           : dict  — height, fps 등 비디오 스펙
  worker.audio_desc       : str   — 오디오 설명
  worker.current_url       : str   — 현재 처리 중인 URL
  worker.current_file      : str|None — 현재 다운로드 파일 경로
  ctx.speed_win        : SpeedWindow — 이동평균 속도 (hook 내부에서 add)
  worker.total_count / current_idx : int — 배치 진행 현황
  worker.live_partially_saved : bool — 라이브 부분 저장 플래그
──────────────────────────────────────────────────────────────────
"""
import os
import time

from minint.core.media import cli_format_desc, format_bytes
from minint.foundation.diagnostics import raw_log_handler as raw_log
from minint.foundation.diagnostics.log_emitter_service import (
    emit_dl,
    emit_event,
)
from minint.foundation.site_detector import platform_of_ctx
from minint.foundation.speed_window import format_speed
from minint.infra.ytdlp.logger_bridge import PROGRESS_COMPONENT_ID


def hook(ctx, d):
    """yt-dlp progress_hook 콜백 — downloading→틱, finished→완료 메타."""
    # [취소 배선] 진행 중 ESC는 여기서 멈춘다. 워커 루프의 항목 경계 검사는
    # 수 GB 단일 다운로드에 닿지 않아, 틱을 타는 이 지점이 유일한 중단점이다.
    # yt-dlp은 hook 예외를 위로 올리며 다운로드를 중단한다 (.part 잔류).
    try:
        state = getattr(ctx, "state", None)
        canceled = state.get("canceled") if isinstance(state, dict) else getattr(state, "canceled", False)
    except Exception:  # noqa: BLE001 — 상태 확인 실패는 진행 계속
        canceled = False
    if canceled:
        raise UserCanceledDownload("canceled by user")
    # [일시중지 배선] F5 pause는 여기서 멈춘다 — 취소와 같은 중단점이지만
    # 별도 예외로 구분한다. 취소가 set이면 취소가 이긴다 (파괴 의도 우선).
    # yt-dlp은 hook 예외를 위로 올리며 다운로드를 중단한다 (.part 잔류 —
    # 재시작이 이어받으므로 pause 경로에서는 삭제하지 않는다).
    if is_paused(ctx):
        raise UserPausedDownload("paused by user")
    # [skip 계약 — hook 목격] 어떤 hook이든 왔다는 사실 자체가 증거다.
    # 병합-레벨 스킵은 hook 없이 성공으로 끝나므로, 무hook+무바이트가
    # 스킵 판정의 한 축이 된다 (아래 _download_vod).
    try:
        ctx._hook_seen_any = True
    except Exception:  # noqa: BLE001, S110 — 플래그 실패가 다운로드를 막지 않음
        logger.debug("noqa: BLE001, S110 — 플래그 실패가 다운로드를 막지 않음", exc_info=True)
        pass
    status = d.get("status")
    # [skip 계약] 실제 바이트가 흐른 증거. 스킵된 파일에는 hook 이벤트가 없다.
    if d.get("downloaded_bytes"):
        try:
            ctx._downloaded_any = True
        except Exception:  # noqa: BLE001, S110 — 플래그 실패가 다운로드를 막지 않음
            logger.debug("noqa: BLE001, S110 — 플래그 실패가 다운로드를 막지 않음", exc_info=True)
            pass
    # [취소 정리] 현재 기록 중인 임시 파일 — 취소 시 cleanup 대상.
    tmp = d.get("tmpfilename") or d.get("filename")
    if tmp:
        try:
            ctx._last_tmpfile = tmp
        except Exception:  # noqa: BLE001, S110 — 상동
            logger.debug("noqa: BLE001, S110 — 상동", exc_info=True)
            pass
    if status == "downloading":
        return emit_progress_tick(ctx, d)
    if status == "finished":
        fpath = d.get("filename") or ctx.current_file or ""
        # [P6] 결과 슬롯 클릭-열기용 확정 경로 (병합분은 pp가 최종으로 덮는다).
        try:
            if fpath:
                ctx._last_finished_path = fpath
        except Exception:  # noqa: BLE001, S110 — 기록 실패 무시
            logger.debug("noqa: BLE001, S110 — 기록 실패 무시", exc_info=True)
            pass
        # [B7/D-F5] skip 감지 — finished + 바이트 0. 로거 문자열 목격 불필요.
        # 파일 실존 확인은 소비(_download_vod)가 한다. 로거는 원문 통과만.
        if not d.get("downloaded_bytes") and not getattr(ctx, "_downloaded_any", False):
            try:
                ctx._hook_skip_file = fpath
            except Exception:  # noqa: BLE001, S110 — 플래그 실패가 다운로드를 막지 않음
                logger.debug("noqa: BLE001, S110 — 플래그 실패가 다운로드를 막지 않음", exc_info=True)
                pass
        if d.get("downloaded_bytes") or getattr(ctx, "_downloaded_any", False):
            # [P7] 파일 완료 확정 100 — 비행 중 99.9 상한과 짝을 이룬다.
            # 병합 대기 중이면 제목 대신 merging — 100% dwell 설명.
            try:
                ctx._last_pct = 100.0
            except Exception:  # noqa: BLE001, S110 — 기록 실패 무시
                logger.debug("noqa: BLE001, S110 — 기록 실패 무시", exc_info=True)
                pass
            if getattr(ctx, "_merge_expected", False):
                fin_msg = _state_msg(
                    ctx, "merging...",
                    str(getattr(ctx, "_last_title", "") or ""))
            else:
                # [4줄 계약] 단일이면 제목 금지 → "done"이 상태다.
                # 다중이면 "<제목> · done"으로 구분한다.
                fin_msg = _state_msg(
                    ctx, "done",
                    str(getattr(ctx, "_last_title", "") or ""))
            # [브랜드 1회] opener 뒤의 후속줄은 블랭크.
            _fin = emit_dl(
                status="RUN",
                scope=platform_of_ctx(ctx),
                msg=fin_msg,
                speed="",
                pct=100.0,
                bar_frac=1.0,
                is_status=True,
            )
            _fin.is_continuation = True
            raw_log.raw(
                "dl",
                _fin,
                to_tui=True,
                component_id=dl_slot(ctx),
                is_progress=True,
            )
        # [R1] 조각 여부는 파일명이 아니라 병합 결정 지점이 안다.
        # `_download_vod`가 세운 `_merge_expected`를 읽는다 (없으면 최종 취급).
        return log_success_info(
            ctx, fpath,
            is_intermediate=bool(getattr(ctx, "_merge_expected", False)))
    return None


_TICK_INTERVAL = 1.0  # E-2 TUI 발행 1Hz — ingestion(속도창)은 매 콜백 유지

# [P3-10] 진행 하트비트의 **소유자 ID**. TUI는 이 라인을 한 줄로 덮어쓰고,
# F12는 아예 받지 않는다(HANDOVER §47 "F12 = 원문 창고, 진행률 제외").
# [왜 이게 반드시 필요한가 — 결함 A]
# `log_console.append`의 제자리 갱신 분기는 `component_id and is_progress`다.
# `is_progress`만 세우면 그 분기를 **타지 못한다.** `is_status=True`라
# `_remove_status_blocks()`로 직전 줄을 지우긴 하는데, 그 사이에 다른
# 로그(MERG/OK)가 끼면 `last_log_was_status`가 False가 되어 진행 틱이
# **새 줄로 append된다.** 그래서 화면에 `[download] 0.0%`가 히스토리로 박혔다.
# [단일 출처] `yt_logger_bridge`의 로거 틱과 같은 ID여야 두 경로가 한 줄을
# 공유한다. 값은 저기 정의되어 있다(여기서 재정의하면 두 줄이 된다).
_DL_PROGRESS_ID = PROGRESS_COMPONENT_ID
_BATCH_RESULT_ID = "batch-result"


def _epoch_of(ctx) -> int:
    """슬롯 세대 — `ctx.cfg["_slot_epoch"]`, 없으면 0 (구 경로 호환).

    세대는 다운로드 기동(`_start_download`)이 배치 키(URL)별로 매긴다.
    같은 batch 재시작은 같은 세대(슬롯 재사용), 새 URL은 다음 세대다.
    """
    try:
        cfg = getattr(ctx, "cfg", None) or {}
        return int(cfg.get("_slot_epoch", 0) or 0)
    except Exception:  # noqa: BLE001 — 판정 실패 시 0세대(기본 ID)
        return 0


def dl_slot_for_epoch(epoch: int) -> str:
    """세대별 진행 슬롯 ID — 0세대는 기본 ID 그대로 (하위 호환)."""
    try:
        epoch = int(epoch or 0)
    except Exception:  # noqa: BLE001 — 판정 실패 시 기본 ID
        return _DL_PROGRESS_ID
    return f"{_DL_PROGRESS_ID}#{epoch}" if epoch > 0 else _DL_PROGRESS_ID


def batch_slot_for_epoch(epoch: int) -> str:
    """세대별 결론 슬롯 ID — 0세대는 기본 ID 그대로 (하위 호환)."""
    try:
        epoch = int(epoch or 0)
    except Exception:  # noqa: BLE001 — 판정 실패 시 기본 ID
        return _BATCH_RESULT_ID
    return f"{_BATCH_RESULT_ID}#{epoch}" if epoch > 0 else _BATCH_RESULT_ID


def task_dl_slot(task_id: str) -> str:
    """태스크 귀속 진행 슬롯 ID — epoch 세대와 무관하게 태스크당 1줄."""
    return f"dl_task_{task_id}"


def task_batch_slot(task_id: str) -> str:
    """태스크 귀속 결론 슬롯 ID."""
    return f"batch_task_{task_id}"


def batch_progress_slot(batch_id: str) -> str:
    """배치 귀속 슬롯 ID — 배치 결론줄용."""
    return f"dl_batch_{batch_id}"




def _task_of(ctx) -> str:
    """ctx의 소유 태스크 ID — 없으면 "" (epoch 구 경로 호환)."""
    try:
        return str(getattr(ctx, "task_id", "") or "")
    except Exception:  # noqa: BLE001 — 판정 실패 시 구 경로
        return ""


def dl_slot(ctx) -> str:
    """ctx 세대의 진행 슬롯 ID (발행자는 이걸 쓴다 — 상수 직참조 금지).

    멤버 매핑(current_url → 멤버 태스크)이 있으면 멤버 슬롯을 우선한다.
    task_id가 있으면 태스크 슬롯, 둘 다 없으면 epoch 유지.
    """
    try:
        from minint.core.url_normalizer import same_target

        member_map = getattr(ctx, "member_map", None) or {}
        current_url = getattr(ctx, "current_url", "") or ""
        if current_url:
            for url, tid in member_map.items():
                if tid and same_target(url, current_url):
                    return task_dl_slot(tid)
    except Exception:  # noqa: BLE001, S110 — 판정 실패 시 하위 분기
        logger.debug("noqa: BLE001, S110 — 판정 실패 시 하위 분기", exc_info=True)
        pass
    task_id = _task_of(ctx)
    if task_id:
        return task_dl_slot(task_id)
    return dl_slot_for_epoch(_epoch_of(ctx))


def batch_slot(ctx) -> str:
    """ctx 세대의 결론 슬롯 ID (발행자는 이걸 쓴다 — 상수 직참조 금지).

    배치 소유면 배치 슬롯, task_id가 있으면 태스크 슬롯, 둘 다 없으면 epoch.
    """
    try:
        batch_id = str(getattr(ctx, "batch_id", "") or "")
    except Exception:  # noqa: BLE001 — 판정 실패 시 하위 분기
        batch_id = ""
    if batch_id:
        return batch_progress_slot(batch_id)
    task_id = _task_of(ctx)
    if task_id:
        return task_batch_slot(task_id)
    return batch_slot_for_epoch(_epoch_of(ctx))


class UserCanceledDownload(Exception):
    """진행 중 사용자 취소 — hook이 틱에서 올린다.

    heal·재시도·에러 기록을 전부 우회한다. 호출자는 잡아서 조용히
    "canceled"로 마감한다 (실패 아님).
    """


class UserPausedDownload(Exception):
    """진행 중 사용자 일시중지 — hook이 틱에서 올린다.

    취소와 달리 임시 파일(.part)을 지우지 않는다 — 재시작이 중단점에서
    이어받는다. 호출자는 잡아서 조용히 "paused"로 마감한다 (실패 아님).
    """


def is_paused(ctx) -> bool:
    """일시중지 여부 — hook 진입 검사의 단일 진실 (is_canceled 쌍둥이).

    dict 상태와 객체 상태를 모두 읽는다. 판정 실패는 진행 계속(안전측).
    """
    try:
        state = getattr(ctx, "state", None)
        if isinstance(state, dict):
            return bool(state.get("paused"))
        return bool(getattr(state, "paused", False))
    except Exception:  # noqa: BLE001 — 판정 실패는 진행 계속(안전측)
        return False


def is_canceled(ctx) -> bool:
    """취소 여부 — hook/pp/success 게이트의 단일 진실.

    hook 진입 검사를 그대로 뺐다 (판정식 중복 방지). 동기 킬이 바쁜
    워커에도 닿으므로 여기서 보면 된다.
    """
    try:
        state = getattr(ctx, "state", None)
        if isinstance(state, dict):
            return bool(state.get("canceled"))
        return bool(getattr(state, "canceled", False))
    except Exception:  # noqa: BLE001 — 판정 실패는 진행 계속(안전측)
        return False


def _normalized_pct(ctx, done, total, filename):
    """타겟별 진행률 — 타겟이 바뀌면 0부터, 타겟 안에서는 단조 증가 (P7 파일별).

    [구 fix B 배치 누적과의 관계] 배치는 결과줄(`▪ n/N`)이 맡으므로 바는
    파일(타겟)에 집중한다. 타겟 전환은 current_idx로 감지한다 (同 URL 반복도
    구분). 타겟 내 스트림 전환(映像→音声)은 기존 base 누적 + max()로 후퇴 없이.
    분모 불명 동결 + 99.9 상한(가짜 100 방지)은 유지 — 100은 finished 틱이 찍는다.
    """
    cur_idx = getattr(ctx, "current_idx", None)
    try:
        seen_marker = "_pct_target_idx" in vars(ctx)
    except TypeError:
        seen_marker = getattr(ctx, "_pct_target_idx", None) is not None
    try:
        if seen_marker:
            if cur_idx != getattr(ctx, "_pct_target_idx", None):
                ctx._pct_target_idx = cur_idx
                ctx._done_base = 0.0
                ctx._last_pct = 0.0
                ctx._prev_file = None
                ctx._prev_bytes = None
        else:
            ctx._pct_target_idx = cur_idx
    except Exception:  # noqa: BLE001, S110 — 마커 실패 시 계산 계속
        logger.debug("noqa: BLE001, S110 — 마커 실패 시 계산 계속", exc_info=True)
        pass
    prev = getattr(ctx, "_prev_bytes", None)
    prev_file = getattr(ctx, "_prev_file", None)
    if filename and filename != prev_file:
        if prev:
            base = float(getattr(ctx, "_done_base", 0.0) or 0.0)
            try:
                ctx._done_base = base + float(prev[1] or 0.0)
            except Exception:  # noqa: BLE001, S110 — 누적 실패 시 per-file로
                logger.debug("noqa: BLE001, S110 — 누적 실패 시 per-file로", exc_info=True)
                pass
        try:
            ctx._prev_file = filename
            ctx._prev_bytes = (done, total)
        except Exception:  # noqa: BLE001, S110 — 상동
            logger.debug("noqa: BLE001, S110 — 상동", exc_info=True)
            pass
    base = float(getattr(ctx, "_done_base", 0.0) or 0.0)
    if not (total or 0):
        frozen = max(0.0, float(getattr(ctx, "_last_pct", 0.0) or 0.0))
        return min(frozen, 99.9)
    denom = base + total
    pct = round((base + done) / denom * 100.0, 1) if denom > 0 else 0.0
    # [클램프] 내려가지 않고, 비행 중 100을 찍지 않는다 (99.9 상한).
    return min(max(pct, float(getattr(ctx, "_last_pct", 0.0) or 0.0)), 99.9)


def _is_multi(ctx) -> bool:
    """배치가 복수 타겟인가 — msg 제목 포함 판정의 단일 진실.

    단일이면 msg에 제목 금지, 다중이면 구분용 제목 포함 (사용자 확정).
    total_count 미기재(0)는 단일로 취급한다.
    """
    try:
        return int(getattr(ctx, "total_count", 0) or 0) > 1
    except Exception:  # noqa: BLE001 — 판정 실패는 단일(제목 없음)으로
        return False


def _state_msg(ctx, state: str, title: str = "") -> str:
    """진행줄 msg — 상태가 본체, 제목은 다중일 때만 구분용 접두.

    단일: "downloading..." / "merging..." / "user canceled" / "<에러요약>".
    다중: "<제목> · <상태>" — 어느 영상이 그 상태인지 구분한다.
    """
    t = str(title or "").strip()
    if t and _is_multi(ctx):
        return f"{t} · {state}"
    return state


def emit_progress_tick(ctx, d):
    """VOD 진행 틱 — ingestion 매 콜백, 발행 1Hz + 동내용 억제, 컬럼 라인.
    [Watchdog] 다운로드 진행 시 게이트/분석 워치독 하트비트 연장."""
    # [Watchdog] 진행 이벤트 발생 시 메인 워치독 하트비트 (ctx에서 메인 윈도우 접근 불가하므로 raw_log 이벤트로 전달)
    # 실제 하트비트는 DownloadWorker.run()에서 _gate_watchdog/_analysis_watchdog에 직접 연결 권장
    # 여기서는 진행 중임을 알리는 이벤트만 로깅
    #
    # [P3-10 결함 D] `is_progress=True`를 **반드시** 세운다. `to_tui=False`는
    # TUI만 막고 F12(`to_f12`)은 열어둔다. `_dispatch`의 필터는
    # `not event.is_progress`이므로 이 플래그가 없으면 하트비트가 그대로
    # F12 구독자·`_full_events` 링·`log_history`에 쌓였다 (HANDOVER §47 위반).
    # [E-2] 하트비트도 발행 게이트 안 — hook당 1회가 아니라 틱당 1회.
    # 게이트 전(raw 발행)은 yt-dlp 콜백 빈도(수십Hz) 그대로 버스를 태웠다.

    # [ingestion — 항상] 속도창·정규화 상태는 매 콜백 갱신 (발행과 무관).
    done = float(d.get("downloaded_bytes") or 0)
    total = float(d.get("total_bytes") or d.get("total_bytes_estimate") or 0)
    filename = d.get("filename") or ""

    # [A — 실측 2026-10-08] 스트림 전환 시 속도 윈도우 비우기. `speed_win`
    # docstring이 약속한 reset()의 **실제 호출부**가 없어서, 오디오 스트림
    # 진입 순간 Video 2GB 표본과 Audio 0B 표본이 같은 10초 창에共存하며
    # 음수 속도가 나갔다. `speed()`의 클램프가 최후방어지만 원인은 여기다.
    if filename and filename != getattr(ctx, "_prev_file", None):
        ctx.speed_win.reset()
    ctx.speed_win.add(done)
    rate = ctx.speed_win.speed()
    # [U-SPEED] 속도 표기는 format_speed 단일 진실 (M/s 무공백).
    speed_s = format_speed(rate)

    # [P3-10 결함 B] 파일별 done/total이 아니라 배치 기준으로 정규화한다.
    pct = _normalized_pct(ctx, done, total, filename)

    # [다음 틱을 위한 파일 상태 기록] prev는 "직전 파일이 끝났다"의 근거다.
    # 파일이 바뀌었을 때만 prev로 넘기고, 새 파일 기준으로 덮어쓴다.
    if filename and filename != getattr(ctx, "_prev_file", None):
        ctx._prev_file = filename
        ctx._prev_bytes = (done, total)
    else:
        ctx._prev_bytes = (done, total)
    ctx._last_pct = pct
    try:
        ctx._last_speed = speed_s
    except Exception:  # noqa: BLE001, S110 — 기록 실패 무시
        logger.debug("noqa: BLE001, S110 — 기록 실패 무시", exc_info=True)
        pass

    # [4줄 계약] 바줄 msg는 상태가 본체 — 제목은 다중일 때만 구분용 접두.
    # 단일이면 "downloading..."만 (제목 금지). 다중이면 "<제목> · downloading...".
    import os as _os

    title = _os.path.basename(filename) if filename else ""
    if title:
        try:
            ctx._last_title = title
        except Exception:  # noqa: BLE001, S110 — 기록 실패 무시
            logger.debug("noqa: BLE001, S110 — 기록 실패 무시", exc_info=True)
            pass
    tick_msg = _state_msg(ctx, "downloading...", title)
    # [E-2 발행 게이트] 1Hz + 동내용 억제 — ingestion(위)은 매 콜백 살린다.
    # [소용량] 5pct 이상 진행이면 0.1s 하한으로 조기 발행 — 작은 파일도
    # 바가 움직인다. 상한 10Hz라 렌더(dataChanged 1행) 부담 없음.
    now = time.monotonic()
    _last_t = getattr(ctx, "_last_tick_t", 0) or 0
    _dt = now - _last_t
    _dpct = abs(pct - float(getattr(ctx, "_last_tick_pct", 0.0) or 0.0))
    if _dt < _TICK_INTERVAL and not (_dpct >= 5.0 and _dt >= 0.1):
        return
    _sig = (tick_msg, round(pct, 1), speed_s)
    if _sig == getattr(ctx, "_last_tick_sig", None):
        return
    try:
        ctx._last_tick_t = now
        ctx._last_tick_sig = _sig
        ctx._last_tick_pct = pct
    except Exception:  # noqa: BLE001, S110 — 게이트 기록 실패 무시
        logger.debug("noqa: BLE001, S110 — 게이트 기록 실패 무시", exc_info=True)
        pass
    raw_log.raw("dl", "progress_tick", to_tui=False, is_progress=True)
    # [브랜드 1회] opener(분석카드·▪줄) 뒤의 후속줄은 블랭크.
    _tick = emit_dl(
        status="RUN",
        scope=platform_of_ctx(ctx),
        msg=tick_msg,
        speed=speed_s,
        pct=pct,
        bar_frac=min(pct / 100.0, 1.0),
        is_status=True,
    )
    _tick.is_continuation = True
    # [TaskCard] hook 구조 제목 — 제목 없는 태스크 카드 1행이 여기서 채워진다.
    # info_dict.title 원문, 파싱 없음. 없으면 빈 채로 둔다.
    try:
        _info_title = str(((d.get("info_dict") or {}).get("title") or "")).strip()
    except Exception:  # noqa: BLE001 — 추출 실패 시 빈 제목
        _info_title = ""
    if _info_title:
        _tick.title = _info_title
    raw_log.raw(
        "dl",
        _tick,
        to_tui=True,
        # [P3-10 결함 A] component_id가 있어야 TUI가 제자리 갱신한다.
        # [슬롯 세대] 고정 ID가 아니라 ctx 세대의 ID — 새 배치가 옛 바를
        # 낚아채지 못한다 (실측: 4번째가 3번째 바를 덮음).
        component_id=dl_slot(ctx),
        is_progress=True,
    )


def log_success_info(ctx, file_path, is_intermediate=False):
    """개별 파일 수급 완료 — 용량 포함 한 줄.

    [R1] 조각 은닉은 호출부가 명시한다 (`_download_vod`의 병합 결정).
    파일명 정규식 역추론 폐지 — `.f1080.` 포함 제목이 최종물이어도
    통과한다.
    """
    size = 0
    if file_path and os.path.exists(file_path):
        size = os.path.getsize(file_path)
    # [채널명 포함] DL 완료 Msg에 채널명 추가
    channel = platform_of_ctx(ctx)
    fname = os.path.basename(file_path) if file_path else "done"
    msg = f"{fname} ({format_bytes(size)})" if file_path else "done"
    evt = emit_event("DL", "OK", channel, msg)
    # [B2] 클릭 원자 참조 — 파일줄 클릭은 부분일치 없이 경로 직접 조회.
    if file_path:
        evt.media_ref = str(file_path)
    # [P6] 개별 제목줄 F12로 — TUI는 배치 결과 1줄이 맡는다.
    # 클릭-열기는 결과 슬롯 최신 파일이 잇는다 (media_ref 전달).
    raw_log.raw(
        "dl",
        evt,
        to_tui=False,
    )


def emit_member_done(ctx, url: str) -> None:
    """멤버 1건 완료 — 배치 생방송 진전용 (성공 경로 전용).

    배치 워커는 끝까지 가야 멤버 FINISHED가 찍혀 카드가 [1/N]에
    고착됐다 (실측: 2건 완료에도 2% 정지). 항목 성공 직후 멤버
    슬롯으로 DONE을 내면 TUI가 조용히 FINISHED로 흡수한다.
    멤버 귀속 불가(epoch 폴백)는 finalizer가 맡으므로 조용히 패스.
    """
    try:
        _slot = dl_slot(ctx)
    except Exception:  # noqa: BLE001 — 슬롯 실패 시 생략
        return
    if not _slot.startswith("dl_task_"):
        return
    try:
        from minint.foundation.site_detector import _dl_platform

        _ev = emit_event("DL", "DONE", _dl_platform(url), "done")
    except Exception:  # noqa: BLE001 — 발행 실패 시 생략
        return
    try:
        _path = (getattr(ctx, "_pp_last_file", None)
                 or getattr(ctx, "_last_finished_path", None))
        if _path:
            _ev.media_ref = str(_path)
    except Exception:  # noqa: BLE001, S110 — 참조 실패 무시
        logger.debug("noqa: BLE001, S110 — 참조 실패 무시", exc_info=True)
        pass
    try:
        raw_log.raw("dl", _ev, to_tui=True, component_id=_slot,
                    is_progress=False)
    except Exception:  # noqa: BLE001, S110 — 발행 실패 무시
        logger.debug("noqa: BLE001, S110 — 발행 실패 무시", exc_info=True)
        pass


### [v3.8.0] yt-dlp 분리 포맷 스트림 조각 은닉 — 호출부 명시 (R1)
# 파일명 정규식(`\.f\d+\.`) 폐지. yt-dlp 2026.8.19 본체 근거:
# - `process_info`의 requested_formats 분기가 조각명에 `.f<id>`를 박으므로
#   (YoutubeDL.py), 파일명 읽기는 렌더 결과 역추론이다.
# - PP 후크(`postprocessor/common.py run_wrapper` → `run_all_pps`)는
#   결합 info(최종 경로)로만 발화한다 — 조각 경로가 올 수 없어 검사는
#   죽은 코드 + `.f1080.` 포함 제목 오은닉 위험만 남긴다.
# 그래서 은닉 판정은 병합 결정 지점(`_download_vod` → `_merge_expected`)과
# `log_success_info(is_intermediate=)` 명시 인자만 담당한다.
_PP_FINAL_STATUS = "finished"


def pp_hook(ctx, d):
    """yt-dlp postprocessor 훅 — 병합/후처리 완료 시 최종 결과물 1줄만 발행.

    MergeVideo 등 후처리 finished 시 info_dict.filename이 최종 산출물이다.
    중복 방지: 이미 발행한 경로는 재발행하지 않는다 (ctx._pp_last_file).
    [R1] 파일명 검사를 하지 않는다 — PP 후크는 결합 info로만 오므로
    조각 선별이 필요 없고, `.f1080.` 포함 최종물을 오은닉하던 구 정규식을
    삭제한다.
    """
    # [PP 게이트] 거부된 파일은 stash(클릭 참조)도 F12줄도 없다.
    if is_canceled(ctx):
        return
    if not isinstance(d, dict) or d.get("status") != _PP_FINAL_STATUS:
        return
    info = d.get("info_dict") or {}
    final = info.get("filepath") or info.get("_filename") or ""
    if not final:
        return
    if getattr(ctx, "_pp_last_file", None) == final:
        return
    ctx._pp_last_file = final
    size = os.path.getsize(final) if os.path.exists(final) else 0
    # [결과 1줄 계약] 최종 산출물 줄은 _emit_vod_success가 단독 발행한다.
    # 여기는 F12 기록 + 크기 stash만. TUI에 두 줄(파일줄+제목줄)이 나오던 중복 제거.
    try:
        ctx._pp_final_size = size
    except Exception:  # noqa: BLE001, S110 — 구 ctx 호환
        logger.debug("noqa: BLE001, S110 — 구 ctx 호환", exc_info=True)
        pass
    raw_log.raw(
        "dl",
        emit_dl(
            status="OK",
            scope=platform_of_ctx(ctx),
            msg=f"{os.path.basename(final)} ({format_bytes(size)})",
        ),
        to_tui=False,
    )


# ── 헤더 ───────────────────────────────────────────────────────────────────


def _title_of(info):
    return str(info.get("title") or info.get("videoTitle") or "video")


def emit_chzzk_header(ctx, ch_info, fmt):
    """치지직(클립/VOD) 헤더 — 컬럼 포맷 통일.

    [브랜드 1회 / Clean 2-Line] 메인 TUI에는 분석 카드가 이미 제목·메타데이터를
    단독 소유하므로, 다운로드 시작 시 메타를 재출력하지 않는다 (to_tui=False).
    F12와 영구 로그에만 상세 스펙을 기록한다.
    """
    title = ch_info.get("videoTitle") or ch_info.get("title") or "untitled"
    fmt_desc = cli_format_desc(fmt) if fmt else ""
    msg = f"chzzk - {title}"
    if fmt_desc:
        msg += f" ({fmt_desc})"
    raw_log.raw("dl", emit_event("DL", "RUN", "CHZZK", msg), to_tui=False)
    ctx._meta_logged = True


def emit_live_final_stats(ctx, total_bytes, start_time):
    """라이브 종료 통계 — F12로만. TUI는 카드 FINISHED가 말한다."""
    dur = (time.monotonic() - start_time) if start_time else 0.0
    rate = (total_bytes / dur) if dur > 0 else 0.0
    raw_log.raw(
        "dl",
        emit_dl(
            status="DONE",
            scope=platform_of_ctx(ctx),
            speed=format_speed(rate),
            pct=100,
            bar_frac=1.0,
            stage="LIVE",
            msg=f"live done ({format_bytes(total_bytes)})",
        ),
        to_tui=False,
    )
    ctx.live_partially_saved = False
