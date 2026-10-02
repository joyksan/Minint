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
    channel: str = "stable"        # "stable" | "nightly"
    # 플랫폼별 asset 필터 키워드
    asset_filters: tuple[str, ...] = ()


# 미러 레지스트리 — 외부 설정 파일로 분리 가능
MIRROR_REGISTRY: dict[str, ComponentSpec] = {
    "ytdlp": ComponentSpec(
        name="yt-dlp",
        # [ADR-016] BINARY → PYTHON_PKG. onefile 바이너리는 기동 11.7초
        # (ADR-015). `.pylib` whl을 import하면 0.14초다. 순수 Python이라
        # ABI·플랫폼 무관(`py3-none-any`)해 어느 환경에서나 성립한다.
        type=ComponentType.PYTHON_PKG,
        version_strategy="latest_stable",
        mirrors=(
            # pypi 우선 — whl + sha256이 함께 온다(GitHub 릴리스 에셋은 없음).
            Mirror("pypi", "https://pypi.org/pypi/yt-dlp/json", priority=0),
            # [마이그레이션 안전망] 기존 설치분을 그대로 쓸 수 있게 남겨둔다.
            Mirror("github_ytdl", "https://api.github.com/repos/yt-dlp/yt-dlp/releases/latest", priority=1),
        ),
        verify_cmd=("yt-dlp", "--version"),
        # [ADR-016] 컴포넌트 폴더에 whl을 해제한다 (macOS:
        # ~/Library/Application Support/ChzzkTube/yt-dlp,
        # Windows: %LOCALAPPDATA%/ChzzkTube/yt-dlp).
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
            # [v3.13.4 Phase 2] macOS 정적 단일 바이너리 — **1순위**.
            # BtbN은 Windows/Linux 전용이다(win64/winarm64/linux64/linuxarm64만
            # 배포). darwin에서 priority=0 자리를 비워둔 채 homebrew bottle로
            # 떨어지면, bottle은 `@@HOMEBREW_PREFIX@` placeholder 미치환 +
            # `libvmaf` dylib 부재로 **구조적으로 실행 불가**하다(B4).
            #   dyld: Library not loaded: @@HOMEBREW_PREFIX@'opt/libvmaf/lib/libvmaf.3.dylib'
            # 정적 빌드는 dylib 링크 자체가 없으므로 이 문제가 원천 없다.
            # 규칙 27 준수: 단일 출처(프로젝트 릴리스) + `SHASUMS256.txt`
            # SHA-256 단일 진실 — 단계적 폴백 체인이 아니다.
            Mirror("github_chzzktube_ffmpeg", "https://api.github.com/repos/joyksan/ChzzkTube/releases/latest", priority=0),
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
        install_rel_path="bgutil-ytdlp-pot-provider",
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
        if f"/{seg}/" in f"/{norm}/":
            if len(seg) > len(best):
                best = key
    if best:
        return best

    # ② 폴더명으로 못 잡으면 실행 파일명으로 판정 (Cellar처럼 깊이 파인 배치)
    base = norm.rsplit("/", 1)[-1].lower()
    stem = base[:-4] if base.endswith(".exe") else base
    for key, spec in MIRROR_REGISTRY.items():
        # `verify_cmd[0]`이 그 컴포넌트가 실행하는 파일명이다.
        #     ffmpeg → "ffmpeg"    node → "node"    bgutil → "node"
        # verify_cmd는 배치 경로가 아니라 **실행 파일 이름**이므로
        # 어느 OS에서나 이름이 같다(`.exe`는 suffix로 처리).
        cmd0 = spec.verify_cmd[0].lower()
        cmd_stem = cmd0[:-4] if cmd0.endswith(".exe") else cmd0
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
        from chzzktube.core.diagnostics import raw_log_handler as raw_log
        raw_log.raw("DEPS", f"get_platform_asset_filters error: {type(e).__name__}: {e}", is_error=True, to_tui=False)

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
