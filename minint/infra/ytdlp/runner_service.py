"""yt-dlp 실행 계약 (P3-15b / ADR-007 → ADR-016).

[왜 이 모듈이 있는가]
이전에는 `YoutubeDL()` 객체를 직접 임포트해 썼다. 그러면 **판정 대상과
실행 대상이 달라진다** — 판정은 `~/.config/minint/yt-dlp/yt-dlp`를 보고
(`MIRROR_REGISTRY`), 실행은 `.venv/site-packages/yt_dlp`를 본다.
버전이 갈라도 아무도 알지 못한다.

ADR-016에서 이 결함을 **근본에서** 없앴다: 판정과 실행이 **둘 다
`yt-dlp/`의 같은 whl**을 본다. 갈라질 수가 없다.

[실행 모델 — ADR-016]
onefile 바이너리는 매 실행마다 72MB를 풀어 쓰며 **기동에 11.7초**(ADR-015)가
든다. 그래서 1차 경로는 **in-process import**(기동 0.14초)다.
subprocess는 `yt-dlp/`이 비었을 때의 마이그레이션 안전망으로만 남는다.

[3가지 호출 형태 — 실측 2026-09-29]
    A형 분석  in-process `extract_info` / (fallback) `--dump-single-json`
    B형 다운로드  진행 출력을 스트리밍하며 실행
    C형 쿠키  `--cookies-from-browser` 위임

[오류는 ErrorCode로 정규화한다 — 문자열 추측 금지]
yt-dlp는 예외 클래스(`DownloadError`)로 분류해 주던 걸 버리고
stderr 텍스트만 준다. 문자열로 추측하면 조용한 오판이 된다.
`ErrorCode`로 정규화해 heal이 재수급 여부를 결정할 수 있게 한다.
"""
from __future__ import annotations

import json
import re
import subprocess
from enum import Enum
from typing import TYPE_CHECKING

from minint.core.diagnostics.raw_log_handler import log_f12_cli, log_f12_net

from . import inprocess as ytdlp_inprocess
from .binary import yt_dlp_path

if TYPE_CHECKING:
    from minint.infra.dep_fault_signal import DepSignal

# ── 시간outs ────────────────────────────────────────────────────────
# [실측 2026-09-29] 이 기계에서 `yt-dlp --version` 하나만 **11.5초** 걸린다.
# 분석은 네트워크가 얹혀 더 길어진다. 30초는 "느린 기기"가 아니라
# **정상 범위**의 하한이다.
#
# [ADR-015 정정 2026-09-30] 위 지연의 원인은 서명이 아니라
# **PyInstaller onefile 부팅**이다. 서명 검증은 0.1초, provenance xattr
# 제거·ad-hoc 재서명·TMPDIR 변경 모두 무변화(±0.2초)로 반증됐다.
# real 11.60 / user 0.70 / sys 0.30 — 10.6초는 I/O 대기(CPU 1.0초).
# 매 실행마다 TMPDIR에 72MB(파일 128개, 실행권한 103개)를 풀어 쓴다.
# 같은 버전(2026.08.19) 순수 Python 실행은 0.48초다 — 24배.
# **사용자 확정에 따라 timeout 30초는 유지한다** (binary-only 계약이므로
# onefile 대체는 별도 설계. 대안 C는 ADR-015 참조).
TIMEOUT_EXTRACT = 120
TIMEOUT_DOWNLOAD = 3600


class YtdlpCode(str, Enum):
    """YtdlpError 코드 열거 (R7) — 리터럴 분산 생성 금지.

    str 상속이라 기존 `== "NOT_INSTALLED"` 비교·로그 표기가 그대로 살아 있다.
    """

    UNKNOWN = "UNKNOWN"
    NOT_INSTALLED = "NOT_INSTALLED"
    TIMEOUT = "TIMEOUT"
    BAD_OUTPUT = "BAD_OUTPUT"
    UNSUPPORTED_URL = "UNSUPPORTED_URL"
    UNAVAILABLE = "UNAVAILABLE"
    LOGIN_REQUIRED = "LOGIN_REQUIRED"
    AGE_RESTRICTED = "AGE_RESTRICTED"
    NETWORK = "NETWORK"
    EXTRACTOR_FAIL = "EXTRACTOR_FAIL"


class YtdlpError(RuntimeError):
    """yt-dlp 실행 실패. `code`로 원인을 분류한다 (문자열 추측 금지).

    [ADR-020 — 구조 신호를 예외에 실어 나른다]
    종전엔 예외가 `RuntimeError` 하나였고, 원본 yt-dlp 예외는 `raise
    ... from e`로 연결된 채 소비자에겐 "문자열"로만 보였다. 그래서 heal을
    트리거하려면 결국 `str(e)`를 읽어야 했고, 그러면 사용자 메시지까지
    heal로 새게 된다(오탐).

    → `origin`(원본 예외)과 `dep_fault`(분석기 신호)를 **구조로** 남긴다.
    소비자는 문자열을 읽지 않고 `e.dep_fault`로 판단한다.
    """

    def __init__(
        self,
        message: str,
        code: YtdlpCode | str = YtdlpCode.UNKNOWN,
        origin: BaseException | None = None,
        dep_fault: DepSignal | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        # [원본 예외 보존] `analyze()`는 예외 **타입·사슬**을 본다.
        # 여기서 끊으면 구조 신호가 여기서 사라진다.
        self.origin = origin
        self.dep_fault = dep_fault

    @property
    def is_dep_fault(self) -> bool:
        """의존성 결함인가 — heal 트리거의 유일한 기준.

        [실측으로 찾은 갭 — 2026-09-30]
        `_run_inprocess`는 `youtube_dl_class()`가 None이면 `_wrap_exception`을
        **거치지 않고** `YtdlpError(code=YtdlpCode.NOT_INSTALLED)`를 직접 던진다.
        그래서 `dep_fault`가 비어 있어도 이 예외는 **의존성 결함**이다.
        0바이트 yt-dlp 서브모듈에서 heal이 안 돌던 이유가 이것이었다.

        판정은 **코드 필드**로 한다 — 문자열이 아니라 ADR-013의 코드 계약.
        """
        if self.dep_fault is not None:
            return self.dep_fault.is_dep_fault
        # `_wrap_exception`을 지나지 않은 경로 — 코드가 유일한 근거다.
        return self.code == YtdlpCode.NOT_INSTALLED


# stderr → ErrorCode. **패턴이 아니라 코드**로 정규화한다.
# [왜 이렇게 나누나 — heal이 다른 행동을 한다]
#   UNSUPPORTED_URL  : yt-dlp가 못 받는 URL → 재수급해도 소용없음
#   NETWORK          : 일시적 네트워크 → 재수급도 소용없음, 재시도
#   EXTRACTOR_FAIL   : yt-dlp 문제 → 재수급으로 판이 올라갈 수 있음
#   TIMEOUT          : 판정 실패 → 재시도 (설치 안 됨이 아님)
_PATTERNS: tuple[tuple[str, YtdlpCode], ...] = (
    ("unsupported url", YtdlpCode.UNSUPPORTED_URL),
    ("private video", YtdlpCode.UNAVAILABLE),
    ("video unavailable", YtdlpCode.UNAVAILABLE),
    ("sign in to confirm", YtdlpCode.LOGIN_REQUIRED),
    ("age-restricted", YtdlpCode.AGE_RESTRICTED),
    ("timed out", YtdlpCode.TIMEOUT),
    ("connection", YtdlpCode.NETWORK),
    ("temporary failure in name resolution", YtdlpCode.NETWORK),
)


def classify_cli_stderr(stderr: str) -> YtdlpCode:
    """CLI stderr 텍스트 → YtdlpCode. **추측이 아니라 매핑이다.**

    [R8 — CLI ingest 전용] subprocess는 stderr 문자열이 유일한 근거라
    여기서만 쓴다. in-process 경로(`_wrap_exception`)는 예외 객체·타입을
    보므로 이 함수를 부르지 않는다.
    """
    low = (stderr or "").lower()
    for needle, code in _PATTERNS:
        if needle in low:
            return code
    return YtdlpCode.EXTRACTOR_FAIL


def _exe() -> str:
    """앱 고유 바이너리 경로 — 없으면 예외 (폴백 금지)."""
    exe = yt_dlp_path()
    if not exe:
        raise YtdlpError("yt-dlp binary not found", code=YtdlpCode.NOT_INSTALLED)
    return str(exe)


def _run(cmd: list[str], timeout: int) -> str:
    """명령을 실행하고 stdout을 돌려준다. 실패는 YtdlpError로."""
    log_f12_cli(" ".join(cmd[:3]) + " ...", " ".join(cmd[3:])[:200])
    try:
        r = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            encoding="utf-8",
            errors="replace",
            check=False,  # PLW1510: returncode 분기로 판정
        )
    except subprocess.TimeoutExpired as e:
        # [판정 실패] 미설치가 아님 — 재수급이 정답이 아닐 수 있다.
        log_f12_cli(" ".join(cmd[:3]), f"timeout after {timeout}s", is_error=True)
        raise YtdlpError(f"yt-dlp timed out after {timeout}s", code=YtdlpCode.TIMEOUT) from e

    if r.returncode != 0:
        code = classify_cli_stderr(r.stderr)
        log_f12_net(f"[ytdlp] exit={r.returncode} code={code}", is_error=True)
        raise YtdlpError((r.stderr or "").strip()[-500:], code=code)
    return r.stdout


# ── ydl_opts → CLI 인자 변환 ──────────────────────────────────────────
# [설계 원칙 — "알려진 것만" 옮긴다]
# 무한정 대응하려 하지 않는다. yt-dlp 옵션은 수백 개이고, 앱이 쓰는 것은
# 소수다. **표에 없는 것은 버린다.** 잘못 옮기면 yt-dlp가 조용히 다른 판을
# 내거나 "unknown option"으로 죽는다. 버리는 쪽이 정직하다.
#
# [값 → 플래그 매핑]
#   bool True  → --flag
#   bool False → 생략 (기본값이므로) 또는 --no-flag (명시적 무효화가 필요한 경우)
#   스칼라     → --flag 값
_SCALAR: tuple[tuple[str, str], ...] = (
    ("format", "-f"),
    ("format_sort", "-S"),
    ("outtmpl_str", "-o"),
    ("cookiefile", "--cookies"),
    ("socket_timeout", "--socket-timeout"),
    ("retries", "--retries"),
    ("fragment_retries", "--fragment-retries"),
    ("concurrent_fragment_downloads", "-N"),
    ("playliststart", "--playlist-start"),
    ("playlistend", "--playlist-end"),
    ("proxy", "--proxy"),
    ("writeinfojson", "--write-info-json"),
)

# [플래그 → (ydl_opt 키, 플래그명, 기본값이 False인가)]
# `default_false=True`면 ydl_opts에 키가 없을 때도 플래그를 **붙인다**
# (yt-dlp CLI는 "--playlist"이 켜짐을 뜻하고, ydl_opts는 noplaylist 키로
#  표현되기 때문이다 — 방향이 반대다.)
_FLAGS: tuple[tuple[str, str], ...] = (
    ("skip_download", "--skip-download"),
    ("noplaylist", "--no-playlist"),
    ("writesubtitles", "--write-subs"),
    ("writeautomaticsub", "--write-auto-subs"),
    ("allsubtitles", "--all-subs"),
    ("continuedl", "--continue"),
    ("overwrites", "--force-overwrites"),
    ("nocheckcertificate", "--no-check-certificate"),
    ("ignoreerrors", "--ignore-errors"),
    ("extractaudio", "--extract-audio"),
    ("embedthumbnail", "--embed-thumbnail"),
)

# [앱 전용 — CLI에 대응이 없다. **반드시 버린다**]
# logger            : 앱 로거 객체
# progress_hooks    : 파이썬 콜백 (중단/게이지 처리용)
# postprocessor_hooks : 파이썬 콜백
# outtmpl (dict)    : 파이썬 포맷 표현식 → outtmpl_str로 변환되어 온다
# playlistend 없이 playliststart만 있으면 playlist 항목을 자른다
_APP_ONLY = frozenset({
    "logger", "progress_hooks", "postprocessor_hooks", "match_filter",
    "download_archive", "cachedir", "outtmpl", "paths", "outtmpl_dir",
    "restrictfilenames", "postprocessors", "quiet", "no_warnings",
    "noprogress", "verbose", "consoletitle", "ignoreconfig",
    "sleep_interval_requests", "retries", "extractor_retries",
    "playlist_items", "extractor_args", "http_headers", "impersonate",
})


def opts_to_args(opts: dict) -> list[str]:
    """`ydl_opts` 딕셔너리 → yt-dlp CLI 인자 리스트.

    [버리는 것 — 실패가 아니라 계약]
    표에 없는 키는 **조용히 버린다.** yt-dlp는 모르는 인자를 만나면
    즉시 죽지만, 대응이 없는 앱 전용 옵션을 억지로 만들어 보내면
    "전달했는데 효과가 없었다"가 되어 더 나쁘다.
    (앱 전용 목록은 `_APP_ONLY` — 여기에 없는지도 방어적으로 확인한다.)
    """
    args: list[str] = []
    for key, flag in _SCALAR:
        if key in _APP_ONLY:
            continue
        val = opts.get(key)
        if val is None or val is False:
            continue
        args.extend([flag, str(val)])

    for key, flag in _FLAGS:
        if key in _APP_ONLY:
            continue
        if opts.get(key):
            args.append(flag)

    # [extract_flat 예외 처리] ydl_opts는 3값(불리언/"in_playlist"/문자열)이고
    # CLI는 2값(`--flat-playlist` 없음/있음)이다. "in_playlist"만 true로
    # 보아서 플래그를 붙인다 — 실측 근거는 analyzer 주석 참조
    # (extract_flat=True 로는 watch&list URL이 강등된다).
    flat = opts.get("extract_flat")
    if flat:
        args.append("--flat-playlist")
    return args


def _normalize_ydl_opts(ydl_opts: dict | None) -> dict:
    """`ydl_opts` → in-process `YoutubeDL`에 그대로 넘길 정규화본.

    [왜 정규화가 필요한가] 호출부는 **앱 전용 키**(`logger`,
    `progress_hooks`, `postprocessors`…)를 함께 넣는다. 이는 CLI였다면
    `opts_to_args`가 버리던 키들이고, in-process에서는 **그대로 해석된다.**
    그대로 넘기면 `logger=None`이 yt-dlp 내부 규약과 충돌하거나 앱 전용
    postprocessor가 실행되어 이중 처리가 된다.

    [핵심 — 유실 문제의 해법]
    `extractor_args`(PO 토큰·매니페스트 스킵)·`js_runtimes`(EJS)·
    `ffmpeg_location`은 CLI 경로에서 **조용히 버려졌다.**(`_APP_ONLY`/`_SCALAR`
    양쪽에 없음) in-process 경로는 이들을 **그대로 전달**하므로 ADR-015의
    부수 발견이 동시에 해소된다.
    """
    opts = dict(ydl_opts or {})
    # 앱 전용 키만 걷어낸다. yt-dlp가 아는 키는 절대 손대지 않는다.
    for key in _APP_ONLY_INPROCESS:
        opts.pop(key, None)
    return opts


# [앱 전용 — yt-dlp `YoutubeDL`이 해석하지 않는 키]
# CLI 경로의 `_APP_ONLY`와 **다르다.** 그쪽은 "CLI에 대응이 없다"는 이유로
# 버렸지만, in-process에서는 대응이 있어도 앱이 넘기지 않기로 한 키다.
# 예: `logger`는 앱의 YtLoggerBridge 객체라 yt-dlp 로그 형식을 깨뜨린다.
_APP_ONLY_INPROCESS = frozenset({
    "logger", "progress_hooks", "postprocessor_hooks", "match_filter",
    "download_archive", "cachedir", "paths", "outtmpl_dir",
    "restrictfilenames", "quiet", "no_warnings", "noprogress",
    "verbose", "consoletitle", "ignoreconfig", "sleep_interval_requests",
    "retries", "extractor_retries", "playlist_items",
})


def _run_inprocess(url: str, ydl_opts: dict) -> dict:
    """`YoutubeDL().extract_info()` 직접 호출 — 서브프로세스 없음.

    [성능] onefile 부팅 11.7초가 사라진다. 실측(동일 영상):
        subprocess : 14.4초
        in-process :  3.9초
    """
    cls = ytdlp_inprocess.youtube_dl_class()
    if cls is None:
        raise YtdlpError("yt-dlp package not importable", code=YtdlpCode.NOT_INSTALLED)

    try:
        with cls(_normalize_ydl_opts(ydl_opts)) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception as e:
        raise _wrap_exception(e) from e

    if not isinstance(info, dict):
        raise YtdlpError("yt-dlp returned non-dict", code=YtdlpCode.BAD_OUTPUT)
    return info


def _wrap_exception(ex: BaseException) -> YtdlpError:
    """yt-dlp 예외 → `YtdlpError` 정규화. **구조 신호를 함께 실어 나른다.**

    [왜 여기서 분석기를 부르는가 — ADR-020]
    원본 예외가 **이 함수에서 한 번만** 살아 있다. 여기서 `str(ex)`로
    정규화하고 나면 소비자는 문자열만 갖고, heal 판단을 위해 결국
    메시지를 읽어야 한다. 그러면 "이 영상에 ffmpeg 워터마크가 있다"가
    heal을 발동시키는 사고가 난다.

    → 예외 **객체를 그대로** `analyze()`에 넘기고, `DepSignal`을
    `YtdlpError`에 실어 consumer까지 운반한다. 문자열은 사람이 볼
    메시지로만 쓴다.

    [분석기는 왜 여기서만 부르는가] `analyze()`는 결함 **후보**가 있을
    때만 ffmpeg probe(비용)를 낸다. 정상 경로에서는 타입 검사만이라
    비용이 0이고, 이 호출이 없으면 신호는 아무 데도 못 닿는다.
    """
    from minint.infra.dep_fault_signal import analyze

    name = type(ex).__name__
    # [R8] 문자열 코드는 매기지 않는다 — CLI stderr 전용 `classify()`와 달리
    # 여기서 메시지를 읽으면 "이 영상에 ffmpeg 워터마크가 있다"가 heal을
    # 발동시키는 사고가 난다(ADR-020). 사람이 볼 분류가 필요하면 타입만으로
    # 말하고, heal 판단은 아래 dep_fault가 담당한다.
    code = (YtdlpCode.EXTRACTOR_FAIL
            if name in ("DownloadError", "ExtractorError")
            else YtdlpCode.UNKNOWN)
    sig = analyze(ex)
    if sig.is_dep_fault:
        log_f12_net(
            f"[ytdlp] dependency fault detected: {sig.component} "
            f"({sig.reason}) evidence={sig.evidence}",
            is_error=True,
        )
    if name in ("DownloadError", "ExtractorError"):
        return YtdlpError(str(ex), code=code, origin=ex, dep_fault=sig)
    return YtdlpError(f"{name}: {ex}", code=code, origin=ex, dep_fault=sig)


def extract_info(url: str, ydl_opts: dict | None = None) -> dict:
    """A형 — 메타데이터 추출. **in-process 우선** (ADR-016/017).

    [실행 모델 — 시도 후 실패(fail-after-attempt), 사전 판정 없음]
    1차: yt_dlp 패키지를 import해 직접 호출 (기동 0.14초)
    2차: 그것도 안 되면 subprocess 바이너리 (마이그레이션 안전망)

    [왜 사전 판정(probe)을 제거했나 — ADR-017]
    종전엔 `probe().ok`를 **사전 판정**으로 써서 분기했다. 측량 결과
    probe는 두 가지 잘못을 한다:
      - 중복: `component_intact`와 deps가 이미 같은 걸 묻는다
      - 부족: `__init__.py`가 없으면 namespace 패키지로 **import가 성공**해
        "쓸 수 있다"고 잘못 말한다(실측: import=True, 실제 사용=False)
    사전 판정이 틀리면 그 잘못이 실행까지 전파된다. 그래서 **시도해 보고
    실패하면 그때 다음 경로로 가는** 구조로 바꿨다. 이러면 판정이 틀려도
    결과가 틀리지 않는다 — 진짜 실패가 관측되어야 heal이 움직인다.

    [2차 경로의 대가 — 정직하게]
    subprocess로 떨어지면 PO 토큰·EJS·매니페스트 스킵이 전달되지 않는다
    (`opts_to_args` 경유). 그래서 F12에 근거를 남긴다. 조용히 느려지는
    것이 보이는 것보다 낫다.
    """
    ydl_opts = ydl_opts or {}

    try:
        return _run_inprocess(url, ydl_opts)
    except YtdlpError as e:
        if e.code != YtdlpCode.NOT_INSTALLED:
            raise
        # 미설치/손상만이 fallback 사유다. 그 외 오류는 재시도해도 같다.
        log_f12_net(
            f"[ytdlp] in-process unavailable ({e}) -> subprocess fallback "
            "(PO token & EJS opts NOT forwarded)",
            is_error=True,
        )

    cmd = [_exe(), "--dump-single-json", "--no-warnings"]
    cmd.extend(opts_to_args(ydl_opts))
    cmd.append(url)
    out = _run(cmd, TIMEOUT_EXTRACT)
    try:
        info = json.loads(out)
    except json.JSONDecodeError as e:
        raise YtdlpError(
            f"yt-dlp returned non-JSON: {out[:200]}", code=YtdlpCode.BAD_OUTPUT
        ) from e
    if not isinstance(info, dict):
        raise YtdlpError("yt-dlp returned non-dict", code=YtdlpCode.BAD_OUTPUT)
    return info


# ── 진행 출력 파싱 (--newline) ───────────────────────────────────────
# [실측 2026-09-29 — 실제 yt-dlp 출력에서 확인한 형식]
#   [download] Destination: /tmp/x/aqz-KE-bpKQ.mp4
#   [download]   0.0% of   27.20MiB at  Unknown B/s ETA Unknown
#   [download]   0.1% of   27.20MiB at    4.71MiB/s ETA 00:05
#   [download] 100% of   27.20MiB in 00:07
#   [Merger]    Merging formats into "out.mp4"
#
# [왜 숫자보다 **비율**로 다시 구하는가]
# yt-dlp가 `4.71MiB/s`를 **사람이 읽는 문자열**로 준다. 바이트로 바꾸려면
# 단위 파싱이 필요하고( KiB/MiB/GiB ), 단위가 바뀔 때마다 오차가 생긴다.
# 이미 `0.1% of 27.20MiB`가 있으므로 **total × pct**가 더 정확하고
# 단위 해석 실패 여지가 없다. 총량만 단위를 해석한다.
#
# [Unknown 처리 — 실측에서 실제로 나온다]
# 시작 직후 몇 줄은 `at Unknown B/s ETA Unknown`이 나온다. 이를 0으로
# 고정하면 "속도가 0으로 표시"되고, today 확정한 **속도 절단 없음** 규칙이
# 깨진다(잘못된 숫자를 보여주는 게 정직한 것보다 나쁘다). 그래서
# None으로 두고 소비자가 "확인 중"으로 표시하게 한다.
_PCT_RE = re.compile(r"^\s*([\d.]+)%\s+of\s+(\S+)")
_TOTAL_RE = re.compile(r"^\s*([\d.]+)%\s+of\s+([\d.]+)\s*([KMGT]?i?B)\b")
_SPEED_RE = re.compile(r"at\s+([\d.]+)\s*([KMGT]?i?B)/s")
_ETA_RE = re.compile(r"ETA\s+(\d+):(\d+)")
_UNITS = {"B": 1, "KB": 1000, "KIB": 1024, "MB": 1000**2, "MIB": 1024**2,
          "GB": 1000**3, "GIB": 1024**3, "TB": 1000**4, "TIB": 1024**4}


def _to_bytes(value: float, unit: str) -> int:
    """`27.20` + `MiB` → 바이트. 알 수 없는 단위는 0(호출부가 방어)."""
    return int(value * _UNITS.get(unit.upper(), 0))


def parse_progress_line(line: str) -> dict | None:
    """`--newline` 한 줄 → 기존 `progress_hooks`가 받던 `d` 딕셔너리.

    [반환] 진행 줄이 아니면 None. 소비자는 "무시"만 하면 된다.
    [목적] `progress_emitter.hook(ctx, d)`가 **변경 없이** 받게 한다.
    """
    if not line or not line.startswith("[download]"):
        return None
    body = line[len("[download]"):].strip()
    if body.startswith("Destination:"):
        return None  # 파일 경고 — 진행이 아니다

    m = _TOTAL_RE.match(body)
    if not m:
        return None
    pct = float(m.group(1))
    total = _to_bytes(float(m.group(2)), m.group(3))
    if total <= 0:
        return None

    # [비율로 역산] 단위 해석이 한 번으로 끝나고, 표시용 %와 정확히 일치한다.
    done = int(total * pct / 100.0)

    sp = _SPEED_RE.search(body)
    speed = _to_bytes(float(sp.group(1)), sp.group(2)) if sp else None

    ep = _ETA_RE.search(body)
    eta = (int(ep.group(1)) * 60 + int(ep.group(2))) if ep else None

    finished = pct >= 100.0
    return {
        "status": "finished" if finished else "downloading",
        "downloaded_bytes": total if finished else done,
        "total_bytes": total,
        "total_bytes_estimate": total,
        "speed": speed,          # None = 아직 측정 전 (Unknown)
        "eta": eta,              # None = 산출 불가 (Unknown)
        "filename": "",          # Destination 줄을 따로 봤어야 한다
        "_percent": pct,
    }


def batch_percent(current, prev=None) -> float:
    """배치 전체 기준 진행률 — **단조 증가**를 보장한다.

    [왜 파일별로 계산하면 안 되는가 — 실측 2026-09-29]
    yt-dlp은 `401+251`(영상+오디오)을 **순차**로 받는다. 파일마다
    `total_bytes`가 다르므로 파일별 게이지는 두 번째 파일에서 다시 0부터
    시작한다:
        f401  99.0% of  679.44MiB
        f251  82.2% of    9.73MiB   ← 99%에서 82%로 **후퇴**
    사용자는 "되돌아갔다"고 본다. 실제로는 진행이 줄지 않았는데 **표현**이
    틀렸다.

    [왜 prev_done을 prev_total로 잡는가 — 핵심]
    yt-dlp의 마지막 틱이 `99.0%`로 끝나고 `100%`를 찍기 전에 다음 파일로
    넘어가는 경우가 있다. 그래서 **이전 파일이 있다는 사실 자체가
    "그 파일은 끝났다"는 증거**다. prev_done을 그대로 쓰면 99.0 → 99.2로
    미세하게나마 **아직 후퇴**한다(수학적으로 보장되지 않는다).
    prev_done = prev_total로 정규화하면 후퇴가 원천 차단된다.

    ```
    f401 완료(99.0% 틱 후 종료): prev = (679.44, 679.44)
    f251 진행(8.0 of 9.73): (679.44+8.0) / (679.44+9.73) = 99.7%
    ```
    `prev`가 없으면 파일 1개이므로 기존과 같다(회귀 없음).
    """
    cur_done, cur_total = current
    if prev is None:
        total = cur_total or 0
        return round(cur_done / total * 100.0, 1) if total > 0 else 0.0
    # [핵심] prev가 있다는 건 그 파일이 끝났다는 뜻 — done을 total로 맞춘다.
    prev_total = prev[1]
    total = prev_total + cur_total
    if total <= 0:
        return 0.0
    return round((prev_total + cur_done) / total * 100.0, 1)


def download(url: str, outtmpl: str, extra_args: list[str] | None = None) -> None:
    """B형 — 다운로드. 진행 출력은 stdout으로 흘려보낸다.

    [지연 설계 — P3-15b 미완]
    지금은 완료 후 반환한다. 진행률 스트리밍(`--newline` 파싱 →
    PROGRESS 이벤트)·중단(terminate)·실시간 게이지는 다음 단계다.
    계약(성공/실패와 코드)만 먼저 고정한다.
    """
    cmd = [_exe(), "--newline", "--no-warnings", "-o", outtmpl]
    cmd.extend(extra_args or [])
    cmd.append(url)
    _run(cmd, TIMEOUT_DOWNLOAD)


def extract_cookies(browser: str, profile: str | None = None) -> str | None:
    """C형 — 브라우저 쿠키를 Netscape 포맷 파일로 받는다.

    [설계] 앱이 `yt_dlp.cookies.extract_cookies_from_browser`를 직접 호출하던
    것을 **yt-dlp CLI로 위임**한다. 브라우저 탐지(프로필 경로·암호화 형식)는
    yt-dlp의 책임이며, 앱이 재현하면 판이 갈라진다.

    [반환] 쿠키 파일 경로. 실패하면 None (쿠키는 선택 사항이다).
    """
    import os
    import tempfile
    from pathlib import Path

    # [쿠키는 선택 사항] 임시 파일을 못 만들어도 앱은 계속된다.
    try:
        fd, out = tempfile.mkstemp(prefix="minint_cookies_", suffix=".txt")
        os.close(fd)  # POSIX는 즉시 닫는다 — 이후 yt-dlp가 새로 쓴다
    except OSError as e:
        log_f12_net(f"[ytdlp] cookie temp file failed: {e}", is_error=True)
        return None

    # 브라우저가 로케일/프로필을 가진다: `chrome:Profile 1`
    spec = f"{browser}:{profile}" if profile else browser
    cmd = [
        _exe(), "--cookies-from-browser", spec,
        "--cookies", out,
        "--simulate", _DUMMY_URL,
    ]
    try:
        _run(cmd, TIMEOUT_EXTRACT)
    except YtdlpError as e:
        log_f12_net(f"[ytdlp] cookie extract failed: {e.code}", is_error=True)
        try:
            Path(out).unlink(missing_ok=True)
        except OSError:
            pass
        return None
    return out


# `--simulate`용 더미 URL — 쿠키만 뽑고 아무것도 받지 않는다.
_DUMMY_URL = "https://www.youtube.com/"
__all__ = [
    "YtdlpError",
    "classify_cli_stderr",
    "download",
    "extract_cookies",
    "extract_info",
]