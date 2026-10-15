### error_log_handler.py - 오류 분류 단일 진실 (v3.13.0)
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
    # [사적 시스템 목록 — 앱 책임 차단] 단독 폴백 없이 거부한다.
    # 액션 없음 → summary가 값 그대로 (F12 원문 없음).
    LIKED_LIST = '"Liked videos" are not supported'
    WATCH_LATER = '"Watch later" are not supported'
    # [사적·비정상 플리 — yt-dlp 책임] 원문은 detail로 F12에 보존된다.
    PRIVATE_PLAYLIST = "private/unknown playlist"

    # 의존성(DEPS)
    BINARY_INCOMPATIBLE = "binary incompatible"
    CHECKSUM_MISMATCH = "checksum mismatch"
    MISSING = "missing"
    # [A7] 아카이브 손상 — 결손(없음)과 원인이 다르다(깨짐, 재수급으로 복구).
    CORRUPT = "corrupt"
    SETUP_FAILED = "setup failed"
    BUILD_FAILED = "build failed"
    # [v3.13.0 P3-6] 실행 검증이 시간 초과된 경우 — "설치 실패"와 원인이
    # 다르다(바이너리가 구동되는 데 15초를 넘긴 것). TUI 원인어도 달라야 한다.
    VERIFICATION_TIMEOUT = "verification timeout"

    # 다운로드(DL)
    DOWNLOAD_FAILED = "download failed"
    PORT_CONFLICT = "port conflict"
    PERMISSION_DENIED = "permission denied"
    # [R5] 터미널(되돌릴 수 없음) — 재시도해도 바뀌지 않는다.
    UNAVAILABLE = "unavailable"
    # [T-14] 비공개 단독 코드 — UNAVAILABLE에서 분리. 삭제와 달리 부활 가능이라
    # 표시([PRIVATE])와 장래 부활 재시도가 갈린다. 터미널 취급은 동일 (재시도 제외).
    PRIVATE_VIDEO = "private video"

    ABORTED = "aborted"
    UNKNOWN = "unknown error"


# ── TUI 표기: 분류코드 → '<원인> (<액션>)' ────────────────────────────
# [사용자 지정] "오류 로깅 때 TUI msg는 설명은 간략하게. F12에 원문 보존."
#             원문은 F12에 남으므로 TUI는 **무엇을 하고 무엇을 할지**만 말한다.
_TUI_ACTION: dict[ErrorCode, str] = {
    ErrorCode.NOT_FOUND: "check URL (F12)",
    ErrorCode.BOT_CHECK: "retry shortly (F12)",
    ErrorCode.AGE_RESTRICTED: "set up account cookies",
    ErrorCode.AUTH_EXPIRED: "set up account cookies",
    ErrorCode.BROADCAST_ENDED: "wait for next broadcast",
    ErrorCode.NO_FORMATS: "check availability (F12)",
    ErrorCode.INVALID_URL: "fix URL format",
    ErrorCode.PRIVATE_PLAYLIST: "set up account cookies",
    # [사적 목록 차단] 액션 없음이 설계다 — 값 자체가 완결된 안내문이라
    # summary()가 값을 그대로 낸다. 빈 문자열로 명시 등록한다.
    ErrorCode.LIKED_LIST: "",
    ErrorCode.WATCH_LATER: "",
    ErrorCode.NETWORK: "retry (F12)",
    ErrorCode.ANALYSIS_FAILED: "check logs (F12)",
    ErrorCode.BINARY_INCOMPATIBLE: "retry mirror (1/3)",
    ErrorCode.CHECKSUM_MISMATCH: "retry mirror (1/3)",
    # [Task 19 교정] 종전엔 "check network (F12)"였다. 결손 파일에
    # 네트워크는 관계없다 — 사용자가 네트워크를 점검해도 아무것도
    # 바뀌지 않는다. 액션은 **사용자가 실제로 할 수 있는 것**이어야 한다.
    ErrorCode.MISSING: "check logs (F12)",
    # [A7] 손상은 재수급으로 복구된다 — 미러 재시도가 실제 액션이다.
    ErrorCode.CORRUPT: "retry mirror (1/3)",
    ErrorCode.SETUP_FAILED: "check logs (F12)",
    ErrorCode.BUILD_FAILED: "check logs (F12)",
    ErrorCode.VERIFICATION_TIMEOUT: "retry mirror (1/3)",
    ErrorCode.DOWNLOAD_FAILED: "retry (F12)",
    # [R5] 터미널 — 사용자가 바꿀 수 없으므로 F12 근거만 안내한다.
    ErrorCode.UNAVAILABLE: "check logs (F12)",
    ErrorCode.PRIVATE_VIDEO: "check logs (F12)",
    ErrorCode.PORT_CONFLICT: "close port or retry",
    ErrorCode.PERMISSION_DENIED: "check folder permissions",
    ErrorCode.ABORTED: "",
    ErrorCode.UNKNOWN: "check logs (F12)",
}

# TUI msg 상한 (컬럼 폭 보호). 초과 시 '…' 절단.
_TUI_MAX_LEN = 55


# [안내 전용 — 카드 없음] 재시도 버튼이 무의미한 입력·상태 오류.
# on_analyze_error가 FAILED 카드를 씨드하지 않고 TUI 1줄만 낸다.
# (LL/WL 차단·사적 플리·없는 주소·지원 불가·미분류 분석 실패)
GUIDANCE_ONLY_CODES = frozenset({
    ErrorCode.LIKED_LIST,
    ErrorCode.WATCH_LATER,
    ErrorCode.PRIVATE_PLAYLIST,
    ErrorCode.NOT_FOUND,
    ErrorCode.INVALID_URL,
    ErrorCode.ANALYSIS_FAILED,
    ErrorCode.AGE_RESTRICTED,
    ErrorCode.AUTH_EXPIRED,
    ErrorCode.UNAVAILABLE,
    ErrorCode.PRIVATE_VIDEO,
    ErrorCode.BROADCAST_ENDED,
    ErrorCode.UNKNOWN,
})


# ── 봇블록 마커 단일 출처 (B4 — C-F1/C-F5 중복 해소) ──────────────
# analyzer `_is_bot_block` 5문구와 DL `_RETRYABLE_BOT_MARKERS`가 같은 문구를
# 두 파일에 하드코딩해 한쪽만 갱신되면 엇갈렸다. 판정은 이 함수 1곳이 소유한다.
_BOT_BLOCK_MARKERS = (
    "the page needs to be reloaded",
    "n challenge solving failed",
    "challenge solving failed",
    "no video formats found",
    "requested format is not available",
)


def classify_bot_block(ex: BaseException | str) -> bool:
    """봇블록 여부 — 문자열을 보는 유일한 지점 (B4)."""
    s = str(ex).lower()
    return any(m in s for m in _BOT_BLOCK_MARKERS)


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
        """TUI용 1줄 요약 — '<원인> (<액션>)'."""
        action = _TUI_ACTION.get(self.code, "")
        msg = f"{self.code.value} ({action})" if action else str(self.code.value)
        return msg[:_TUI_MAX_LEN]

    def precard_summary(self, retrying: bool = False) -> str:
        """카드 스폰 전 bare줄 — '<상태>: <원인> - <팁>' 3박자 (카드 L2와 동형).

        재시도 중이면 주황 슬롯용 RETRYING, 유저 인계면 빨강 ERROR.
        """
        status = "ANALYSIS RETRYING" if retrying else "ANALYSIS ERROR"
        tip = ("starting pot server..." if retrying
               else (_TUI_ACTION.get(self.code, "") or "check logs (F12)"))
        return f"{status}: {self.code.value} - {tip}"[:_TUI_MAX_LEN]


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
        "http error 403",
    )),
    # [사적·비정상 플리 — yt-dlp 원문 판정] 쿠키 안내+팝업은 AUTH 계열과
    # 공유한다. NOT_FOUND보다 앞에 둔다 ("playlist does not exist"가
    # "not found"와 겹치지 않게 구체적인 것을 먼저).
    (ErrorCode.PRIVATE_PLAYLIST, (
        "this playlist is private",
        "playlist is private",
        "private playlist",
        "playlist does not exist",
        "playlist unavailable",
    )),
    # [R5] 터미널 — 되돌릴 수 없는 요청. 재시도 판정에서 제외한다.
    # [T-14] 비공개 먼저 — "private video unavailable"이 양쪽에 걸리므로
    # 구체적인 쪽을 앞에 둔다 (§12-48 순서 원칙).
    (ErrorCode.PRIVATE_VIDEO, (
        "private video",
        "this video is private",
    )),
    (ErrorCode.UNAVAILABLE, (
        "video unavailable",
        "this video is not available",
        "has been removed",
        "account has been terminated",
        "copyright",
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
        "http error 400",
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
    # [순서 규칙 — 실측으로 교정] 위 `VERIFICATION_TIMEOUT`은 `NETWORK`보다
    # **앞에** 있어야 한다. `_RULES`는 먼저 매칭된 것이 이기는데, NETWORK에
    # "timeout"이 들어 있어 뒤에 두면 "verification timeout"이 "network error"로
    # 잡혀 원인이 사라진다(테스트가 잡았다). 네트워크 지연은 URL 단계에서
    # 생기고, 이건 **설치는 끝났는데 구동 검증이** 늦은 것이라 원인이 다르다.
    (ErrorCode.VERIFICATION_TIMEOUT, (
        "verification timeout",
        "verifying .. timed out",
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
    (ErrorCode.CHECKSUM_MISMATCH, (
        "checksum mismatch",
        "hash mismatch",
        "sha256 mismatch",
    )),
    # [v3.13.0 P3-6] DEPS 실패 규칙 추가 — 종전엔 DEPS 발행자가
    # log_error를 우회해 원문 예외 문자열을 TUI에 그대로 실었다.
    # 실측: "install failed: FileNotFoundError: required file missing
    # ([Errno 2] No such file or directory: '…/downloads/node')"가
    # TUI를 3배 넘게 넘쳤다. 아래 매칭이 원문에서 **판정에 필요한
    # 부분만** 뽑고, detail(F12)에는 원문 전체를 남긴다.
    (ErrorCode.SETUP_FAILED, (
        "setup failed",
        "install failed",
        "provisioning error",
        "no runnable",
        "all mirrors exhausted",
    )),
    (ErrorCode.BUILD_FAILED, (
        "build failed",
        "npm ci failed",
        "tsc failed",
    )),
    (ErrorCode.MISSING, (
        # [무결성 결손 — Task 19, 실측 2026-10-10]
        # verify가 **실행은 성공했는데** 패키지가 불완전할 때 낸다. 원문:
        # "integrity check failed (missing: server/build/main.js)"
        # 종전엔 이 문구가 어떤 규칙에도 걸리지 않아 호출부의 fallback이
        # 임의로 골랐고, 그 결과 TUI에 "verification timeout"이 떴다 —
        # 실제 원인은 결손 파일이었다. 판정표가 이 사실을 모르면 fallback이
        # **임의로 정한 말**이 TUI에 그대로 노출된다(원칙 4).
        "integrity check failed",
        "missing members",
        "filenotfounderror",
        "no such file",
        "required file missing",
        "not installed",
        "node missing",
    )),
    (ErrorCode.BINARY_INCOMPATIBLE, (
        "binary incompatible",
    )),
    # [A7 — T19 후속] 아카이브 손상 규칙. 실측 문구: "BadZipFile",
    # "truncated file", "CRC check failed", "Unexpected end of archive".
    # 결손(MISSING)과 순서 무관 — 마커가 겹치지 않는다.
    (ErrorCode.CORRUPT, (
        "corrupt",
        "truncated",
        "badzip",
        "bad zip",
        "crc check failed",
        "crc error",
        "unexpected end of",
        "unexpected eof",
    )),
    (ErrorCode.PERMISSION_DENIED, (
        "permission denied",
        "errno 13",
        "filelocked",
        "file in use",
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


def summarize(raw: str, *, fallback: ErrorCode = ErrorCode.ANALYSIS_FAILED) -> str:
    """원문 → TUI 1줄. **발행 지점에서만** 쓴다.

    [fallback — v3.13.0 P3-6]
    호출부 계층마다 "판정 못 하면 뭐로 볼 것인가"가 다르다:
      - ANAL 워커: ANALYSIS_FAILED가 자연스럽다
      - DEPS 워커: SETUP_FAILED가 자연스럽다
    종전엔 fallback을 고를 수 없어 **분석 계층의 기본값이 DEPS에도 적용**
    됐다. 그래서 DEPS 실패가 "analysis failed"로 보일 수 있었다.
    호출부가 계층에 맞는 기본값을 넘긴다.
    """
    return classify(raw, fallback=fallback).summary()

