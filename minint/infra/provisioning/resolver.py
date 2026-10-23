"""Component Resolver — 버전 해석 & 미러 선택.

설계 원칙:
- 버전 하드코딩 없음: latest_stable/latest_lts/channel 전략으로 런타임 해석
- 미러 체인: 우선순위 기반 자동 폴백
- 플랫폼별 asset 필터링: resolver 내부에서 처리
"""
import sys
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Literal


class ComponentType(Enum):
    PYTHON_PKG = "python_pkg"      # yt-dlp → yt-dlp/ (whl)
    BINARY = "binary"              # ffmpeg, node → writable_base/bin (tar.gz/zip)
    SERVER = "server"              # bgutil → writable_base/bgutil (npm build)


@dataclass(frozen=True)
class Mirror:
    name: str                      # "pypi", "github", "nodejs.org", "ghcr.io"
    url_template: str              # "https://pypi.org/pypi/{pkg}/json"
    auth_required: bool = False
    priority: int = 0              # 낮을수록 우선
    # [v3.13.4] 이 미러가 **macOS 자산을 배포하지 않는가**.
    #
    # [왜 필드인가 — 실측 결함]
    # 종전엔 `planner._fetch_latest`에 `mirror.name == "github_btb"` 문자열
    # 비교가 있었다. "BtbN은 darwin 자산을 없다"는 **속성**을 미러의
    # **이름**으로 구현한 것이다. 그래서:
    #   - 새 macOS 정적 미러를 추가하려면 이름을 또 하나 하드코딩해야 했고
    #   - 이름을 오타내면 skip이 조용히 풀려 darwin에 없는 자산을 받는다
    # 규칙은 미러의 성질이지 이름이 아니다. 이름을 쓰면 규칙이 문자열이 된다.
    no_darwin: bool = False


@dataclass(frozen=True)
class ComponentSpec:
    name: str
    type: ComponentType
    mirrors: tuple[Mirror, ...]
    verify_cmd: tuple[str, ...]    # ("ffmpeg", "-version")
    install_rel_path: str          # "ffmpeg/bin/ffmpeg", "yt-dlp/"
    # 버전 해석 전략
    version_strategy: Literal["latest_stable", "latest_lts", "pinned", "channel"] = "latest_stable"
    # [T-C12] nightly 배포판이 있는 컴포넌트만 채운다(예: yt-dlp → yt-dlp-nightly).
    #
    # [왜 `channel` 필드를 지웠나] 채널은 **요청**이지 스펙 속성이 아니다.
    # 종전 `channel="stable"` 필드를 `resolve`가 `spec.channel != channel`로
    # 필터해, nightly 요청이 모든 컴포넌트를 지워 **수급 0건**이 됐다.
    # 필드가 "이 컴포넌트의 채널"을 뜻하는 것처럼 보인 것이 원인이다.
    nightly_dist_name: str = ""
    # 플랫폼별 asset 필터 키워드
    asset_filters: tuple[str, ...] = ()
    # [F2] PYTHON_PKG 상류 배포명(PyPI project/dist-info 조회용).
    # 비어 있으면 name을 쓴다. 플러그인은 manifest 식별자(`ytdlp_plugins`)와
    # 상류 프로젝트(`bgutil-ytdlp-pot-provider`)가 다르므로 분리한다 —
    # 한 이름으로 두 의미를 겸하면 `_archive_type_from`의 서버 판정이
    # 플러그인 whl을 `server`로 오판한다(실측 전).
    dist_name: str = ""
    # [F2] PYTHON_PKG 최상위 코드 패키지 (dist-info 존재 + 코드 실재 이중 확인용).
    # 비어 있으면 dist명에서 유도한다. 플러그인은 배포(`bgutil_ytdlp_pot_provider`)
    # 와 코드(`yt_dlp_plugins`)가 다르므로 명시한다.
    top_package: str = ""


# 미러 레지스트리 — 외부 설정 파일로 분리 가능
MIRROR_REGISTRY: dict[str, ComponentSpec] = {
    "ytdlp": ComponentSpec(
        name="yt-dlp",
        # [ADR-016] BINARY → PYTHON_PKG. onefile 바이너리는 기동 11.7초
        # (ADR-015). `.pylib` whl을 import하면 0.14초다. 순수 Python이라
        # ABI·플랫폼 무관(`py3-none-any`)해 어느 환경에서나 성립한다.
        type=ComponentType.PYTHON_PKG,
        version_strategy="latest_stable",
        nightly_dist_name="yt-dlp-nightly",
        mirrors=(
            # pypi 우선 — whl + sha256이 함께 온다(GitHub 릴리스 에셋은 없음).
            # `{pkg}`는 채널에 따라 `yt-dlp` / `yt-dlp-nightly`로 치환된다.
            Mirror("pypi", "https://pypi.org/pypi/{pkg}/json", priority=0),
            # [마이그레이션 안전망] 기존 설치분을 그대로 쓸 수 있게 남겨둔다.
            Mirror("github_ytdl", "https://api.github.com/repos/yt-dlp/yt-dlp/releases/latest", priority=1),
        ),
        verify_cmd=("yt-dlp", "--version"),
        # [ADR-016] 컴포넌트 폴더에 whl을 해제한다 (macOS:
        # ~/Library/Application Support/Minint/yt-dlp,
        # Windows: %LOCALAPPDATA%/Minint/yt-dlp).
        # 판정(`infra/ytdlp_inprocess.probe`)과 실행(import)이 **같은 폴더의
        # 같은 whl**을 보므로 판정은 A·실행은 B의 3중 중복이 원천 제거된다.
        install_rel_path="yt-dlp",
        asset_filters=("yt_dlp",),
    ),
    "ffmpeg": ComponentSpec(
        name="ffmpeg",
        type=ComponentType.BINARY,
        version_strategy="latest_stable",
        mirrors=(
            # [Task 16 — 개인 계정 미러 제거 2026-10-06]
            # `github_minint_ffmpeg`(joyksan/Minint 릴리스)는 releases 페이지
            # 자체가 없어 매 기동 404를 냈다. Minint는 ffmpeg를 *소비*하는
            # 앱이지 공급하는 앱이 아니므로 자기 릴리스를 공급원으로 삼는 것은
            # 순환이다. 제거 후 1순위는 Windows/Linux BtbN, macOS는 BtbN
            # skip(no_darwin) → homebrew다. homebrew 유지는 AD-6.
            # Windows/Linux 정적 공급원 — 검증된 기존 경로(변경 없음).
            # `no_darwin=True`: BtbN 릴리스에는 win64/winarm64/linux64/
            # linuxarm64만 있고 macOS 자산이 없다. 속성으로 표시한다.
            Mirror("github_btb", "https://api.github.com/repos/BtbN/FFmpeg-Builds/releases/latest", priority=1, no_darwin=True),
            # macOS 정적 폴백 실패 시 마지막 안전망. bottle은 비재배치
            # 문제로 dyld 실패할 수 있으므로 **실행 검증 후에만** 채택된다.
            Mirror("homebrew", "https://formulae.brew.sh/api/formula/ffmpeg.json", priority=2),
        ),
        verify_cmd=("ffmpeg", "-version"),
        install_rel_path="ffmpeg",
        asset_filters=("ffmpeg", "gpl"),
    ),
    "node": ComponentSpec(
        name="node",
        type=ComponentType.BINARY,
        version_strategy="latest_lts",
        mirrors=(
            Mirror("nodejs.org", "https://nodejs.org/dist/index.json", priority=0),
            Mirror("github_node", "https://api.github.com/repos/nodejs/node/releases/latest", priority=1),
        ),
        verify_cmd=("node", "--version"),
        install_rel_path="node",
        asset_filters=("node",),
    ),
    "bgutil": ComponentSpec(
        name="bgutil-ytdlp-pot-provider",
        type=ComponentType.SERVER,
        version_strategy="latest_stable",
        mirrors=(
            Mirror("github", "https://api.github.com/repos/Brainicism/bgutil-ytdlp-pot-provider/releases/latest", priority=0),
        ),
        verify_cmd=("node", "server.js", "--health-check"),
        install_rel_path="bgutil",
    ),
    # [F2] yt-dlp PO 토큰 플러그인 — yt-dlp의 판단에 위임한다.
    #
    # [왜 수급하는가 — 실측]
    # 앱이 실패를 보고 PO 토큰 주입 시점을 판단하던 기존 방식 대신,
    # yt-dlp의 POT 프레임워크가 필요 시점을 직접 판단해 플러그인에
    # 토큰을 요청한다(CLI 기동실험 실측). 앱 판단보다 정확하고 우아하다.
    # 수급은 PyPI whl(PYTHON_PKG, sha256 동봉) — GitHub zipball(무해시)과
    # 달리 HANDOVER §27 검증을 만족한다. 서버(소스 빌드)와 버전이
    # 어긋나면 플러그인 자체가 `_check_version`으로 경고한다(F12 가시).
    "ytdlp_plugins": ComponentSpec(
        name="ytdlp_plugins",
        type=ComponentType.PYTHON_PKG,
        version_strategy="latest_stable",
        mirrors=(
            Mirror("pypi", "https://pypi.org/pypi/bgutil-ytdlp-pot-provider/json", priority=0),
        ),
        # PYTHON_PKG는 실행하지 않는다 — Verifier 진입 게이트 전용
        # (ytdlp 선례 `("yt-dlp", "--version")`과 동일).
        verify_cmd=("yt-dlp-plugins", "--version"),
        install_rel_path="yt-dlp/yt-dlp-plugins",
        dist_name="bgutil-ytdlp-pot-provider",
        top_package="yt_dlp_plugins",
    ),
}


def component_for_exec_path(exec_path: str | Path) -> str:
    """실행 파일 경로 → 컴포넌트 키. 역조회 SSOT (ADR-020).

    [왜 이게 필요한가]
    런타임 결함 신호는 `OSError`로 도착하는데, `errno`만으로는
    **어느 컴포넌트가 죽었는지 알 수 없다** (실측 — node와 ffmpeg이
    둘 다 `ENOEXEC`로 낸다). 그래서 heal 대상을 정하려면 경로가 필요하다.

    [왜 문자열 비교가 예외인가 — ADR-020]
    ADR-020은 "사람이 쓴 메시지"를 판정에서 금지한다. 여기서는 **표준
    속성**(`OSError.filename`, Python이 채운다)을 읽는다. 앱이 만든
    문자열이 아니라 **의존성이 내보낸 값**이므로 같은 문제가 아니다.
    사용자가 지시한 예외다.

    [왜 경로가 안정적이인가]
    이 컴포넌트들은 **표준 바이너리**다(ffmpeg·ffprobe·node·npm·tsc).
    배치 이름이 바뀔 일이 없다. 그래서 경로 고정 비교가 오히려 안전하다
    — 추측이나 정규식보다 예측 가능하다.

    [SSOT 재사용]
    매칭 규칙을 여기서 새로 만들지 않고 `MIRROR_REGISTRY`의
    `install_rel_path`를 **역조회**한다. 두 개의 진실이 생기지 않는다
    (ADR-006과 같은 원리).

    Returns: 컴포넌트 키(`"node"`/`"ffmpeg"`/`"bgutil"`). 없으면 `""`.
    """
    if not exec_path:
        return ""
    # 경로 구분자를 정규화한다 — Windows는 `\`를 쓰고 `os.sep`가 다르다.
    norm = str(exec_path).replace("\\", "/")

    # ① 컴포넌트 폴더명으로 판정 (설치 단위 = 폴더)
    #    `yt-dlp`가 `bgutil-ytdlp-pot-provider` 안에 문자열로 들어 있으므로
    #    **긴 이름부터** 비교해야 짧은 쪽이 먼저 걸리지 않는다.
    best = ""
    for key, spec in MIRROR_REGISTRY.items():
        seg = spec.install_rel_path.rstrip("/")
        if not seg:
            continue
        if f"/{seg}/" in f"/{norm}/" and len(seg) > len(best):
            best = key
    if best:
        return best

    # ② 폴더명으로 못 잡으면 실행 파일명으로 판정 (Cellar처럼 깊이 파인 배치)
    base = norm.rsplit("/", 1)[-1].lower()
    stem = base.removesuffix(".exe")
    for key, spec in MIRROR_REGISTRY.items():
        # `verify_cmd[0]`이 그 컴포넌트가 실행하는 파일명이다.
        #     ffmpeg → "ffmpeg"    node → "node"    bgutil → "node"
        # verify_cmd는 배치 경로가 아니라 **실행 파일 이름**이므로
        # 어느 OS에서나 이름이 같다(`.exe`는 suffix로 처리).
        cmd0 = spec.verify_cmd[0].lower()
        cmd_stem = cmd0.removesuffix(".exe")
        if stem and stem == cmd_stem:
            return key
    return ""


def get_platform_asset_filters() -> tuple[str, ...]:
    """현재 플랫폼에 맞는 asset 필터 반환."""
    platform = sys.platform
    machine = ""
    try:
        import platform as _platform
        machine = _platform.machine().lower()
    except Exception as e:  # noqa: BLE001 — arch 조회 실패는 raw 버스 로깅 후 빈 값 유지
        from minint.foundation.diagnostics import raw_log_handler as raw_log
        from minint.foundation.diagnostics.log_emitter_service import (
            emit_error_standard,
        )
        raw_log.raw("DEPS", emit_error_standard("DEPS", "DEPS", "get_platform_asset_filters error", f"{type(e).__name__}: {e}"), to_tui=False)

    if platform == "darwin":
        # 'arm64' 단독 키워드는 winarm64, linuxarm64에도 매칭되므로 배제
        return ("macos", "darwin", "apple", "osx")
    elif platform == "win32":
        if machine in ("arm64", "aarch64"):
            return ("winarm64", "win-arm64", "windows-arm64")
        # 'x64' 단독 키워드는 linux64에도 매칭되므로 win 접두가 있는 키워드만 사용
        return ("win64", "windows", "win-x64", "win_x64")
    else:
        if machine in ("arm64", "aarch64"):
            return ("linuxarm64", "linux-arm64", "aarch64")
        return ("linux64", "linux-x64", "linux_x64", "linux")


# [stdlib-only] 표준 라이브러리로 해제 불가능한 아카이브 — 수급 후보에서 배제.
# py7zr 등 외부 의존성을 수급 계층(L0)에 들이지 않기 위한 명시적 경계.
# .tar.xz/.tar.gz는 tarfile로 해제 가능하므로 배제 대상이 아니다.
ARCHIVE_UNSUPPORTED_EXT = (".7z", ".rar", ".tar.zst", ".zst")
# 선호 순위: 앞일수록 우선. .zip/.tar.xz 최우선, 확장자 없음(원시 바이너리) 차선.
ARCHIVE_PREFERRED_EXT = (".zip", ".tar.xz", ".tar.gz", "")


def filter_assets(assets: list[dict], spec: ComponentSpec) -> list[dict]:
    """플랫폼·스펙 필터 + 아카이브 확장자 선호 정렬로 asset 선별."""
    platform_filters = get_platform_asset_filters()
    spec_filters = spec.asset_filters
    cur_platform = sys.platform

    candidates = []
    for asset in assets:
        name = asset.get("name", "").lower()
        
        # SERVER 타입은 크로스플랫폼 순수 JS/TS이므로 플랫폼 필터 적용 생략
        if getattr(spec, "type", None) != ComponentType.SERVER:
            # 타 OS 키워드 명시적 차단 (크로스 플랫폼 유출 방지)
            # [주의] "win-" 같은 접미사 단편은 쓰지 않는다 — "darwin-arm64"의
            # 부분 문자열 "win-"에 오매칭되어 darwin 에셋이 전멸한다(실측).
            if cur_platform == "win32" and any(p in name for p in ("linux", "darwin", "macos", "osx")):
                continue
            if cur_platform == "darwin" and any(p in name for p in ("windows", "win32", "win64", "linux")):
                continue
            if cur_platform.startswith("linux") and any(p in name for p in ("windows", "win32", "win64", "darwin", "macos", "osx")):
                continue

            if platform_filters and not any(p in name for p in platform_filters):
                continue
            
        if spec_filters and not all(s in name for s in spec_filters):
            continue

        # 제외 키워드: shared(동적 라이브러리 미포함 바이너리 방지), lgpl(GPL 정적 빌드 선호)
        if any(x in name for x in ("debug", "symbols", "pdb", ".sig", ".asc", "shared", "lgpl")):
            continue
        if any(name.endswith(ext) for ext in ARCHIVE_UNSUPPORTED_EXT):
            continue

        rank = next(
            (i for i, ext in enumerate(ARCHIVE_PREFERRED_EXT) if name.endswith(ext)),
            len(ARCHIVE_PREFERRED_EXT),
        )
        candidates.append((rank, asset))

    candidates.sort(key=lambda pair: pair[0])
    return [asset for _, asset in candidates]
