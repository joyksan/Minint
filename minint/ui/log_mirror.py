"""TUI/F12 미러 전담 모듈.

MainWindow는 이 모듈 함수에 (fake-self 호환) 바인딩으로 위임한다.
"""
from minint.foundation.diagnostics import log_emitter_service as log_emitter
from minint.foundation.diagnostics.log_event import LogEvent


def clear_concise_progress(self, component_id):
    """추적 중인 TUI 진행 슬롯을 제거한다 (성공 마감 후 잔류 금지).

    실패 마감은 남긴다 — 화면에 남은 빨강이 증거다. 성공 마감 줄은
    F12·파일에 전량 남고 TUI에서만 사라진다.
    """
    if not component_id:
        return False
    console = getattr(self, "console", None)
    clear = getattr(console, "clear_component", None)
    if not callable(clear):
        return False
    try:
        return bool(clear(component_id))
    except Exception:  # noqa: BLE001 — 제거 실패는 잔류로 (관측성 손실 금지)
        return False


def finalize_concise_progress(self, line, is_status, is_error, component_id):
    """component_id로 추적 중인 TUI 진행 라인을 마감 이벤트로 확정한다."""
    if not component_id:
        return False
    console = getattr(self, "console", None)
    progress_lines = getattr(console, "_progress_lines", None)
    buffer = getattr(console, "_buffer", None)
    if not isinstance(progress_lines, dict) or buffer is None:
        return False

    index = progress_lines.get(component_id)
    if not isinstance(index, int) or not (0 <= index < len(buffer)):
        progress_lines.pop(component_id, None)
        return False

    entry = dict(buffer[index])
    entry.update({
        "msg": line,
        "is_status": bool(is_status),
        "is_error": bool(is_error),
        "component_id": component_id,
        "is_progress": False,
    })
    buffer[index] = entry
    progress_lines.pop(component_id, None)
    reflow = getattr(console, "reflow", None)
    if callable(reflow):
        reflow()
    return True


def _is_retired_slot(self, component_id) -> bool:
    """은퇴 슬롯 판정 — dl/batch 슬롯만 epoch 비교, 모르면 통과(안전측).

    닫힌 batch ID는 과거 epoch다. 같은 batch 재시작은 epoch를 재사용하므로
    살아남고, 좀비 worker의 늦은 틱·결론만 버려진다 (R3 부활금지).
    """
    try:
        cid = str(component_id or "")
    except Exception:  # noqa: BLE001 — 판정 실패 시 통과
        return False
    if "#" in cid:
        base, _, suff = cid.rpartition("#")
    else:
        base, suff = cid, ""
    if base not in ("dl_progress", "batch-result"):
        return False
    try:
        ev_epoch = int(suff) if suff else 0
    except (TypeError, ValueError):
        return False
    try:
        cur = int(getattr(self, "_dl_epoch", 0) or 0)
    except Exception:  # noqa: BLE001 — 현 세대 모르면 통과
        return False
    return ev_epoch < cur


def render_concise(self, event, is_status=False, is_error=False):
    """문자열(화면용)과 판정 플래그(판정용)를 함께 전달한다 — 문자열 재파싱 금지."""
    if isinstance(event, LogEvent):
        # [verbatim 블록] 발행자가 조판을 끝낸 텍스트 — 헤더도 붙이지 않는다.
        verbatim = bool(getattr(event, "verbatim", False))
        # [슬롯 닫기] 줄 없이 슬롯만 제거 — 추적 중이 아니어도 stray 줄 없음.
        if bool(getattr(event, "close_slot", False)):
            component_id = getattr(event, "component_id", None)
            if component_id:
                clear_concise_progress(self, component_id)
            return
        line = event.msg if verbatim else log_emitter.format_log_line_for_event(event)
        no_wrap = True
        component_id = getattr(event, "component_id", None)
        is_progress = bool(getattr(event, "is_progress", False))
        # [판정 사실 전달] 이벤트가 살아 있는 유일한 지점이다. 여기서
        # 버리면 아래로는 문자열만 남아 플래그를 되읽을 수 없다.
        # [2026-10-09] tag — TUI 단일 컬럼 브랜드 역할. 이벤트 데이터(scope)에서
        # 직접 부여하고 렌더러는 매핑만 한다(§12-48). verbatim은 제외(조판 블록 보호).
        verdict = {
            "is_error": bool(event.is_error),
            "blocking": bool(getattr(event, "blocking", False)),
            "degraded": bool(getattr(event, "degraded", False)),
            "rebuild": bool(getattr(event, "rebuild", False)),
            "tag": None if verbatim else log_emitter.tag_role(event.scope),
        }
        # [B5/A10/A-F5] spans 정합 — TUI 텍스트는 spans 합으로.
        # B5형(spans 합 == msg): line 불변. A10형(msg+action): action 덧붙임.
        # A-F5형(spans 합 == line 전체): 그대로. F12/파일은 msg 기준.
        # 접미사 불일치면 spans를 버리고 중립 렌더로 폴백한다.
        spans = getattr(event, "spans", None)
        # [B2] 클릭 원자 참조 — 블록 userData로 운반한다.
        media_ref = getattr(event, "media_ref", None)
        if spans is not None and not verbatim:
            msg_text = event.msg or ""
            spans_text = "".join(t for t, _r in spans)
            # [2026-10-09] 헤더 spans 역할은 브랜드 태그로 — 중립 "value"가 아님.
            trole = (verdict or {}).get("tag") or "value"
            if spans_text and spans_text == line:
                spans = list(spans)
            elif msg_text and spans_text and line.endswith(msg_text):
                header = line[:len(line) - len(msg_text)]
                line = header + spans_text
                spans = [(header, trole)] + list(spans)
            else:
                spans = None
    else:
        line = str(event)
        no_wrap = False
        component_id = None
        is_progress = False
        verdict = None
        verbatim = False
        spans = None
    if len(line) > 4096:
        line = line[:4096] + "…"
    # [R3 부활금지] 은퇴한 batch 슬롯의 틱·결론은 TUI에 반영하지 않는다 —
    # 밑으로 새 줄을 붙이는 것도 금지. F12는 진행물을 원래 안 받는다.
    if _is_retired_slot(self, component_id):
        return
    # [큐 경계 백스톱] opener 렌더 시 구분 개행을 보증한다. 동기 separator가
    # 살아 있으면 멱등 스킵(마지막 항목 구분자), 죽었으면(비동기 사이 reflow)
    # 여기서 보충한다 — 정확히 1줄. F12/파일 경로는 이 함수를 안 탄다.
    if getattr(event, "new_queue", False):
        try:
            _sep = getattr(getattr(self, "console", None), "add_task_separator", None)
            if callable(_sep):
                _sep()
        except Exception:  # noqa: BLE001, S110 — 백스톱 실패 무시 (동기분 유지)
            pass
    if component_id and not is_progress:
        # [성공 마감은 제거, 실패 마감은 확정] 설치가 끝나면 슬롯은
        # 사라진다. 실패 줄은 화면에 남긴다 (증거). 추적 중이 아니면
        # 기존 경로로 폴백한다.
        if not is_error and clear_concise_progress(self, component_id):
            return
        if finalize_concise_progress(
            self, line, is_status, is_error, component_id
        ):
            return
    try:
        self.console.append(
            line, is_status, is_error, no_wrap=no_wrap,
            component_id=component_id, is_progress=is_progress,
            verdict=verdict, verbatim=verbatim, spans=spans,
            media_ref=media_ref,
        )
    except TypeError:
        self.console.append(line, is_status, is_error, no_wrap=no_wrap)


def mirror_event_full(self, event, is_status=False):
    # F12는 어휘 토큰을 전주한다 — 파일 로그와 동일 함수.
    if isinstance(event, LogEvent):
        body = event.msg if event.msg else ""
        detail = (getattr(event, "detail", "") or "").strip()

        prefix = log_emitter.f12_token(event)
        # 3 tag(20자) + 구분 공백(3자) = 23자 인덴트
        # mirror_full_log의 타임스탬프 공백(11자)과 결합 시 총 34자 인덴트를 구성.
        prefix_indent = " " * (len(prefix) + 3)

        body_lines = str(body).split("\n")
        lines = [body_lines[0]]
        for bl in body_lines[1:]:
            lines.append(f"{prefix_indent}{bl}")

        if detail and detail not in str(body):
            for dl in detail.split("\n"):
                lines.append(f"{prefix_indent}{dl}")

        line = "\n".join(lines)
        if line:
            line = f"{prefix}   {line}"
        else:
            line = prefix
        self._last_full_event = event
        component_id = getattr(event, "component_id", None)
        is_progress = bool(getattr(event, "is_progress", False))
    else:
        line = str(event)
        component_id = None
        is_progress = False
    f12_is_status = bool(is_status or is_progress)
    if f12_is_status:
        self._last_status_line = line
    try:
        mirror_full_log(self, line, f12_is_status, component_id=component_id,
                        stamped=False)
    except TypeError:
        mirror_full_log(self, line, f12_is_status)


def mirror_full_log(self, line, is_status=False, component_id: str | None = None,
                    stamped: bool | None = None):
    """F12 버퍼 적재 + 다이얼로그 제자리 갱신 — 진행 틱은 스냅샷 치환, 전량 보존은 history/ring 담당."""
    import time
    from collections import deque

    msg = str(line)
    if len(msg) > 4096:
        msg = msg[:4096] + "…"
    ts = time.strftime("%H:%M:%S")
    raw_lines = msg.split("\n")
    if raw_lines:
        first = raw_lines[0]
        # [B8/A-F7] 스탬프済 여부는 호출자가 플래그로 선언한다.
        # event 경로(mirror_event_full)는 미스탬프 확정이므로 False를 넘긴다.
        # None(직접 문자열 호출·레거시 대역)은 기존 판정으로 폴백한다.
        already = stamped if stamped is not None else (
            first.startswith("[") and len(first) >= 10 and first[9] == "]"
        )
        if already:
            stamped_lines = [first]
        else:
            stamped_lines = [f"[{ts}] {first}" if first else f"[{ts}]"]

        # 서브라인은 타임스탬프를 반복하지 않고 11자 공백으로 대체하여
        # mirror_event_full의 23자 인덴트와 결합 시 총 34자 공백을 완성 (3 tag 이후 시작)
        ts_indent = " " * 11
        for sub in raw_lines[1:]:
            stamped_lines.append(f"{ts_indent}{sub}")
        stamped = "\n".join(stamped_lines)
    else:
        stamped = f"[{ts}]"

    buf = getattr(self, "_full_log_buf", None)
    if buf is None:
        # 테스트 대역 등 버퍼 미보유 호출자: 다이얼로그 미러 경로로 폴백.
        _mirror_to_window_only(self, stamped, is_status, component_id, raw_msg=msg)
        return
    if not isinstance(buf, deque):
        buf = deque(buf, maxlen=4096)
        self._full_log_buf = buf

    # [F12 append-only] 창고는 덮어쓰지 않는다 — 상태줄 제자리 교체가
    # 찍힌 줄을 지웠다 (실측: analyzing...가 분석 카드 결과줄을 먹음).
    # Single-Line In-Place는 TUI concise 콘솔이 전담, 여기는 전량 적재한다.
    buf.append(stamped)

    win = getattr(self, "verbose_win", None)
    win_visible = win is not None and win.isVisible()
    if win_visible:
        self._full_log_win_n = len(buf)
        try:
            win.append(stamped, is_status, component_id)
        except (AttributeError, RuntimeError, TypeError):
            try:
                win.append(stamped, is_status)
            except (AttributeError, RuntimeError):
                pass
    # 버퍼 미보유 대역(_FakeMain 등) 호환: 기존 _mirror_full_log 오버라이드 경유.
    _mirror_compat = getattr(type(self), "_mirror_full_log", None)
    if buf is None and callable(_mirror_compat):
        pass  # 위 폴백에서 이미 처리


def _mirror_to_window_only(self, stamped, is_status, component_id, raw_msg: str | None = None):
    """버퍼 없이 다이얼로그 미러만 수행 (테스트 대역 호환).

    레거시 _FakeMain._mirror_full_log(line, is_status) 오버라이드가 있으면
    그것을 호출해 rendered 수집을 유지한다.

    [B8/A-F8] 스탬프 전 원문(raw_msg)이 있으면 그것을 넘긴다.
    없으면 기존 분할로 폴백한다 (호환 — 본문 `"] "` 포함 시 오절단 가능).
    """
    override = getattr(self, "_mirror_full_log", None)
    # 무한 재귀 방지: 바인딩된 메서드가 log_mirror.mirror_full_log 자체면 스킵.
    if callable(override) and getattr(override, "__func__", None) is not mirror_full_log:
        try:
            if raw_msg is not None:
                return override(raw_msg, is_status)
            return override(stamped.split("] ", 1)[-1] if "] " in stamped else stamped,
                            is_status)
        except TypeError:
            pass
    win = getattr(self, "verbose_win", None)
    if win is not None and win.isVisible():
        try:
            win.append(stamped, is_status, component_id)
        except (AttributeError, RuntimeError, TypeError):
            pass
