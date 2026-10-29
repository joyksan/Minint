"""Planner — 프로비저닝 플랜 생성 (resolve 단계만 담당).

ProvisioningManager에서 resolve 로직을 분리한 순수 플래너.
미러 체인에서 최신 버전/URL/sha256 조회 → ProvisionPlan 리스트 생성.
"""

import asyncio
import json
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from minint.foundation import config
from minint.foundation.diagnostics.log_emitter_service import (
    emit_error_standard,
)
from minint.foundation.diagnostics.raw_log_handler import log_f12_net
from minint.foundation.errors import Boundary, guard
from minint.infra.provisioning.manifest import ProvisionManifest
from minint.infra.provisioning.resolver import (
    MIRROR_REGISTRY,
    ComponentSpec,
    ComponentType,
    filter_assets,
)

# [T-8] resolve 메모 저장소 — 프로세스 전역 (Planner 인스턴스는 호출마다
# 새로 생겨 인스턴스 캐시가 무용하다). _DEPS_INTEGRITY_CACHE 선례와 동일.
_RESOLVE_MEMO: dict = {}
_RESOLVE_MEMO_TTL = 600.0


@dataclass
class ProvisionPlan:
    component: str
    spec: ComponentSpec
    mirror_name: str
    version: str
    download_url: str
    expected_sha256: str | None
    install_path: Path
    is_update: bool
    archive_type: str  # "whl", "zip", "tar.gz", "tar.xz", "server"
    channel: str = "stable"
    trigger: str = "update"
    # [T-C11] 갱신 전 버전 — 스탬프 줄의 전이 표기(`old → new`) 근거.
    # 설치(첫 수급)는 None이다.
    previous_version: str | None = None


def _with_v_prefix(version: str) -> str:
    """버전 문자열에 'v' 접두를 정확히 하나만 붙인다.

    [배경] 미러마다 버전 형식이 다르다.
      - GitHub API / Homebrew: "2026.08.19" → "v2026.08.19"
      - nodejs.org:            "v22.23.3"  → "v22.23.3"  (이미 'v'가 붙어 있음)

    예전에는 f"v{version}" 하드코딩이라 node가 "vv22.23.3"로 로그와
    manifest에 오염됐다. 여기로 정규화한다.
    """
    v = str(version or "").strip()
    if not v:
        return ""
    return v if v.startswith("v") else f"v{v}"


class Planner:
    """resolve 단계만 담당 — 플랜 생성."""

    def __init__(self, base_dir: Path, log_func=None):
        self.base_dir = base_dir
        self.manifest = ProvisionManifest.load(base_dir)
        self.log = log_func
        # [ADR-016] .pylib 대신 yt-dlp/ 컴포넌트 폴더를 오버레이 루트로 사용한다.
        self.overlay_root = Path(config.yt_dlp_package_dir())

    async def _fetch_latest_memoized(self, name: str, spec, channel: str = "stable"):
        """resolve 메모 — 세션 내 gate 반복 resolve의 네트워크 중복 제거 (T-8).

        fetch 성공분만 TTL 600초. 실패는 캐시 안 함 (회복 시 즉시 재시도).
        지역 판정(`_needs_provision`·무결성)은 매번 그대로 돈다 —
        삭제 heal은 네트워크 없이도 동작한다. 릴리스 주기(일 단위) 대비
        TTL 내 신버전 미감지는 10분 지연에 불과하다 (부팅時は 캐시 빈손).

        [T-C12] 키에 **요청 채널**을 넣는다. 종전 키는 `spec.channel`(항상
        "stable")이라 nightly 조회가 stable 캐시에 부딪혔다.
        """
        key = (name, channel)
        with guard(Boundary.PERSISTENCE, "planner._fetch_latest_memoized:90"):
            hit = _RESOLVE_MEMO.get(key)
            if hit is not None:
                _at, _val = hit
                if time.monotonic() - _at < _RESOLVE_MEMO_TTL:
                    return _val
        val = await self._fetch_latest(spec, channel)
        with guard(Boundary.PERSISTENCE, "planner._fetch_latest_memoized:99"):
            if val and val[0] and val[1]:
                _RESOLVE_MEMO[key] = (time.monotonic(), val)
        return val

    def _emit(self, stage, status, scope, msg, is_status=False, is_error=False,
              component_id: str | None = None, is_progress: bool = False, to_tui: bool | None = None):
        """raw_log 버스 단일 경유 — 본체는 committer.emit_provisioning_event."""
        from minint.infra.provisioning.committer import emit_provisioning_event

        emit_provisioning_event(
            stage, status, scope, msg, is_status=is_status,
            is_error=is_error, component_id=component_id,
            is_progress=is_progress, to_tui=to_tui)

    async def _fetch_json(self, url: str, *, headers: dict[str, str] | None = None):
        """Worker thread에서 동기 urllib JSON 요청을 수행한다."""
        return await asyncio.to_thread(self._fetch_json_sync, url, headers)

    @staticmethod
    def _fetch_json_sync(
        url: str, headers: dict[str, str] | None = None
    ) -> dict | list | None:
        log_f12_net(f"HTTP GET {url}")
        request = urllib.request.Request(url, headers=headers or {})
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                return json.loads(response.read().decode("utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, urllib.error.HTTPError) as e:
            log_f12_net(f"HTTP GET failed ({url}): {e}", is_error=True)
            return None

    async def _fetch_text(self, url: str) -> str | None:
        """Worker thread에서 동기 urllib 텍스트 요청을 수행한다."""
        return await asyncio.to_thread(self._fetch_text_sync, url)

    @staticmethod
    def _fetch_text_sync(url: str) -> str | None:
        log_f12_net(f"HTTP GET {url}")
        request = urllib.request.Request(url, headers={"User-Agent": "Minint-Provisioner/1.0"})
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                return response.read().decode("utf-8")
        except (OSError, UnicodeDecodeError, urllib.error.HTTPError) as e:
            log_f12_net(f"HTTP GET failed ({url}): {e}", is_error=True)
            return None

    async def _fetch_latest(self, spec: ComponentSpec, channel: str = "stable"):
        """미러 체인에서 최신 버전/URL/sha256/미러명/arch타입 조회."""
        for mirror in sorted(spec.mirrors, key=lambda m: m.priority):
            try:
                # [v3.13.4] darwin 미지원 미러는 **속성**으로 건너뛴다.
                # 종전엔 `mirror.name == "github_btb"` 문자열 비교였다 —
                # 미러 하나를 건너뛰는 규칙을 그 미러의 *이름*으로 구현한
                # 것이어서, 새 미러를 추가할 때 이름을 또 하나 적어야 했다.
                # 이름이 바뀐 미러(typo·개명)는 조용히 skip이 풀려
                # darwin에 없는 자산을 받으려 한다.
                if sys.platform == "darwin" and mirror.no_darwin:
                    log_f12_net(f"skip mirror on darwin (no macOS asset): {mirror.name}")
                    continue

                if mirror.name == "pypi":
                    result = await self._fetch_from_pypi(spec, mirror, channel)
                elif mirror.name == "homebrew":
                    result = await self._fetch_from_homebrew(spec, mirror)
                elif "github" in mirror.name:
                    result = await self._fetch_from_github(spec, mirror)
                elif mirror.name == "nodejs.org":
                    result = await self._fetch_from_nodejs(spec, mirror)
                else:
                    result = None

                if result and result[0] and result[1]:
                    log_f12_net(
                        f"resolved {spec.name}: {_with_v_prefix(result[0])} "
                        f"via {result[3]} -> {result[1]}"
                    )
                    return result
                # [Task 3] 예외 없는 빈 결과도 근거를 남긴다.
                # 종전엔 다음 미러로 조용히 넘어가 "왜 건너뛰었는지"가
                # F12에 남지 않았다 (시도 순서·근거 공백).
                log_f12_net(f"mirror {mirror.name} yielded nothing for {spec.name} — trying next")
            except Exception as e:  # noqa: BLE001 — 개별 미러 조회 실패는 다음 미러로 폴백
                from minint.foundation.diagnostics import raw_log_handler as raw_log
                raw_log.raw("DEPS", emit_error_standard("DEPS", "DEPS", f"_fetch_latest mirror {mirror.name} error", f"{type(e).__name__}: {e}"), to_tui=False)
                log_f12_net(f"mirror {mirror.name} query error for {spec.name}: {e}", is_error=True)
        return None, None, None, None, None

    async def _fetch_from_homebrew(self, spec, mirror):
        """Homebrew formulae API에서 최신 버전 + bottle URL 조회 (macOS 전용)."""
        import platform as _platform
        if sys.platform != "darwin":
            return None, None, None, None, None

        data = await self._fetch_json(mirror.url_template)
        if not data:
            return None, None, None, None, None

        version = data.get("versions", {}).get("stable")
        if not version:
            return None, None, None, None, None

        files = data.get("bottle", {}).get("stable", {}).get("files", {})
        arch = _platform.machine().lower()
        prefix = "arm64_" if arch in ("arm64", "aarch64") else "x86_64_"
        candidates = [k for k in files if k.startswith(prefix) and "linux" not in k]

        try:
            darwin_major = int(_platform.release().split(".")[0])
        except (ValueError, IndexError):  # 빌드 번호 판정 실패 시 기본값(sequoia=24)
            darwin_major = 24

        _BUILD_ORDERS = (
            ("sequoia", 24),
            ("sonoma", 23),
            ("ventura", 22),
            ("monterey", 21),
            ("big_sur", 20),
            ("catalina", 19),
        )
        chosen_key = None
        for name, bnum in _BUILD_ORDERS:
            k = prefix + name
            if k in files and bnum <= darwin_major:
                chosen_key = k
                break
        if not chosen_key and candidates:
            chosen_key = candidates[0]
        if not chosen_key:
            return None, None, None, None, None

        entry = files[chosen_key]
        url = entry.get("url")
        sha256 = entry.get("sha256")
        return version, url, sha256, mirror.name, "tar.gz"

    @staticmethod
    def _archive_type_from(filename: str, spec: ComponentSpec) -> str:
        """아카이브 파일명 확장자로 해제 방법 판정 (하드코딩 금지).

        bgutil 서버는 npm 소스 구조이므로 항상 server로 간주하고(해제 후 npm 빌드),
        그 외는 .zip / .tar.gz / .tar.xz 확장자를 그대로 반환한다.
        """
        # [F2] 이름이 아니라 타입으로 판정한다 — 플러그인 whl의 상류명이
        # 서버와 같아(`bgutil-ytdlp-pot-provider`) 이름 판정은 whl을
        # `server`로 오판한다. SERVER 타입은 bgutil 하나뿐이라 동치다.
        if getattr(spec, "type", None) == ComponentType.SERVER:
            return "server"

        fn = filename.lower()
        if fn.endswith(".whl"):
            return "whl"
        if fn.endswith(".tar.xz"):
            return "tar.xz"
        if fn.endswith(".tar.gz"):
            return "tar.gz"
        if fn.endswith(".zip"):
            return "zip"
        return "binary"

    async def _fetch_from_pypi(self, spec, mirror, channel: str = "stable"):
        """PyPI JSON API에서 최신 버전 + whl URL.

        [T-C12] 배포명은 **채널**이 정한다 — yt-dlp ↔ yt-dlp-nightly.
        스펙의 `nightly_dist_name`이 비어 있으면 그 컴포넌트에 nightly
        배포판이 없다는 뜻이므로 stable 이름을 그대로 쓴다.
        """
        dist = getattr(spec, "dist_name", "") or spec.name
        if channel == "nightly" and getattr(spec, "nightly_dist_name", ""):
            dist = spec.nightly_dist_name
        data = await self._fetch_json(mirror.url_template.format(pkg=dist))
        if not data:
            return None, None, None, None, None
        version = data.get("info", {}).get("version")
        sha256 = None

        for f in data.get("releases", {}).get(version, []):
            fn = f["filename"].lower()
            if "py3-none-any" in fn and "whl" in fn:
                sha256 = f.get("digests", {}).get("sha256")
                return version, f["url"], sha256, "pypi", "whl"

        for f in data.get("releases", {}).get(version, []):
            if "whl" in f["filename"].lower():
                sha256 = f.get("digests", {}).get("sha256")
                return version, f["url"], sha256, "pypi", "whl"

        return None, None, None, None, None

    async def _fetch_from_github(self, spec, mirror):
        """GitHub Releases API에서 최신 버전 + asset URL + SHA-256.

        [SHA-256 — v3.12.7] yt-dlp는 릴리스에 `SHA2-256SUMS` 애셋을 배포한다.
        이전에는 여기서 None을 반환해 무검증 수급이 조용히 통과했으나
        (HANDOVER §27 위반), 소스가 존재하므로 반드시 조회한다.
        `digest` 필드는 신뢰하지 않고 공식 체크섬 파일만 사용한다.
        """
        data = await self._fetch_json(mirror.url_template)
        if not data:
            return None, None, None, None, None
        version = (data.get("tag_name") or "").lstrip("v")
        if not version:
            return None, None, None, None, None

        if getattr(spec, "type", None) == ComponentType.SERVER:
            # [B-2] bgutil은 소스 체크섬을 배포하지 않는다 (GitHub zipball은
            # 자동 생성 아카이브라 해시 소스가 없음). 무검증임을 명시하고
            # downloader가 F12에 UNVERIFIED로 남기게 한다. 검증은 후행 단계
            # (execute verify + is_stale) 에 의존한다.
            tag = data.get("tag_name") or version
            url = data.get("zipball_url") or f"https://github.com/Brainicism/bgutil-ytdlp-pot-provider/archive/refs/tags/{tag}.zip"
            log_f12_net(
                f"[{spec.name}] UNVERIFIED: no upstream checksum published "
                f"(GitHub auto-generated zipball) — verify by execution only"
            )
            return version, url, None, mirror.name, "server"

        assets = data.get("assets") or []
        if spec.name in ("yt-dlp", "ytdlp"):
            from minint.infra.ytdlp.binary import _platform_asset_name
            target_asset_name = _platform_asset_name(version)
            for a in assets:
                if a.get("name") == target_asset_name:
                    url = a.get("browser_download_url")
                    sha256 = await self._fetch_release_sha256(
                        assets, target_asset_name
                    )
                    return version, url, sha256, mirror.name, "binary"

        candidates = filter_assets(assets, spec)
        if not candidates:
            return None, None, None, None, None

        asset = candidates[0]
        archive_type = self._archive_type_from(asset["name"], spec)
        # 일반 GitHub 바이너리도 같은 체크섬 파일이 있으면 사용한다.
        sha256 = await self._fetch_release_sha256(assets, asset["name"])
        return version, asset["browser_download_url"], sha256, mirror.name, archive_type

    async def _fetch_release_sha256(self, assets: list, asset_name: str) -> str | None:
        """릴리스의 체크섬 파일(SHA2-256SUMS 등)에서 특정 애셋의 해시를 찾는다.

        [형식] GitHub 표준 checksums 파일은 `hash␣␣filename` (node의 SHASUMS256.txt와 동일).
        파일을 찾지 못하거나 항목이 없으면 None — downloader가 F12에 UNVERIFIED로 남긴다.
        """
        sums_url = None
        for a in assets:
            name = str(a.get("name") or "")
            # [Task 28a] BtbN은 소문자 `checksums.sha256`을 게시한다.
            # 종전 허용 목록에 없어 ffmpeg 해시를 영원히 못 읽었다 (Q5 실측:
            # SHASUMS GET yet UNVERIFIED). 형식은 같은 `hash␣filename`이라
            # 파싱은 재사용한다 (구 경로 `_parse_btbn_checksums`와 동일 계약).
            if name.upper() in ("SHA2-256SUMS", "SHA2-256SUMS.TXT", "CHECKSUMS.TXT", "CHECKSUMS.SHA256"):
                sums_url = a.get("browser_download_url")
                break
        if not sums_url:
            return None

        text = await self._fetch_text(sums_url)
        if not text:
            return None
        from minint.infra.components_registry import _parse_btbn_checksums

        try:
            return _parse_btbn_checksums(text, asset_name)
        except ValueError:
            return None

    async def _fetch_from_nodejs(self, spec, mirror):
        """nodejs.org dist index에서 latest LTS + SHA256 체크섬 조회."""
        data = await self._fetch_json(mirror.url_template)
        if not data:
            return None, None, None, None, None
        entries = data
        ver = next(
            (e.get("version") for e in entries if str(e.get("version", "")).startswith("v22.")),
            None,
        )
        if not ver:
            ver = entries[0]["version"]

        from minint.infra.node_provider_service import _platform_node_url
        url = _platform_node_url(ver)
        archive_type = "tar.gz" if "darwin" in url else "zip"

        # SHA256 체크섬 조회 (SHASUMS256.txt에서 해당 파일 해시 추출)
        sha256 = await self._fetch_nodejs_sha256(ver, url)
        return ver, url, sha256, "nodejs.org", archive_type

    async def _fetch_nodejs_sha256(self, version: str, download_url: str) -> str | None:
        """nodejs.org SHASUMS256.txt에서 특정 버전/플랫폼 파일의 SHA256 조회."""
        # SHASUMS256.txt URL 구성
        shasums_url = f"https://nodejs.org/dist/{version}/SHASUMS256.txt"
        try:
            shasums_text = await self._fetch_text(shasums_url)
            if not shasums_text:
                return None
            # 파일명 추출 (URL에서)
            filename = download_url.split("/")[-1]
            # SHASUMS256.txt에서 해당 파일명 찾기
            from minint.infra.components_registry import _parse_btbn_checksums

            try:
                return _parse_btbn_checksums(shasums_text, filename)
            except ValueError:
                return None
        except Exception as e:  # noqa: BLE001 — SHASUMS 조회 실패는 None (무검증 채택 금지)
            from minint.foundation.diagnostics import raw_log_handler as raw_log
            raw_log.raw("DEPS", emit_error_standard("DEPS", "DEPS", "_fetch_nodejs_sha256 error", f"{type(e).__name__}: {e}"), to_tui=False)
        return None

    def _needs_provision(self, name: str, latest_ver: str,
                           latest_sha256: str | None = None,
                           channel: str = "stable") -> bool:
        """지금 받을 필요가 있는가 — **온전함 또는 최신성** 중 하나.

        [Task 28b · Q5 다이제스트 핀] 버전이 같아도 상류 산출물이 바뀌면
        받는다. `latest` 리터럴은 신규 빌드를 영원히 못 보고, 바이너리
        문자열(`N-…`) 비교는 무한 재수급이다. 다이제스트는 안정적이다:
        같은 바이트면 같은 값이라 한 번 받으면 record가 따라잡고 루프가
        닫힌다. 양쪽 해시가 있을 때만 대조한다 — 없으면 버전 판정 그대로
        (bgutil 무해시·구 record의 오탐 방지). is_stale의 느슨함 계약은
        건드리지 않는다 (여기는 planner의 수급 필요성, 게이트가 아니다).

        [결함 — 실측 2026-09-30, 자가치유 매트릭스]
        종전엔 `manifest.is_stale()`만 봤다. 그 함수는 버전 + 설치
        **디렉터리** 존재만 확인하므로, `ffmpeg/bin/`(실행 파일)을 통째로
        지워도 "최신"으로 통과했다. 실측:
            [삭제]   ffmpeg/bin 통째 삭제
            [heal]   0.5초 / 플랜 0건 / SKIP   ← 복구를 하지 않고 통과
        게이트(verify_deps_integrity)는 ffmpeg 부재를 잡는데, 플랜은
        안 만들어지므로 **수급이 일어나지 않는다.** 두 판정이 어긋난 채로
        앱은 실행 파일 없는 ffmpeg으로 돈다.

        [왜 두 판정을 함께 봐야 하는가]
        `is_stale`의 "느슨함은 heal이 메운다"는 전제 — 즉
        무결성 판정이 깨지면 deps가 FAIL을 내고 그게 heal을 부른다 — 는
        **가정이었다. 코드로 확인되지 않았다.** 지금 이 함수가 그 다리를
        직접 놓는다. heal이 heal을 기다리는 구조는 순환이었고,
        실제로 heal이 아무것도 하지 않았다.

        [왜 무한 재수급은 생기지 않는가]
        온전한 컴포넌트는 `component_intact`가 True를 주므로
        `is_stale`의 판정으로 넘어간다. Cellar 배치(깊은 경로)에서
        매 기동 20MB를 다시 받는 문제도 그대로 없다 — 무결성 판정이
        **resolver의 실제 실행 파일 경로**에서 수행되기 때문이다.
        """
        if not self.manifest.is_stale(name, latest_ver, base_dir=self.base_dir):
            # [T-C12] 채널 전환은 버전 비교로 잡히지 않는다 — nightly
            # `2026.10.24.123456`은 stable `2026.10.24`보다 **수치로 크다**.
            # 그래서 stable로 돌아와도 is_stale=False가 나와 다운그레이드가
            # 영영 일어나지 않았다. 기록된 채널과 요청 채널이 다르면 받는다.
            recorded = self.manifest.components.get(name)
            if recorded is not None and getattr(recorded, "channel", "stable") != channel:
                self._emit(
                    "DEPS", "RUN", name.upper(),
                    f"channel {getattr(recorded, 'channel', 'stable')} → {channel}",
                    component_id=f"deps_{name}", is_progress=False,
                    is_status=True,
                )
                return True
            # 최신이거나 설치 전 — 무결성만 확인한다.
            # 결손이면(is_stale가 느슨해서 놓쳤어도) 여기서 잡는다.
            if latest_sha256:
                recorded_sha = (getattr(recorded, "sha256", "") or "").lower()
                if recorded_sha and recorded_sha != latest_sha256.lower():
                    self._emit(
                        "DEPS", "RUN", name.upper(),
                        "digest changed — updating",
                        component_id=f"deps_{name}", is_progress=False,
                        is_status=True,
                    )
                    return True
            return not self._is_intact(name)
        return True

    def _is_intact(self, name: str) -> bool:
        """컴포넌트가 온전한가 — `component_intact`에 위임 (ADR-019).

        [결함 — 실측 2026-09-30, 자가치유 매트릭스]
        종전엔 `_entry_path()`가 None(해석 실패)을 **"판정 기준을 모른다"**는
        뜻으로 보고 True를 돌려주었다. 그래서 결함이 "모름"으로 승격됐다:
            [삭제]   ffmpeg/bin 삭제 → ffmpeg_exe() = None
            [판정]   _is_intact = True  ← 실제론 결함
            [heal]   플랜 0건, SKIP
        방향이 정반대다. 해석기가 None이라는 것은 **"없다"**는 가장 강한
        신호지, 판단할 수 없다는 뜻이 아니다. 알 수 없는 채로 통과시키는
        것이 실측으로 heal을 죽였다.

        [이제]
            해석기 None  → 결함 (무조건 받는다)
            경로가 None  → 기준을 모르는 컴포넌트만 True (예: bgutil)
        구분자는 **컴포넌트의 해석기가 있는지**이지 경로 값이다.
        """
        entry, known = self._entry_path(name)
        if not known:
            # 이 컴포넌트에 대한 해석기가 없다 = 판정 기준을 모른다.
            # (bgutil 등. 무한 재수급보다 무효화가 나쁘지 않지만,
            #  모르는 것을 "정상"이라 부르지는 않는다.)
            return True
        if entry is None:
            # 해석기가 있는데 경로가 없다 = **결함**. 가장 강한 신호.
            return False
        try:
            from minint.infra.provisioning.manifest import component_intact

            return component_intact(name, entry)
        except Exception as e:  # noqa: BLE001 — 판정 실패는 '받아야 한다'로
            self._emit(
                "DEPS", "WARN", name.upper(),
                f"intact check failed: {type(e).__name__} — provisioning",
                component_id=f"deps_{name}", is_progress=False,
            )
            return False

    def _entry_path(self, name: str) -> tuple[Path | None, bool]:
        """컴포넌트 → (대표 경로, 해석기를 아는가).

        [두 값을 돌려주는 이유] `None`이 "경로 없음(결함)"과
        "해석기 없음(모름)"으로 겹치면 구분할 수 없다. 두 경우를
        갈라야 `_is_intact`가 올바른 방향을 고른다.

        [결함 — 실측 2026-09-30, 자가치유 매트릭스]
        bgutil 분기를 처음엔 적어 **않았다.** 그래서 삭제된 bgutil이
        "판정 기준을 모른다"로 통과했고 heal이 아무것도 하지 않았다:
            [삭제]   bgutil-ytdlp-pot-provider 통째 삭제
            [판정]   _is_intact = True (해석기 없음)
            [heal]   플랜 0건
            [확인]   stale_only=False로 강제하니 4개 전부 success=True
        즉 강제 경로는 멀쩡했다 — **느슨한 판정만 heal을 막았다.**
        `component_intact`의 표에는 이미 `bgutil → server/build/main.js`가
        등록돼 있었다. 해석기만 제공하면 끝나는 일이었다.
        """
        if name == "ytdlp":
            from minint.infra.ytdlp import inprocess as ytdlp_inprocess

            return ytdlp_inprocess.package_entry(), True
        if name == "ffmpeg":
            from minint.infra.components_registry import ffmpeg_exe

            return ffmpeg_exe(), True
        if name == "node":
            from minint.infra.pot_provider_service import node_exe

            return node_exe(probe_version=False), True
        if name == "bgutil":
            # 빌드 산출물이 곧 사용 가능성의 기준이다 (POT 서버가 실행하는 것)
            from minint.infra.pot_provider_service import built_server_js

            return built_server_js(), True
        if name == "ytdlp_plugins":
            # [F2] 플러그인 대표 경로 — 수급 폴더 SSOT(config). 없으면 결함.
            from minint.foundation.config import ytdlp_plugins_dir

            return Path(ytdlp_plugins_dir()), True
        # 이 표에 없는 컴포넌트는 기준을 모른다
        return None, False

    async def resolve(self, stale_only: bool = False, channel: str = "stable") -> tuple[list[ProvisionPlan], list[str]]:
        """모든 구성요소에 대해 최신 버전 확인 + 플랜 생성.

        Returns:
            `(plans, unresolved)` — `unresolved`는 최신 버전/URL을 확보하지
            못한 컴포넌트다. **플랜 0건은 두 가지 뜻**을 가질 수 있다:
            (a) 전부 최신, (b) 미러 해석 실패. 종전엔 둘을 구분하지 않아
            (b)가 "all components up-to-date"로 발행됐고 호출부는 이를
            성공으로 읽어 게이트를 **빈손으로** 열었다. 판정 불가는
            판정 성공이 아니다 — 소비자가 구분할 수 있게 함께 돌려준다.
        """
        self.manifest.last_check = time.time()
        plans = []
        unresolved = []

        for name, spec in MIRROR_REGISTRY.items():
            # [T-C12] 채널은 **요청**이다. 종전엔 `spec.channel != channel`로
            # 걸러 nightly 요청이 전 컴포넌트를 지웠다(수급 0건). 채널을 가진
            # 것은 ytdlp뿐이고, 나머지는 요청과 무관하게 stable 산출물이다.
            plan_channel = (
                "nightly"
                if channel == "nightly" and getattr(spec, "nightly_dist_name", "")
                else "stable"
            )

            latest_ver, latest_url, sha256, mirror_name, archive_type = \
                await self._fetch_latest_memoized(name, spec, channel)
            if not latest_ver or not latest_url:
                self._emit(
                    "DEPS", "WARN", name.upper(), "no mirror resolved",
                    component_id=f"deps_{name}", is_progress=False,
                )
                unresolved.append(name)
                continue

            if stale_only and not self._needs_provision(
                    name, latest_ver, sha256, plan_channel):
                continue

            if spec.type == ComponentType.PYTHON_PKG:
                # [F2] ytdlp는 오버레이 SSOT, 플러그인은 자기 폴더 SSOT.
                # 둘 다 config 단일 출처 — base_dir 상대 계산을 두 곳에 두지 않는다.
                if name == "ytdlp":
                    install_path = self.overlay_root
                else:
                    install_path = Path(config.ytdlp_plugins_dir())
            else:
                install_path = self.base_dir / spec.install_rel_path

            plans.append(ProvisionPlan(
                component=name,
                spec=spec,
                mirror_name=mirror_name,
                version=latest_ver,
                download_url=latest_url,
                expected_sha256=sha256,
                install_path=install_path,
                is_update=name in self.manifest.components,
                archive_type=archive_type,
                channel=plan_channel,
                trigger="update" if name in self.manifest.components else "first_run",
                previous_version=(
                    self.manifest.components[name].version
                    if name in self.manifest.components else None
                ),
            ))

        return plans, unresolved