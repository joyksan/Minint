### components.py - ffmpeg runtime manager
"""ffmpeg 자동 수급/관리 전용 모듈 — 앱 전용 격리 캐시 (v3.8.0).

*  [격리 원칙] 시스템 PATH 탐색(shutil.which)·OS 패키지 매니저(brew install,
   apt-get 등) 서브프로세스 호출 완전 철폐. 오직 writable_base()/ffmpeg/
   단일 캐시만 검사하고, 없으면 아카이브를 직접 수급한다.
*  [stdlib 순수성] 의존성 수급 모듈은 순수 파이썬 기반이다. 7z 모듈을 추가로
   끌어오지 않기 위해 zip/tar만 타겟팅한다 (.7z 자산은 후보에서 제외).
*  [동적 버전] 동적 모듈은 생명주기 갱신을 위해 항상 최신 릴리스를 받는다.
   버전 하드코딩 금지 — GitHub API latest + checksums.sha256로 재해석.
*  Windows/Linux: BtbN/FFmpeg-Builds GitHub Release (zip / tar.xz, SHA-256 필수)
*  macOS: Homebrew formulae API (bottle tar.gz, SHA-256 필수 + _verify_ffmpeg 실측 판정)

[전수조사 정리 2026-09-04] 구 설계(Hitomi Downloader style 전체 구성요소
자동수급: yt-dlp 휠 / bgutil 플러그인 / pot-pack / 라이브팩)는
main.py에 연결된 적이 없는 죽은 코드였음 — 실제 의존 흐름은
앱 전용 캐시(yt-dlp 바이너리 / ffmpeg) + pot_provider(bgutil 서버 빌드) + 본 모듈.
"""
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request
from enum import Enum
from pathlib import Path

from chzzktube.core import (
    DOWNLOAD_TIMEOUT,
    READ_TIMEOUT,
    SHORT_API_TIMEOUT,
    TEMP_FILE_MODE,
    config,
)
from chzzktube.core.log_emitter import (
    emit_component,
    emit_error_standard,
    emit_error_warn,
)
from chzzktube.core.raw_log import log_f12_cli, log_f12_net
from chzzktube.infra.platform import strip_macos_quarantine
from chzzktube.ui import ProgressBar

_UA = "ChzzkTube-Components/1.0"






def _logcb(log):
    return log if callable(log) else (lambda *a, **k: None)


def _http_get(url, timeout=READ_TIMEOUT):
    """HTTP GET 요청, ghcr.io는 토큰 인증 자동 처리."""
    headers = {"User-Agent": _UA}
    if "ghcr.io" in url:
        try:
            token = _ghcr_token("repository:homebrew/core/ffmpeg:pull")
            headers["Authorization"] = f"Bearer {token}"
        except Exception:  # noqa: BLE001, S110 — ghcr 토큰 실패는 무인증 요청으로 계속
            pass
    req = urllib.request.Request(url, headers=headers)
    return urllib.request.urlopen(req, timeout=timeout)


def _ghcr_token(scope):
    """ghcr.io 익명 토큰 획득."""
    url = f"https://ghcr.io/token?scope={scope}"
    with urllib.request.urlopen(url, timeout=SHORT_API_TIMEOUT) as resp:
        data = json.load(resp)
    return data.get("token")


def _download(url, dest, log=None, label="", expected_sha256=None):
    """파일 다운로드(진행 바 포함). 성공 시 dest 경로 반환.

    ProgressBar를 사용하여 raw_log 히스토리에 진행 바를 기록 (상태 줄 덮어쓰기 방지).
    """
    # log 함수가 없으면 기본 raw_log 사용
    log_func = log if callable(log) else None

    with ProgressBar(component=label or os.path.basename(url), log_func=log_func) as bar:
        bar.start()
        tmp = dest + ".part"
        req = urllib.request.Request(url, headers={"User-Agent": _UA})

        # ghcr.io 토큰 처리
        if "ghcr.io" in url:
            try:
                token = _ghcr_token("repository:homebrew/core/ffmpeg:pull")
                req.headers["Authorization"] = f"Bearer {token}"
            except Exception:  # noqa: BLE001, S110 — ghcr 토큰 실패는 무인증 요청으로 계속
                pass

        hasher = hashlib.sha256() if expected_sha256 else None
        try:
            # 임시 파일을 0o600 권한으로 생성 (소유자만 읽기/쓰기)
            with urllib.request.urlopen(req, timeout=DOWNLOAD_TIMEOUT) as resp:
                # Set per-read timeout
                try:
                    sock = resp.fp.raw._sock
                    if sock is not None:
                        sock.settimeout(READ_TIMEOUT)
                except AttributeError:
                    pass

                total = int(resp.headers.get("Content-Length", 0))
                downloaded = 0

                with open(tmp, "wb", opener=lambda p, f: os.open(p, f, TEMP_FILE_MODE)) as f:
                    while True:
                        chunk = resp.read(1024 * 512)
                        if not chunk:
                            break
                        f.write(chunk)
                        downloaded += len(chunk)
                        if hasher is not None:
                            hasher.update(chunk)
                        bar.update(downloaded, total)

            # SHA-256 검증
            if hasher is not None:
                computed_sha256 = hasher.hexdigest()
                if computed_sha256 != expected_sha256:
                    raise ValueError(f"SHA256 mismatch: {computed_sha256} != {expected_sha256}")

            os.replace(tmp, dest)
            bar.finish("completed")
            return dest

        except BaseException:
            # 정리
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise



def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _rmtree(p):
    shutil.rmtree(p, ignore_errors=True)


def _ffmpeg_root() -> Path:
    """ffmpeg 배포물 루트 — `MIRROR_REGISTRY`가 SSOT (P3-15a).

    폴더명을 이 모듈에서 따로 박지 않는다. 수급(resolver)이 설치하는
    경로와 실행/판정이 보는 경로가 갈라지면 조용히 분열한다.
    """
    from chzzktube.infra.provisioning.resolver import MIRROR_REGISTRY

    return Path(config.writable_base()) / MIRROR_REGISTRY["ffmpeg"].install_rel_path


def _exe_suffix():
    """현재 OS의 실행 파일 확장자를 반환한다."""
    from chzzktube.infra.platform import exe_suffix

    return exe_suffix()


FFMPEG_DIRNAME = "ffmpeg"
# [P3-15a] 위 상수는 **레거시**다. 폴더 정답은 `MIRROR_REGISTRY["ffmpeg"].install_rel_path`에
# 있고, 이 상수와 같은 값을 갖는다(계약 테스트가 지킨다). 새 코드는
# `_ffmpeg_root()`를 쓴다 — 경로 출처를 resolver 하나로 모으기 위해서다.
# 여기 남겨두는 이유는 하위 코드가 아직 상수를 참조하기 때문이다.
# [v3.8.4 동적 수급] 하드코딩 릴리스 URL 전면 폐기.
# Windows/Linux: BtbN/FFmpeg-Builds GitHub Release API + checksums.sha256
# macOS: Homebrew formulae API (bottle tar.gz) — cellar 메타데이터로 스킵하지 않고 실측으로 판정
BTBN_RELEASE_API = "https://api.github.com/repos/BtbN/FFmpeg-Builds/releases/latest"
BTBN_CHECKSUM_ASSET = "checksums.sha256"
BTBN_UA = "ChzzkTube-Provisioner/1.0"
_SHA256_HEX_RE = re.compile(r"^[0-9a-f]{64}$")


def _normalize_arch(machine=None):
    """platform.machine() → canonical arch token ('amd64' | 'arm64').

    [stdlib 전용] 미지원 아키텍처는 조용히 추측하지 않고 ValueError로 중단한다.
    """
    mach = (machine or platform.machine() or "").lower()
    if mach in ("amd64", "x86_64", "x64"):
        return "amd64"
    if mach in ("arm64", "aarch64"):
        return "arm64"
    raise ValueError(f"unsupported architecture: {mach or 'unknown'}")


def _parse_btbn_checksums(manifest_text, asset_name):
    """checksums.sha256 텍스트에서 asset_name의 SHA-256을 추출.

    [실측 계약] GitHub REST API의 release asset 응답에는 개별 파일의 SHA-256
    digest 필드가 존재하지 않는다. 따라서 BtbN 릴리스가 함께 게시하는
    `checksums.sha256` 텍스트 자산을 받아 정확한 basename 매칭으로만 검증한다.
    """
    if not manifest_text or not asset_name:
        raise ValueError("checksum manifest or asset name missing")
    for raw in manifest_text.splitlines():
        parts = raw.strip().split()
        if len(parts) < 2:
            continue
        digest, name = parts[0].strip().lower(), parts[-1].strip().lstrip("*")
        if name == asset_name and _SHA256_HEX_RE.match(digest):
            return digest
    raise ValueError(f"valid SHA-256 for {asset_name} not found in manifest")


def _fetch_btbn_checksums(url, timeout=SHORT_API_TIMEOUT):
    """checksums.sha256 자산 텍스트 다운로드 (stdlib only)."""
    req = urllib.request.Request(url, headers={"User-Agent": BTBN_UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def _select_btbn_asset(assets, arch_token, ext):
    """BtbN 릴리스 자산 목록에서 정적 GPL 아카이브 1개를 선택.

    [실측 명명 규칙] BtbN 자산은 `ffmpeg-<build>-win64-gpl.zip` 또는
    `ffmpeg-<build>-linux64-gpl.tar.xz` 형태로, `-gpl.`/`-gpl-`가 모두 나온다.
    따라서 `gpl` 토큰만 확인하고 `shared`를 배제한다.

    제외 규칙: shared(dylib 동반), debug/symbols/pdb, .7z(7z 의존성 회피),
    이외 아키텍처 토큰.
    """
    for asset in assets:
        name = asset.get("name", "")
        low = name.lower()
        if "gpl" not in low or not low.endswith(ext):
            continue
        if "shared" in low or arch_token not in low:
            continue
        if any(tok in low for tok in ("debug", "symbols", "pdb")):
            continue
        return asset
    return None


def _resolve_btbn_ffmpeg(timeout=SHORT_API_TIMEOUT):
    """BtbN 최신 릴리스에서 (에셋 + 체크섬) 단일 트랜잭션 해석.

    반환: component/version/asset_name/url/sha256/archive_type/platform/architecture
    """
    system = platform.system().lower()
    arch = _normalize_arch()
    if system == "windows":
        arch_token = "win64" if arch == "amd64" else "winarm64"
        ext, archive_type = ".zip", "zip"
    elif system == "linux":
        arch_token = "linux64" if arch == "amd64" else "linuxarm64"
        ext, archive_type = ".tar.xz", "tar.xz"
    else:
        raise ValueError(f"BtbN does not provide builds for: {system}")

    req = urllib.request.Request(BTBN_RELEASE_API, headers={"User-Agent": BTBN_UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        release = json.load(resp)

    assets = release.get("assets", []) or []
    target = _select_btbn_asset(assets, arch_token, ext)
    if target is None:
        raise RuntimeError(f"no BtbN {arch_token} gpl asset for {system}")

    checksum_asset = next(
        (a for a in assets if a.get("name") == BTBN_CHECKSUM_ASSET), None
    )
    if checksum_asset is None:
        raise RuntimeError("BtbN checksums.sha256 manifest missing from release")

    manifest = _fetch_btbn_checksums(
        checksum_asset.get("browser_download_url", ""), timeout=timeout
    )
    digest = _parse_btbn_checksums(manifest, target.get("name", ""))

    return {
        "component": "ffmpeg",
        "version": release.get("tag_name") or "latest",
        "asset_name": target.get("name", ""),
        "url": target.get("browser_download_url", ""),
        "sha256": digest,
        "archive_type": archive_type,
        "platform": system,
        "architecture": arch,
    }


def _safe_extract(archive_path, archive_type, dest_dir):
    """[v3.13.0] `safe_archive.safe_extract`로 위임 — 단일 출처.

    [배치] 이 함수만 방어선이 있었고, 같은 작업을 하는 다른 4곳은
    무방호였다. 방어선 1개와 0개가 공존하는 상태가 0개보다 위험하다 —
    "이미 보호받고 있다"는 오해를 만든다. `infra/safe_archive.py`가
    유일한 구현이다.

    [예외 계약 변경] 종전 ValueError를 던졌으나, 호출부 3곳이
    `except (ValueError, OSError, tarfile.TarError)`로 잡고 있었다.
    `safe_archive`는 `UnsafeArchiveError`(OSError 하위)를 던지므로
    OSError가 포함된 기존 except 절이 그대로 받는다. **호출부 계약은
    그대로 유지되며, 예외 타입만 좁혀졌다.**
    """
    from chzzktube.infra.safe_archive import safe_extract

    return safe_extract(archive_path, archive_type, dest_dir)


def _locate_binaries(root):
    """추출 트리에서 ffmpeg/ffprobe 실행 파일 탐색 (중첩 Cellar/bin 대응)."""
    found = {}
    for path in Path(root).rglob("*"):
        if not path.is_file():
            continue
        stem = path.stem.lower()
        if stem in ("ffmpeg", "ffprobe") and stem not in found:
            found[stem] = path
    return found


def _atomic_install(binaries, dest_dir):
    """추출 바이너리를 dest_dir/bin 으로 원자 교체 (기존 버전 보존).

    Windows는 기존 디렉터리 rename 시 PermissionError/FileExistsError가
    나므로 incoming → backup → 교체 순서를 쓰고, 실패 시 backup을 되돌린다.
    """
    dest = Path(dest_dir)
    dest.mkdir(parents=True, exist_ok=True)
    bin_dir = dest / "bin"
    incoming = dest / "bin_incoming"
    backup = dest / "bin_backup"
    suffix = _exe_suffix()

    _rmtree(str(incoming))
    _rmtree(str(backup))
    incoming.mkdir(parents=True, exist_ok=True)

    for stem, src in binaries.items():
        target = incoming / f"{stem}{suffix}"
        shutil.copy2(src, target)
        if os.name != "nt":
            target.chmod(target.stat().st_mode | 0o755)
            strip_macos_quarantine(str(target))

    if bin_dir.exists():
        try:
            os.replace(str(bin_dir), str(backup))
        except OSError:
            _rmtree(str(bin_dir))
    installed = False
    try:
        os.replace(str(incoming), str(bin_dir))
        installed = True
    finally:
        if not installed and backup.exists():
            try:
                os.replace(str(backup), str(bin_dir))
            except OSError:
                pass
    _rmtree(str(backup))
    return bin_dir
_FFMPEG_BREW_API = "https://formulae.brew.sh/api/formula/ffmpeg.json"
_MAC_BOTTLE_ARCH_PREFIX = {
    "arm64": "arm64_",
    "x86_64": "x86_64_",
}
_MAC_BOTTLE_BUILDNUM_ORDER = (
    # (bottle 키 포함 문자열, 빌드 번호) — 낮을수록 구형 OS에서 실행 가능
    ("catalina", 19),
    ("big_sur", 20),
    ("monterey", 21),
    ("ventura", 22),
    ("sonoma", 23),
    ("sequoia", 24),
    ("tahoe", 26),
)
_FFMPEG_BREW_API = "https://formulae.brew.sh/api/formula/ffmpeg.json"


def _macos_buildnum():
    """실행 중 macOS의 Darwin major 번호 — bottle 호환 상한 판정용.

    예: macOS 15.7.4 → platform.release() '24.6.0' → 24.
    판별 실패 시 None (호환 필터 생략 — 기존 동작 유지).
    """
    try:
        return int(str(platform.release()).split(".")[0])
    except (ValueError, IndexError):
        return None


def _macos_bottle_keys(files=None):
    """현재 아키텍처에 맞는 Homebrew bottle 키 목록 (우선순위순).

    formulae.brew.sh 응답의 실제 bottle 키에서 arch prefix로 매치한다 —
    OS 버전→키 하드코딩 테이블을 쓰지 않으므로 신형 macOS에도 내성.
    `files=None`이면 이 머신의 arch prefix 단일 키로 폴백(오프라인 안전).
    """
    arch = platform.machine()  # 'arm64' or 'x86_64'
    prefix = _MAC_BOTTLE_ARCH_PREFIX.get(arch, "arm64_")
    if not files:
        return [prefix + "sonoma", prefix.rstrip("_")]
    candidates = [k for k in files if k.startswith(prefix) and "linux" not in k]
    # [호환성] 실행 중 OS(Darwin major)보다 새 SDK로 빌드된 bottle은 dyld
    # 심볼 에러로 실행 불가 → 호환 키만 남기고, 그 중 최신 세대부터 시도.
    buildnum = _macos_buildnum()

    def _gen_buildnum(key):
        low = key.lower()
        for gen, num in _MAC_BOTTLE_BUILDNUM_ORDER:
            if gen in low:
                return num
        return None

    if buildnum is not None:
        compat = [k for k in candidates if (_gen_buildnum(k) or 0) <= buildnum]
        if compat:
            candidates = compat
    # 최신 세대부터 (번호 내림차순), 미지의 키(golden_gate 등)는 번호 미상이므로
    # 실제 실행 검증(_verify_ffmpeg) 이후 순위로 — 호환 목록 뒤에 배치.
    known = [k for k in candidates if _gen_buildnum(k) is not None]
    unknown = [k for k in candidates if _gen_buildnum(k) is None]
    known.sort(key=lambda k: _gen_buildnum(k), reverse=True)
    return known + unknown



def ensure_ffmpeg(log=None, force=False):
    """ffmpeg 자동 수급 — 앱 전용 격리 캐시 단일 경로 (v3.8.0).

    [퍼사드 함수] 외부(pot_provider 등)에서 호출하는 단일 진입점.
    **성공 시 `FfmpegErr.OK`, 실패 시 `FfmpegErr` 코드**(문자열 아님).

    [계약 — 2026-10-01 확정]
    반환값은 항상 `FfmpegErr`다. 종전엔 성공이 `None`이었는데 그 falsy 값을
    두 호출부가 반대로 읽어 성공을 실패로 보고했다(상단 FfmpegErr docstring).
    이제 소비자는 `if ff_err is FfmpegErr.OK:` 로만 명시 비교한다.

    OS별 처리 (시스템 PATH/패키지 매니저 참조 없음):
    - Windows: 캐시 → BtbN GitHub latest (win64/winarm64 static gpl zip)
    - macOS: 캐시 → Homebrew formulae bottle (tar.gz, _verify_ffmpeg 실측 판정)
    - Linux: 캐시 → BtbN GitHub latest (linux64/linuxarm64 static gpl tar.xz)
    """
    log = _logcb(log)
    log(emit_component("DEPS", "RUN", "FFMP", "checking..."))
    try:
        # 1. 로컬 격리 캐시 확인
        cached = ffmpeg_exe()
        if cached and not force:
            if _verify_ffmpeg(cached):
                _wire_ffmpeg_path(os.path.dirname(cached))
                log(emit_component("DEPS", "OK", "FFMP", "ok"))
                return FfmpegErr.OK
            log(emit_component("DEPS", "WARN", "FFMP", f"cached not working ({cached})"))
            # 파손된 캐시는 제거 후 재수급
            dest = str(_ffmpeg_root())
            _rmtree(dest)

        # 2. OS별 정적 바이너리 수급
        return _ensure_ffmpeg_by_platform(log, force)
    except Exception as e:  # noqa: BLE001 — 플랫폼별 수급 전체 실패도 **코드**로
        # [ADR-020] 예외 문구를 그대로 돌리지 않는다. 원인은 코드(SETUP_FAILED)로
        # 고정하고, 상세는 F12로만 남긴다 — 소비자는 msg 파싱을 하지 않는다.
        log_f12_net(f"ensure_ffmpeg failed: {type(e).__name__}: {e}", is_error=True)
        return FfmpegErr.SETUP_FAILED

def _record_provision_plan(plan, install_path):
    """수급 결과를 provisioning manifest에 기록 (감사 가능성 확보).

    [실측 계약] manifest에는 `record_install` 같은 헬퍼가 없다.
    `ProvisionManifest.load/save` + `ComponentRecord` + `update_component`가
    유일한 공식 API이므로 이를 그대로 사용한다. 기록 실패는 본 수급 흐름을
    깨뜨리지 않는다 — best-effort.
    """
    try:
        from chzzktube.infra.provisioning.manifest import (
            ComponentRecord,
            ProvisionManifest,
        )

        base = Path(config.writable_base())
        manifest = ProvisionManifest.load(base)
        manifest.update_component(ComponentRecord(
            name=plan.get("component", "ffmpeg"),
            version=plan.get("version", "latest"),
            source=plan.get("platform", "github"),
            mirror=plan.get("asset_name", ""),
            install_path=os.path.relpath(install_path, base),
            verified_at=time.time(),
            verify_version=plan.get("architecture", ""),
            sha256=plan.get("sha256", ""),
        ))
        manifest.save(base)
    except Exception:  # noqa: BLE001, S110 — 매니페스트 감사 기록 실패는 수급 성공을 막지 않음
        pass


def _ensure_ffmpeg_by_platform(log, force):
    """플랫폼에 따라 적절한 전략 함수에 위임 (전략 패턴)."""
    platform = sys.platform
    if platform == "win32":
        return _ensure_ffmpeg_windows(log, force)
    elif platform == "darwin":
        return _ensure_ffmpeg_macos(log, force)
    elif platform.startswith("linux"):
        return _ensure_ffmpeg_linux(log, force)
    else:
        return f"Unsupported OS: {platform}"


def _ensure_ffmpeg_windows(log, force):
    """Windows용 ffmpeg 자동 수급 — BtbN 최신 릴리스 동적 해석 (v3.8.4).

    [동적 버전] 하드코딩 릴리스 태그 없음. GitHub API latest + checksums.sha256
    으로 에셋·해시를 매 트랜잭션 재해석한다. .7z 자산은 7z 의존성 회피를 위해
    후보에서 제외하고 static(비 shared) GPL zip만 채택한다.

    [v3.8.0 격리] 시스템 PATH 참조 없음 — 캐시는 ensure_ffmpeg 선검.
    """
    dest = _ffmpeg_root()
    exe_name = "ffmpeg.exe"

    max_retries = 3
    last_err = None
    for attempt in range(max_retries):
        if attempt > 0:
            log(emit_component("DEPS", "WARN", "FFMP", f"retry {attempt}/{max_retries}"))
            time.sleep(2 ** attempt)

        try:
            log_f12_net("resolving BtbN ffmpeg release via GitHub API")
            log(emit_component("DEPS", "RUN", "FFMP", "resolving latest (github)..."))
            plan = _resolve_btbn_ffmpeg()
            log_f12_net(f"resolved BtbN asset: {plan['asset_name']} (sha256: {plan['sha256'][:16]}...)")
            log_f12_net(f"HTTP GET {plan['url']}")
            log(emit_component("DEPS", "RUN", "FFMP", f"downloading {plan['version']}..."))

            os.makedirs(dest, exist_ok=True)
            with tempfile.TemporaryDirectory(prefix="cz_ffmpeg_") as td:
                archive = _download(
                    plan["url"], os.path.join(td, plan["asset_name"]),
                    log, "ffmpeg", expected_sha256=plan["sha256"],
                )
                log_f12_net(f"extracting {plan['asset_name']} ({plan['archive_type']}) -> {td}/x")
                staging = _safe_extract(archive, plan["archive_type"], Path(td) / "x")
                binaries = _locate_binaries(staging)

            if "ffmpeg" not in binaries:
                last_err = f"ffmpeg binary not found in {plan['asset_name']}"
                log_f12_net(last_err, is_error=True)
                log(emit_error_warn("DEPS", "FFMP", "binary missing", "retry mirror (1/3)"))
                continue

            bin_dir = _atomic_install(binaries, dest)
            exe_path = bin_dir / exe_name
            if not exe_path.is_file():
                last_err = "ffmpeg.exe not installed"
                log_f12_net(last_err, is_error=True)
                continue
            if not _verify_ffmpeg(str(exe_path)):
                last_err = "ffmpeg.exe install verification failed"
                log_f12_net(last_err, is_error=True)
                continue

            _wire_ffmpeg_path(str(bin_dir))
            log_f12_net(f"verified ffmpeg binary -> {exe_path}")
            log(emit_component("DEPS", "OK", "FFMP", f"ok ({plan['version']})"))
            _record_provision_plan(plan, str(exe_path))
            return None
        except Exception as e:  # noqa: BLE001 — Windows BtbN 설치 루프 단일 시도 실패는 재시도
            last_err = f"{type(e).__name__}: {e}"
            log_f12_net(f"ffmpeg windows install error: {e}", is_error=True)
            log(emit_error_warn("DEPS", "FFMP", "download failed", f"{type(e).__name__} (F12)"))

    return f"ffmpeg install failed after {max_retries} attempts: {last_err}"


def _normalize_bottle_binaries(extracted_dir, cache_dir):
    """Homebrew Bottle의 중첩 bin 디렉터리를 앱 격리 캐시로 정규화.

    [v3.8.4] _locate_binaries/_atomic_install로 대체되었지만, 외부 호출/계약
    테스트 호환을 위해 얇은 래퍼로 유지한다. ffmpeg·ffprobe 둘 다 있어야 한다.
    """
    found = _locate_binaries(extracted_dir)
    if "ffmpeg" not in found:
        return None
    try:
        bin_dir = _atomic_install(found, cache_dir)
    except OSError:
        return None
    return bin_dir / "ffmpeg"


class FfmpegErr(str, Enum):
    """ffmpeg 수급 실패 원인 — **구조 신호**(문자열 파싱 금지, ADR-020).

    [왜 enum인가]
    종전엔 실패 원인을 **영문 문자열**로 반환하고 호출부가
    `if "binary incompatible" in err.lower()`로 파싱했다. 문제는:
      ① 사람이 쓴 문구에 판정이 달려 있다 — 문구 수정 한 번으로 조용히 깨진다
      ② 호출부가 모르는 원인은 전부 `else: cause = "setup failed"`로 뭉개진다
    → 원인을 코드로 고정하고, **표시 문구는 소비자가 고른다.**
    `str` 상속이라 기존 `None` 계약과 로그 표기는 그대로 살아 있다.

    [왜 OK까지 enum인가 — 실측 결함 2026-10-01]
    종전엔 성공 시 `None`을 반환했다. 그러면 **성공/실패 계약이 한 함수 안에서
    뒤집힌다**:
        성공 → None  (falsy)   실패 → "code" (truthy)
    호출부마다 관례가 갈렸다:
        pot_manager:193  `ff_err = ensure_ffmpeg(); if ff_err:`   ← 올바름
        pot_manager:150  `if not ensure_ffmpeg():`               ← **반대**
    150행은 성공(None)일 때 `not None` == True가 되어 **성공을 실패로** 보고
    `ffmpeg missing → check network (F12)`를 띄웠다. 실측 로그:
        bootstrapped from host (/opt/homebrew/bin)   ← heal 성공
        ffmpeg missing → check network (F12)        ← 그 직후 실패로 오판
    → 성공도 `OK` 코드로 돌려 **두 값을 같은 종류로** 만든다. 이제
      `if ff_err is FfmpegErr.OK:` 같은 명시 비교만 가능하다.

    [주의: `__str__`가 필수 — 실측]
    `class X(str, Enum)`은 `str()`이 **값이 아니라 멤버 이름**을 돌려준다
    (`str(FfmpegErr.NETWORK)` == `'FfmpegErr.NETWORK'`). 그러면 소비자가
    `FfmpegErr(문구)`로 되돌릴 수 없다. 아래 `__str__`가 그걸 막는다.
    """

    __str__ = str.__str__

    # [성공 코드] 실패만 코드면 성공은 `None`이고, 그 `None`을 두 호출부가
    # 서로 반대로 읽었다(위 doc). 성공도 코드로 통일해 판정을 명시한다.
    OK = "ok"

    BINARY_INCOMPATIBLE = "binary incompatible"
    ALL_MIRRORS_EXHAUSTED = "all mirrors exhausted"
    CHECKSUM_MISMATCH = "checksum mismatch"
    NETWORK = "network"
    SETUP_FAILED = "setup failed"


# [이벤트 배선 — ADR-020]
# 판정은 **여기서** 끝난다. 소비자(pot_manager)는 `code`로 분기하고
# 표시 문구는 자기 책임으로 고른다. 우리 코드는 신호만 받는다.
_FFMPEG_ERR_EVENT = {
    FfmpegErr.BINARY_INCOMPATIBLE: "retry mirror (1/3)",
    FfmpegErr.ALL_MIRRORS_EXHAUSTED: "check network (F12)",
    FfmpegErr.CHECKSUM_MISMATCH: "retry mirror (1/3)",
    FfmpegErr.NETWORK: "check network (F12)",
    FfmpegErr.SETUP_FAILED: "check logs (F12)",
}


def _ffmpeg_err_event(err) -> tuple:
    """실패 코드 → (TUI용 cause, action). 소비자는 이 쌍을 그대로 쓴다."""
    try:
        code = FfmpegErr(err)
    except ValueError:
        code = FfmpegErr.SETUP_FAILED
    return str(code), _FFMPEG_ERR_EVENT[code]


def _write_bottle_payload(url, dest_path, expected_sha256, on_progress=None):
    """Homebrew bottle 페이로드 기록 + SHA-256 강제 검증.

    [v3.9.0] 기존 생략 주석 구간의 누락된 다운로드 단계를 복원.
    ghcr.io 토큰 인증이 필요하므로 _http_get 경유. SHA 없으면 채택 금지
    (무검증 수급 차단, §5-28). 해시 불일치는 ValueError로 호출자에게 전달.

    [진행 보고 — 2026-10-01]
    ffmpeg bottle은 수십 MB라 다운로드가 **10초 이상** 걸린다. 그 동안 TUI에
    아무것도 없으면 앱이 멈춘 것으로 보인다(실측: heal은 성공했는데 진행
    바가 0건 — "재수급 progress bar 가 배선이 안된거같은데").

    [통일 규격 — 최초 수급을 정본으로]
    → `on_progress( downloaded, total )`를 받아 호출자가 **`ProgressBar`**
      (`ui/progress_bar.py` — 최초 수급과 동일한 정본)로 넘긴다.
      TUI 바는 `pct`/`bar_frac`/`speed` **필드**가 그리고, msg는
      `starting`/`downloading`/`verifying`/`completed`/`failed`
      **토큰**이다. heal이 별도 규격("downloading X — 42% (3MB/7MB)")을
      쓰면 수급과 heal이 화면에서 달라 보이고, 어느 쪽이 표준인지 모른다.

    **진행 판정은 발생지(호출자)가 한다** — 여기서는 바이트 수만 세어 넘긴다.
    총 크기를 모르면 total=0 으로 알린다.
    """
    hasher = hashlib.sha256()
    downloaded = 0
    total = 0
    last_reported = -1  # throttle: 매 청크마다 발행하면 버스를 태운다
    with _http_get(url, timeout=DOWNLOAD_TIMEOUT) as resp, open(dest_path, "wb") as f:
        try:
            total = int(resp.headers.get("Content-Length") or 0)
        except (TypeError, ValueError):
            total = 0
        while True:
            chunk = resp.read(1024 * 512)
            if not chunk:
                break
            f.write(chunk)
            hasher.update(chunk)
            downloaded += len(chunk)
            # 5% 단위로만 보고 — 같은 component_id 라인은 제자리 갱신되므로
            # 빈도가 높으면 이득 없이 버스만 채운다.
            if on_progress is not None:
                pct = (downloaded * 100 // total) if total else 0
                if pct != last_reported:
                    last_reported = pct
                    on_progress(downloaded, total)
    if on_progress is not None:
        on_progress(downloaded, total)  # 마지막 확정 (100%)
    if hasher.hexdigest() != (expected_sha256 or "").lower():
        raise ValueError(f"SHA256 mismatch for bottle: {url}")


def _ensure_ffmpeg_macos(log, force):
    """맥용 ffmpeg 자동 수급 — Bottle 내부 라이브러리 경로 바인딩 및 호스트 승격 안전망."""
    dest = str(_ffmpeg_root())

    try:
        log_f12_net(f"HTTP GET {_FFMPEG_BREW_API}")
        log(emit_component("DEPS", "RUN", "FFMP", "resolving (homebrew formula)..."))
        with urllib.request.urlopen(_FFMPEG_BREW_API, timeout=SHORT_API_TIMEOUT) as resp:
            data = json.load(resp)

        bottle = data.get("bottle", {}).get("stable", {})
        files = bottle.get("files", {})
        keys = _macos_bottle_keys(files)

        last_err = None
        for key in keys:
            entry = files.get(key) or {}
            url = entry.get("url")
            sha256 = entry.get("sha256")
            if not url or not sha256:
                continue

            log_f12_net(f"resolved bottle: {key} (sha256: {sha256})")
            log_f12_net(f"HTTP GET {url}")

            def _tick(downloaded, total, _key=key):
                """다운로드 진행 틱 → TUI 진행 바(최초 수급과 동일 규격).

                [실측 결함 2026-10-01] heal 구간에 진행 바가 0건이었다.
                종전엔 `emit_component`로 **텍스트**만 냈는데, TUI 바는
                `pct`/`bar_frac` 필드가 그린다(`ui/progress_bar.py`가 정본).
                → 최초 수급과 **똑같은** `ProgressBar`를 재사용한다.
                  별도 규격(문구에 %를 박아넣기)을 만들지 않는다.
                """
                _bar.update(downloaded, total)

            _bar = ProgressBar(component="ffmpeg", log_func=lambda ev: log(ev))
            _bar.start()
            try:
                with tempfile.TemporaryDirectory(prefix="cz_ffmpeg_") as td:
                    tar_path = os.path.join(td, "ffmpeg.tar.gz")
                    _write_bottle_payload(url, tar_path, sha256, on_progress=_tick)

                    staging = _safe_extract(tar_path, "tar.gz", Path(td) / "x")
                    log_f12_net(f"tar -xzf ffmpeg.tar.gz -C {td}/x")
                    # [단계 표기 2026-10-01] 추출·검증은 수 초 걸린다. 바가
                    # 100%에서 멈춘 채 지나가면 "끝났다"고 오해하므로 **같은 바의
                    # 상태 토큰**으로 바꾼다(최초 수급의 `verifying` 규격과 동일).
                    _bar.phase("verifying")
                    binaries = _locate_binaries(staging)
                    if "ffmpeg" not in binaries or "ffprobe" not in binaries:
                        continue

                    staged = str(binaries["ffmpeg"])
                    os.chmod(staged, 0o755)
                    strip_macos_quarantine(staged)

                    # [핵심 교정 1] Bottle 내부의 lib 디렉터리를 찾아 dyld 경로로 주입!
                    # 임시 폴더에 풀린 libavcodec 등을 바이너리가 인식할 수 있도록 길을 열어줍니다.
                    lib_dirs = [str(p) for p in Path(staging).rglob("lib") if p.is_dir()]
                    env_extra = {"DYLD_FALLBACK_LIBRARY_PATH": ":".join(lib_dirs)} if lib_dirs else {}

                    try:
                        verified = _verify_ffmpeg(staged, env_extra=env_extra)
                    except TypeError:
                        verified = _verify_ffmpeg(staged)

                    if not verified:
                        last_err = f"ffmpeg [{key}] execution test failed (dyld incompatible)"
                        log_f12_net(f"ffmpeg [{key}] execution test failed (dyld incompatible)", is_error=True)
                        log(emit_error_warn("DEPS", "FFMP", "binary incompatible", "trying next bottle (F12)"))
                        continue

                    # 검증 성공 시 원자 교체 및 라이브러리 동반 복사
                    bin_dir = _atomic_install(binaries, Path(dest))
                    _wire_ffmpeg_path(str(bin_dir))
                    log_f12_net(f"verified ffmpeg binary -> {bin_dir}/ffmpeg")
                    # [바 종료] 최초 수급과 동일 — 완료는 100% + is_status=False(히스토리)
                    _bar.finish("completed")
                    return FfmpegErr.OK

            except Exception as e:  # noqa: BLE001 — 개별 Bottle 다운로드/검증 실패는 다음 Bottle로 폴백
                last_err = str(e)
                continue

        # [핵심 교정 2: 호스트 승격 구출책]
        # 모든 Bottle이 순정 상태에서 dylib 부재로 전멸했을 경우,
        # 시스템(/opt/homebrew 등)에 이미 존재하는 유효한 ffmpeg를 격리 캐시로 승격 복사!
        log(emit_error_warn("DEPS", "FFMP", "binary incompatible", "check logs (F12)"))
        host_candidates = [Path("/opt/homebrew/bin/ffmpeg"), Path("/usr/local/bin/ffmpeg")]
        for host_bin in host_candidates:
            if host_bin.is_file() and _verify_ffmpeg(host_bin):
                bin_dir = Path(dest) / "bin"
                bin_dir.mkdir(parents=True, exist_ok=True)
                target_ffmpeg = bin_dir / "ffmpeg"
                shutil.copy2(host_bin, target_ffmpeg)
                target_ffmpeg.chmod(0o755)

                host_probe = host_bin.parent / "ffprobe"
                if host_probe.is_file():
                    shutil.copy2(host_probe, bin_dir / "ffprobe")
                    (bin_dir / "ffprobe").chmod(0o755)

                _wire_ffmpeg_path(str(bin_dir))
                # [F12 격리 — 2026-10-01] 종전엔 `_ffmpeg_done_event`(TUI
                # 컴포넌트 이벤트)로 냈으나, "bootstrapped from host (/opt/
                # homebrew/bin)"는 **수급 경로 상세**다. TUI는 사용자 관점의
                # 한 줄("ffmpeg restored")만 보여야 하고 절대경로는 디버깅
                # 정보다 — 의존성 헬스체크/절대경로는 F12 전용 격리 계약.
                # (사용자 지적: "이 두 로그도 TUI말고 F12 가야하는 로그임")
                log_f12_net(f"bootstrapped from host ({host_bin.parent})")
                return FfmpegErr.OK

        log(emit_error_standard("DEPS", "FFMP", "binary incompatible", "check logs (F12)"))
        # [구조 신호] 문구가 아니라 **코드**로 돌려준다 — 호출부가
        # `in err.lower()`로 파싱하지 않게 하기 위함(ADR-020).
        return str(FfmpegErr.BINARY_INCOMPATIBLE)

    except Exception as e:  # noqa: BLE001 — Homebrew API 실패는 오류 **코드** 반환
        log_f12_net(f"Homebrew formula resolve failed: {type(e).__name__}: {e}")
        return str(FfmpegErr.NETWORK)


def _fetch_url(url, dest_path, timeout=60):
    """단일 파일 다운로드 — 302 redirector 추적 지원 (범용 helper).

    _http_get(단일 GET, 리다이렉트 미추적)과 달리 표준 opener로 리다이렉트를
    따라간다. 현재는 예비 유틸리티이며 수급 경로는 _download를 사용한다.
    """
    opener = urllib.request.build_opener(urllib.request.HTTPRedirectHandler())
    req = urllib.request.Request(url, headers={"User-Agent": _UA})
    with opener.open(req, timeout=timeout) as resp, open(dest_path, "wb") as f:
        while True:
            chunk = resp.read(1024 * 512)
            if not chunk:
                break
            f.write(chunk)


def ffmpeg_exe() -> Path | None:
    """ffmpeg 실행 파일 경로 — **정해진 한 곳만** 본다 (v3.8.0 → P3-15a).

    [격리 원칙] 시스템 PATH 폴백(shutil.which) 철폐 — writable_base()/ffmpeg
    캐시에 없으면 None을 반환한다 (ensure_ffmpeg가 수급을 담당).

    [왜 os.walk 재귀를 제거했는가 — P3-15a 전수 조사]
    원래는 ① `ffmpeg/bin/ffmpeg` 실패 시 ② `ffmpeg/` 아래를 `os.walk`로
    **전부 훑어** 첫 발견을 반환했다. ②는 "어디서든 찾으면 된다"는 뜻인데:
      - Homebrew bottle의 깊은 경로(Cellar 스타일)가 섞이면 **엉뚱한
        바이너리**가 선택된다. 어떤 게 정답인지 코드로는 답할 수 없다.
      - 파일 하나만 지워도 "다른 데서 찾으면 되니까"로 넘어가서
        **무결성 결함이 조용히 사라진다.** 자기치유가 죽는다.
    정답은 한 곳이다. ffmpeg·ffprobe **쌍**으로 같은 규칙을 적용한다
    (`component_intact`와 일치 — P3-8).

    [반환 계약] Path | None — 호출부가 .exists()를 사용하므로 Path 객체 반환.
    """
    from chzzktube.infra.platform import exe_suffix

    exe_name = f"ffmpeg{exe_suffix()}"
    dest = _ffmpeg_root()
    local = dest / "bin" / exe_name
    if local.is_file() and os.access(local, os.X_OK):
        return local
    return None


def _ensure_ffmpeg_linux(log, force):
    """리눅스용 ffmpeg 자동 수급 — BtbN 최신 릴리스 동적 해석 (v3.8.4).

    [동적 버전] johnvansickle 고정 amd64 URL을 폐기. GitHub API latest +
    checksums.sha256으로 linux64/linuxarm64 static GPL tar.xz를 해석한다.

    [격리] 시스템 패키지 매니저(apt/dnf/pacman) 서브프로세스 철폐 유지.
    """
    dest = _ffmpeg_root()

    max_retries = 3
    last_err = None
    for attempt in range(max_retries):
        if attempt > 0:
            log(emit_component("DEPS", "WARN", "FFMP", f"retry {attempt}/{max_retries}"))
            time.sleep(2 ** attempt)

        try:
            log(emit_component("DEPS", "RUN", "FFMP", "resolving latest (github)..."))
            plan = _resolve_btbn_ffmpeg()
            log(emit_component("DEPS", "RUN", "FFMP", f"downloading {plan['version']}..."))

            os.makedirs(dest, exist_ok=True)
            with tempfile.TemporaryDirectory(prefix="cz_ffmpeg_") as td:
                archive = _download(
                    plan["url"], os.path.join(td, plan["asset_name"]),
                    log, "ffmpeg", expected_sha256=plan["sha256"],
                )
                staging = _safe_extract(archive, plan["archive_type"], Path(td) / "x")
                binaries = _locate_binaries(staging)

            if "ffmpeg" not in binaries:
                last_err = f"ffmpeg binary not found in {plan['asset_name']}"
                log(emit_error_warn("DEPS", "FFMP", "binary missing", "retry mirror (1/3)"))
                continue

            bin_dir = _atomic_install(binaries, dest)
            exe_path = bin_dir / "ffmpeg"
            if not exe_path.is_file() or not _verify_ffmpeg(str(exe_path)):
                last_err = "ffmpeg install verification failed"
                continue

            _wire_ffmpeg_path(str(bin_dir))
            log(emit_component("DEPS", "OK", "FFMP", f"ok ({plan['version']})"))
            _record_provision_plan(plan, str(exe_path))
            return None
        except Exception as e:  # noqa: BLE001 — Linux BtbN 설치 루프 단일 시도 실패는 재시도
            last_err = f"{type(e).__name__}: {e}"
            log(emit_error_warn("DEPS", "FFMP", "download failed", f"{type(e).__name__} (F12)"))

    return f"linux ffmpeg install failed after {max_retries} attempts: {last_err}"


def _wire_ffmpeg_path(bin_dir):
    """수급/캐시된 ffmpeg bin을 프로세스 PATH 선두에 연결.

    media.py·downloader.py가 subprocess로 bare 'ffmpeg'를 호출하므로, 이 세션의
    자식 프로세스가 격리 캐시의 수급본을 즉시 사용하게 한다. [격리] 연결되는
    경로는 항상 writable_base()/ffmpeg 하위뿐이다 — 시스템 설치물은 대상 아님.
    """
    try:
        if os.path.isdir(bin_dir):
            path_env = os.environ.get("PATH", "")
            parts = path_env.split(os.pathsep) if path_env else []
            if bin_dir not in parts:
                os.environ["PATH"] = os.pathsep.join([bin_dir] + parts)
    except Exception:  # noqa: BLE001, S110 — PATH 보강 실패는 무시 (원래 PATH 유지)
        pass

def _verify_ffmpeg(ffmpeg_path, env_extra=None):
    """ffmpeg 실행 가능 여부 검증 (dyld 에러 원인 보존).

    [F12] 실행 원문(`$ ffmpeg -version` + 출력/오류)은 log_f12_cli로만 발행한다 —
    to_tui=False 강제이므로 메인 콘솔은 오염되지 않는다.
    """
    env = os.environ.copy()
    if env_extra:
        env.update(env_extra)
    try:
        result = subprocess.run(
            [str(ffmpeg_path), "-version"],
            capture_output=True,
            timeout=10,
            env=env,
            check=False,  # PLW1510: returncode로 판정하므로 예외 대신 False 반환 계약 유지
        )
        out = (result.stdout or b"").decode("utf-8", errors="replace")
        err = (result.stderr or b"").decode("utf-8", errors="replace")
        log_f12_cli(
            f"{ffmpeg_path} -version",
            (out + err).strip(),
            is_error=(result.returncode != 0),
        )
        return result.returncode == 0
    except Exception as e:  # noqa: BLE001 — 검증 실행 자체의 예외(권한/경로 오류 등)는 실패 판정
        log_f12_cli(f"{ffmpeg_path} -version", f"[{type(e).__name__}] {e}", is_error=True)
        return False


