"""bgutil PO Token 서버 수명 주기 전용 모듈.

- 재귀 I/O 탐색 샘플러 제거 및 라인 스트리밍 기반 진행률/상태 보고
- 로컬 루프백 소켓 바인딩 기반 상호배제 락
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
from pathlib import Path

from minint.core.diagnostics import ProgressBar
from minint.core.diagnostics.log_emitter_service import emit_component
from minint.core.diagnostics.raw_log_handler import log_f12_cli, log_f12_net
from minint.infra import archiver
from minint.infra.dep_fault_signal import _EXEC_BROKEN
from minint.infra.node_provider_service import (
    bundled_npm_ok,
    ensure_node_runtime,
    node_exe,
    node_ok,
)
from minint.infra.os_platform import (
    attach_to_parent_lifecycle,
    daemon_spawn_kwargs,
    is_windows,
)
from minint.infra.os_platform import kill_tree as kill_tree_platform
from minint.infra.paths import get_writable_base
from minint.infra.po_client import DEFAULT_PORT, probe_server


@dataclass
class Result:
    """표준화된 성공/실패 결과."""

    success: bool
    value: object | None = None
    error: str | None = None
    code: str = ""
    cause: BaseException | None = None

    @property
    def healable(self) -> bool:
        return self.code in _HEALABLE_CODES


_HEALABLE_CODES = frozenset(
    {
        "NODE_MISSING",
        "NPM_MISSING",
        "SOURCE_MISSING",
        "ARTIFACT_MISSING",
        "EXEC_BROKEN",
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
            pass

    pkg_json = os.path.join(server_home(), "server", "package.json")
    if os.path.isfile(pkg_json):
        try:
            with open(pkg_json, encoding="utf-8") as f:
                return json.load(f).get("version")
        except (OSError, json.JSONDecodeError):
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
            pass


def _kill(proc: subprocess.Popen | None) -> None:
    """단일 프로세스 침묵 종료."""
    if proc is not None:
        try:
            proc.kill()
        except OSError:
            pass


def kill_tree(proc: subprocess.Popen | None) -> None:
    """프로세스 트리 정리."""
    if proc is not None:
        kill_tree_platform(proc)


def clean_stale_plugin() -> bool:
    """구버전 yt-dlp 플러그인 디렉터리 정리."""
    roots = [
        os.path.join(get_writable_base(), "yt_dlp_plugins"),
        os.path.join(get_writable_base(), "components", "yt-dlp", "yt_dlp_plugins"),
    ]
    removed = False
    for d in roots:
        if os.path.isdir(d):
            shutil.rmtree(d, ignore_errors=True)
            removed = True
    return removed


def _wait_port(seconds: float, log_full_func=None) -> bool:
    """포트가 열릴 때까지 폴링."""
    deadline = time.monotonic() + seconds
    last_log = 0.0
    while time.monotonic() < deadline:
        if probe_server()[0] == "ok":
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


def kill_process_on_port(port: int = DEFAULT_PORT, log_func=None) -> bool:
    """포트 점유 프로세스 강제 종료."""
    killed = False
    try:
        if is_windows():
            out = subprocess.check_output(
                ["netstat", "-ano"], text=True, stderr=subprocess.DEVNULL
            )
            for line in out.splitlines():
                if f":{port} " in line and "LISTENING" in line:
                    parts = line.split()
                    if parts and parts[-1].isdigit():
                        subprocess.run(
                            ["taskkill", "/F", "/PID", parts[-1]],
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                            check=False,
                        )
                        killed = True
        else:
            out = subprocess.check_output(
                ["lsof", "-ti", f":{port}"], text=True, stderr=subprocess.DEVNULL
            )
            for pid_str in out.strip().split():
                if pid_str.isdigit():
                    os.kill(int(pid_str), 9)
                    killed = True
    except (OSError, subprocess.SubprocessError):
        pass
    if killed and log_func:
        log_func(f"[pot] terminated zombie process holding port {port}")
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
            pass
        if log_func:
            log_func("[prewarm-lock] released")


# ── 경량 진행률 샘플러 ───────────────────────────────────────────
def _read_lock_packages(server_dir: str) -> tuple[str, ...]:
    """package-lock.json에서 node_modules 패키지 키 목록 판독."""
    try:
        lock_file = os.path.join(server_dir, "package-lock.json")
        if not os.path.isfile(lock_file):
            return ()
        with open(lock_file, encoding="utf-8") as f:
            data = json.load(f)
        packages = data.get("packages") or {}
        return tuple(sorted(k for k in packages if k.startswith("node_modules/")))
    except (OSError, ValueError):
        return ()


def _count_present_packages(server_dir: str, keys: tuple[str, ...]) -> int:
    """디스크에 생성된 패키지 폴더 수 확인 (키당 isdir 1회, 재귀 없음)."""
    count = 0
    for key in keys:
        try:
            if os.path.isdir(os.path.join(server_dir, key)):
                count += 1
        except OSError:
            continue
    return count


class _BuildProgressUpdater(threading.Thread):
    """빌드 중 TUI 게이지를 부드럽게 갱신하는 경량 백그라운드 스레드."""

    daemon = True

    def __init__(
        self,
        *,
        kind: str,
        server_dir: str,
        log_func,
        msg: str,
        slot: str,
        interval: float = 0.25,
    ) -> None:
        super().__init__(daemon=True, name=f"build-progress-{kind}")
        self._kind = kind
        self._server_dir = server_dir
        self._log_func = log_func
        self._msg = msg
        self._slot = slot
        self._interval = interval
        self._stop_event = threading.Event()
        self._t0 = time.monotonic()

        if kind == "npm":
            self._lock_keys = _read_lock_packages(server_dir)
            self._total_pkgs = len(self._lock_keys)
        else:
            self._lock_keys = ()
            self._total_pkgs = 0

    def run(self) -> None:
        while not self._stop_event.wait(self._interval):
            self._tick()

    def _tick(self) -> None:
        elapsed = time.monotonic() - self._t0
        if self._kind == "npm":
            installed = 0
            if self._total_pkgs > 0:
                installed = _count_present_packages(self._server_dir, self._lock_keys)

            if installed == 0:
                # 초기 준비 및 다운로드 단계: 1% -> 15% 자연스러운 선형 상승
                pct = min(15.0, 1.0 + (elapsed / 3.0) * 14.0)
            else:
                # 실제 디렉터리 생성 반영: 15% -> 99% 매끄러운 진행
                ratio = installed / self._total_pkgs
                pct = min(99.0, 15.0 + ratio * 84.0)
        else:
            # tsc 컴파일: 10% -> 95% 점근적 곡선 갱신
            pct = min(95.0, 10.0 + 85.0 * (1.0 - (0.5 ** (elapsed / 2.0))))

        event = emit_component(
            "DEPS", "RUN", "BGUT", self._msg, is_progress=True, component_id=self._slot
        )
        event.pct = round(pct, 1)
        event.bar_frac = pct / 100.0
        self._log_func(event)

    def stop(self) -> None:
        self._stop_event.set()
        self.join(timeout=2.0)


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
    log_func=None,
    slot: str = "deps_bgutil_build",
) -> int:
    del log_func, slot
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
            env=env,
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
                    # 모든 터미널 출력은 F12 CLI 로그 및 백그라운드 파일로만 격리
                    log_f12_cli(None, stripped, stage="POT", tag="pot-cli")
                    if log_full_func:
                        log_full_func(stripped)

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
    log,
    log_full,
    tick_func,
    proc_registry=None,
) -> Result:
    init_event = emit_component(
        "DEPS", "RUN", "BGUT", "npm install...", is_progress=True, component_id="deps_bgutil_npm"
    )
    init_event.pct = 1.0
    init_event.bar_frac = 0.01
    log(init_event)

    env = os.environ.copy()
    env["PATH"] = (
        os.path.dirname(os.path.abspath(curr_node)) + os.pathsep + env.get("PATH", "")
    )

    updater = _BuildProgressUpdater(
        kind="npm",
        server_dir=server_dir,
        log_func=log,
        msg="npm install...",
        slot="deps_bgutil_npm",
    )
    updater.start()
    try:
        ret = _run_and_stream_log(
            [*npm_cmd, "ci", "--include=dev", "--no-audit", "--no-fund"],
            server_dir,
            log_full_func=log_full,
            env=env,
            timeout=_NPM_CI_TIMEOUT,
            tick_func=tick_func,
            proc_registry=proc_registry,
        )
    finally:
        updater.stop()

    if ret != 0:
        return Result(
            success=False, code="NPM_FAILED", error=f"npm install failed (exit {ret})"
        )

    npm_done = emit_component(
        "DEPS", "OK", "BGUT", "npm complete", component_id="deps_bgutil_npm"
    )
    npm_done.pct = 100.0
    npm_done.bar_frac = 1.0
    log(npm_done)
    return Result(success=True, code="OK")


def _run_tsc_compile(
    server_dir: str,
    curr_node: str,
    npm_cmd: list[str],
    log,
    log_full,
    tick_func,
    proc_registry=None,
) -> Result:
    init_event = emit_component(
        "DEPS", "RUN", "BGUT", "tsc compiling...", is_progress=True, component_id="deps_bgutil_tsc"
    )
    init_event.pct = 5.0
    init_event.bar_frac = 0.05
    log(init_event)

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

    updater = _BuildProgressUpdater(
        kind="tsc",
        server_dir=server_dir,
        log_func=log,
        msg="tsc compiling...",
        slot="deps_bgutil_tsc",
    )
    updater.start()
    try:
        ret = _run_and_stream_log(
            cmd,
            server_dir,
            log_full_func=log_full,
            env=env,
            timeout=_TSC_TIMEOUT,
            tick_func=tick_func,
            proc_registry=proc_registry,
        )
    finally:
        updater.stop()

    if ret != 0:
        return Result(
            success=False, code="TSC_FAILED", error=f"tsc compile failed (exit {ret})"
        )

    tsc_done = emit_component(
        "DEPS", "OK", "BGUT", "build complete", component_id="deps_bgutil_tsc"
    )
    tsc_done.pct = 100.0
    tsc_done.bar_frac = 1.0
    log(tsc_done)
    return Result(success=True, code="OK")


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
            urllib.request.urlretrieve(url, zpath)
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
        if not (
            ensure_node_runtime(log)
            and node_ok()
            and bundled_npm_ok(node_exe(probe_version=False))
        ):
            return Result(
                success=False,
                code="NODE_MISSING",
                error="Node.js/npm runtime corrupted",
            )
        return Result(success=True, value=os.path.dirname(server_home()), code="OK")

    ver = want_ver or latest_server_ver()
    if not ver:
        return Result(
            success=False,
            code="VERSION_UNRESOLVED",
            error="cannot resolve server version",
        )

    server_dir = os.path.join(server_home(), "server")
    if not os.path.isfile(os.path.join(server_dir, "package.json")):
        try:
            download_and_install_source(ver, log)
        except (OSError, RuntimeError) as e:
            return Result(success=False, code="SOURCE_MISSING", error=str(e), cause=e)

    if not ensure_node_runtime(log):
        return Result(
            success=False, code="NODE_MISSING", error="Node.js runtime missing"
        )

    curr_node = node_exe()
    if not curr_node:
        return Result(
            success=False, code="NODE_MISSING", error="Node.js executable missing"
        )
    npm_cmd = _npm_command(curr_node)
    if not npm_cmd:
        return Result(success=False, code="NPM_MISSING", error="npm binary missing")

    npm_res = _run_npm_install(
        server_dir, npm_cmd, curr_node, log, log_full, tick_func, proc_registry
    )
    if not npm_res.success:
        return npm_res

    tsc_res = _run_tsc_compile(
        server_dir, curr_node, npm_cmd, log, log_full, tick_func, proc_registry
    )
    if not tsc_res.success:
        return tsc_res

    intact, why = build_artifact_intact()
    if not intact:
        return Result(success=False, code="ARTIFACT_MISSING", error=why)

    done_event = emit_component(
        "DEPS", "OK", "BGUT", "build complete", component_id="deps_bgutil_tsc"
    )
    done_event.pct = 100.0
    done_event.bar_frac = 1.0
    log(done_event)

    return Result(success=True, value=server_dir, code="OK")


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
            env=env,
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
