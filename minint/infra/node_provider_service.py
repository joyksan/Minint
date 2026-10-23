"""Node.js 런타임 수급 전용 모듈 (SSOT: writable_base()/node 단일 경로).

- node_exe / node_major_version / npm_exe : node 실행 파일 탐색
- node_ok / ensure_node_runtime : bgutil 요구 버전 충족 검증·자동 수급
- npm 무결성 판정은 manifest 표(`component_intact`)에 위임 (F8) —
  이중 판정 금지. 이 모듈에 npm 경로 판정을 두지 않는다.

[SSOT 원칙 v3.10.0]
- 오직 writable_base()/node/ 단일 경로만 읽기/쓰기
- 시스템 PATH / frozen 번들(_MEIPASS, _internal) / bundle_root 탐색 완전 제거
- 수급은 ProvisioningManager(bridge) 위임 — 이 모듈은 경로 판정만 담당
- 앱 전용 경로에 없으면 정직하게 None 반환 (FAIL FAST, silent fallback 없음)

서버 기동/빌드/소스 수급은 pot_server.py가 담당.
"""
import json
import os
import platform
import re
import subprocess
import urllib.request
from pathlib import Path

from minint.foundation.diagnostics.raw_log_handler import log_f12_cli, log_f12_net

# [ADR-020] "실행 불가" errno 목록 SSOT 재사용 — 여기서 다시 정의하면 두 개의
# 진실이 생긴다(ADR-006과 같은 원리). 순환 없음: `dep_fault_signal`은
# `node_provider`를 import하지 않는다.
from minint.infra.dep_fault_signal import _EXEC_BROKEN
from minint.infra.paths import get_writable_base

# ── 상수 (node_provider 전용) ──────────────────────────────────────
NODE_MIN_MAJOR = 22  # bgutil 서버의 Node 요구사항 (require(esm) 기본 지원선)
# [HAL 이관] _NO_WINDOW는 하위 호환 별칭 — 실체는 platform.spawn_kwargs().
# pot_provider가 `from node_provider import _NO_WINDOW`로 재수출하므로 유지.
_NO_WINDOW = 0
_node_ver_cache: dict = {}


def node_major_version(node_path, timeout=10):
    """node --version 출력에서 major 버전 추출 (판별 실패 시 None, 결과 캐시)."""
    if not node_path:
        return None
    if node_path in _node_ver_cache:
        return _node_ver_cache[node_path]
    major = None
    try:
        from minint.infra.os_platform import sanitized_spawn_env, spawn_kwargs

        out = subprocess.run(
            [node_path, "--version"],
            capture_output=True, text=True,
            encoding="utf-8", errors="replace",
            timeout=timeout, check=False,  # PLW1510: 파싱 실패는 None 반환 계약
            env=sanitized_spawn_env(),
            **spawn_kwargs(),
        )
        version_out = (out.stdout or "").strip()
        log_f12_cli(f"{node_path} --version", version_out)
        m = re.match(r"v?(\d+)", version_out)
        if m:
            major = int(m.group(1))
    except Exception as e:  # noqa: BLE001 — node --version은 **버전 표시용 fallback**
        # [판정이 아니라 표시다 — 재-raise 하지 않는다]
        # 이 함수의 유일한 역할은 `_resolve_component`의 3번 항목
        # ("deps에 버전이 없을 때만 probe로 버전 확보")이다. 즉 **표시**.
        # 트리거 probe가 아니므로 heal 신호를 올릴 이유가 없다 —
        # heal 신호는 실제 실행 지점(스폰/빌드)이 이미 내보낸다:
        #     pot_server._spawn_node_server → Popen → OSError(ENOEXEC)
        #     pot_server._run_and_stream_log → Popen → OSError(ENOEXEC)
        # 게이트에서 raise하면 그 예외가 L0 판정 경로까지 새어
        # "아직 아무것도 안 한 시점에 heal이 걸린다"가 되었고, 실제로
        # L0 비용 계약(subprocess 0회)도 깨뜨렸다(테스트가 1바이트 픽스처로
        # 실증 — TestPreP316Migration이 ENOEXEC로 죽었다).
        major = None
        # [캐시 오염 방지 — 이건 판정 정확도의 문제다]
        # 손상은 heal로 바뀌어야 하는데 `None`을 캐시에 남기면
        # heal로 바이너리를 교체해도 구버전/없음 판정이 계속된다.
        # 실패를 캐시하지 않는다 → heal 후 재검증이 정상적으로 돈다.
        if isinstance(e, OSError) and getattr(e, "errno", None) in _EXEC_BROKEN:
            log_f12_cli(
                f"{node_path} --version",
                f"exec broken (errno={e.errno}) — not cached",
                is_error=True,
            )
            return None
        # [Silent fallback 제거] 버전 판별 실패 로그
        log_f12_cli(f"{node_path} --version", f"Exception: {e}", is_error=True)
    _node_ver_cache[node_path] = major
    return major


def latest_lts_node_url(major=NODE_MIN_MAJOR):
    """nodejs.org dist index에서 지정 major의 최신 플랫뷸 URL.

    [호환 유지] ProvisioningManager._fetch_from_nodejs가 사용.
    """
    try:
        with urllib.request.urlopen(
            "https://nodejs.org/dist/index.json", timeout=15
        ) as resp:
            entries = json.load(resp)
        ver = next(
            (
                e.get("version")
                for e in entries
                if str(e.get("version", "")).startswith(f"v{major}.")
            ),
            None,
        )
        if ver:
            return _platform_node_url(ver)
    except Exception as e:  # noqa: BLE001 — 호출부가 명시적 실패로 처리
        log_f12_net(f"nodejs.org dist fetch failed: {type(e).__name__}", is_error=True)
    return None


def _platform_node_url(ver):
    """플랫폼별 Node.js 배포 URL 생성 (Windows: zip, macOS: tar.gz).

    [호환 유지] ProvisioningManager._fetch_from_nodejs에서 재사용.
    """
    from minint.infra.os_platform import is_macos, is_windows

    if is_windows():
        return f"https://nodejs.org/dist/{ver}/node-{ver}-win-x64.zip"
    if is_macos():
        arch = "arm64" if platform.machine() == "arm64" else "x64"
        return f"https://nodejs.org/dist/{ver}/node-{ver}-darwin-{arch}.tar.gz"
    arch = "arm64" if platform.machine() == "arm64" else "x64"
    return f"https://nodejs.org/dist/{ver}/node-{ver}-linux-{arch}.tar.gz"


# ── Node.js 실행 파일 탐색 (SSOT: writable_base()/node 단일 경로) ──
def npm_exe() -> Path | None:
    """npm 실행 스크립트 경로 — `node_exe()`와 **같은 자리**.

    [P3-15a] 반환 타입을 `Path`로 통일했다. 원래는 `str`을 반환해서
    호출부마다 `str()`/`Path()` 변환이 흩어졌고, `component_intact`처럼
    `Path`를 기대하는 코드와 어긋났다. **같은 대상이면 같은 계약.**

    [동일 자리의 근거] `node_exe()`가 `<base>/node/bin/node`로 확정됐으므로
    npm은 같은 `bin/` 아래다. Node 배포 구조상 `bin/node` + `bin/npm`은 쌍이다.
    """
    node = node_exe()
    if not node:
        return None
    from minint.infra.os_platform import is_windows as _is_win

    name = "npm.cmd" if _is_win() else "npm"
    cand = Path(node).parent / name
    return cand if cand.is_file() else None


def node_ok():
    """현재 탐색된 node가 bgutil 요구 버전(Node >= 22)을 충족하는지."""
    return (node_major_version(node_exe()) or 0) >= NODE_MIN_MAJOR


def _node_root() -> Path:
    """node 배포물 루트 — `MIRROR_REGISTRY`가 SSOT (P3-15a).

    폴더명을 여기서 박지 않는다. `resolver`가 설치하는 경로와
    실행이 보는 경로가 갈라지면 조용히 분열한다 — yt-dlp에서 이미 그랬다.
    """
    from minint.infra.provisioning.resolver import MIRROR_REGISTRY

    return Path(get_writable_base()) / MIRROR_REGISTRY["node"].install_rel_path


def node_exe(probe_version: bool = True) -> Path | None:
    """PO Token 서버 기동용 node 탐색 — SSOT 단일 경로 (v3.8.2).

    [SSOT 원칙] 오직 writable_base()/node/ 하위만 탐색.
    - frozen 번들(_MEIPASS, _internal), bundle_root, 시스템 PATH 완전 제거
    - 실행 비트 보장(macOS) + 요구 버전 필터
    - 후보 없으면 None → ProvisioningManager 수급 트리거

    [반환 계약] Path | None — 호출부가 .exists()를 사용하므로 Path 객체 반환.

    [probe_version] 버전 필터에서 `node --version` subprocess를 띄울지 여부.
    - True  (기본): 요구 버전(NODE_MIN_MAJOR) 충족 후보를 우선 선택.
              정확하지만 subprocess 1회/후보 (~15ms) — 수급·검증 경로용.
    - False (L0)  : 존재하는 첫 후보를 즉시 반환. subprocess 0회.
              check_deps() 등 기동 게이트 경로용 — 버전은 manifest가 SSOT.

    [Windows 구조 폴백] Windows용 Node.js zip은 `node.exe`와 `node_modules/`
    이 아카이브 루트에 위치하므로, 표준 `bin/` 구조가 없을 때 루트도 확인한다.
    """
    from minint.infra.os_platform import exe_suffix
    from minint.infra.os_platform import is_windows as _np_is_win

    exe_name = f"node{exe_suffix()}"

    # [P3-15a] **정해진 한 곳만** 본다: `<writable_base>/node/bin/node`
    #
    # 원래는 ① `node/node` ② `node/bin/node` ③ `os.walk` 재귀를 순서대로
    # 시도해 후보를 쌓았다. ③이 문제다:
    #   - `cz_*`/`tmp`만 걸러냈으니 다른 이름의 임시 추출 디렉터리는 통과한다.
    #     거기에 낡은 node가 남으면 **그게 선택된다.**
    #   - 파일 하나만 지워도 "다른 데서 찾으면 되니까"로 넘어가서
    #     **무결성 결함이 조용히 사라진다.** 자기치유가 죽는다.
    #   - P3-1에서 해치린 `component_intact` 분열의 동일 유형이다.
    #
    # [왜 `bin/` 하위가 정답인가]
    # Node 공식 배포 구조가 그대로다 (tarball: `node-vX/bin/node`,
    # zip: `node.exe`). P3-11 표에도 "유지 (tarball 구조 — 예외)"로 적혀 있다.
    # 예외를 인정하되 **위치를 정한다** — 추측으로 찾지 않는다.
    exe = _node_root() / "bin" / exe_name
    if exe.is_file():
        # [macOS] tar.gz 추출 시 실행 비트 누락 방지
        if not _np_is_win():
            try:
                mode = os.stat(exe).st_mode
                if not (mode & 0o111):
                    os.chmod(exe, mode | 0o755)
            except OSError:
                logger.debug("silent OSError", exc_info=True)
                pass
        # [L0 경로] 버전 probe 생략 — 존재 확인만으로 반환 (subprocess 0회)
        return exe

    # [Windows 폴백] Windows용 zip은 node.exe가 루트에 있음
    if _np_is_win():
        exe_root = _node_root() / exe_name
        if exe_root.is_file():
            return exe_root

    return None


def ensure_node_runtime(log_func):
    """bgutil 서버 요구(Node >= 22) 충족 — ProvisioningManager 위임 (v3.8.2).

    [SSOT] 수급은 ProvisioningManager → bridge → ProvisioningManager로 위임.
    npm 무결성 판정은 manifest 표(`component_intact`)에 위임한다 (F8).
    이 모듈은 경로 탐색(node_exe)만 담당.

    Returns:
        True: node 요구 버전 충족 + npm 무결
        False: 수급 실패 또는 수급 후에도 요구 미충족
    """
    # 1. 현재 상태 확인 (SSOT: writable_base()/node만)
    cur = node_exe()
    cur_major = node_major_version(cur) if cur else None
    # [F8] npm 판정은 manifest 표에 위임 — 이중 판정 금지. 결손명은
    # F12에 남겨 "깨졌다"가 아니라 "무엇이 없는지"를 말한다.
    from minint.infra.provisioning.manifest import (
        component_intact,
        missing_members,
    )

    cur_intact = bool(cur) and component_intact("node", cur)
    if cur_major is not None and cur_major >= NODE_MIN_MAJOR and cur_intact:
        return True
    if cur_major is not None and cur_major >= NODE_MIN_MAJOR and not cur_intact:
        missing = ", ".join(missing_members("node", cur)) if cur else "node binary"
        log_func(f"[~] node ok but npm incomplete (missing: {missing}) — reinstalling runtime.")
    elif cur_major is not None:
        log_func(
            f"Node.js v{cur_major} is below bgutil requirement "
            f"(Node >= {NODE_MIN_MAJOR}) — reconfiguring to latest runtime."
        )
    else:
        log_func("node.js >= 22 missing — downloading portable runtime")

    # 2. ProvisioningManager 위임 (동기 브리지)
    try:
        from minint.infra.provisioning.bridge import provision_component_sync

        def _bridge_log(evt, **kwargs):
            is_status = kwargs.get("is_status", getattr(evt, "is_status", False))
            is_error = kwargs.get("is_error", getattr(evt, "is_error", False))
            component_id = kwargs.get("component_id", getattr(evt, "component_id", "deps_node"))
            is_progress = kwargs.get("is_progress", getattr(evt, "is_progress", False))
            msg = evt if isinstance(evt, str) else getattr(evt, "msg", str(evt))
            try:
                log_func(msg, is_status=is_status, is_error=is_error,
                         component_id=component_id, is_progress=is_progress)
            except TypeError:
                try:
                    log_func(msg, is_status=is_status, is_error=is_error)
                except TypeError:
                    log_func(msg)
        result = provision_component_sync("node", log_func=_bridge_log, force=True)
        if result is None or not result.success:
            log_func(f"Node.js provisioning failed: {result.error if result else 'unavailable'}", False, True)
            return False
    except Exception as e:  # noqa: BLE001 — 프로비저닝 예외는 log_func 전달 후 False
        log_func(f"Node.js provisioning failed: {e}", False, True)
        return False

    # 3. 재검증 (수급 후) — 버전 부족과 npm 결손을 구분한다 (Task 9).
    # 종전엔 둘 다 "still below requirement"라 버전 충족 + npm 결손 때도
    # 버전 탓으로 돌렸다 (거짓 메시지). 조건을 나눠 사실을 말한다.
    _node_ver_cache.clear()
    new_node = node_exe()
    new_major = node_major_version(new_node) if new_node else None
    if new_major is not None and new_major >= NODE_MIN_MAJOR:
        # [F8] 수급 후 재검증도 같은 표로 — 판정 주체가 둘로 갈라지지 않는다.
        from minint.infra.provisioning.manifest import (
            component_intact,
            missing_members,
        )

        if bool(new_node) and component_intact("node", new_node):
            log_func(f"portable Node.js v{new_major} ready.")
            _prune_outdated_node_dirs()
            return True
        missing = (
            ", ".join(missing_members("node", new_node)) if new_node else "node binary"
        )
        log_func(
            f"Node.js v{new_major} meets requirement (Node >= {NODE_MIN_MAJOR}) "
            f"but npm is incomplete (missing: {missing})",
            False, True,
        )
        return False
    log_func(
        f"Node.js still below requirement (>= {NODE_MIN_MAJOR}) after configure",
        False, True,
    )
    return False


def _prune_outdated_node_dirs():
    """오래된 node 버전 디렉토리 정리 (SSOT: writable_base()/node만 대상)."""
    node_dir = os.path.join(get_writable_base(), "node")
    if not os.path.isdir(node_dir):
        return
    import shutil as _shutil

    # 최신 node 실행파일 위치 기준으로 상위 디렉토리 유지
    current = node_exe()
    if not current:
        return
    keep_root = os.path.dirname(current)
    for entry in os.listdir(node_dir):
        full = os.path.join(node_dir, entry)
        if not os.path.isdir(full):
            continue
        # 유지 대상이면 스킵
        try:
            if os.path.samefile(full, keep_root) or keep_root.startswith(full + os.sep):
                continue
        except OSError:
            continue
        # npm/node_modules가 포함된 폴더만 대상 (안전장치)
        if any(f.startswith("node") for f in os.listdir(full)[:5]):
            try:
                _shutil.rmtree(full, ignore_errors=True)
            except OSError:
                logger.debug("silent OSError", exc_info=True)
                pass