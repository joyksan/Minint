### log_error.py - 오류 분류 단일 진실 (v3.13.0)
"""오류 **분류(판정)** 만 담당한다 — SRP.

[왜 신설했나 — 실측 2026-09-28]
  TUI 오류 발행 지점 39건 중 표준 헬퍼를 거치지 않는 것이 22건(56%)이고,
  그 22건이 **전부 ui/main_window.py**였다. 인프라는 100% 헬퍼를 지킨다.
  근본 결함은 포맷이 아니라 **판정 방식**이었다:

    · error_occurred = Signal(str)   — 워커가 문자열로 실패를 알린다
    · _needs_pot_retry(err_msg)     — 뷰가 그 문자열을 읽어 행동을 정한다

  발행자가 문자로 의미를 표현하고 소비자가 다시 해석한다. 표기가 바뀌면
  판정이 조용히 깨진다. §12-48이 금지한 바로 그것이다.

[설계 — 발행구독]
  발행자(워커): 예외 → classify() → AnalysisError → 시그널로 **분류코드** 전달
  소비자(뷰)  : error.code 만 읽는다. 문자열을 파싱하지 않는다.
  원문(detail)은 F12에 보존하고, TUI에는 짧은 요약만 낸다.

[이 모듈의 책임 — 이것만]
  1. 분류코드 taxonomy (ErrorCode)
  2. 예외 원문 → 분류코드 매핑 (classify)
  3. 분류코드 → TUI 1줄 요약 (AnalysisError.summary)
  포맷·컬럼·버스·F12 저장은 이 모듈의 일이 아니다(log_emitter / raw_log).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum


class ErrorCode(str, Enum):
    """오류 분류코드 — **판정의 유일한 vocabulary**.

    [계약] 소비자는 `ErrorCode`로만 분기한다. 사람이 읽는 문자열로
    분기하지 않는다(§12-48). 새 코드는 여기에만 추가한다.
    """

    # 분석(ANAL)
    NOT_FOUND = "not found"
    BOT_CHECK = "bot check"
    AGE_RESTRICTED = "age restricted"
    AUTH_EXPIRED = "auth expired"
    BROADCAST_ENDED = "broadcast ended"
    NO_FORMATS = "no formats"
    INVALID_URL = "invalid url"
    NETWORK = "network error"
    ANALYSIS_FAILED = "analysis failed"

    # 의존성(DEPS)
    BINARY_INCOMPATIBLE = "binary incompatible"
    CHECKSUM_MISMATCH = "checksum mismatch"
    MISSING = "missing"
    SETUP_FAILED = "setup failed"
    BUILD_FAILED = "build failed"

    # 다운로드(DL)
    DOWNLOAD_FAILED = "download failed"
    PORT_CONFLICT = "port conflict"
    PERMISSION_DENIED = "permission denied"

    ABORTED = "aborted"
    UNKNOWN = "unknown error"


# ── TUI 표기: 분류코드 → '<원인> → <액션>' ────────────────────────────
# [사용자 지정] "오류 로깅 때 TUI msg는 설명은 간략하게. F12에 원문 보존."
#             원문은 F12에 남으므로 TUI는 **무엇을 하고 무엇을 할지**만 말한다.
_TUI_ACTION: dict[ErrorCode, str] = {
    ErrorCode.NOT_FOUND: "check URL (F12)",
    ErrorCode.BOT_CHECK: "retry with PO token (F12)",
    ErrorCode.AGE_RESTRICTED: "sign in (F12)",
    ErrorCode.AUTH_EXPIRED: "reconfigure cookies (F12)",
    ErrorCode.BROADCAST_ENDED: "wait for next broadcast",
    ErrorCode.NO_FORMATS: "check availability (F12)",
    ErrorCode.INVALID_URL: "fix URL format",
    ErrorCode.NETWORK: "retry (F12)",
    ErrorCode.ANALYSIS_FAILED: "check logs (F12)",
    ErrorCode.BINARY_INCOMPATIBLE: "retry mirror (1/3)",
    ErrorCode.CHECKSUM_MISMATCH: "retry mirror (1/3)",
    ErrorCode.MISSING: "check network (F12)",
    ErrorCode.SETUP_FAILED: "check logs (F12)",
    ErrorCode.BUILD_FAILED: "check logs (F12)",
    ErrorCode.DOWNLOAD_FAILED: "retry (F12)",
    ErrorCode.PORT_CONFLICT: "close port or retry",
    ErrorCode.PERMISSION_DENIED: "check folder permissions",
    ErrorCode.ABORTED: "",
    ErrorCode.UNKNOWN: "check logs (F12)",
}

# TUI msg 상한 (컬럼 폭 보호). 초과 시 '…' 절단.
_TUI_MAX_LEN = 55


@dataclass(frozen=True, slots=True)
class AnalysisError:
    """분류된 오류 사건 — **시그널이 실을 유일한 페이로드**.

    [왜 dataclass인가] 문자열 하나로 알면 소비자가 다시 파싱해야 하고
    (§12-48 위반) 표기가 바뀌면 판정이 깨진다. code와 detail을 **분리**하면
    소비자는 code만 보고, detail은 F12 보존용으로 남는다.
    """

    code: ErrorCode
    detail: str = ""          # 원문 (F12 전용, TUI 미노출)

    def summary(self) -> str:
        """TUI용 1줄 요약 — '<원인> → <액션>'."""
        action = _TUI_ACTION.get(self.code, "")
        msg = f"{self.code.value} → {action}" if action else str(self.code.value)
        return msg[:_TUI_MAX_LEN]


# ── 분류 규칙 ──────────────────────────────────────────────────────────
# [구조] (ErrorCode, 패턴) 목록. 순서대로 먼저 매칭된 것이 이긴다.
# [주의] 이 매핑은 **발행 시점에 예외를 보고** 만드는 것이지,
#        TUI에 이미 그려진 출력을 읽어 만들지 않는다(§12-48).
_RULES: tuple[tuple[ErrorCode, tuple[str, ...]], ...] = (
    # 봇 체크 — POT 재시도 대상. 가장 먼저 판정한다(원문이 가장 길다).
    (ErrorCode.BOT_CHECK, (
        "sign in to confirm you're not a bot",
        "confirm you're not a bot",
        "not a bot",
        "po token",
        "challenge solving failed",
        "the page needs to be reloaded",
        "failed to extract any player response",
    )),
    (ErrorCode.AGE_RESTRICTED, (
        "sign in to confirm your age",
        "age-restricted",
        "age-gated",
        "age restricted",
        "members-only",
        "subscriber only",
    )),
    (ErrorCode.AUTH_EXPIRED, (
        "chzzk cookie",
        "cookie expired",
        "cookie invalid",
    )),
    (ErrorCode.BROADCAST_ENDED, (
        "broadcast ended",
        "not downloadable",
    )),
    (ErrorCode.NOT_FOUND, (
        "http error 404",
        "not found",
    )),
    # [순서] NO_FORMATS를 NOT_FOUND보다 앞에 둔다.
    #   "Requested format is not available"은 "not available"이 NOT_FOUND의
    #   "not found"와 겹치지 않지만, 규칙 순서가 판정을 바꾸면 안 된다는
    #   §12-48 원칙에 따라 **구체적인 것을 앞에** 둔다.
    (ErrorCode.NO_FORMATS, (
        "no video formats found",
        "no formats found",
        "requested format is not available",
        "only images are available",
    )),
    (ErrorCode.INVALID_URL, (
        "invalid url",
        "unsupported url",
    )),
    (ErrorCode.NETWORK, (
        "timed out",
        "timeout",
        "connection reset",
        "connection aborted",
        "temporary failure in name resolution",
        "network is unreachable",
        "http error 5",
    )),
    (ErrorCode.BINARY_INCOMPATIBLE, (
        "binary incompatible",
    )),
    (ErrorCode.PERMISSION_DENIED, (
        "permission denied",
        "errno 13",
    )),
)

# yt-dlp 보일러플레이트 — TUI에 올릴 이유가 없다(§12-47 F12=원문 창고).
_BOILERPLATE = re.compile(
    r";\s*please report.*|;\s*filling out.*|\.\s*Use --list-formats.*",
    re.IGNORECASE | re.DOTALL,
)


def strip_boilerplate(text: str) -> str:
    """yt-dlp 오류 문구에서 보일러플레이트를 걷어낸다 (F12 보관용)."""
    return _BOILERPLATE.split(str(text or ""))[0].strip()


def classify(raw: str, *,
             fallback: ErrorCode = ErrorCode.ANALYSIS_FAILED) -> AnalysisError:
    """원문 예외 문자열 → 분류된 사건.

    [호출 시점] **예외를 잡은 발행자(워커)** 만 부른다. 소비자는 부르지 않는다.
    [반환] detail에는 F12에 남길 원문을 담는다(정리 후).

    >>> classify("ERROR: [youtube] X: HTTP Error 404: Not Found").code
    <ErrorCode.NOT_FOUND: 'not found'>
    """
    text = str(raw or "")
    low = text.lower()
    for code, markers in _RULES:
        if any(m in low for m in markers):
            return AnalysisError(code, strip_boilerplate(text))
    return AnalysisError(fallback, strip_boilerplate(text))


def summarize(raw: str) -> str:
    """원문 → TUI 1줄. **발행 지점에서만** 쓴다."""
    return classify(raw).summary()

