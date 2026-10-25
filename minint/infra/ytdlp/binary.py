"""yt-dlp 바이너리 경로·버전 판정 (SRP).

- 실행 파일 위치는 `MIRROR_REGISTRY["ytdlp"].install_rel_path` 단일 출처
- `--version` probe로 버전을 판정하고, 실패는 미설치와 구분해 기록
"""
import os
import platform
import re
import subprocess
import sys
from pathlib import Path

from minint.foundation.diagnostics.raw_log_handler import log_f12_cli
from minint.infra.paths import get_writable_base

# ── 상수 ──────────────────────────────────────────────────────────────
# `--version` probe timeout (초).
# [P3-15a 실측 2026-09-29] 이 기계에서 11.5초 걸렸다(3회 측정 편차 <0.4초).
# 기존 10초는 **항상 실패**해서 `yt_dlp_version()`이 None을 돌려주었다.
# 느린 기기·첫 실행·AV/Endpoint Security 스캔이 겹치면 더 길어진다.
_VERSION_PROBE_TIMEOUT = 30


def _exe_suffix() -> str:
    """현재 OS의 실행 파일 확장자 반환."""
    return ".exe" if sys.platform == "win32" else ""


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
        → 설치 여부 판정이 조용히 틀어짐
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


