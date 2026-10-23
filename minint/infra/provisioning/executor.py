"""Executor — 프로비저닝 실행 (download → verify 단계 담당).

Planner가 생성한 플랜을 받아 다운로드, 추출/설치, 검증을 수행.
"""
import asyncio
import os
import shutil
import sys
import tempfile
import traceback
from dataclasses import dataclass
from pathlib import Path

from minint.foundation.diagnostics import raw_log_handler as raw_log
from minint.foundation.diagnostics.log_emitter_service import emit_component
from minint.foundation.diagnostics.log_event import LogEvent
from minint.foundation.diagnostics.raw_log_handler import log_f12_net
from minint.infra.archiver import safe_extract_tar, safe_extract_zip
from minint.infra.os_platform import astrip_macos_quarantine, strip_macos_quarantine
from minint.infra.provisioning.downloader import DownloadTask, ParallelDownloader
from minint.infra.provisioning.planner import ProvisionPlan
from minint.infra.provisioning.verifier import Verifier

# [v3.13.0] 아카이브 해제는 `infra/safe_archive` 단일 출처를 쓴다.
# 이전에 이 모듈에 자체 구현(_safe_extract_zip/_safe_extract_tar)이 있었으나,
# 같은 작업이 5곳에 흩어져 있고 4곳은 방어선이 없었다. 방어선 1개와 0개가
# 공존하는 상태가 0개보다 위험하다 — "이미 보호받고 있다"는 오해를 만든다.
# 구현과 그 근거는 infra/safe_archive.py docstring에 있다.


@dataclass
class ProvisionResult:
    component: str
    success: bool
    version: str | None = None
    error: str | None = None
    action: str = ""
    sha256: str = ""
    # [F12] 설치 직후 마커 파일 해시 {상대경로: sha256} — 내용 판정 근거.
    # 기동 intact는 이것을 읽지 않고(stat만), `verify_content()`가
    # 실행 실패 시 대조한다.
    file_sha256: dict | None = None
    # [B6/C-F3] 구조 실패 코드 — 있으면 호출부가 문자열을 읽지 않는다.
    # None이면 레거시 문자열 분기가 받는다 (잔여, 제거 예정).
    code: object = None


_SCOPE_MAP = {"ytdlp": "YTDL", "ffmpeg": "FFMP", "node": "NODE", "bgutil": "BGUT", "pot": "POT",
              # [F2] 플러그인은 yt-dlp 엔진의 일부로 본다 — SCOPE 집합 변경 없음.
              "ytdlp_plugins": "YTDL"}

def _to_scope(comp: str) -> str:
    return _SCOPE_MAP.get(str(comp).lower(), str(comp).upper()[:8])


# 아카이브 최상위에서 컴포넌트 루트를 식별할 때 쓰는 이름 접두사.
# [실측 근거] node tarball은 `node-v22.0.0-darwin-arm64/`, bgutil GitHub
# zipball은 `bgutil-ytdlp-pot-provider-1.3.2/`로 이름을 정한다(플래너가
# 만드는 URL에서 확정). 이름은 컴포넌트가 이미 아는 정보라 판정 비용이 0.
_ROOT_PREFIXES = {
    "node": ("node-",),
    "bgutil": ("bgutil-ytdlp-pot-provider",),
    "bgutil-ytdlp-pot-provider": ("bgutil-ytdlp-pot-provider",),
}


def _single_root(temp_dir: Path, component_name: str) -> Path:
    """아카이브 최상위에서 **컴포넌트 루트**를 찾아 반환한다.

    [실측으로 고친 실제 제품 버그 — 두 가지]
    종전 코드는 이랬다:
        entries = [e for e in td_path.iterdir() if e.is_dir()]
        src_dir = entries[0] if len(entries) == 1 else td_path

    버그 1 — **판정이 개수에만 의존한다.** 최상위 폴더가 하나면 그것이
    루트라고 가정하는데, 스테이징 트리에 최상위 `ffmpeg/` 같은 게 섞이면
    `entries`가 2개가 되어 `td_path`를 통째로 고른다. 그 결과:
      - node에 `ffmpeg/`이 하위로 올라간다 (컴포넌트 오염)
      - 진짜 루트인 `node-v22/`이 평범한 하위 디렉터리가 된다

    버그 2 — **아카이브가 최상위 파일을 동반하면 깨진다.** `entries`는
    디렉터리만 세므로, `node-v22/` + `LICENSE` 처럼 폴더 1개 + 파일若干인
    정당한 아카이브는 `td_path`가 되어 루트를 못 찾는다.

    [해법] 컴포넌트가 아는 이름으로 루트를 식별한다. 컴포넌트별 접두사
    (`node` → `node-v22.x.x`, `bgutil` → `bgutil-ytdlp-pot-provider-*`)가
    일치하는 최상위 항목이 **정확히 하나**면 그것이 루트다. 일치가 없으면
    최상위 폴더가 하나일 때 그것(기존 동작), 그 외에는 `temp_dir` 그대로
    두되 **경고를 남긴다** — 애매하면 조용히 잘못된 트리를 설치하기보다
    F12에 근거를 남기는 편이 낫다.

    [왜 이름 기반인가 — 실측]
    개수 기반 판정은 "최상위 폴더가 정확히 하나"라는 **형식적 조건**에
    의존한다. 실제로 node tarball(`node-v22.0.0-darwin-arm64/`)과 Homebrew
    bottle(`opt/homebrew/Cellar/ffmpeg/9.0.2/`)은 최상위 구조가 서로 다르고,
    병렬 수급 중 스테이징 트리에는 다른 컴포넌트의 산출물이 함께 존재한다.
    이름은 컴포넌트가 이미 알고 있는 정보이므로 판정 비용이 0이고 오판이 없다.
    """
    dirs = [e for e in temp_dir.iterdir() if e.is_dir()]
    if not dirs:
        return temp_dir

    # [순서가 중요] 컴포넌트 고유 이름 매칭을 **먼저** 시도한다.
    # "최상위 폴더가 하나면 그것"을 먼저 검사하면, 형제 디렉터리가 있는
    # 정상 아카이브에서 접두사 매칭을 못 하고 temp_dir를 반환해
    # 다른 컴포넌트의 산출물이 섞여 들어간다. (실측으로 확인한 버그)
    for prefix in _ROOT_PREFIXES.get(component_name, ()):
        matched = [d for d in dirs if d.name.startswith(prefix)]
        if len(matched) == 1:
            return matched[0]

    if len(dirs) == 1:
        return dirs[0]

    # [실측] 스테이징 루트 위에 **컴포넌트명 디렉터리**가 있는 경우가 있다
    # (node 산출물이 `node/bin`, `node/lib` 구조로 도착하는 레이아웃).
    # 위 접두사 매칭(`node-`)은 `node-v22.0.0-darwin-arm64` 같은 배포물
    # 이름에만 걸리고, 정확히 `node`인 디렉터리에는 걸리지 않는다.
    exact = [d for d in dirs if d.name == component_name]
    if len(exact) == 1:
        return exact[0]

    log_f12_net(
        f"promote: ambiguous top-level dirs {[d.name for d in dirs]} "
        f"for {component_name} — installing temp_dir as-is",
        is_error=True,
    )
    return temp_dir


def _swap_dir(staged: Path, dest: Path) -> None:
    """staged 트리를 dest로 원자 교체한다 — 실패 시 dest 보존.

    [왜 rename 두 번인가]
    "덮어쓴다"는 방식은 중간에 죽으면 **기존과 신규가 둘 다 없는** 상태가
    된다. 되돌릴 단위가 디스크에 남지 않기 때문이다. 그래서:
      1. 기존 dest → dest_backup (rename, 빠름)
      2. staged → dest        (rename, 빠름)
      3. 실패하면 dest_backup → dest 로 되돌림
    rename은 같은 파일시스템 안에서 원자적이다. `shutil.move`가 아니라
    `os.replace`/`os.rename`을 쓰는 이유가 이것이다.

    [Windows 주의] 대상 디렉터리가 열려 있으면 rename이 PermissionError
    다. 그 경우에도 dest_backup은 이미 옮겨진 상태이므로 복원이 필요하다.
    """
    backup = dest.with_name(dest.name + "_backup")
    _rmtree(backup)

    had_previous = dest.exists()
    if had_previous:
        os.replace(dest, backup)

    try:
        os.replace(staged, dest)
    except OSError:
        # 교체 실패 → 백업에서 되돌린다. 여기서도 실패하면 dest가 없는
        # 상태가 되므로 예외를 올려 호출자가 실패로 수렴하게 한다.
        if had_previous and backup.exists():
            os.replace(backup, dest)
        raise
    else:
        _rmtree(backup)


def _rmtree(path) -> None:
    """best-effort 삭제 — 실패해도 교체 결과는 이미 확정된 상태."""
    shutil.rmtree(str(path), ignore_errors=True)


def _stage_copy(src: Path, dest: Path) -> Path:
    """src 트리를 dest 옆 임시 디렉터리에 복사하고 그 경로를 반환.

    [왜 복사인가 — move가 안 되는 이유]
    항목을 `shutil.move`로 옮기면 실패 지점마다 dest가 **부분 교체** 상태가
    된다. 복사→완성→한 번의 rename으로 바꾸면 dest는 교체 전까지 손대지
    않는다. rename은 원자적이므로 관측 가능한 중간 상태가 없다.

    임시 위치는 dest의 형제(`<name>_incoming`)다. **같은 파일시스템이어야
    rename이 가능**하므로, 시스템 temp(`/tmp`)에 두면 크로스 디바이스로
    rename이 실패한다(EXDEV). 이 점이 중요하다.
    """
    staging = dest.with_name(dest.name + "_incoming")
    _rmtree(staging)
    # [dirs_exist_ok=False] 대상이 남아 있으면 조용히 섞여 들어간다 —
    # `_rmtree`는 best-effort라 실패해도 살아남을 수 있다. `copytree`가
    # refuses to overwrite로 직접 실패하도록 두는 편이 정직하다.
    # (실측: 이 부분을 dirs_exist_ok=True로 두니 다른 테스트의 잔여
    #  디렉터리가 섞여 FileExistsError가 났다.)
    shutil.copytree(str(src), str(staging), symlinks=True)
    return staging


def _has_bin_node(src_root: Path) -> bool:
    """아카이브 루트가 이미 Unix 레이아웃(`bin/node[.exe]`)인지 본다."""
    return any((src_root / "bin" / n).is_file() for n in ("node.exe", "node"))


def _normalize_windows_node(src_root: Path, dest: Path) -> Path:
    """Windows node zip을 Unix 레이아웃으로 정규화해 스테이징 경로를 반환한다.

    입력: <root>/node.exe, <root>/node_modules/   (nodejs.org win-x64.zip)
    출력: <dest>/bin/node.exe, <dest>/lib/node_modules/   (설치 후 표준 모양)

    목적지에 `node_modules`를 두 번 붙이지 않는다 — 한 번 붙이면 판정이
    보는 `lib/node_modules/npm/package.json`을 만들지 못해 heal이 무한 재수급한다.
    """
    staging = dest.with_name(dest.name + "_incoming")
    _rmtree(staging)
    (staging / "bin").mkdir(parents=True)
    (staging / "lib").mkdir(parents=True)

    exe = src_root / "node.exe"
    if not exe.is_file():
        raise FileNotFoundError(f"node archive has no node.exe: {src_root}")
    shutil.copy2(exe, staging / "bin" / "node.exe")

    # node.exe는 같은 디렉터리의 DLL을 로드한다 (STATUS_DLL_NOT_FOUND 방지)
    for dll_file in src_root.rglob("*.dll"):
        target = staging / "bin" / dll_file.name
        if not target.exists():
            shutil.copy2(dll_file, target)

    node_modules = src_root / "node_modules"
    if not node_modules.is_dir():
        raise FileNotFoundError(f"node archive has no node_modules/: {src_root}")
    shutil.copytree(node_modules, staging / "lib" / "node_modules")

    return staging


def _chmod_node_bins(node_root: Path) -> None:
    """node/npm/npx 실행 비트 보장 + macOS 격리 속성 제거."""
    if sys.platform == "win32":
        return
    for name in ("node", "npm", "npx"):
        bp = node_root / "bin" / name
        if bp.exists():
            bp.chmod(0o755)
            strip_macos_quarantine(str(bp))


# macOS 호스트 ffmpeg 후보 경로 — HANDOVER §32 승격 대상.
#
# [왜 상수로 꺼냈나 — v3.13.4]
# 종전엔 `_promote_extracted_binaries` 안에 리터럴로 박혀 있었다. 그 결과
# 테스트가 실제 `/opt/homebrew/bin/ffmpeg`(= 이 개발 머신에는 **존재한다**)
# 을 조작할 수밖에 없었고, 그래서 "검증을 안 하는" 동작이 957 passed 동안
# 조용히 통과했다 — 격리된 임시 경로를 주입할 방법이 없었기 때문이다.
# 상수로 빼면 테스트가 자기 규칙 안에 갇히지 않는다.
_HOST_FFMPEG_CANDIDATES = (Path("/opt/homebrew/bin/ffmpeg"), Path("/usr/local/bin/ffmpeg"))


def _verify_host_ffmpeg(host_bin: Path) -> bool:
    """호스트 ffmpeg 바이너리의 **실행 가능 여부**를 확인한다 (HANDOVER §32).

    [왜 이 함수가 필요한가 — 실측 결함]
    `components._ensure_ffmpeg_macos`는 호스트 승격 전에 `_verify_ffmpeg`을
    돌린다. 그런데 **같은 승격 로직이 이 모듈에 두 번째로 복제**돼 있었고
    거기선 `is_file()`만 보고 복사했다. 같은 이름의 규칙이 두 지점에서
    서로 다른 강도로 구현돼 있었다 — "어느 쪽이 규칙인지" 알 수 없는 상태.

    [재사용 원칙]
    판정 로직을 **새로 쓰지 않는다.** `components._verify_ffmpeg`이
    SSOT다(dyld 오류 원인 보존 + 실행 프로브). 여기서 두 번째 실행 프로브를
    만들면 같은 판정이 두 곳에 생기고, 어느 쪽이 느리게 진화한지 추적이
    안 된다. 그래서 **위임**한다.

    [왜 실패해도 조용히 넘어가지 않는가]
    규칙 27: "Primary 공급자와 `_verify_ffmpeg` 실행 검증에 실패할 경우,
    **어떻게든 실행되게 만든다**는 명목의 무검증 우회는 악성 퇴행".
    실행 불가한 바이너리를 격리 캐시에 심는 것이 그 우회의 한 형태다.
    검증 실패면 **승격하지 않는다** → 아카이브 산출물 경로로 내려간다.
    """
    from minint.infra.provisioning.resolver import MIRROR_REGISTRY
    from minint.infra.provisioning.verifier import Verifier

    spec = MIRROR_REGISTRY["ffmpeg"]
    try:
        return Verifier.verify_binary(spec, host_bin).success
    except Exception as e:  # noqa: BLE001 — 프로브 자체가 죽어도 '승격 불가'로 수렴
        log_f12_net(
            f"host ffmpeg verification error ({host_bin}): {type(e).__name__}: {e}",
            is_error=True,
        )
        return False


def _promote_extracted_binaries(temp_dir: str, target_dest: Path, component_name: str) -> Path:
    """아카이브 추출 산출물을 target_dest로 배치 (node 레이아웃 보존, ffmpeg 검증/호스트 폴백, bgutil 서버 전개).

    [v3.13.0] node·bgutil 분기를 **제자리 교체에서 원자 교체로** 바꿨다.
    종전 코드는 항목마다 `rmtree` 후 `move`였다:

        for item in src_dir.iterdir():
            if dest_item.exists(): shutil.rmtree(dest_item)   # ← 여기서 소실
            shutil.move(item, dest_item)                      # ← 여기까지 죽으면 둘 다 없음

    구멍은 세 가지였다:
      ① rmtree 직후 죽으면 이전 버전 **영구 소실** — 되돌릴 단위가 없다
      ② node는 `lib/node_modules/npm`을 항목별로 옮겨 창이 길다. 그동안
         앱이 죽으면 node가 아예 없는 상태가 된다
      ③ 부분 교체(node는 갱신, bgutil은 구버전)가 관측 가능해 다음 기동이
         "정상"으로 오판한다

    이제 **복사 → 완성 → rename → rename**으로 교체한다. rename은 같은
    파일시스템에서 원자적이고, 실패하면 백업에서 되돌린다.

    (`ffmpeg`은 `components._atomic_install`의 개별 바이너리 경로를 그대로
    쓴다 — 그쪽이 이미 백업/복원 패턴을 갖추고 있다.)
    """
    td_path = Path(temp_dir)
    target_dest.mkdir(parents=True, exist_ok=True)

    # 1. node: 설치 후에는 bin/node.exe + lib/node_modules/ 모양으로 통일한다.
    #    Unix tarball은 이미 이 모양이고, Windows zip만 루트 배치라 변환한다.
    #    (DEVELOPMENT_GUARDRAILS §2 — 배포 형태는 여러 개여도 설치물은 하나)
    if component_name == "node":
        src_root = _single_root(td_path, "node")
        staging = _stage_copy(src_root, target_dest) if _has_bin_node(src_root) \
            else _normalize_windows_node(src_root, target_dest)
        _chmod_node_bins(staging)
        _swap_dir(staging, target_dest)
        return target_dest

    # 2. bgutil 서버: 소스 트리 전개 + .version 기록
    if component_name in ("bgutil", "bgutil-ytdlp-pot-provider"):
        staging = _stage_copy(_single_root(td_path, component_name), target_dest)
        _swap_dir(staging, target_dest)
        return target_dest

    # 3. ffmpeg: ffmpeg/ffprobe 바이너리 색출 및 배치
    target_bin_dir = target_dest / "bin"
    target_bin_dir.mkdir(parents=True, exist_ok=True)

    # macOS: 아카이브 내 미서명 바이너리의 AMFI 커널 트랩 방지를 위해 호스트 ffmpeg 승격.
    #
    # [v3.13.4 — 규칙 32 준수 교정]
    # 종전 코드는 `host_bin.is_file()`만 보고 승격했다. 그 결과:
    #   - dyld 실패하는 호스트 바이너리가 격리 캐시에 **성공으로** 심어진다
    #   - heal은 `FfmpegErr.OK`를 받고 "성공"을 보고하는데 런타임은 죽는다
    # `components._ensure_ffmpeg_macos`는 같은 승격에 `_verify_ffmpeg`을
    # 요구한다(HANDOVER §32: "**정상 실행 검증된** 바이너리"). 두 지점이
    # 같은 이름의 규칙을 서로 다른 강도로 구현하던 상태였다.
    # → 검증 추가. 실패하면 승격하지 않고 아카이브 산출물 경로로 내려간다.
    #
    # [F12 기록] 승격은 "격리 캐시 ffmpeg = 사용자의 brew ffmpeg"를 뜻한다.
    # 기록이 없으면 heal 후 버전이 같은 이유를 추적할 수 없다.
    if sys.platform == "darwin":
        for host_bin in _HOST_FFMPEG_CANDIDATES:
            if not host_bin.is_file():
                continue
            if not _verify_host_ffmpeg(host_bin):
                log_f12_net(
                    f"host ffmpeg found but execution verification FAILED "
                    f"({host_bin}) — not promoting, falling back to archive payload",
                    is_error=True,
                )
                continue
            dest_ffmpeg = target_bin_dir / "ffmpeg"
            shutil.copy2(host_bin, dest_ffmpeg)
            dest_ffmpeg.chmod(0o755)
            strip_macos_quarantine(str(dest_ffmpeg))
            host_probe = host_bin.parent / "ffprobe"
            if host_probe.is_file():
                dest_probe = target_bin_dir / "ffprobe"
                shutil.copy2(host_probe, dest_probe)
                dest_probe.chmod(0o755)
                strip_macos_quarantine(str(dest_probe))
            log_f12_net(
                f"host promotion (verified): {host_bin} -> {dest_ffmpeg} "
                f"(ffprobe={'copied' if host_probe.is_file() else 'absent'})"
            )
            return target_dest

    targets = ("ffmpeg", "ffprobe")
    found_bins = {}

    for p in td_path.rglob("*"):
        if p.is_file() and p.name.lower() in [t + (".exe" if sys.platform == "win32" else "") for t in targets]:
            stem = p.name.replace(".exe", "").lower()
            if stem not in found_bins:
                found_bins[stem] = p

    for stem, src_path in found_bins.items():
        dest_file = target_bin_dir / src_path.name
        if dest_file.exists():
            dest_file.unlink()
        shutil.copy2(src_path, dest_file)
        if sys.platform != "win32":
            dest_file.chmod(dest_file.stat().st_mode | 0o755)
            strip_macos_quarantine(str(dest_file))

    # Windows: DLL 동반 수급 — 아카이브 내 동반 DLL을 target_bin_dir로 복사
    if sys.platform == "win32":
        for dll_file in td_path.rglob("*.dll"):
            dest_dll = target_bin_dir / dll_file.name
            if not dest_dll.exists():
                shutil.copy2(dll_file, dest_dll)
                log_f12_net(f"copied companion DLL: {dll_file.name} -> {dest_dll}")

    # macOS: bottle 동봉 lib/ 보존 (가드레일 §32 1차 · Task 17).
    # 바이너리만 색출하면 dylib 절대 Cellar 경로가 dangling인 기계에서
    # dyld가 죽는다. `lib/*.dylib`를 target 아래 `lib/`로 데려오면
    # verifier의 DYLD fallback 주입이 leaf 이름으로 살린다.
    # 호스트 승격 경로(위 return)는 brew가 살아 있어 불필요하므로 제외.
    if sys.platform == "darwin":
        for lib_dir in sorted(td_path.rglob("lib")):
            if not lib_dir.is_dir():
                continue
            dylibs = [p for p in lib_dir.iterdir() if p.suffix == ".dylib" and p.is_file()]
            if not dylibs:
                continue
            dest_lib = target_dest / "lib"
            dest_lib.mkdir(parents=True, exist_ok=True)
            for dylib in dylibs:
                dest = dest_lib / dylib.name
                if not dest.exists():
                    shutil.copy2(dylib, dest)
            log_f12_net(f"preserved {len(dylibs)} bundled dylib(s): {lib_dir} -> {dest_lib}")
            break

    return target_dest


class Executor:
    """download → verify 단계 담당."""

    def __init__(self, base_dir: Path, log_func=None):
        self.base_dir = base_dir
        self.log = log_func
        self._active_progress: dict[str, dict] = {}
        self._downloader = ParallelDownloader(progress_cb=self._on_progress)

    def _on_progress(self, component: str, downloaded: int, total: int, speed_bps: float = 0.0, eta_sec: float = 0.0):
        """다운로드 진행률 하트비트 — TUI: 컴포넌트별 개별 갱신형 라인, F12: 개별 누적."""
        downloaded_mb = downloaded / (1024 * 1024)
        if total > 0:
            pct = int(downloaded / total * 100)
            total_mb = total / (1024 * 1024)
            nm_str = f"{downloaded_mb:.1f}/{total_mb:.1f} MB"
        else:
            pct = 0
            total_mb = 0.0
            nm_str = f"{downloaded_mb:.1f} MB"

        speed_str = self._format_speed(speed_bps)

        # 개별 진행 저장 (100% 완료 및 추출/실패 후에도 bar, pct, speed, n/m 유지)
        self._active_progress[component] = {
            "pct": pct,
            "speed": speed_str,
            "nm": nm_str,
            "downloaded_mb": downloaded_mb,
            "total_mb": total_mb,
        }

        # [v3.13.0 P3-3] 게이지를 문자열에 박아넣지 않는다 — LogEvent 필드로
        # 실어 보낸다. 그래야 렌더러(log_emitter)가 규격대로 **한 번만**
        # 조립한다. 종전에는 `_fmt_progress`가 게이지를 만들어 msg에 넣고
        # pct/speed/bar_frac를 비워 보냈는데, 그럼 렌더러가 "정보가 없다"고
        # 판단해 게이지를 새로 조립해 **게이지·pct가 이중으로** 찍혔다.
        # [Task 20] NM은 문자열이 아니라 필드로 실어 보낸다.
        # 종전엔 `_fmt_progress`가 `f"{nm:>14}"`를 msg에 박아 TUI 요약과
        # F12 원문이 뒤섞였다. 조립은 렌더러(`format_log_line`)가 맡는다.
        event = emit_component(
            "DEPS", "FETCH", _to_scope(component),
            self._fmt_progress(pct, speed_str, msg=""),
            is_status=True,
            is_error=False,
        )
        event.pct = float(min(max(pct, 0), 100))
        event.speed = speed_str
        event.nm = nm_str
        event.bar_frac = min(pct / 100.0, 1.0) if pct else 0.0
        event.component_id = f"deps_{component}"
        event.is_progress = True
        if not self._emit_via_log(event):
            raw_log.raw(
                "provisioning", event, to_tui=True,
                component_id=event.component_id, is_progress=True,
            )

    def _emit(self, stage, status, scope, msg, is_status=False, is_error=False,
              component_id: str | None = None, is_progress: bool = False,
              to_tui: bool | None = None, pct: int | None = None,
              speed: str = "", nm: str = "", detail: str = "",
              spans: tuple[tuple[str, str], ...] | None = None):
        """raw_log 버스 단일 경유.

        [v3.13.0 P3-3] `pct`·`speed`·`nm`을 **LogEvent 필드로** 실어 보낸다.
        종전에는 발행자가 게이지를 문자열로 만들어 `msg`에 넣었는데, 그럼
        렌더러가 "게이지 정보가 없다"고 판단해 게이지를 새로 조립해
        **게이지·pct가 이중으로** 찍혔다(실측 2026-09-29).

        [Task 18] `detail` 파라미터 — 한 사건의 원문을 같은 발행에 실어
        `log_f12_net` 우회를 없앤다. `msg`=TUI 요약, `detail`=F12 원문.
        """
        from minint.infra.provisioning.committer import emit_provisioning_event

        emit_provisioning_event(
            stage, status, scope, msg, is_status=is_status,
            is_error=is_error, component_id=component_id,
            is_progress=is_progress, to_tui=to_tui, pct=pct,
            speed=speed, nm=nm, detail=detail, spans=spans)

    def _emit_via_log(self, event: LogEvent) -> bool:
        """Progress event를 기존 log_func 계약으로 한 번만 중계한다."""
        if self.log is None:
            return False
        try:
            self.log(
                event,
                is_status=event.is_status,
                is_error=event.is_error,
                component_id=event.component_id,
                is_progress=event.is_progress,
            )
        except TypeError:
            # 기존 동기 브리지처럼 LogEvent 하나만 받는 콜백과 호환
            self.log(event)
        return True

    @staticmethod
    def _format_speed(bps: float) -> str:
        """속도 표기는 `core.speed_window.format_speed`가 단일 진실 (U-SPEED)."""
        from minint.foundation.speed_window import format_speed

        return format_speed(bps)

    @staticmethod
    def _fmt_progress(pct: int, speed: str = "", msg: str = "") -> str:
        """진행 라인의 **텍스트 부분**만 만든다 — 게이지·NM은 렌더러가 붙인다.

        [v3.13.0 P3-3] **게이지 중복 제거.** 종전 이 함수가 게이지까지 직접
        만들어 `msg`에 실어 보냈고, 그 결과 렌더러(log_emitter)가 또
        자신의 게이지를 붙였다. 실측으로 두 개가 나란히 찍혔다:

            ━━━ 100% · 3.2 MB/s ━━━ · ━━━ 100% · 43.2 MB/s · 47.6/47.6 MB · …

        게이지가 두 번, pct도 두 번이다. 원인은 구조였다:
        `pct`·`speed`·`bar_frac`를 **LogEvent 필드로** 보내지 않고
        문자열에 박아넣었기 때문에, 렌더러는 "게이지 정보가 없다"고
        판단해 **빈 게이지 자리를 새로 조립**했다.

        [Task 20] NM도 같은 이유로 제거 — `nm` 파라미터 삭제.
        호출부는 `event.nm` 필드로 실어 보내고(HANDOVER §6.1-389:
        `GAUGE → PCT → SPEED → MSG`), 이 함수는 `MSG`만 만든다.

        [왜 bar를 선두에 두는가] 최신 의도다. 근거는
        tests/test_gauge_order_single.py docstring 참조 — 최초 실행이
        executor 경로이고, "Sleek Dash & **Head**" 명명이 바가 앞에
        오는 전제이며, NM(47.6/47.6 MB)도 이 순서에서만 자연스럽다.
        """
        if msg == "waiting" or (pct <= 0 and not speed and not msg):
            return "waiting"

        return msg

    async def provision(self, plans: list[ProvisionPlan]) -> list[ProvisionResult]:
        """플랜 실행: 다운로드 → 추출/설치 → 검증."""

        if not plans:
            return []
        
        self._plan_versions = {plan.component: plan.version for plan in plans}

        # 모든 대상 컴포넌트에 대해 초기 0% 대기 라인을 즉시 등록 및 발행 (동시 노출 보장 — SPEC-2026-UI-002)
        for plan in plans:
            comp_id = f"deps_{plan.component}"
            scope = _to_scope(plan.component)
            self._active_progress[plan.component] = {
                "pct": 0,
                "speed": "",
                "nm": "",
                "downloaded_mb": 0.0,
                "total_mb": 0.0,
            }
            init_event = emit_component(
                "DEPS", "QUEUED", scope,
                self._fmt_progress(0, "", msg="waiting"),
                is_status=True, is_error=False,
            )
            init_event.pct = 0.0
            init_event.bar_frac = 0.0
            init_event.component_id = comp_id
            init_event.is_progress = True
            if not self._emit_via_log(init_event):
                raw_log.raw(
                    "provisioning", init_event, to_tui=True,
                    component_id=comp_id, is_progress=True,
                )

        tasks = []
        for plan in plans:
            dest = self.base_dir / "downloads" / plan.component
            dest.parent.mkdir(parents=True, exist_ok=True)
            tasks.append(DownloadTask(
                url=plan.download_url,
                dest=dest,
                component=plan.component,
                # [Task 25] planner가 SHASUMS에서 회수한 해시를 전달한다.
                # 종전엔 미전달이라 `hasher=None` → 전 컴포넌트 검증 스킵
                # (07:14 실측: SHASUMS GET yet `[node] UNVERIFIED`).
                expected_sha256=plan.expected_sha256,
            ))
            log_f12_net(f"queue download: {plan.component} -> {plan.download_url}")

        # [Task 27] 완료順 처리 — 전체 gather 배리어를 세우지 않는다.
        # 종전엔 `download_all`이 전부 끝나야 추출 루프에 들어갔다. 그래서
        # ytdlp/bgutil 완료(07:14:09)가 ffmpeg(190MB) 완료(07:14:21)까지
        # 12초 대기했다. 먼저 끝난 것부터 settle해 네트워크+디스크를 겹친다.
        # 반환 순서는 플랜 순서로 유지한다 (호출부 계약 불변).
        plan_by_component = {plan.component: plan for plan in plans}
        settled: dict[str, ProvisionResult] = {}
        async for dl_result in self._downloader.download_as_completed(tasks):
            comp = dl_result.task.component
            try:
                settled[comp] = await self._settle_download(
                    plan_by_component[comp], dl_result
                )
            except asyncio.CancelledError:
                raise
            except Exception as e:  # noqa: BLE001 — 한 컴포넌트 파열이他 수급을 막지 않는다
                comp_id = f"deps_{comp}"
                scope = _to_scope(comp)
                # [A3] 동일 사건 이중 발행 제거 — 원문(traceback 포함)은 같은 발행의 detail로 싣는다.
                crash_detail = f"{type(e).__name__}: {e}\n{traceback.format_exc()}"
                # [A10] 액션 분리 — msg=cause만(F12/파일), action은 spans로 TUI에만.
                self._emit("DEPS", "FAIL", scope, "provisioning crashed",
                           component_id=comp_id, is_progress=False, is_error=True,
                           detail=crash_detail,
                           spans=(("provisioning crashed", "value"),
                                  (" → check logs (F12)", "action")))
                settled[comp] = ProvisionResult(
                    comp, False, error=f"settle crashed: {e}", action="fail"
                )
        return [settled[plan.component] for plan in plans]

    async def _settle_download(
        self, plan: ProvisionPlan, dl_result,
    ) -> ProvisionResult:
        """다운로드 1건의 추출→검증→마감 (Task 27: 완료 즉시 처리 단위).

        종전 `provision()`의 순차 루프 본문을 그대로 옮겼다. `continue`는
        `return`으로 바뀌었을 뿐 분기·발행·계약은 동일하다.
        """
        # [v3.13.0 P3-6] DEPS 실패는 예외 원문 대신 분류 요약을 TUI에 낸다.
        from minint.foundation.diagnostics import error_log_handler as log_error

        comp_id = f"deps_{plan.component}"
        scope = _to_scope(plan.component)

        prog = self._active_progress.get(plan.component, {})
        pct = 100 if (dl_result and dl_result.success) else prog.get("pct", 0)
        speed = prog.get("speed", "")
        nm = prog.get("nm", "")
        if dl_result and dl_result.bytes_downloaded > 0:
            mb = dl_result.bytes_downloaded / (1024 * 1024)
            nm = f"{mb:.1f}/{mb:.1f} MB"

        if not dl_result or not dl_result.success:
            error_msg = dl_result.error if dl_result else "download task vanished"
            # [v3.13.0 P3-6] 분류 요약 — 원문은 F12로.
            # [A1] 동일 사건 이중 발행 제거 — 원문은 같은 발행의 detail로 싣는다.
            # [B6/C-F3] 원인 예외가 있으면 구조 코드 동봉 — 호출부가 문자열을 읽지 않는다.
            # [R2] 네트워크 계열도 타입으로 — 문자열 추측 금지.
            import socket as _socket
            import urllib.error as _urlerr

            from minint.infra.provisioning.downloader import ChecksumMismatchError
            code = None
            exc = getattr(dl_result, "exc", None) if dl_result is not None else None
            if isinstance(exc, ChecksumMismatchError):
                from minint.infra.components_registry import FfmpegErr
                code = FfmpegErr.CHECKSUM_MISMATCH
            elif isinstance(exc, (_urlerr.URLError, _urlerr.HTTPError,
                                  _socket.timeout, TimeoutError, ConnectionError)):
                from minint.infra.components_registry import FfmpegErr
                code = FfmpegErr.NETWORK
            self._emit("DEPS", "FAIL", scope,
                       log_error.summarize(
                           f"download failed: {error_msg}",
                           fallback=log_error.ErrorCode.DOWNLOAD_FAILED,
                       ),
                       component_id=comp_id, is_progress=False, is_error=True,
                       pct=pct, speed=speed, nm=nm, detail=error_msg)
            return ProvisionResult(
                plan.component, False, error=error_msg, action="fail", code=code,
            )

        # [S-3] fail-closed — SERVER(bgutil)만 무해시를 허용한다. 해시 없는
        # BINARY/PYTHON_PKG는 추출 전에 실패로 마감한다 (조용한 UNVERIFIED
        # 승격 금지). planner가 정상이면 해시가 있어 평시 무영향이다.
        try:
            from minint.infra.provisioning.resolver import ComponentType

            _need_hash = (
                getattr(getattr(plan, "spec", None), "type", None)
                is not ComponentType.SERVER
            )
        except Exception:  # noqa: BLE001 — 판정 실패 시 관대 (기존 동작)
            _need_hash = False
        if _need_hash and not plan.expected_sha256:
            _err = (f"no sha256 source for {plan.component} "
                    f"— refusing unverified install")
            self._emit("DEPS", "FAIL", scope, _err,
                       component_id=comp_id, is_progress=False, is_error=True,
                       pct=pct, speed=speed, nm=nm, detail=_err)
            return ProvisionResult(
                plan.component, False, error=_err, action="fail",
            )

        # [S-3 TOFU] SERVER(bgutil)는 상류 체크섬이 없어 최초 수급 값을
        # 핀으로 삼는다. 버전 동일 + 해시 변경 = 무통보 교체 → 거부하고
        # 기존 설치를 유지한다 (재수급 루프 방지: Fail이지 Retry가 아님).
        try:
            from minint.infra.provisioning.manifest import ProvisionManifest
            from minint.infra.provisioning.resolver import ComponentType
            from minint.infra.updater import is_version_equal

            _is_server = (
                getattr(getattr(plan, "spec", None), "type", None)
                is ComponentType.SERVER
            )
        except Exception:  # noqa: BLE001 — 판정 실패 시 관대 (기존 동작)
            _is_server = False
        _computed = getattr(dl_result, "sha256", None)
        if _is_server and _computed:
            _rec = ProvisionManifest.load(self.base_dir).get_record(plan.component)
            _prior_sha = getattr(_rec, "sha256", "") or ""
            _prior_ver = getattr(_rec, "version", "") or ""
            if (_prior_sha and _prior_ver
                    and is_version_equal(_prior_ver, plan.version)
                    and _prior_sha != _computed):
                _err = (f"supply changed without version bump for {plan.component} "
                        f"— refusing unverified replace (TOFU pin mismatch)")
                self._emit("DEPS", "FAIL", scope, _err,
                           component_id=comp_id, is_progress=False, is_error=True,
                           pct=pct, speed=speed, nm=nm, detail=_err)
                return ProvisionResult(
                    plan.component, False, error=_err, action="fail",
                )

        # 1. 추출 단계: bar, pct, speed, n/m 유지 + msg='extracting...'
        self._emit("DEPS", "FETCH", scope, "extracting...",
                   component_id=comp_id, is_progress=True, is_status=True,
                   pct=100, speed=speed, nm=nm)
        log_f12_net(f"extracting {plan.component} ({plan.archive_type}) -> {plan.install_path}")

        installed_path = await self._extract_and_install(plan, dl_result.task.dest)

        if isinstance(installed_path, str):  # str means error message
            # [v3.13.0 P3-6] 원문 예외를 TUI에 그대로 실지 않는다.
            # 종전에는 "install failed: FileNotFoundError: required file
            # missing ([Errno 2] No such file or directory: '…')"가
            # TUI를 그대로 넘겼고 예산(55자)의 3배를 넘겼다(실측).
            # 판정만 helper에 맡기고 detail은 F12에 남긴다.
            # [A2] A1과 동형 — 동일 사건 이중 발행 제거.
            self._emit(
                "DEPS", "FAIL", scope,
                log_error.summarize(
                    installed_path, fallback=log_error.ErrorCode.SETUP_FAILED
                ),
                component_id=comp_id, is_progress=False, is_error=True,
                pct=100, speed=speed, nm=nm, detail=installed_path,
            )
            return ProvisionResult(
                plan.component, False, error=f"install failed: {installed_path}", action="fail"
            )

        # 2. 검증 단계
        if plan.spec.verify_cmd:
            v_res = Verifier.verify(plan.spec, installed_path)
            # [실실행 로그의 주인 — 12:01 첫실행 실측] `$` 실행문은 스폰한
            # `verify_binary`가 남긴다. 여기서 찍으면 스폰하지 않은
            # whl/서버 검증까지 `$ <디렉터리> --version`처럼 거짓말한다
            # (F12의 ytdlp `$ .../yt-dlp --version`이 그 사례).
            if not v_res.success:
                # [v3.13.0 P3-6] 원문 예외 문자열 대신 분류 요약.
                # [Task 18] 원문은 `detail` 필드로 같은 발행에 싣는다.
                # 종전엔 아래 `log_f12_net`이 같은 사건을 다시 불러
                # 3중 발행이었다. 실행 명령 + 결과(`log_f12_cli`)는
                # 별도 사건이므로 유지한다.
                self._emit(
                    "DEPS", "FAIL", scope,
                    log_error.summarize(
                        f"verification failed: {v_res.error}",
                        # [Task 19 교정] 종전엔 VERIFICATION_TIMEOUT이었고,
                        # 규칙 표가 이 문구를 몰라 그 값이 그대로 TUI에
                        # 노출됐다(실측: 결손 파일인데 "timeout"으로 표시).
                        # 이제 표가 판정한다. 여기 남는 값은 **아무것도
                        # 매칭되지 않았을 때**의 한계선이다.
                        fallback=log_error.ErrorCode.SETUP_FAILED,
                    ),
                    component_id=comp_id, is_progress=False, is_error=True,
                    pct=100, speed=speed, nm=nm,
                    detail=v_res.error,
                )
                return ProvisionResult(
                    plan.component, False, error=f"verification failed: {v_res.error}", action="fail"
                )
            log_f12_net(f"verified {plan.component} binary -> {v_res.version or plan.version}")

        # 3. 마감 확정 (Commit): bar, pct, speed, n/m 유지 + msg='{component} installed' / '{component} updated'
        # [is_status=True — 화석 슬롯 방지] 성공 마감은 TUI 슬롯을 제자리
        # 확정한다. False면 visibility가 F12-only로 닫혀 TUI에
        # `extracting...` 100%가 화석처럼 남는다(가드레일 §30, 12:01 첫실행
        # 실측). 실패 마감(is_error)은 이미 보인다 — 성공만 빠져 있었다.
        action_desc = "updated" if plan.is_update else "installed"
        # [T-C11] 컴포넌트 1건 = 스탬프 1줄. 갱신은 전이를, 설치는 결과를 말한다.
        prev = getattr(plan, "previous_version", None)
        if prev and prev != plan.version:
            status_text = f"{plan.component} {prev} → {plan.version}"
        elif plan.is_update:
            status_text = f"{plan.component} {plan.version} (reinstalled)"
        else:
            status_text = f"{plan.component} {plan.version} installed"
        self._emit("DEPS", "OK", scope, status_text, component_id=comp_id,
                   is_progress=False, is_status=True,
                   pct=100, speed=speed, nm=nm)
        log_f12_net(f"provision complete: {plan.component} ({action_desc}) -> {plan.version}")
        # [F12] 설치 직후 1회 내용 기록 — 이후 대조의 기준점. 실패해도
        # 설치 자체는 성공이므로 F12에만 남기고 결과는 바꾸지 않는다.
        try:
            from minint.infra.provisioning.manifest import hash_content_markers

            content_hashes = hash_content_markers(plan.component, installed_path)
        except Exception:  # noqa: BLE001 — 해시 기록 실패는 수급 성공을 막지 않음
            content_hashes = {}
        return ProvisionResult(
            plan.component, True, version=plan.version, sha256=plan.expected_sha256 or getattr(dl_result, "sha256", None) or "", action="update" if plan.is_update else "install",
            file_sha256=content_hashes,
        )

    async def _extract_and_install(self, plan: ProvisionPlan, archive: Path) -> Path | str:
        """아카이브 추출/설치 수행."""
        try:
            if plan.archive_type == "whl":
                # [ADR-016] 단일 출처: 해제는 `_extract_pylib_whl` →
                # `_extract_from_whl` → `safe_archive` 한 경로뿐이다.
                # 여기서 `safe_extract_zip`을 또 부르면 **같은 whl을 두 번
                # 해제**한다(지금 내가 한 실수). 결과는 우연히 맞지만
                # 책임이 두 곳에 생기고, 한쪽이 고쳐지면 다른 쪽이 조용히
                # 어긋난다(§12-48).
                from minint.infra.updater import _extract_pylib_whl

                # [F2] 해제 대상은 플랜의 설치 경로다. ytdlp는 오버레이와
                # 같아 기존 동작과 동일하고, 플러그인은 자기 폴더에 풀린다.
                # dist-info 접두사는 스펙의 배포명에서 유도한다.
                dist = ((getattr(plan.spec, "dist_name", "") or plan.spec.name)
                        .replace("-", "_"))
                if not _extract_pylib_whl(
                    str(archive), str(plan.install_path), f"{dist}-"
                ):
                    raise RuntimeError(f"whl extract failed: {archive}")
                return plan.install_path

            elif plan.archive_type in ("zip", "server"):
                with tempfile.TemporaryDirectory(prefix=f"cz_{plan.component}_") as td:
                    safe_extract_zip(archive, Path(td))
                    dest = plan.install_path
                    promoted = _promote_extracted_binaries(td, dest, plan.component)
                    if plan.archive_type == "server" and plan.version:
                        try:
                            (dest / ".version").write_text(str(plan.version), encoding="utf-8")
                            if (dest / "server").is_dir():
                                (dest / "server" / ".version").write_text(str(plan.version), encoding="utf-8")
                        except OSError as e:
                            # .version 마커 기록 실패는 설치를 막지 않는다 (F12 진단 기록만)
                            log_f12_net(
                                "failed to write .version marker for "
                                f"{plan.component}: {type(e).__name__}: {e}",
                                is_error=True,
                            )
                    return promoted

            elif plan.archive_type in ("tar.gz", "tar.xz"):
                with tempfile.TemporaryDirectory(prefix=f"cz_{plan.component}_") as td:
                    safe_extract_tar(
                        archive, td,
                        {"tar.gz": "r:gz", "tar.xz": "r:xz"}[plan.archive_type])
                    dest = plan.install_path
                    return _promote_extracted_binaries(td, dest, plan.component)

            elif plan.archive_type == "binary":
                dest = plan.install_path
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(archive, dest)
                if sys.platform != "win32":
                    dest.chmod(0o755)
                    # async 컨텍스트 — xattr 프로세스는 worker thread에서 실행 (블로킹 금지)
                    await astrip_macos_quarantine(str(dest))
                return dest

            return f"unknown archive type: {plan.archive_type}"

        except PermissionError as e:
            return f"PermissionError: file locked or access denied ({e}) — close conflicting programs, press ENTER to retry"
        except FileNotFoundError as e:
            return f"FileNotFoundError: required file missing ({e})"
        except OSError as e:
            if getattr(e, "winerror", None) == 32:
                return "file in use by another process (WinError 32) — close background processes, press ENTER to retry"
            return f"{type(e).__name__}: {e}"
