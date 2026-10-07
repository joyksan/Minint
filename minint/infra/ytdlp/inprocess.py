"""yt-dlp in-process 로더 — 서드파티 `yt_dlp` 패키지 로더 (ADR-016).

[왜 이 모듈이 있는가]
`yt-dlp_macos`는 PyInstaller **onefile** 바이너리다. 매 실행마다 TMPDIR에
72MB(파일 128개)를 풀어 쓰기 때문에 **기동에만 11.7초**가 든다. 서명이나
Gatekeeper가 원인이 아니다 — 서명 검증은 0.1초다(ADR-015).

    onefile subprocess : 11.7초 (기동) + 2.8초 (분석) = 14.4초
    in-process import :  0.14초 (import) + 3.7초 (분석) =  3.9초

[패키지를 subprocess로 돌리지 않는 이유]
yt_dlp는 **순수 Python**이다(네이티브 확장 0개, 실측). 그래서 컴포넌트
폴더(writable_base() 아래 yt-dlp)에 whl을 해제해 `sys.path`에 올리면 그대로
import된다. C 확장이 있었다면 ABI 태그가 갈라져 이 전략이 성립하지 않았을
것이다.

[배치 — 컴포넌트 폴더 관례]
    macOS   : ~/Library/Application Support/Minint/yt-dlp/
    Windows : %LOCALAPPDATA%/Minint/yt-dlp/
    Linux   : ~/.local/share/Minint/yt-dlp/
    ├── yt_dlp/                 ← 코드 (import 대상)
    └── yt_dlp-<ver>.dist-info/ ← 메타데이터 (버전 판정 근거)
ffmpeg·node·bgutil과 **같은 깊이의 컴포넌트 폴더**다. 경로만 보고 성격을
추론할 수 있어야 한다.

[판정 = 실행 (ADR-007의 진짜 의도)]
이전 설계의 결함은 "판정은 바이너리를 보고 실행은 패키지를 한다"는
**3중 중복**이었다. 여기서는 둘을 **같은 폴더의 같은 whl**로 통일한다.
- 판정: `yt_dlp-*.dist-info/METADATA` 의 Version
- 실행: `import yt_dlp`
같은 whl에서 나오므로 갈라질 수 없다.

[자가치유]
[ADR-017] 아래 `probe()`는 **판정에서 제외**되었다. 판정은
`infra/provisioning/verdict.py`의 4상태(READY/FIRST_RUN/UPDATE/DAMAGE)가
SSOT다. probe는 F12 진단용으로만 남겼다 — **판정에 쓰지 않는다.**
실행 가능성은 "시도 후 실패"로 판정한다(`youtube_dl_class()`가 None이면
그 자체가 진짜 실패). 사전 판정을 쓰면 그 잘못이 실행까지 전파된다.

[해시]
`hashlib.sha256`은 이 모듈에서 쓰지 않는다. 무결성 검증은 수급 계층
(`infra/provisioning/verifier.py::verify_python_pkg`)의 몫이며, 여기서
중복하면 두 개의 진실이 생긴다. ADR-006(경로 SSOT)과 같은 원리다.
"""
from __future__ import annotations

import importlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from minint.core.diagnostics.raw_log_handler import log_f12_net

# import 캐시 — 한 번 성공하면 다시 시도하지 않는다(성공 판정 재실행 방지).
# 실패는 캐시하지 않는다: 재수급 직후 같은 프로세스에서 복구돼야 한다.
_LOADED: bool = False
_MODULE: Any = None


@dataclass(frozen=True)
class ProbeResult:
    """수급/판정 상태. `ok`가 False면 `reason`이 재수급을 결정한다."""

    ok: bool
    version: str | None = None
    reason: str | None = None
    source: str | None = None


def _overlay_ready() -> bool:
    """`yt_dlp/`와 `dist-info/`가 **둘 다** 있는가 — 미설치/부분 해제 판별.

    [왜 두 개를 함께 보는가]
    앞자는 실행에 필요하고 뒤자는 **판정에** 필요하다. 하나만 있으면
    "import는 되지만 버전을 모른다" 또는 "메타데이터는 있지만 못 쓴다"로
    나뉜다. 둘 중 어느 상태도 앱이 조용히 넘어가면 안 된다.
    """
    import glob
    import os

    from minint.core.config import yt_dlp_package_dir

    try:
        path = yt_dlp_package_dir()
    except Exception as e:  # noqa: BLE001 — 경로 계산 실패는 미설치로 (재수급 대상)
        log_f12_net(f"[ytdlp-inproc] pkg dir failed: {type(e).__name__}", is_error=True)
        return False

    if not os.path.isdir(os.path.join(path, "yt_dlp")):
        return False
    return bool(glob.glob(os.path.join(path, "yt_dlp-*.dist-info")))


def bootstrap() -> str:
    """`yt_dlp` 패키지 디렉터리를 `sys.path` 선두에 올린다. 없으면 "".

    [sys.path 조작을 여기서만 하는 이유]
    전용 부트스트랩이 더 정직하다. 범용 "pip 오버레이 전체" 부트스트랩은
    yt-dlp 하나를 위해 쓰면 다른 패키지를 실수로 끌어올 여지가 생긴다.
    여기서는 **자기 컴포넌트 폴더 하나만** 올린다.

    [F2] 플러그인 폴더(`yt-dlp-plugins/`)도 함께 올린다 — 존재할 때만.
    whl 해제물은 `yt_dlp_plugins/` + `dist-info/`뿐이라 다른 패키지를
    끌어올 여지가 없다. yt-dlp의 `default` 플러그인 발견이 sys.path 후보를
    보므로, 이 한 줄로 YoutubeDL 파라미터 변경 없이 플러그인이 로드된다.
    """
    import os
    import sys

    from minint.core.config import yt_dlp_package_dir, ytdlp_plugins_dir

    try:
        path = os.path.abspath(yt_dlp_package_dir())
    except Exception:  # noqa: BLE001 — 경로 계산 실패는 미설치로
        return ""
    if not os.path.isdir(path):
        return ""
    if path in sys.path:
        sys.path.remove(path)
    sys.path.insert(0, path)
    try:
        plugins = os.path.abspath(ytdlp_plugins_dir())
        if os.path.isdir(plugins) and plugins not in sys.path:
            sys.path.insert(1, plugins)
    except Exception:  # noqa: BLE001, S110 — 플러그인 경로 실패는 오버레이와 무관
        pass
    try:
        import importlib

        importlib.invalidate_caches()
    except Exception:  # noqa: BLE001, S110 — 캐시 무효화 실패는 부트스트랩에 영향 없음
        pass
    return path


def _declared_version() -> str | None:
    """`dist-info/METADATA`에서 버전 읽기 — subprocess 없이 판정.

    [왜 직접 읽나] `importlib.metadata`는 `sys.path` **전체**를 훑는다.
    [왜 직접 읽나] `importlib.metadata`는 `sys.path` **전체**를 훑는다. 우리 폴더를
    못 찾으면 venv/site-packages의 버전을 집어삼켜 설치돼 있다고 속인다 —
    그것이 ADR-007이 없애려던 3중 중복이다. **경로를 직접** 읽어
    오염을 원천 차단한다.
    """
    import glob
    import os

    from minint.core.config import yt_dlp_package_dir

    try:
        path = yt_dlp_package_dir()
    except Exception:  # noqa: BLE001 — 경로 실패는 판정 불가(None)
        return None
    for dist_info in glob.glob(os.path.join(path, "yt_dlp-*.dist-info")):
        meta = os.path.join(dist_info, "METADATA")
        if not os.path.isfile(meta):
            continue
        try:
            with open(meta, encoding="utf-8") as f:
                for line in f:
                    if line.startswith("Version:"):
                        return line.split(":", 1)[1].strip()
        except OSError:
            continue
    return None


def load() -> Any:
    """`yt_dlp` 모듈을 in-process로 로드한다. 실패 시 None.

    **캐시하지 않는 실패**가 설계다: 수급 직후 같은 프로세스에서 복구돼야
    하므로, 실패 상태를 모듈 전역에 남겨두면 재시도가 영영 불가능해진다.
    """
    global _LOADED, _MODULE

    if _LOADED and _MODULE is not None:
        return _MODULE

    if not _overlay_ready():
        log_f12_net("[ytdlp-inproc] package dir empty or missing", is_error=True)
        return None

    if not bootstrap():
        log_f12_net("[ytdlp-inproc] bootstrap failed (no overlay on sys.path)", is_error=True)
        return None

    try:
        module = importlib.import_module("yt_dlp")
    except ImportError as e:
        # 부분 해제(파일 일부만 있음)도 여기서 걸린다 → 재수급 대상
        log_f12_net(f"[ytdlp-inproc] import failed: {e}", is_error=True)
        return None
    except Exception as e:  # noqa: BLE001 — 손상된 산출물의 비-ImportError 예외
        log_f12_net(f"[ytdlp-inproc] import crashed: {type(e).__name__}: {e}", is_error=True)
        return None

    _LOADED = True
    _MODULE = module
    return module


def youtube_dl_class() -> Any:
    """`yt_dlp.YoutubeDL` 클래스. 없으면 None."""
    module = load()
    if module is None:
        return None
    return getattr(module, "YoutubeDL", None)


def probe() -> ProbeResult:
    """설치/무결성 판정 — **ADR-017에서 폐기됨.**

    [왜 폐기했나 — 실측]
    이 함수는 세 가지 잘못을 하고 있었다:

    ① **중복** — `component_intact()`와 deps가 이미 같은 걸 묻는다.
    ② **부족** — `__init__.py`가 없으면 Python이 namespace 패키지로
       받아 **import가 성공한다.** 그래서 "쓸 수 있다"고 잘못 말한다.
       실측: `import=True / 실제 YoutubeDL 사용=False`.
    ③ **틀린 판정이 실행까지 전파** — `extract_info`가 이 값으로 분기해서
       사전 판정이 틀리면 정당한 경로까지 막았다.

    [대신 무엇을 쓰는가]
    - 기동/ heal 판정: `provisioning.verdict.classify()` (4상태 SSOT)
    - 실행 가능성: **시도 후 실패** — `youtube_dl_class()`가 None이면 그
      자체가 진짜 실패다. 별도 판정 단계가 필요 없다.

    [남겨 둔 이유 — 진단]
    F12에 "왜 in-process를 못 썼는가"를 남기기 위한 용도. 판정에는 **쓰지 않는다.**
    판정으로 쓰지 않겠다는 계약은 테스트가 지킨다.
    """
    if not _overlay_ready():
        return ProbeResult(False, reason="NOT_INSTALLED")

    version = _declared_version()
    if not version:
        return ProbeResult(False, reason="CORRUPT")

    cls = youtube_dl_class()
    if cls is None:
        return ProbeResult(False, reason="IMPORT_FAILED")

    return ProbeResult(True, version=version, source="package")


def reset_cache() -> None:
    """모듈 캐시 초기화 — 테스트/자가치유 후 재시도용."""
    global _LOADED, _MODULE
    _LOADED = False
    _MODULE = None


# ── 실행 진입점 (앱 코드는 여기만 거친다) ──────────────────────────────
#
# [왜 실행까지 여기 있는가]
# ADR-016 계약은 "yt_dlp import는 인프라 한 곳에서만"이다. 분석만 이 모듈로
# 보내고 다운로드는 각자 `YoutubeDL`을 직접 부르면 규약이 절반만 지켜진다.
# 그리고 그 직접 import 지점들이 **venv의 yt_dlp**를 집어삼키면
# 판정(우리 폴더)과 실행(venv)이 갈라져 ADR-007의 3중 중복이 부활한다.

def extract_info(url: str, ydl_opts: dict) -> dict:
    """A형 — 메타데이터 추출. 미설치면 `YtdlpError`."""
    cls = youtube_dl_class()
    if cls is None:
        raise _not_installed()
    try:
        with cls(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception:  # noqa: TRY203
        raise
    if not isinstance(info, dict):
        raise ValueError("yt-dlp returned non-dict")  # noqa: TRY004 — yt-dlp 반환 타입 불일치 시 기존 ValueError 계약 보존
    return info


def download(url: str, ydl_opts: dict) -> dict:
    """B형 — 실제 다운로드. 미설치면 `YtdlpError`.

    [성격] 예외를 **그대로 올린다.** 호출부(`youtube_vod._try_download`)가
    `DownloadError`를 잡아 재시도/PO 승격을 판단하므로, 여기서 감싸면
    호출부가 못 알아본다. 분류는 `ytdlp_runner`의 책임이다.
    """
    cls = youtube_dl_class()
    if cls is None:
        raise _not_installed()
    with cls(ydl_opts) as ydl:
        return ydl.extract_info(url, download=True)


def download_error_class() -> type[BaseException]:
    """`yt_dlp.utils.DownloadError` 클래스. 없으면 `Exception`.

    [왜 반환형으로 주는가] 호출부가 `except DownloadError`를 쓰려면
    클래스 객체가 필요하다. 이것도 인프라가 들고 있어야 앱 코드가
    `import yt_dlp`를 하지 않는다.
    """
    module = load()
    if module is None:
        return Exception
    utils = getattr(module, "utils", None)
    err = getattr(utils, "DownloadError", None) if utils else None
    if isinstance(err, type) and issubclass(err, BaseException):
        return err
    return Exception


def ffmpeg_availability() -> dict[str, bool]:
    """yt-dlp이 판별한 ffmpeg·ffprobe 해석 결과 — **위임**한다 (ADR-020).

    [왜 위임하는가 — 사용자가 정확히 짚었다]
    ffmpeg이 어디 있는지, ffprobe가 짝으로 존재하는지 판단하는 로직을
    **이미 yt-dlp이 갖고 있다.** 직접 만들어도 다음을 못 따라간다:
        - Windows/리눅스/macOS별 실행 파일명 규칙
        - `--ffmpeg-location` 우선순위
        - ffprobe가 ffmpeg 짝으로 붙는 규칙
    우리는 **판정하지 않고 결과만 받는다.**

    [신뢰하는 이유 — 구조, 문자열 아님]
        FFmpegPostProcessor.available       → bool  (ffmpeg 해석 성공)
        FFmpegPostProcessor.probe_available → bool  (ffprobe 해석 성공)
    둘 다 property이고, 내부에서 해석을 **직접 수행**한다. 그래서 이 값을
    읽는 행위 자체가 판정이다(이중 확인이 아니라 원천 신호).
    ADR-013 §12-48이 금지하는 문자열 매칭이 구조적으로 불가능하다.

    Returns:
        {"ffmpeg": bool, "ffprobe": bool, "error": str, "missing_runtime": "ytdlp" | None}
        패키지가 없으면 둘 다 False + error에 사유 + missing_runtime에 구조 신호.
        error는 진단 전용 — 판정은 missing_runtime으로 (B7/D-F3).
    """
    module = load()
    if module is None:
        return {
            "ffmpeg": False, "ffprobe": False,
            "error": "yt_dlp not importable",
            "missing_runtime": "ytdlp",
        }
    try:
        post = getattr(module, "postprocessor", None)
        ffmpeg_mod = getattr(post, "ffmpeg", None) if post else None
        fp = getattr(ffmpeg_mod, "FFmpegPostProcessor", None) if ffmpeg_mod else None
        if fp is None:
            return {
                "ffmpeg": False, "ffprobe": False,
                "error": "FFmpegPostProcessor not found",
                "missing_runtime": "ytdlp",
            }
        return {
            "ffmpeg": bool(getattr(fp, "available", False)),
            "ffprobe": bool(getattr(fp, "probe_available", False)),
            "error": "",
            "missing_runtime": None,
        }
    except Exception as e:  # noqa: BLE001 — 실패를 값으로 돌려준다(추측 금지)
        return {
            "ffmpeg": False, "ffprobe": False,
            "error": f"{type(e).__name__}: {e}",
            "missing_runtime": None,
        }


def package_entry() -> Path | None:
    """yt-dlp 패키지의 대표 파일 경로 (무결성 판정 입력). 없으면 None.

    [ADR-016] yt-dlp는 바이너리가 아니라 **파이썬 패키지**다. 판정 기준이
    되어야 할 대상은 `__init__.py` — 존재 확인과 무결성 판정이 같은
    입력을 보게 해 어긋날 여지를 없앤다.
    """
    module = load()
    origin = getattr(module, "__file__", None) if module else None
    if origin:
        return Path(origin)
    # 모듈이 없으면 설정 경로에서 구성 (설치 전 판정용)
    from minint.core.config import yt_dlp_package_dir

    p = Path(yt_dlp_package_dir()) / "yt_dlp" / "__init__.py"
    return p


def extract_cookies_from_browser(browser: str) -> list:
    """C형 — 브라우저 쿠키 추출(위임). 미설치/실패면 예외."""
    module = load()
    if module is None:
        raise _not_installed()
    cookies = getattr(module, "cookies", None)
    fn = getattr(cookies, "extract_cookies_from_browser", None) if cookies else None
    if fn is None:
        raise RuntimeError("yt-dlp cookie extraction unavailable")
    return fn(browser)


def cookies_from_browser(browser: str) -> list | None:
    """C형 — 쿠키 추출 후 **결과를 반환**. 미설치/미지원이면 None.

    [왜 이것이 별도로 있는가]
    `core/cookies.py`는 추출된 쿠키 **딕셔너리**가 필요하다(반환값이 목적이면
    예외 삼키기만 하면 되고, 성공 시 값이 필요하다). 위
    `extract_cookies_from_browser()`는 성공 시 값을 주지만 예외를 올린다.
    cookie 경로는 "없으면 빈 값"이 정상이라 예외를 삼킨다. 두 성격이 달라
    진입점도 둘로 나눈다.

    [성공/실패 구분] 성공이면 리스트(빈 리스트여도 성공), 실패면 None.
    """
    module = load()
    if module is None:
        return None
    cookies = getattr(module, "cookies", None)
    fn = getattr(cookies, "extract_cookies_from_browser", None) if cookies else None
    if fn is None:
        return None
    return fn(browser)


def _not_installed() -> Exception:
    from .runner_service import YtdlpCode, YtdlpError

    return YtdlpError("yt-dlp package not importable", code=YtdlpCode.NOT_INSTALLED)


__all__ = [
    "ProbeResult",
    "bootstrap",
    "download",
    "download_error_class",
    "extract_cookies_from_browser",
    "extract_info",
    "load",
    "probe",
    "reset_cache",
    "youtube_dl_class",
]