"""Parallel Downloader — stdlib-only async parallel download & retry."""
import asyncio
import hashlib
import random
import socket
import time
import urllib.error
import urllib.request
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path

from minint.foundation.diagnostics.raw_log_handler import log_f12_net

_CHUNK_SIZE = 64 * 1024
_USER_AGENT = "Minint-Provisioner/1.0"
_READ_TIMEOUT = 30.0  # per-read timeout in seconds


@dataclass(frozen=True)
class DownloadTask:
    component: str
    url: str
    dest: Path
    expected_sha256: str | None = None
    mirror_name: str = ""


@dataclass(frozen=True)
class DownloadResult:
    task: DownloadTask
    success: bool
    error: str | None = None
    bytes_downloaded: int = 0
    sha256: str | None = None
    # [B6/C-F3] 원인 예외 보관 — 문자열 역추론 없이 타입으로 판정한다.
    exc: BaseException | None = None


ProgressCallback = Callable[[str, int, int, float, float], Awaitable[None]]


class ChecksumMismatchError(ValueError):
    """SHA-256 불일치 전용 예외 (B4/D-F4).

    [왜 타입인가] 종전엔 `"SHA256 mismatch" in str(exc)`로 판별해 문구 수정 시
    분기가 조용히 소실됐다 (raise 3곳 문구 불일치 실측). 타입이면 except 체인이
    판정하고, expected/computed는 필드로 읽는다 — 문구는 진단용으로 격하.
    """

    def __init__(self, component: str = "", expected: str = "",
                 computed: str = "", url: str = ""):
        self.component = component
        self.expected = expected
        self.computed = computed
        self.url = url
        super().__init__(
            f"SHA256 mismatch for {component}: {computed} != {expected}"
        )


def _format_network_error(exc: BaseException) -> str:
    """네트워크/수급 에러를 사용자가 쉽게 파악할 수 있는 안내 문구로 변환."""
    if isinstance(exc, urllib.error.HTTPError):
        if exc.code == 404:
            return "HTTP 404 Not Found (asset removed or unavailable at mirror) — check update/mirror"
        if exc.code == 403 or exc.code == 429:
            return f"HTTP {exc.code} Rate Limited by host — please try again in a few minutes"
        if exc.code >= 500:
            return f"HTTP {exc.code} Server Error (mirror domain down) — try again later or restart app"
        return f"HTTP {exc.code} {exc.reason} — mirror request failed"
    if isinstance(exc, (socket.timeout, TimeoutError)):
        return "download timed out (connection stalled) — check internet speed and restart app"
    if isinstance(exc, urllib.error.URLError):
        reason = getattr(exc, "reason", str(exc))
        return f"network connection failed ({reason}) — check internet connection and restart app"
    if isinstance(exc, ConnectionError):
        return f"connection dropped ({exc}) — check network stability and restart app"
    if isinstance(exc, ChecksumMismatchError):
        return f"{exc} — corrupted download file removed, retry recommended"
    return f"{type(exc).__name__}: {exc}"


class ParallelDownloader:
    """urllib 요청을 worker thread로 위임하는 비동기 다운로더."""

    def __init__(
        self,
        max_concurrent: int = 5,
        max_retries: int = 3,
        base_timeout: float = 120.0,
        progress_cb: ProgressCallback | None = None,
    ):
        self.semaphore = asyncio.Semaphore(max_concurrent)
        self.max_retries = max_retries
        self.base_timeout = base_timeout
        self.progress_cb = progress_cb

    async def _download_one(self, task: DownloadTask) -> DownloadResult:
        async with self.semaphore:
            return await self._download_with_retry(task)

    async def download_all(self, tasks: list[DownloadTask]) -> list[DownloadResult]:
        """모든 태스크를 세마포어 제한 아래 병렬 다운로드한다 (요청 순서 반환)."""
        return await asyncio.gather(*[self._download_one(task) for task in tasks])

    async def download_as_completed(self, tasks: list[DownloadTask]):
        """완료順 스트리밍 — 먼저 끝난 것부터 extract에 넘긴다 (Task 27).

        `download_all`은 전체 gather 배리어를 세워 소형 파일이 대형 파일
        (ffmpeg 190MB)을 12초 기다렸다(07:14 실측). 완료 즉시 처리해
        네트워크+디스크를 겹친다. 순서만 다르고 재시도·세마포어 계약은
        `download_all`과 동일하다.
        """
        for coro in asyncio.as_completed([self._download_one(task) for task in tasks]):
            yield await coro

    async def _download_with_retry(self, task: DownloadTask) -> DownloadResult:
        last_error: BaseException | None = None

        for attempt in range(self.max_retries):
            try:
                return await self._download_once(task)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 — 재시도 루프는 지수 백오프 후 다음 시도
                last_error = exc
                self._remove_part_file(task)
                log_f12_net(
                    f"download attempt {attempt + 1}/{self.max_retries} failed for {task.component}: {exc}",
                    is_error=True,
                )
                if attempt < self.max_retries - 1:
                    wait_time = (2**attempt) + random.uniform(0, 1)
                    await asyncio.sleep(wait_time)

        err_msg = _format_network_error(last_error) if last_error else "Unknown error"
        return DownloadResult(
            task=task,
            success=False,
            error=err_msg,
            exc=last_error,
        )

    @staticmethod
    def _fetch_ghcr_token(url: str) -> str | None:
        """ghcr.io 익명 pull 토큰 조회 (동기 — 반드시 worker thread에서 호출)."""
        try:
            repo = "homebrew/core/ffmpeg"
            if "/v2/" in url and "/blobs/" in url:
                repo = url.split("/v2/")[1].split("/blobs/")[0]
            from minint.infra.components_registry import _ghcr_token

            return _ghcr_token(f"repository:{repo}:pull")
        except Exception:  # noqa: BLE001 — ghcr 토큰 조회 실패는 None (무인증 폴백)
            return None

    async def _download_once(self, task: DownloadTask) -> DownloadResult:
        """Worker thread에서 urllib/file I/O를 수행하고 progress를 회수한다."""
        task.dest.parent.mkdir(parents=True, exist_ok=True)
        part_path = task.dest.with_suffix(task.dest.suffix + ".part")
        headers = {"User-Agent": _USER_AGENT}
        if "ghcr.io" in task.url:
            # 블로킹 토큰 조회는 worker thread로 위임 (이벤트 루프 블로킹 금지)
            tok = await asyncio.to_thread(self._fetch_ghcr_token, task.url)
            if tok:
                headers["Authorization"] = f"Bearer {tok}"
        loop = asyncio.get_running_loop()
        request = urllib.request.Request(task.url, headers=headers)
        log_f12_net(f"HTTP GET {task.url}")

        def sync_download() -> DownloadResult:
            # [S-3 TOFU] 항상 해시한다 — SERVER 핀 재료. 대조는 expected
            # 있을 때만 (UNVERIFIED 로그 계약은 아래 유지).
            hasher = hashlib.sha256()
            try:
                with urllib.request.urlopen(
                    request, timeout=self.base_timeout
                ) as response, part_path.open("wb") as output:
                    # Set per-read timeout on the underlying socket
                    try:
                        sock = response.fp.raw._sock
                        if sock is not None:
                            sock.settimeout(_READ_TIMEOUT)
                    except AttributeError:
                        logger.debug("Socket not accessible, continuing without per-read timeout", exc_info=True)
                        pass  # socket not accessible, continue without per-read timeout

                    total = int(response.headers.get("Content-Length", 0))
                    status_code = getattr(response, "status", 200)
                    log_f12_net(f"HTTP {status_code} for {task.component} (Content-Length: {total} bytes)")
                    if total > 0:
                        # [G-8] 디스크 프리플라이트 — 길이 판명 시점에 여유 확인.
                        # 다운로드+해제를 2배로 잡는다. 부족하면 시작하지 않는다.
                        import shutil as _shutil

                        try:
                            _free = _shutil.disk_usage(part_path.parent).free
                        except OSError:
                            _free = -1
                        if _free >= 0 and _free < total * 2:
                            raise OSError(
                                f"insufficient disk space for {task.component}: "
                                f"need ~{total * 2 // (1024 * 1024)} MB, "
                                f"have {_free // (1024 * 1024)} MB"
                            )
                    downloaded = 0
                    start_time = time.monotonic()
                    last_cb_time = 0.0
                    last_cb_pct = -1

                    def report(d_bytes: int, t_bytes: int, is_final: bool = False):
                        nonlocal last_cb_time, last_cb_pct
                        if self.progress_cb is None:
                            return
                        now = time.monotonic()
                        pct = int(d_bytes * 100 / t_bytes) if t_bytes > 0 else 0
                        if not is_final and (now - last_cb_time < 0.15) and (pct == last_cb_pct):
                            return
                        elapsed = now - start_time
                        speed_bps = d_bytes / elapsed if elapsed > 0 else 0.0
                        eta_sec = (t_bytes - d_bytes) / speed_bps if (speed_bps > 0 and t_bytes > d_bytes) else 0.0
                        last_cb_time = now
                        last_cb_pct = pct
                        if asyncio.iscoroutinefunction(self.progress_cb):
                            asyncio.run_coroutine_threadsafe(
                                self.progress_cb(task.component, d_bytes, t_bytes, speed_bps, eta_sec),
                                loop,
                            )
                        else:
                            self.progress_cb(task.component, d_bytes, t_bytes, speed_bps, eta_sec)

                    while True:
                        chunk = response.read(_CHUNK_SIZE)
                        if not chunk:
                            break
                        output.write(chunk)
                        downloaded += len(chunk)
                        if hasher is not None:
                            hasher.update(chunk)
                        report(downloaded, total)

                    effective_total = total if total > 0 else downloaded
                    report(downloaded, effective_total, is_final=True)

                computed_sha256 = hasher.hexdigest()
                if task.expected_sha256 is not None and computed_sha256 != task.expected_sha256:
                    log_f12_net(
                        f"SHA256 mismatch for {task.component}: got {computed_sha256}, expected {task.expected_sha256}",
                        is_error=True,
                    )
                    raise ChecksumMismatchError(
                        task.component, task.expected_sha256 or "",
                        computed_sha256 or "",
                    )
                part_path.replace(task.dest)
                if task.expected_sha256 is None:
                    # [B-3 · v3.12.7] 무검증 수급을 조용히 통과시키지 않는다.
                    # 해시 소스가 없는 컴포넌트(bgutil 등)는 실행 검증과
                    # is_stale() 재확인으로만 방어된다 — 그 사실을 F12에 남긴다.
                    # [S-3 TOFU] 계산값은 기록해 핀으로 쓴다.
                    log_f12_net(
                        f"[{task.component}] UNVERIFIED: no sha256 source "
                        f"(install relies on execute-verify + is_stale only, "
                        f"computed {computed_sha256[:16]}... TOFU-pinned)"
                    )
                log_f12_net(
                    f"downloaded {task.component} -> {task.dest} "
                    f"({downloaded / (1024 * 1024):.1f} MB, "
                    f"sha256: {computed_sha256[:16] if computed_sha256 else 'UNVERIFIED'})"
                )
                return DownloadResult(
                    task=task,
                    success=True,
                    bytes_downloaded=downloaded,
                    sha256=computed_sha256,
                )
            except BaseException as e:
                self._remove_part_file(task)
                log_f12_net(f"download stream error for {task.component}: {e}", is_error=True)
                raise

        return await asyncio.to_thread(sync_download)

    @staticmethod
    def _remove_part_file(task: DownloadTask) -> None:
        part_path = task.dest.with_suffix(task.dest.suffix + ".part")
        try:
            part_path.unlink()
        except FileNotFoundError:
            logger.debug("silent FileNotFoundError", exc_info=True)
            pass
        except OSError:
            logger.debug("silent OSError", exc_info=True)
            pass
