"""bgutil PO Token 서버 수명 주기 전용 모듈.

- 단일 슬롯(deps_bgutil_build) 바운스 펄스 바 기반 서버 빌드 진행률 통합
- 불필요한 줄 복제 및 build complete 중복 발행 원천 차단 (첫 실행 총 5개 바 유지)
- pot_provider_service 요구 심볼 18종 100% 호환 제공
"""

import json
import os
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import urllib.request
from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from minint.foundation.diagnostics import ProgressBar
from minint.foundation.diagnostics.log_emitter_service import (
    emit_component,
)
from minint.foundation.diagnostics.log_emitter_service import (
    make_bouncing_bar as _make_bouncing_bar,
)
from minint.foundation.diagnostics.raw_log_handler import log_f12_cli, log_f12_net
from minint.infra import archiver
from minint.infra.dep_fault_signal import _EXEC_BROKEN
from minint.infra.node_provider_service import (
    ensure_node_runtime,
    node_exe,
    node_ok,
)
from minint.infra.os_platform import (
    attach_to_parent_lifecycle,
    daemon_spawn_kwargs,
    is_windows,
    sanitized_spawn_env,
)
from minint.infra.os_platform import (
    kill_tree as kill_tree_platform,
)
from minint.infra.paths import get_writable_base
from minint.infra.po_client import DEFAULT_PORT, probe_server


class ResultCode(str, Enum):
    """Result 코드 열거 (B7/D-F8) — 리터럴 분산 생성 금지.

    str 상속이라 기존 문자열 비교·로그 표기가 그대로 살아 있다.
    """

    OK = "OK"
    NPM_FAILED = "NPM_FAILED"
    TSC_FAILED = "TSC_FAILED"
    NODE_MISSING = "NODE_MISSING"
    NPM_MISSING = "NPM_MISSING"
    SOURCE_MISSING = "SOURCE_MISSING"
    ARTIFACT_MISSING = "ARTIFACT_MISSING"
    EXEC_BROKEN = "EXEC_BROKEN"
    VERSION_UNRESOLVED = "VERSION_UNRESOLVED"


@dataclass
class Result:
    """표준화된 성공/실패 결과."""

    success: bool
    value: object | None = None
    error: str | None = None
    code: ResultCode = ResultCode.OK
    cause: BaseException | None = None

    @property
    def healable(self) -> bool:
        return self.code in _HEALABLE_CODES


_HEALABLE_CODES = frozenset(
    {
        ResultCode.NODE_MISSING,
        ResultCode.NPM_MISSING,
        ResultCode.SOURCE_MISSING,
        ResultCode.ARTIFACT_MISSING,
        ResultCode.EXEC_BROKEN,
    }
)

_TAG_ZIP = (
    "https://github.com/Brainicism/bgutil-ytdlp-pot-provider/archive/refs/tags/{ver}.zip"
)

_NPM_CI_TIMEOUT = 600
_TSC_TIMEOUT = 300
_PREWARM_LOCK_PORT = 49151


def server_home() -> str:
    """PO Token 서버 소스/빌드 경로."""
    from minint.infra.provisioning.resolver import MIRROR_REGISTRY

    writable_path = os.path.join(
        get_writable_base(), MIRROR_REGISTRY["bgutil"].install_rel_path
    )
    os.makedirs(writable_path, exist_ok=True)
    return writable_path


def server_log_path() -> str:
    return os.path.join(get_writable_base(), "bgutil_server.log")


def read_server_log_tail(n: int = 10) -> str:
    log_file_path = server_log_path()
    if os.path.isfile(log_file_path):
        try:
            with open(log_file_path, encoding="utf-8", errors="replace") as f:
                return "".join(f.readlines()[-n:])
        except OSError:
            return ""
    return ""


def latest_server_ver(timeout: int = 3) -> str | None:
    try:
        req = urllib.request.Request(
            "https://api.github.com/repos/Brainicism/bgutil-ytdlp-pot-provider/releases/latest",
            headers={"User-Agent": "Minint"},
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return (json.load(resp).get("tag_name") or "").strip() or None
    except (OSError, urllib.error.URLError, json.JSONDecodeError):
        return None


def server_installed_ver() -> str | None:
    for cand in (
        os.path.join(server_home(), ".version"),
        os.path.join(server_home(), "server", ".version"),
    ):
        try:
            if os.path.isfile(cand):
                with open(cand, encoding="utf-8") as f:
                    v = f.read().strip()
                    if v:
                        return v
        except OSError:
            logger.debug("silent OSError", exc_info=True)
            pass

    pkg_json = os.path.join(server_home(), "server", "package.json")
    if os.path.isfile(pkg_json):
        try:
            with open(pkg_json, encoding="utf-8") as f:
                return json.load(f).get("version")
        except (OSError, json.JSONDecodeError):
            logger.debug("silent (OSError, json.JSONDecodeError)", exc_info=True)
            pass
    return None


def built_server_js() -> str | None:
    from minint.infra.provisioning.manifest import component_artifact

    js_path = os.path.join(server_home(), component_artifact("bgutil"))
    return os.path.normpath(js_path) if os.path.isfile(js_path) else None


def bgutil_source_present() -> bool:
    src_dir = os.path.join(server_home(), "server")
    return os.path.isfile(os.path.join(src_dir, "package.json")) and os.path.isfile(
        os.path.join(src_dir, "package-lock.json")
    )


def build_artifact_intact() -> tuple[bool, str]:
    js = built_server_js()
    if not js:
        return False, "ARTIFACT_MISSING: build/main.js 없음"
    try:
        size = os.path.getsize(js)
    except OSError as e:
        return False, f"ARTIFACT_MISSING: stat 실패 ({type(e).__name__})"
    if size == 0:
        return False, "ARTIFACT_MISSING: main.js 0바이트"
    return True, f"main.js {size:,}B"


def pot_readiness(
    log_func=None, check_stale: bool = False, want_refresh: bool = False
) -> tuple[bool, str]:
    """기동 가능성 L0 경량 판정."""
    if not node_exe(probe_version=False):
        if log_func:
            log_func("[pot-readiness] not ready: node missing")
        return False, "node missing"
    if not built_server_js():
        if log_func:
            log_func("[pot-readiness] not ready: no build")
        return False, "no build"
    if check_stale:
        local = server_installed_ver()
        remote = latest_server_ver()
        if remote and local and local != remote:
            if want_refresh:
                return True, f"stale {local}→{remote} (refresh pending)"
            return False, f"stale {local}→{remote}"
    if log_func:
        log_func("[pot-readiness] standby")
    return True, "standby"


def assign_to_job_object(proc) -> None:
    """Windows: Job Object 할당을 통한 수명주기 연동."""
    assigned = attach_to_parent_lifecycle(proc)
    if proc is not None:
        try:
            proc._ct_job = bool(assigned)
        except AttributeError:
            logger.debug("silent AttributeError", exc_info=True)
            pass


def _kill(proc: subprocess.Popen | None) -> None:
    """단일 프로세스 침묵 종료."""
    if proc is not None:
        try:
            proc.kill()
        except OSError:
            logger.debug("silent OSError", exc_info=True)
            pass


def kill_tree(proc: subprocess.Popen | None) -> None:
    """프로세스 트리 정리."""
    if proc is not None:
        kill_tree_platform(proc)


def _wait_port(seconds: float, log_full_func=None) -> bool:
    """포트가 열릴 때까지 폴링."""
    deadline = time.monotonic() + seconds
    last_log = 0.0
    while time.monotonic() < deadline:
        if probe_server().reachable:
            return True
        now = time.monotonic()
        if log_full_func and (now - last_log >= 5.0):
            elapsed = int(seconds - (deadline - now))
            log_full_func(
                f"[pot:spawn] waiting for server... {elapsed}s / {int(seconds)}s"
            )
            last_log = now
        time.sleep(0.5)
    return False


def _is_own_server_cmd(cmdline: str) -> bool:
    """자사 서버 판정 — node + bgutil 경로 (S-7, spawn `[node, js]`와 쌍).

    낯선 점유자는 살려둔다 (멀티 인스턴스·타 앱 오폭 방지).
    """
    return "bgutil" in str(cmdline or "").lower()


def kill_process_on_port(port: int = DEFAULT_PORT, log_func=None) -> bool:
    """포트 점유 프로세스 강제 종료 — 자사 확인 후만 (S-7)."""
    killed = False
    skipped = False
    try:
        if is_windows():
            out = subprocess.check_output(
                ["netstat", "-ano"], text=True, stderr=subprocess.DEVNULL,
                timeout=5,
            )
            pids = []
            for line in out.splitlines():
                if f":{port} " in line and "LISTENING" in line:
                    parts = line.split()
                    if parts and parts[-1].isdigit():
                        pids.append(parts[-1])
            for pid in pids:
                try:
                    _flt = f"(Get-CimInstance Win32_Process -Filter 'ProcessId={int(pid)}').CommandLine"
                    cmd = subprocess.check_output(
                        ["powershell", "-NoProfile", "-Command", _flt],
                        text=True, stderr=subprocess.DEVNULL, timeout=10)
                except (OSError, subprocess.SubprocessError):
                    skipped = True
                    continue
                if not _is_own_server_cmd(cmd):
                    skipped = True
                    continue
                subprocess.run(
                    ["taskkill", "/F", "/PID", pid],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,
                )
                killed = True
        else:
            out = subprocess.check_output(
                ["lsof", "-ti", f":{port}"], text=True,
                stderr=subprocess.DEVNULL, timeout=5,
            )
            for pid_str in out.strip().split():
                if not pid_str.isdigit():
                    continue
                try:
                    cmd = subprocess.check_output(
                        ["ps", "-o", "command=", "-p", pid_str], text=True,
                        stderr=subprocess.DEVNULL, timeout=5)
                except (OSError, subprocess.SubprocessError):
                    skipped = True
                    continue
                if not _is_own_server_cmd(cmd):
                    skipped = True
                    continue
                os.kill(int(pid_str), 9)
                killed = True
    except (OSError, subprocess.SubprocessError):
        logger.debug("silent (OSError, subprocess.SubprocessError)", exc_info=True)
        pass
    if killed and log_func:
        log_func(f"[pot] terminated zombie process holding port {port}")
    if skipped and log_func:
        log_func(f"[pot] kept non-own process on port {port}")
    return killed


def listener_is_own(port: int = DEFAULT_PORT) -> bool:
    """리스너 전원이 자사(bgutil)인가 — adopted 사용 전 신원 확인 (G-3).

    낯선 점유자가 하나라도 있으면 False — 타 프로세스 서버에 토큰
    요청을 보내지 않는다. 리스너 없으면 True (스폰 경로로 진행).
    조회 실패는 True (기존 동작 유지 — 판정 실패가 기동을 막지 않는다).
    """
    try:
        if is_windows():
            out = subprocess.check_output(
                ["netstat", "-ano"], text=True, stderr=subprocess.DEVNULL,
                timeout=5,
            )
            pids = []
            for line in out.splitlines():
                if f":{port} " in line and "LISTENING" in line:
                    parts = line.split()
                    if parts and parts[-1].isdigit():
                        pids.append(parts[-1])
            lookups = [
                (["powershell", "-NoProfile", "-Command",
                  f"(Get-CimInstance Win32_Process -Filter 'ProcessId={int(pid)}').CommandLine"], pid)
                for pid in pids
            ]
        else:
            out = subprocess.check_output(
                ["lsof", "-ti", f":{port}"], text=True,
                stderr=subprocess.DEVNULL, timeout=5,
            )
            pids = [p for p in out.strip().split() if p.isdigit()]
            lookups = [
                (["ps", "-o", "command=", "-p", pid], pid) for pid in pids
            ]
        if not pids:
            return True
        for cmd_argv, _pid in lookups:
            try:
                cmd = subprocess.check_output(
                    cmd_argv, text=True, stderr=subprocess.DEVNULL, timeout=5)
            except (OSError, subprocess.SubprocessError):
                continue
            if not _is_own_server_cmd(cmd):
                return False
        return True
    except (OSError, subprocess.SubprocessError):
        return True


def reap_bgutil_orphans(log_func=None) -> bool:
    """bgutil 자식 판명분만 정리 — 종료 경로용 정밀 벨트.

    포트 점유 PID를 뒤져 커맨드라인에 `bgutil`이 든 것만 죽인다.
    낯선 4416 점유자는 살려둔다 (멀티 인스턴스 오폭 방지).
    산출물 유무와 무관 — 종료 시점에는 추적분cancel()이 1차, 여기가 2차다.
    """
    import os as _os

    killed = False
    try:
        if is_windows():
            return _reap_bgutil_orphans_windows(log_func)
        out = subprocess.check_output(
            ["lsof", "-ti", f":{DEFAULT_PORT}"], text=True,
            stderr=subprocess.DEVNULL, timeout=5)
        pids = [p for p in out.strip().split() if p.isdigit()]
    except (OSError, subprocess.SubprocessError):
        return False
    for pid in pids:
        try:
            cmd = subprocess.check_output(
                ["ps", "-o", "command=", "-p", pid], text=True,
                stderr=subprocess.DEVNULL, timeout=5)
        except (OSError, subprocess.SubprocessError):
            continue
        if "bgutil" not in cmd:
            continue
        try:
            _os.kill(int(pid), 9)
            killed = True
        except OSError:
            continue
    if killed and log_func:
        log_func("[pot] reaped bgutil orphan(s) holding port")
    return killed


def _reap_bgutil_orphans_windows(log_func=None) -> bool:
    """Windows 최선 — node.exe 중 bgutil 커맨드만 kill, 수 반환. 실패 no-op."""
    try:
        ps_cmd = (
            "$ks = @(Get-CimInstance Win32_Process -Filter \"name='node.exe'\" | "
            + "Where-Object { $_.CommandLine -match 'bgutil' }); "
            + "$ks | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }; "
            + "$ks.Count"
        )
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command", ps_cmd],
            text=True, stderr=subprocess.DEVNULL, timeout=15)
        killed = int(out.strip().split()[-1]) > 0
    except Exception:  # noqa: BLE001 — 조회 실패는 정리 포기
        return False
    if killed and log_func:
        log_func("[pot] reaped bgutil orphan(s) holding port")
    return killed


def ensure_pot_server_terminated(log_func=None) -> bool:
    """산출물 누락 시 포트 점유 프로세스 정리."""
    if built_server_js():
        return False
    return kill_process_on_port(log_func=log_func)


def acquire_prewarm_lock(timeout: float = 0, log_func=None) -> socket.socket | None:
    """로컬 루프백 소켓 바인딩 상호배제."""
    deadline = time.monotonic() + max(0.0, timeout)
    while True:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            sock.bind(("127.0.0.1", _PREWARM_LOCK_PORT))
            sock.listen(1)
            if log_func:
                log_func("[prewarm-lock] acquired")
            return sock
        except OSError:
            sock.close()
            if time.monotonic() >= deadline:
                if log_func:
                    log_func("[prewarm-lock] busy — timeout")
                return None
            time.sleep(0.2)


def release_prewarm_lock(sock: socket.socket | None, log_func=None) -> None:
    if sock is not None:
        try:
            sock.close()
        except OSError:
            logger.debug("silent OSError", exc_info=True)
            pass
        if log_func:
            log_func("[prewarm-lock] released")


# ── 바운스 펄스 바 인디케이터 (단일 슬롯 통합) ────────────────────────
# [위치] `core.log_emitter_service.make_bouncing_bar`가 단일 출처다.
# `_make_bouncing_bar` 이름은 위 top-level import 별칭으로 유지된다.


class _PulseBarUpdater(threading.Thread):
    """서버 빌드 단일 슬롯에서 바운스 바와 타이머를 갱신하는 경량 스레드."""

    daemon = True

    def __init__(
        self, log_func, slot: str = "deps_bgutil_build", interval: float = 0.1
    ) -> None:
        super().__init__(daemon=True, name="pulse-bar-updater")
        self._log_func = log_func
        self._slot = slot
        self._interval = interval
        self._stop_event = threading.Event()
        self._phase_desc = "building"
        self._t0 = time.monotonic()
        self._step = 0

    def set_phase(self, desc: str) -> None:
        """빌드 단계 전환 및 타이머 리셋."""
        self._phase_desc = desc
        self._t0 = time.monotonic()
        self._tick()

    def run(self) -> None:
        while not self._stop_event.wait(self._interval):
            self._step += 1
            self._tick()

    def _tick(self) -> None:
        elapsed = int(time.monotonic() - self._t0)
        bar = _make_bouncing_bar(self._step)
        # pct=None으로 두어 TUI의 자동 바 렌더링 대신 커스텀 펄스바를 정확한 위치에 투영
        msg = f"{bar} · {self._phase_desc}... ({elapsed}s)"
        event = emit_component(
            "DEPS", "RUN", "BGUT", msg, is_progress=True, component_id=self._slot
        )
        event.pct = None
        event.bar_frac = None
        self._log_func(event)

    def stop(self) -> None:
        self._stop_event.set()
        self.join(timeout=1.0)


def _run_and_stream_log(
    cmd: Sequence[str],
    cwd: str,
    log_full_func=None,
    env: dict[str, str] | None = None,
    use_no_window: bool = True,
    timeout: float | None = None,
    tick_func=None,
    tick_interval: float = 5.0,
    proc_registry: list | None = None,
) -> int:
    cmd_str = " ".join(map(str, cmd))
    log_f12_cli(cmd_str, None, stage="POT", tag="pot-cli")

    proc = None
    try:
        proc = subprocess.Popen(
            cmd,
            cwd=cwd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=sanitized_spawn_env(env),
            **daemon_spawn_kwargs(use_no_window=use_no_window),
        )
        attach_to_parent_lifecycle(proc)
        if proc_registry is not None:
            proc_registry.append(proc)

        last_tick = time.monotonic()
        deadline = (time.monotonic() + timeout) if timeout is not None else None

        if proc.stdout is not None:
            while True:
                if deadline and time.monotonic() > deadline:
                    kill_tree_platform(proc)
                    if log_full_func:
                        log_full_func(f"timeout ({timeout}s) exceeded: {cmd_str}")
                    return -1

                line = proc.stdout.readline()
                if not line and proc.poll() is not None:
                    break

                stripped = line.strip()
                if stripped:
                    # [Task 26] 자식 출력은 F12 1회만 발행한다.
                    # 종전엔 `log_full_func(stripped)`까지 불러 같은 줄이
                    # `pot_server` + `pot_coord` 2회 적재됐다(07:14 실측).
                    # `log_full`은 timeout/Popen-failed 메타 전용이다.
                    log_f12_cli(None, stripped, stage="POT", tag="pot-cli")

                now = time.monotonic()
                if tick_func and (now - last_tick >= tick_interval):
                    tick_func()
                    last_tick = now

        return proc.wait()

    except OSError as e:
        if getattr(e, "errno", None) in _EXEC_BROKEN:
            raise
        if log_full_func:
            log_full_func(f"Popen failed: {e}")
        return -1
    finally:
        if proc_registry is not None and proc in proc_registry:
            try:
                proc_registry.remove(proc)
            except ValueError:
                logger.debug("silent ValueError", exc_info=True)
                pass
        if proc and proc.poll() is None:
            kill_tree_platform(proc)


def _npm_command(curr_node) -> list | None:
    node_base = os.path.dirname(os.path.abspath(str(curr_node)))
    for cand in (
        os.path.join(
            node_base, "..", "lib", "node_modules", "npm", "bin", "npm-cli.js"
        ),
        os.path.join(node_base, "node_modules", "npm", "bin", "npm-cli.js"),
    ):
        if os.path.isfile(cand):
            return [str(curr_node), os.path.normpath(cand)]
    from minint.infra.node_provider_service import npm_exe

    npm_path = npm_exe()
    return [str(npm_path)] if npm_path else None


def _run_npm_install(
    server_dir: str,
    npm_cmd: list[str],
    curr_node: str,
    log_full,
    tick_func,
    proc_registry=None,
) -> Result:
    env = os.environ.copy()
    env["PATH"] = (
        os.path.dirname(os.path.abspath(curr_node)) + os.pathsep + env.get("PATH", "")
    )

    ret = _run_and_stream_log(
        # [S-3] postinstall 임의 실행 차단. 네이티브 의존이면 깨질 수 있어
        # 첫 빌드에서 실측 필요 — 깨지면 해당 패키지 한정 allowlist로.
        [*npm_cmd, "ci", "--include=dev", "--no-audit", "--no-fund",
         "--ignore-scripts"],
        server_dir,
        log_full_func=log_full,
        env=env,
        timeout=_NPM_CI_TIMEOUT,
        tick_func=tick_func,
        proc_registry=proc_registry,
    )
    if ret != 0:
        return Result(
            success=False, code=ResultCode.NPM_FAILED, error=f"npm install failed (exit {ret})"
        )
    return Result(success=True, code=ResultCode.OK)


def _run_tsc_compile(
    server_dir: str,
    curr_node: str,
    npm_cmd: list[str],
    log_full,
    tick_func,
    proc_registry=None,
) -> Result:
    local_tsc = os.path.join(server_dir, "node_modules", "typescript", "bin", "tsc")
    cmd = (
        [curr_node, local_tsc]
        if os.path.isfile(local_tsc)
        else [*npm_cmd, "exec", "tsc"]
    )

    env = os.environ.copy()
    env["PATH"] = (
        os.path.dirname(os.path.abspath(curr_node)) + os.pathsep + env.get("PATH", "")
    )

    ret = _run_and_stream_log(
        cmd,
        server_dir,
        log_full_func=log_full,
        env=env,
        timeout=_TSC_TIMEOUT,
        tick_func=tick_func,
        proc_registry=proc_registry,
    )
    if ret != 0:
        return Result(
            success=False, code=ResultCode.TSC_FAILED, error=f"tsc compile failed (exit {ret})"
        )
    return Result(success=True, code=ResultCode.OK)


def download_and_install_source(want_ver: str, log_func=None) -> None:
    dest_dir = server_home()
    tmp = tempfile.mkdtemp(prefix="minint_bgutil_")
    zpath = os.path.join(tmp, "src.zip")
    try:
        url = _TAG_ZIP.format(ver=want_ver)
        log_f12_net(f"GET {url} -> {zpath}")
        with ProgressBar(
            component="bgutil source downloading", log_func=log_func
        ) as bar:
            bar.start()
            # [S-3] urlretrieve 무타임아웃·무상한 폐지 — urlopen + 60s + 100MB cap.
            # zipball은 상류 해시를 배포하지 않으므로 수신 sha를 F12에 기록한다
            # (UNVERIFIED 잔류 — 실행 검증 + .version 추적이 보완한다).
            import hashlib as _hashlib

            req = urllib.request.Request(
                url, headers={"User-Agent": "Minint"})
            _sha = _hashlib.sha256()
            _size = 0
            with urllib.request.urlopen(req, timeout=60) as resp, \
                    open(zpath, "wb") as _f:
                while True:
                    _chunk = resp.read(1024 * 512)
                    if not _chunk:
                        break
                    _size += len(_chunk)
                    if _size > 100 * 1024 * 1024:
                        raise RuntimeError("source zip exceeds 100MB cap")
                    _sha.update(_chunk)
                    _f.write(_chunk)
            log_f12_net(f"src sha256: {_sha.hexdigest()} ({_size} bytes)")
            bar.finish("completed")

        extracted_dir = archiver.safe_extract_zip(zpath, tmp)
        inner = next((p for p in extracted_dir.glob("*") if p.is_dir()), extracted_dir)
        if not (inner / "server" / "package.json").is_file():
            raise RuntimeError(
                "downloaded source structure invalid (missing server/package.json)"
            )

        os.makedirs(dest_dir, exist_ok=True)
        shutil.copytree(str(inner), dest_dir, dirs_exist_ok=True)
        with open(os.path.join(dest_dir, ".version"), "w", encoding="utf-8") as vf:
            vf.write(str(want_ver))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def ensure_node_server(
    log,
    log_full,
    want_ver,
    rebuild: bool = False,
    tick_func=None,
    proc_registry=None,
) -> Result:
    """Node.js HTTP 서버 및 빌드 구성 메인 진입점."""
    if built_server_js() is not None and not rebuild:
        # [F8] npm 판정은 manifest 표에 위임 — 이중 판정 금지.
        # node_ok() 통과 뒤에도 exe 경로가 비면 표가 False를 낸다.
        from minint.infra.provisioning.manifest import component_intact

        _node_bin = node_exe(probe_version=False)
        if not (
            ensure_node_runtime(log)
            and node_ok()
            and bool(_node_bin)
            and component_intact("node", _node_bin)
        ):
            return Result(
                success=False,
                code=ResultCode.NODE_MISSING,
                error="Node.js/npm runtime corrupted",
            )
        return Result(success=True, value=os.path.dirname(server_home()), code=ResultCode.OK)

    ver = want_ver or latest_server_ver()
    if not ver:
        return Result(
            success=False,
            code=ResultCode.VERSION_UNRESOLVED,
            error="cannot resolve server version",
        )

    server_dir = os.path.join(server_home(), "server")
    if not os.path.isfile(os.path.join(server_dir, "package.json")):
        try:
            download_and_install_source(ver, log)
        except (OSError, RuntimeError) as e:
            return Result(success=False, code=ResultCode.SOURCE_MISSING, error=str(e), cause=e)

    if not ensure_node_runtime(log):
        return Result(
            success=False, code=ResultCode.NODE_MISSING, error="Node.js runtime missing"
        )

    curr_node = node_exe()
    if not curr_node:
        return Result(
            success=False, code=ResultCode.NODE_MISSING, error="Node.js executable missing"
        )
    npm_cmd = _npm_command(curr_node)
    if not npm_cmd:
        return Result(success=False, code=ResultCode.NPM_MISSING, error="npm binary missing")

    # ── 빌드 단계: 단일 슬롯(deps_bgutil_build)에서 펄스바로 연속 실행 ──
    slot_id = "deps_bgutil_build"
    updater = _PulseBarUpdater(log_func=log, slot=slot_id)
    updater.start()
    try:
        updater.set_phase("npm install")
        npm_res = _run_npm_install(
            server_dir, npm_cmd, curr_node, log_full, tick_func, proc_registry
        )
        if not npm_res.success:
            return npm_res

        updater.set_phase("tsc compiling")
        tsc_res = _run_tsc_compile(
            server_dir, curr_node, npm_cmd, log_full, tick_func, proc_registry
        )
        if not tsc_res.success:
            return tsc_res
    finally:
        updater.stop()

    intact, why = build_artifact_intact()
    if not intact:
        return Result(success=False, code=ResultCode.ARTIFACT_MISSING, error=why)

    # 최종 100% 솔리드 바 마감 (딱 1회만 확정 발행)
    done_event = emit_component(
        "DEPS", "OK", "BGUT", "build complete", component_id=slot_id
    )
    done_event.pct = 100.0
    done_event.bar_frac = 1.0
    log(done_event)

    # [F12-b] 빌드 산출물 내용 기준점 기록 — 재빌드 때마다 갱신된다.
    # 빌드는 소스에서 매번 새로 나오므로 수급 시점 해시가 무의미하다.
    # 해시 루트는 설치 루트(server_home) — 표식이 상대 경로이기 때문.
    # 실패해도 빌드 성공을 막지 않는다 (F12 진단 기록만).
    try:
        from minint.foundation.config import writable_base
        from minint.infra.provisioning.manifest import (
            ProvisionManifest,
            hash_content_markers,
        )

        _base = Path(writable_base())
        _man = ProvisionManifest.load(_base)
        _rec = _man.components.get("bgutil")
        if _rec is not None:
            import dataclasses as _dc

            _man.update_component(_dc.replace(
                _rec,
                file_sha256=hash_content_markers(
                    "bgutil", os.path.dirname(server_dir)
                ),
            ))
            _man.save(_base)
    except Exception as _e:  # noqa: BLE001 — 기준점 기록 실패는 빌드 성공과 무관
        if log_full:
            log_full(f"build hash record failed: {type(_e).__name__}")

    return Result(success=True, value=server_dir, code=ResultCode.OK)


def _spawn_node_server(log_full_func=None) -> subprocess.Popen | None:
    """bgutil HTTP 서버 기동 및 포트 바인딩 확인."""
    intact, why = build_artifact_intact()
    if not intact:
        if log_full_func:
            log_full_func(f"spawn aborted: {why}")
        return None

    js, node = built_server_js(), node_exe()
    if not (js and node):
        return None

    try:
        log_file = Path(server_log_path()).open(  # noqa: SIM115
            "a", encoding="utf-8", errors="replace"
        )
    except OSError:
        log_file = subprocess.DEVNULL

    try:
        env = os.environ.copy()
        env["PATH"] = (
            os.path.dirname(os.path.abspath(node)) + os.pathsep + env.get("PATH", "")
        )

        proc = subprocess.Popen(
            [node, js],
            cwd=os.path.dirname(js),
            stdout=log_file,
            stderr=log_file,
            env=sanitized_spawn_env(env),
            **daemon_spawn_kwargs(),
        )
        attach_to_parent_lifecycle(proc)
    except OSError as e:
        if getattr(e, "errno", None) in _EXEC_BROKEN:
            raise
        return None

    if _wait_port(20, log_full_func):
        return proc

    kill_tree_platform(proc)
    return None


def _spawn_existing(log_full_func=None) -> subprocess.Popen | None:
    """기존 빌드 재사용 스폰."""
    return _spawn_node_server(log_full_func)