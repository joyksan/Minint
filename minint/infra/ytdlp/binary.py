"""yt-dlp 바이너리 경로 관리 모듈 (SRP: yt-dlp 실행 파일 탐색·수급·갱신만 담당).

- system PATH의 yt-dlp 최우선 사용
- 없으면 OS 표준 경로(%LOCALAPPDATA%\\Minint\\bin\\ 또는 ~/.local/bin/)에서 탐색
- 없으면 GitHub releases에서 yt-dlp 바이너리 직접 다운로드
- 업데이트는 동일 경로에 덮어쓰기
"""
import json
import os
import platform
import re
import stat
import subprocess
import sys
import urllib.request
from pathlib import Path

from minint.foundation.diagnostics.log_emitter_service import emit_component
from minint.foundation.diagnostics.raw_log_handler import log_f12_cli, log_f12_net
from minint.infra.paths import get_writable_base

# ── 상수 ──────────────────────────────────────────────────────────────
YTDLP_MIN_VERSION = (2024, 1, 1)  # 최소 요구 버전

# `--version` probe timeout (초).
# [P3-15a 실측 2026-09-29] 이 기계에서 11.5초 걸렸다(3회 측정 편차 <0.4초).
# 기존 10초는 **항상 실패**해서 `yt_dlp_version()`이 None을 돌려주었다.
# 느린 기기·첫 실행·AV/Endpoint Security 스캔이 겹치면 더 길어진다.
_VERSION_PROBE_TIMEOUT = 30

# GitHub releases URL 템플릿
_YTDLP_RELEASE_API = "https://api.github.com/repos/yt-dlp/yt-dlp/releases/latest"
# Nightly builds: 플랫폼별 asset 이름 사용 (stable과 동일 패턴)
_YTDLP_NIGHTLY_BASE = "https://github.com/yt-dlp/yt-dlp-nightly-builds/releases/latest/download"


def _exe_suffix() -> str:
    """현재 OS의 실행 파일 확장자 반환."""
    return ".exe" if sys.platform == "win32" else ""


def _bin_dir() -> Path:
    """yt-dlp 바이너리가 설치될 표준 디렉터리 반환.

    Dev/Frozen 공통: get_writable_base()/bin/
    Windows: %LOCALAPPDATA%/Minint/bin/
    Unix: ~/.local/bin/
    """
    base = get_writable_base()
    return Path(base) / "bin"


def _platform_asset_name(ver: str) -> str:
    """플랫폼별 yt-dlp 배포 에셋 이름 생성."""
    system = platform.system().lower()
    suffix = _exe_suffix()

    if system == "windows":
        # Windows는 x86_64만 공식 지원 (arm64는 별도 빌드 필요)
        return f"yt-dlp{suffix}"
    elif system == "darwin":
        # macOS: 유니버설 바이너리(arm64+x86_64)
        return f"yt-dlp_macos{suffix}"
    else:
        # Linux: x86_64 static 빌드
        return f"yt-dlp_linux{suffix}"


def _platform_asset_url(ver: str) -> str:
    """플랫폼별 yt-dlp 배포 URL 생성."""
    asset = _platform_asset_name(ver)
    return f"https://github.com/yt-dlp/yt-dlp/releases/download/{ver}/{asset}"


def _latest_stable_version() -> str | None:
    """GitHub API에서 최신 안정 버전을 조회한다."""
    try:
        req = urllib.request.Request(
            _YTDLP_RELEASE_API,
            headers={"User-Agent": "Minint", "Accept": "application/vnd.github.v3+json"},
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.load(resp)
            tag = data.get("tag_name", "").lstrip("v")
            if tag:
                return tag
    except Exception as e:  # noqa: BLE001 — 호출부가 명시적 실패로 처리
        log_f12_net(f"GitHub API failed for latest yt-dlp version: {e}")
    return None


def _download_with_progress(url: str, dest: Path, log_func=None, label: str = "") -> bool:
    """진행 로그 포함 파일 다운로드. 성공 시 True 반환."""
    log_f12_net(f"GET {url} -> {dest}")
    if log_func:
        log_func(emit_component("DEPS", "RUN", "YTDL", f"{label or os.path.basename(url)} downloading..."))

    tmp = dest.with_suffix(dest.suffix + ".part")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Minint"})
        with urllib.request.urlopen(req, timeout=60) as resp, open(tmp, "wb") as f:
            total = int(resp.headers.get("Content-Length", 0))
            done = 0
            last_pct = -1
            while True:
                chunk = resp.read(1024 * 512)
                if not chunk:
                    break
                f.write(chunk)
                done += len(chunk)
                if total:
                    pct = done * 100 // total
                    if pct != last_pct and pct % 5 == 0:
                        last_pct = pct
                        if log_func:
                            log_func(emit_component("DEPS", "RUN", "YTDL", f"{label} {pct}%"))
        os.replace(tmp, dest)
        log_f12_net(f"Saved {dest} ({dest.stat().st_size / 1048576:.1f} MB)")
        if log_func:
            log_func(emit_component("DEPS", "OK", "YTDL", f"{label} done ({dest.stat().st_size / 1048576:.1f} MB)"))
        return True
    except Exception as e:  # noqa: BLE001 — 다운로드 실패는 log_func 전달 후 False
        log_f12_net(f"Download failed: {url} ({e})", is_error=True)
        if log_func:
            log_func(emit_component("DEPS", "FAIL", "YTDL", f"{label} download failed: {e}", is_error=True))
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            logger.debug("silent OSError", exc_info=True)
            pass
        return False


# ── yt-dlp 실행 파일 탐색 ─────────────────────────────────────────────
def yt_dlp_path() -> Path | None:
    """yt-dlp 실행 파일 경로 — **정해진 한 곳만** 본다 (없으면 None).

    [왜 우선순위가 없어야 하는가 — P3-15a, 사용자 정정]
    여기 원래 3단 폴백이 있었다: manifest → `bin/` → `yt-dlp/`. (ADR-016: .pylib 제거)
    **우선순위 조회는 존재해선 안 된다.** 정답이 여러 개라는 뜻이고,
    그만큼 "어느 쪽이 옳은지"를 실행해 봐야만 알 수 있는 상태가 된다.

    [내가 만든 결함]
    P3-15a에서 manifest를 최우선으로 올리는 방식으로 "고쳤는데",
    그것은 **증상이 아니라 원인**을 고친 것이었다. 후보를 늘린 셈이라
    분열 위험이 그대로였다. P3-8에서 `component_intact`로 없앤 분열과
    같은 종류다 — 기준을 하나 더 둔 것.

    [정답]
    `MIRROR_REGISTRY["ytdlp"].install_rel_path` — 여기로 **설치되고**,
    여기를 **보고**, 여기가 **기록된다**. 수급(resolver)·실행(여기)·manifest가
    같은 상수를 본다. 비교가 필요 없으니 꼬일 수 없다.

    [반환 계약] Path | None — 호출부가 `.exists()`를 쓴다.
    """
    from minint.infra.provisioning.resolver import MIRROR_REGISTRY

    rel = MIRROR_REGISTRY["ytdlp"].install_rel_path
    exe = Path(get_writable_base()) / rel
    if exe.is_file() and os.access(exe, os.X_OK):
        return exe
    return None


def yt_dlp_version(exe_path: str | None = None) -> tuple[int, int, int] | None:
    """yt-dlp --version 출력에서 (major, minor, patch) 튜플 반환.

    [timeout 10 → 30 — 실측 근거, P3-15a]
    앱 첫 실행 후 ready 상태에서 측정하니 `~/.config/minint/yt-dlp/yt-dlp --version`가
    **11.5초** 걸렸다(3회: 11.58 / 11.56 / 11.93). 셸에서 직접 실행해도
    같으므로 Python 문제가 아니다. `timeout=10`을 **항상 넘겨서** 이 함수가
    `None`을 돌려주었다:
        yt_dlp_version() → None
        yt_dlp_ok()      → False
        ensure_yt_dlp()  → "설치돼 있는데" 재다운로드 경로
    판정이 조용히 틀어지는 것이 가장 나쁜 종류의 버그라 여유를 두었다.

    [ADR-015 정정 2026-09-30] 지연의 원인은 **PyInstaller onefile 부팅**이다
    (서명/xattr/AV가 아니다 — 서명 검증 0.1초, xattr 제거·재서명 무변화).
    real 11.60 / user 0.70 / sys 0.30 = 10.6초는 I/O 대기. 매 실행마다
    TMPDIR에 72MB를 풀어 쓴다. 같은 버전 순수 Python은 0.48초.
    **binary-only 사용자 계약 때문에 timeout 30초는 그대로 둔다** —
    onefile 대체는 ADR-015 대안 C로 보류한다.

    [timeout을 예외로 구분 — 조용한 실패 금지]
    timeout은 "설치 안 됨"이 아니라 **판정 실패**다. 구분하지 않으면 heal이
    없는 바이너리를 없는 대로 두고, 있는 바이너리를 없는 것으로 취급한다.
    `TimeoutExpired`는 `is_error=True`로 F12에 남기고 None을 돌려준다
    (기동 경로가 깨지지 않게 하되, 근거는 반드시 남긴다).
    """
    exe = exe_path or yt_dlp_path()
    if not exe:
        return None
    cmd_str = f"{exe} --version"
    try:
        from minint.infra.os_platform import sanitized_spawn_env

        result = subprocess.run(
            [str(exe), "--version"],
            capture_output=True, text=True, timeout=_VERSION_PROBE_TIMEOUT,
            encoding="utf-8", errors="replace",
            check=False,  # PLW1510: returncode==0 분기로 버전 판정
            env=sanitized_spawn_env(),
        )
        output_str = result.stdout or result.stderr or ""
        log_f12_cli(cmd_str, output_str.strip())
        if result.returncode == 0:
            m = re.match(r"(\d+)\.(\d+)\.(\d+)", output_str.strip())
            if m:
                return tuple(map(int, m.groups()))
    except subprocess.TimeoutExpired:
        # [판정 실패] "설치 안 됨"과 구분한다 — 재수급이 정답이 아닐 수 있다.
        log_f12_cli(
            cmd_str,
            f"version probe timeout after {_VERSION_PROBE_TIMEOUT}s "
            "(verdict failed — not uninstalled)",
            is_error=True,
        )
    except Exception as e:  # noqa: BLE001 — 실행 실패는 None (미확인)이되 근거는 남긴다
        log_f12_cli(cmd_str, f"Exception: {e}", is_error=True)
    return None


def yt_dlp_ok(exe_path: str | None = None, min_version: tuple[int, int, int] = YTDLP_MIN_VERSION) -> bool:
    """지정된 버전 이상인지 확인."""
    ver = yt_dlp_version(exe_path)
    return ver is not None and ver >= min_version


# ── yt-dlp 자동 수급/설치 ─────────────────────────────────────────────
def ensure_yt_dlp(log_func=None, channel: str = "stable") -> bool:
    """yt-dlp 실행 파일 확보 (없으면 자동 다운로드/설치)."""
    # 이미 유효한 버전이 있으면 스킵
    if yt_dlp_ok():
        if log_func:
            log_func(emit_component("DEPS", "OK", "YTDL", "yt-dlp already available"))
        return True

    if log_func:
        log_func(emit_component("DEPS", "RUN", "YTDL", "yt-dlp missing or outdated — downloading..."))

    # 설치 대상 디렉터리
    bin_dir = _bin_dir()
    bin_dir.mkdir(parents=True, exist_ok=True)
    suffix = _exe_suffix()
    dest = bin_dir / f"yt-dlp{suffix}"

    # 채널별 다운로드 URL 결정
    if channel == "nightly":
        # Nightly도 플랫폼별 asset 이름 사용 (macOS는 _macos 접미사 필요)
        asset = _platform_asset_name("nightly")
        url = f"{_YTDLP_NIGHTLY_BASE}/{asset}"
    else:
        ver = _latest_stable_version()
        if not ver:
            if log_func:
                log_func(emit_component(
                    "DEPS", "FAIL", "YTDL",
                    "latest yt-dlp version could not be resolved",
                    is_error=True,
                ))
            return False
        url = _platform_asset_url(ver)

    try:
        if not _download_with_progress(url, dest, log_func, "yt-dlp binary downloading"):
            return False

        # 실행 권한 부여
        if suffix == ".exe":
            # Windows에서는 확장자로 충분
            pass
        else:
            dest.chmod(dest.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

        # 버전 검증
        if yt_dlp_ok(str(dest)):
            if log_func:
                log_func(emit_component("DEPS", "OK", "YTDL", f"yt-dlp installed at {dest}"))
            return True
        else:
            if log_func:
                log_func(emit_component("DEPS", "FAIL", "YTDL", "installed binary version check failed", is_error=True))
            return False
    except Exception as e:  # noqa: BLE001 — 바이너리 설치 예외는 log_func 전달 후 False
        if log_func:
            log_func(emit_component("DEPS", "FAIL", "YTDL", f"install failed: {e}", is_error=True))
        return False

    return False


# ── yt-dlp 업데이트 ───────────────────────────────────────────────────
def upgrade_yt_dlp(channel: str = "stable", log_func=None) -> tuple[int, str]:
    """yt-dlp 바이너리 업데이트 (OS 표준 경로에 직접 교체)."""
    if not ensure_yt_dlp(log_func, channel):
        return 1, "ensure_yt_dlp failed"

    # 현재 버전 확인
    current = yt_dlp_version()
    # 최신 버전 확인
    if channel == "nightly":
        # nightly는 항상 최신으로 간주 (버전 번호 없음)
        return 0, "updated to nightly"
    else:
        latest = _latest_stable_version()
        if not latest:
            return 1, "latest yt-dlp version could not be resolved"
        if current:
            cur_ver = ".".join(map(str, current))
            if cur_ver == latest:
                return 0, f"already up to date ({cur_ver})"
        return 0, f"updated to {latest}"