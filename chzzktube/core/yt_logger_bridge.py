### yt_logger_bridge.py - yt-dlp 로거 어댑터 (Analyze/Download 공용)
"""yt-dlp logger 콜백을 raw_log 버스로 연결하는 공용 어댑터.

- ANSI 제거는 utils.clean_ansi()만 사용한다.
- \r progress tick은 한 청크로 조립해 최신 meaningful tick만 발행한다.
- 일반 info/warning/error는 원문을 F12/history에 보존한다.
"""
import os
import re
import threading
import time

from chzzktube.core.utils import clean_ansi

_PROGRESS_RE = re.compile(r"^\s*\[download\].*?(\d+(?:\.\d+)?)%(?:\s|$)")
# [P3-10] **완료(100%)는 진행이 아니다** — 마감이 히스토리로 남아야 한다.
# 종료 라인을 진행으로 오인하면 ① 완료 순간 F12에서 사라지고
# ② TUI 게이지가 100%로 굳어버린다(사용자 지적 3: FAIL인데 100% 바가 나감).
# [Bug 2 수리] HLS 프래그먼트 진행(100.0% of ~ ... (frag N/M))은 완료가 아니다.
# 'frag' 패턴이 있는 라인은 제외하기 위해 negative lookahead 사용.
_DONE_RE = re.compile(r"^\s*\[download\]\s+100(?:\.0)?%\s+of\s+(?!.*\(frag\s)")
_MERGE_TEXT = "Merging formats into"
_ALREADY_DOWNLOADED = "has already been downloaded"

# [P3-10] 진행 하트비트의 소유자 ID — **단일 출처**.
# [왜 상수로 모으는가] yt-dlp은 같은 파일에 대해 로거(`[download] 42% ...`)
# 와 progress_hooks(dict) **양쪽**으로 진행을 낸다. 두 경로가 서로 다른
# component_id를 쓰면 TUI에 진행 줄이 **2줄** 생겨 제자리 갱신이 깨진다.
# 한 ID를 공유해야 "한 파일 = 한 줄"이 성립한다.
# [참고] infra에 두지 않는다. 이 값은 TUI 렌더 계약의 일부이고 infra 계층을
# ui 계약에 묶으면 의존 방향이 뒤집힌다. `progress_emitter`가 여기를 임포트한다.
PROGRESS_COMPONENT_ID = "dl_progress"


class YtLoggerBridge:
    """yt-dlp logger → raw_log bus adapter."""

    _MAX_CARRIAGE_CHARS = 4096

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._carriage_buffer = ""
        self._last_progress = None
        self._last_progress_at = 0.0

    @staticmethod
    def _is_progress(msg: str) -> bool:
        """진행 틱인가 — **완료(100%)는 제외**한다 (P3-10).

        [왜 제외하는가]
        100%는 "끝났다"는 **이벤트**다. 진행 틱으로 취급하면:
          - TUI: 게이지가 100%로 굳는다 (FAIL인데 100% 바가 보이는 결함)
          - F12: 완료 사실이 사라진다
        마감을 히스토리로 남겨야 다음 라인이 그 위에 쌓인다.
        """
        if _DONE_RE.match(msg):
            return False
        return bool(_PROGRESS_RE.match(msg))

    def _emit_progress(self, msg: str) -> None:
        now = time.monotonic()
        with self._lock:
            # yt-dlp progress callbacks are often far faster than 2 Hz.
            if self._last_progress is not None and now - self._last_progress_at < 0.5:
                return
            self._last_progress = msg
            self._last_progress_at = now
        from chzzktube.core import raw_log
        from chzzktube.core.log_event import LogEvent
        raw_log.raw(
            "ytdlp",
            LogEvent(
                stage="DL",
                status="RUN",
                scope="YTDL",
                msg=msg,
                is_status=True,
                # [P3-10] 진행 틱은 **F12에 남기지 않는다.**
                # `raw_log._dispatch`는 `is_progress`를 보고 `to_f12`을 끈다
                # (HANDOVER:940 — "F12는 CLI/Network 원문 창고"). 그런데 여기는
                # `is_status`만 세웠고 `is_progress`를 세우지 않아, 필터가
                # 동작하지 않고 매 0.5초마다 F12에 append됐다.
                # 실측: 30초간 진행 ~600줄이 F12를 범람시켰다.
                is_progress=True,
            ),
            to_tui=True,
            # [P3-10 결함 A] **`is_progress`만으로는 제자리 갱신이 안 된다.**
            # `log_console.append`의 갱신 분기는 `component_id and is_progress`
            # 이다. component_id 없이 보내면 `is_status=True`의 덮어쓰기 경로만
            # 타는데, 그 사이에 다른 로그(MERG/OK)가 끼면 `last_log_was_status`
            # 가 False가 되어 진행 틱이 **새 줄로 append된다.** 실기동 캡처:
            #     [03:03:29] DL RUN YTDL [download] 0.0% of 3.35MiB ... ← 히스토리에 박힘
            # `progress_emitter`의 progress_hooks 틱과 **같은 ID**를 써야
            # 두 경로가 하나의 줄을 공유한다(둘 다 같은 파일을 본다).
            component_id=PROGRESS_COMPONENT_ID,
        )

    def _emit_non_progress(self, clean_msg: str, level: str) -> None:
        from chzzktube.core import raw_log
        from chzzktube.core.log_event import LogEvent
        status = {
            "warning": "WARN",
            "error": "FAIL",
            "info": "OK",
            "debug": "OK",
        }.get(level, "OK")
        raw_log.raw(
            "ytdlp",
            LogEvent(
                stage="DL",
                status=status,
                scope="YTDL",
                msg=clean_msg,
                is_error=level == "error",
            ),
        )
        if _MERGE_TEXT in clean_msg:
            raw_log.raw(
                "dl",
                LogEvent(stage="MERG", status="RUN", scope="FFMP", msg="merging"),
                to_tui=True,
            )
        if _ALREADY_DOWNLOADED in clean_msg:
            fname = (
                clean_msg.replace("[download]", "")
                .replace(_ALREADY_DOWNLOADED, "")
                .strip()
            )
            raw_log.raw(
                "dl",
                LogEvent(
                    stage="DL",
                    status="OK",
                    scope="YTDL",
                    msg=f"skip - exists ({os.path.basename(fname)})",
                ),
                to_tui=True,
            )

    def _flush_carriage(self, msg: str, level: str) -> None:
        clean_msg = clean_ansi(msg)
        if not clean_msg:
            return

        # warning/error는 progress buffer에 갇히지 않고 즉시 보존한다.
        if level in {"warning", "error"}:
            clean_msg = clean_msg.replace("\r", " ").replace("\n", " ").strip()
            if clean_msg:
                self._emit_non_progress(clean_msg, level)
            return

        with self._lock:
            parts = clean_msg.replace("\n", "\r").split("\r")
            if len(parts) > 1:
                # 같은 콜백 안 \r 반복 = 같은 줄 덮어쓰기 스냅샷 → 마지막이 최신.
                candidate = parts[-1] or (parts[-2] if len(parts) > 1 else "")
                if clean_msg.endswith("\r"):
                    # 줄이 아직 진행 중 → 다음 청크와 연결하기 위해 이월 보류.
                    self._carriage_buffer = candidate[-self._MAX_CARRIAGE_CHARS:]
                    return
                self._carriage_buffer = ""
                clean_msg = candidate
            elif self._carriage_buffer:
                # \r 없는 청크 = 직전 이월 조각의 이어짐 → 합쳐 한 줄로 재구성.
                clean_msg = (
                    self._carriage_buffer + parts[-1]
                )[-self._MAX_CARRIAGE_CHARS:]
                self._carriage_buffer = ""
            else:
                clean_msg = parts[-1]

        clean_msg = clean_msg.strip()
        if not clean_msg:
            return
        if self._is_progress(clean_msg):
            self._emit_progress(clean_msg)
            return
        self._emit_non_progress(clean_msg, level)

    def debug(self, msg):
        self._flush_carriage(msg, "debug")

    def info(self, msg):
        self._flush_carriage(msg, "info")

    def warning(self, msg):
        self._flush_carriage(msg, "warning")

    def error(self, msg):
        self._flush_carriage(msg, "error")
