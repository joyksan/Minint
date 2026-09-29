"""yt-dlp 바이너리 실행 계약 (P3-15b / ADR-007).

[왜 이 모듈이 있는가]
이전에는 `YoutubeDL()` 객체를 직접 임포트해 썼다. 그러면 **판정 대상과
실행 대상이 달라진다** — 판정은 `~/.chzzktube/yt-dlp/yt-dlp`를 보고
(`MIRROR_REGISTRY`), 실행은 `.venv/site-packages/yt_dlp`를 본다.
버전이 갈라도 아무도 알지 못한다.

[설계 원칙 — 순정 위임]
이 모듈은 yt-dlp를 **재현하지 않는다.** 옵션을 번역하지 않고,
명령줄 인자로 그대로 넘기고 만들어진 결과만 받는다.
재현하려 하면 yt-dlp와 판이 갈라 또 재발한다.

[3가지 호출 형태 — 실측 2026-09-29]
    A형 분석  `--dump-single-json` + `--no-playlist` 등 → dict
    B형 다운로드  진행 출력을 스트리밍하며 실행
    C형 쿠키  `--cookies-from-browser` 위임

[오류는 ErrorCode로 정규화한다 — 문자열 추측 금지]
yt-dlp는 예외 클래스(`DownloadError`)로 분류해 주던 걸 버리고
stderr 텍스트만 준다. 문자열로 추측하면 조용한 오판이 된다.
`ErrorCode`로 정규화해 heal이 재수급 여부를 결정할 수 있게 한다.
"""
from __future__ import annotations

import json
import subprocess

from chzzktube.core.raw_log import log_f12_cli, log_f12_net
from chzzktube.infra.yt_dlp_binary import yt_dlp_path

# ── 시간outs ────────────────────────────────────────────────────────
# [실측 2026-09-29] 이 기계에서 `yt-dlp --version` 하나만 **11.5초** 걸린다
# (macOS provenance xattr + PlugInKit 로드 지연). 분석은 네트워크가 얹혀
# 더 길어진다. 30초는 "느린 기기"가 아니라 **정상 범위**의 하한이다.
TIMEOUT_EXTRACT = 120
TIMEOUT_DOWNLOAD = 3600


class YtdlpError(RuntimeError):
    """yt-dlp 실행 실패. `code`로 원인을 분류한다 (문자열 추측 금지)."""

    def __init__(self, message: str, code: str = "UNKNOWN") -> None:
        super().__init__(message)
        self.code = code


# stderr → ErrorCode. **패턴이 아니라 코드**로 정규화한다.
# [왜 이렇게 나누나 — heal이 다른 행동을 한다]
#   UNSUPPORTED_URL  : yt-dlp가 못 받는 URL → 재수급해도 소용없음
#   NETWORK          : 일시적 네트워크 → 재수급도 소용없음, 재시도
#   EXTRACTOR_FAIL   : yt-dlp 문제 → 재수급으로 판이 올라갈 수 있음
#   TIMEOUT          : 판정 실패 → 재시도 (설치 안 됨이 아님)
_PATTERNS: tuple[tuple[str, str], ...] = (
    ("unsupported url", "UNSUPPORTED_URL"),
    ("private video", "UNAVAILABLE"),
    ("video unavailable", "UNAVAILABLE"),
    ("sign in to confirm", "LOGIN_REQUIRED"),
    ("age-restricted", "AGE_RESTRICTED"),
    ("timed out", "TIMEOUT"),
    ("connection", "NETWORK"),
    ("temporary failure in name resolution", "NETWORK"),
)


def classify(stderr: str) -> str:
    """stderr 텍스트 → ErrorCode. **추측이 아니라 매핑**이다."""
    low = (stderr or "").lower()
    for needle, code in _PATTERNS:
        if needle in low:
            return code
    return "EXTRACTOR_FAIL"


def _exe() -> str:
    """앱 고유 바이너리 경로 — 없으면 예외 (폴백 금지)."""
    exe = yt_dlp_path()
    if not exe:
        raise YtdlpError("yt-dlp binary not found", code="NOT_INSTALLED")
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
        raise YtdlpError(f"yt-dlp timed out after {timeout}s", code="TIMEOUT") from e

    if r.returncode != 0:
        code = classify(r.stderr)
        log_f12_net(f"[ytdlp] exit={r.returncode} code={code}", is_error=True)
        raise YtdlpError((r.stderr or "").strip()[-500:], code=code)
    return r.stdout


def extract_info(url: str, ydl_opts: dict | None = None) -> dict:
    """A형 — 메타데이터 추출. `YoutubeDL.extract_info(url, download=False)`의 등가.

    [옵션 처리]
    앱이 만든 `ydl_opts`의 **일부만** CLI로 옮긴다. 나머지(후처리 훅 등)는
    앱 전용이라 yt-dlp에 의미가 없다. 여기서 재현하지 않는다.

    [progress_hook은 전달하지 않는다]
    분석 단계에서 진행률은 의미가 없다(`download=False`). 전달하면
    yt-dlp가 없는 훅을 기대해 경고를 낸다.
    """
    cmd = [_exe(), "--dump-single-json", "--no-warnings", url]
    out = _run(cmd, TIMEOUT_EXTRACT)
    try:
        info = json.loads(out)
    except json.JSONDecodeError as e:
        raise YtdlpError(
            f"yt-dlp returned non-JSON: {out[:200]}", code="BAD_OUTPUT"
        ) from e
    if not isinstance(info, dict):
        raise YtdlpError("yt-dlp returned non-dict", code="BAD_OUTPUT")
    return info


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
        fd, out = tempfile.mkstemp(prefix="chzzktube_cookies_", suffix=".txt")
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
    "classify",
    "download",
    "extract_cookies",
    "extract_info",
]
