##### updater.py - pip component (yt-dlp) version check and update helper
"""PyPI metadata query for latest versions, optional pip upgrade on demand.
*  Version check: PyPI JSON API (lightweight, no pip needed)
*  Upgrade:
    - Stable channel: python -m pip install -U <pkg>
    - Nightly channel: python -m pip install -U yt-dlp-nightly (yt-dlp only)
*  frozen(PyInstaller) builds — pip이 없으므로 직접 다운로드:
    - yt-dlp: GitHub release에서 yt-dlp 바이너리 직접 다운로드 후 교체 (yt_dlp_binary 위임, .pylib 미사용)
    - 업데이트 실패 시 기존 버전 유지, 다음 실행 시 재시도
*  네트워크 의존은 이 앱에서 본질적이다 (웹 미디어 추출기). """
import concurrent.futures
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request

from minint.core.diagnostics.raw_log_handler import log_f12_net
from minint.infra.os_platform import spawn_kwargs

# (log_label, pypi_name, pypi_nightly) — log_label is shown in the DEPS PLATFORM column
# pypi_nightly: Nightly 채널 사용 시 설치할 PyPI 패키지명 (None이면 Stable only)
# [v3.10.0] streamlink 제거 — 라이브 녹화는 yt-dlp 단일 경로로 통합.
# [전환] bgutil-ytdlp-pot-provider 제외: 플러그인(pip)에서 독립 Node 서버로
# 이동 — 버전 관리 주체는 pot_provider(latest_server_ver)가 담당.
PACKAGES = [("ytdlp", "yt-dlp", "yt-dlp-nightly")]
# [주의] socket.setdefaulttimeout() 절대 사용 금지 — 프로세스 전체의 소켓 기본
# 타임아웃을 오염시켜 yt-dlp 미디어 스트림 재시도 루프(0.0% 스톨)를 유발.
# DNS hang 방어는 아래 latest_version의 ThreadPoolExecutor + urlopen(timeout)으로 충분.

_PYPI_API = "https://pypi.org/pypi/{pkg}/json"

# verify_deps_integrity 캐싱 — **제거했다** (ADR-019).
#
# [결함 — 실측 2026-09-30, 자가치유 매트릭스가 잡아냄]
# 종전에 TTL 30초 캐시가 있었다. 목적은 "TUI 재그리기 지연 방지"였다.
# 그런데 판정 결과에 TTL을 걸면 **삭제를 30초간 못 본다.** 실측:
#     [사전]     DEPS 판정=True
#     [삭제]     ffmpeg/bin 통째 삭제
#     [삭제후]   DEPS 판정=True   ← 캐시가 옛 판정을 돌려줌
# 앱에서는 게이트가 이미 열린 뒤이므로 heal이 **영영 발동하지 않는다.**
# "UI 지연" 몇 프레임을 아끼는 대신 heal이 죽었다. 절충이 아니다.
#
# 비용이 얼마였나 — 실측: 마커 판정만으로 1ms대. 캐시가 아끼던 것은
# 측정 불가한 수준이었고, 대가는 heal 정지였다. 그래서 캐시를 없앤다.
# 재사용이 필요하면 호출부가 결과를 **직접** 재사용하면 된다(§5 불변식).
_DEPS_INTEGRITY_CACHE = {"timestamp": 0.0, "result": None}
_DEPS_INTEGRITY_TTL = 0.0  # seconds — 무효화됨(과거 값의 잔재, 판정에 미사용)


def startup_state():
    """Resolve startup meaning from manifest and local artifact facts."""
    from pathlib import Path

    from minint.core import config
    from minint.infra.provisioning.auditor import HealthAuditor
    from minint.infra.provisioning.manifest import ProvisionManifest
    from minint.infra.provisioning.state_resolver import StartupStateResolver

    base = Path(config.writable_base())
    manifest_path = base / ProvisionManifest.MANIFEST_FILENAME
    manifest = ProvisionManifest.load(base)
    reports = tuple(
        HealthAuditor().audit(name, base / record.install_path)
        for name, record in manifest.components.items()
    )
    return StartupStateResolver().resolve(
        manifest_exists=manifest_path.exists(),
        component_count=len(manifest.components),
        reports=reports,
    )


def is_first_run() -> bool:
    """첫 실행인가 — `startup_state()` 판정으로 (단일 진입점, Task 13).

    [판별 기준] `StartupStateResolver` verdict `State.FIRST_RUN`
    (manifest·HealthReport·설정 조합 — 가드레일 §45). 설정 파일 존재
    단독 판정은 폐기됐다: `dl_config.json`만 지워도 의존성이 멀쩡하면
    FIRST_RUN이 아니다. 종전 docstring의 "설정 파일 존재" 서술은 그
    이전 기준의 잔재라 정정한다.
    """
    from minint.infra.provisioning.verdict import State

    return startup_state() is State.FIRST_RUN


def _missing_status() -> str:
    """의존성이 없을 때 쓸 status.

    첫 실행 = 의존성 부재가 설계 의도(곧 수급한다) → FETCH (흰색)
    그 외   = 받아야 했는데 없다(장애)           → FAIL (빨강)
    """
    return "FETCH" if is_first_run() else "FAIL"

def installed_version(pypi_name):
    """Installed version string from binary (yt-dlp) or yt-dlp/ 패키지 (others).

    SSOT: yt-dlp는 yt_dlp_binary.yt_dlp_version() 사용 (바이너리 전용), 나머지는 yt-dlp/ 내부 dist-info만 스캔.
    .venv나 시스템 site-packages에 존재하더라도 무시한다.
    L0 Fast-Path: manifest에서 버전 읽기 (subprocess 생략).
    """
    from pathlib import Path

    from minint.infra.paths import get_writable_base
    from minint.infra.provisioning.manifest import ProvisionManifest

    base = Path(get_writable_base())
    manifest = ProvisionManifest.load(base)

    # yt-dlp는 독립 실행형 바이너리 사용
    if pypi_name == "yt-dlp":
        # L0: deps에서 버전 읽기 + 파일 실존 확인
        rec = manifest.components.get("ytdlp")
        if rec and rec.install_path:
            full = base / rec.install_path
            if full.exists():
                return rec.version
        # [P3-15a] 여기선 probe하지 않는다.
        #
        # [왜 — 실측 2026-09-29]
        # 아래 fallback은 `yt_dlp_version()`을 호출하는데, 이 기계에서
        # `--version`이 **11.5초** 걸린다(3회: 11.58/11.56/11.93, 셸 직접 실행도
        # 동일 → Python 문제 아님).
        # `sample`로 확인: 부모 `__wait4` 100%, 자식 `import_find_and_load`에서
        # CPU 0.9초 / 벽시계 11.5초.
        #
        # [ADR-015 정정 2026-09-30] 원인은 macOS `com.apple.provenance` xattr +
        # PlugInKit가 **아니다** — 서명 검증은 0.1초다. xattr 제거·ad-hoc 재서명
        # 모두 무변화(±0.2초)로 반증. 진짜 원인은 **PyInstaller onefile 부팅**
        # (매 실행마다 TMPDIR에 72MB/128파일/실행권한 103개를 풀어 쓴다).
        # 같은 버전 순수 Python 실행은 0.48초 — 24배.
        # **그래서 probe 생략은 여전히 정답이다.** 원인이 규명돼도 fallback에서
        # 12초를 쓸 이유는 없다. onefile 대체는 ADR-015 대안 C(보류).
        #
        # [왜 probe가 정답이 아닌가]
        # 위 분기를 통과하지 못했다면 두 경우뿐이다:
        #   1) 레코드가 없다  → **설치 안 됨**. probe할 바이너리가 없다.
        #   2) 파일이 없다    → **재수급 대상**. probe해도 답이 안 나온다.
        # 어느 쪽이든 `--version` 실행이 답을 주지 않는다. 12초를 쓰고 None을
        # 돌려주는 게 전부였다.
        #
        # [이전 동작이 틀렸던 이유]
        # probe 결과는 "설치돼 있는지"를 알려주는 것이지 "무엇이 최신인지"가
        # 아니다. deps에 레코드가 없다는 건 기록이 없다는 뜻이지
        # "버전을 물어봐야 안다"는 뜻이 아니다.
        log_f12_net(
            "[ytdlp] no deps record or file gone -> reporting NOT INSTALLED "
            "(no --version probe: 11.5s on this host, answers nothing here)",
            is_error=True,
        )
        return None

    # [ADR-016] `.pylib`는 죽었다 — yt-dlp는 `yt_dlp_package_dir()`
    # (= writable_base()/yt-dlp/)로 옮겨 ADR-016에서 컴포넌트 폴더가 됐다.
    # 여기 남은 `.pylib` 스캔 로직은 **제거**했다(죽은 코드).
    #
    # [무엇으로 대체하나] yt-dlp의 버전은 deps 레코드(`rec.version`)가 SSOT다.
    # 4상태 판정(ADR-017)도 deps만 본다. yt-dlp 폴더의 `dist-info`를 직접
    # 스캔하는 경로는 `infra/ytdlp_inprocess._declared_version()`이 단일 출처다.
    # 여기서 같은 걸 다시 구현하면 두 개의 진실이 생긴다(ADR-006).
    #
    # [다른 컴포넌트는?] 현재 deps로 판정하지 않는 파이썬 컴포넌트가 없다.
    # yt-dlp만 PYTHON_PKG이고 나머지는 네이티브 BINARY다. 미래에 추가되면
    # 그때 `install_rel_path` 기준으로 확장한다 — 지금은 두지 않는다.
    return None


def latest_version(pypi_name, timeout=1.5):
    """Latest stable version from PyPI, or None on failure.

    [v3.1.0 변경] 타임아웃 2초→1.5초로 단축. DEPS 로그 표시 시간을
    줄이기 위해. PyPI JSON API는 충분히 빠르므로 1.5초면 충분.
    ThreadPoolExecutor는 DNS 레벨까지 카운트다운하므로 urlopen timeout
    보다 0.5초만 버퍼로 부여.

    [DNS hang defence] socket.setdefaulttimeout does not cover getaddrinfo;
    ThreadPoolExecutor + future.result cuts at DNS level too.
    """
    def _fetch():
        with urllib.request.urlopen(_PYPI_API.format(pkg=pypi_name), timeout=timeout) as resp:
            return json.load(resp)
    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as ex:
            fut = ex.submit(_fetch)
            data = fut.result(timeout=timeout + 0.5)
            return (data.get("info") or {}).get("version")
    except Exception as e:  # noqa: BLE001 — PyPI 조회 실패는 None 폴백 (판정 유지)
        from minint.core.diagnostics import raw_log_handler as raw_log
        raw_log.raw("DEPS", f"latest_version PyPI fetch error: {type(e).__name__}: {e}", is_error=True, to_tui=False)
        return None

def _ver_tuple(version):
    """'2026.8.19' -> (2026, 8, 19) comparable tuple (non-digit chars dropped)."""
    parts = []
    for p in str(version).split("."):
        digits = "".join(ch for ch in p if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts)

def is_outdated(current, latest):
    """True if latest > current (numeric tuple compare avoids string pitfalls)."""
    try:
        return _ver_tuple(latest) > _ver_tuple(current)
    except Exception as e:  # noqa: BLE001 — 버전 비교 실패는 False (업데이트 미표시)
        from minint.core.diagnostics import raw_log_handler as raw_log
        raw_log.raw("DEPS", f"is_outdated version compare error: {type(e).__name__}: {e}", is_error=True, to_tui=False)
        return False


def is_version_equal(v1: str, v2: str) -> bool:
    """문자열 표기 차이(leading zero, 'v' prefix)를 무력화하는 정수 튜플 비교."""
    try:
        return _ver_tuple(v1) == _ver_tuple(v2)
    except Exception as e:  # noqa: BLE001 — 버전 비교 실패는 False (동일 아님)
        from minint.core.diagnostics import raw_log_handler as raw_log
        raw_log.raw("DEPS", f"is_version_equal version compare error: {type(e).__name__}: {e}", is_error=True, to_tui=False)
        return False

def outdated_packages(channel="stable"):
    """List of (label, pypi_name, cur, latest) needing update.
    channel: stable / nightly (yt-dlp-nightly / GitHub builds).
    미설치 상태는 check_deps가 FAIL로 처리하므로 stale 목록에 포함하지 않는다.
    """
    def _norm(v: str) -> str:
        """'2026.08.19' -> '2026.8.19' (각 요소 leading zero 제거)."""
        return ".".join(str(int(p)) for p in str(v).split("."))

    stale = []
    for label, pypi_name, pypi_nightly in PACKAGES:
        if channel == "nightly" and pypi_nightly:
            cur = installed_version(pypi_nightly) or installed_version(pypi_name)
            latest = latest_version(pypi_nightly)
            if cur and latest and is_outdated(_norm(cur), _norm(latest)):
                stale.append((label, pypi_name, _norm(cur), _norm(latest)))
            continue
        # stable channel: leftover nightly -> downgrade target
        if pypi_nightly and installed_version(pypi_nightly):
            stale.append((label, pypi_name, str(installed_version(pypi_nightly)) + " (nightly)", "stable"))
            continue
        cur = installed_version(pypi_name)
        latest = latest_version(pypi_name)
        if cur and latest and is_outdated(_norm(cur), _norm(latest)):
            stale.append((label, pypi_name, _norm(cur), _norm(latest)))
    return stale


def summarize_env_versions(results) -> str:
    """check_deps 결과 → 버전 요약 1줄 (B8/C-F10 단일 출처).

    workers/updater와 pot_coordinator가 같은 로직을 복제해 `" at "` split을
    두 곳에서 했다. 요약은 여기서만 만든다.

    [R3] 버전은 구조 5번째 요소로 받는다 — `" at "` split 폐지.
    results 요소: (label, status, msg, gate[, version]).
    구 4-tuple 호환: version 없으면 msg에서 1회 분리한다 (전이 기간).
    """
    from minint.infra.provisioning.verdict import Gate

    parts = []
    for row in results:
        label = row[0]
        gate = row[3]
        if len(row) > 4 and row[4]:
            v = str(row[4]).strip()
        else:
            v = str(row[2]).split(" at ")[0].strip()
        if label == "ytdlp":
            parts.append(f"ytdlp {v}")
        elif label == "ffmpeg":
            # git 빌드 번호 간결화 (N-126889 → N-126889, 7.1 → 7.1)
            short_ff = "-".join(v.split("-")[:2]) if v.startswith("N-") else v.split("-")[0]
            parts.append(f"ffmpeg {short_ff or v}")
        elif label == "node":
            parts.append(f"node {v.split('.')[0] if '.' in v else v}")
        elif label in ("pot", "bgutil"):
            parts.append("pot active" if gate is Gate.OK
                         else f"pot {getattr(gate, 'value', gate)}")
    return " · ".join(dict.fromkeys(parts))


def check_deps(log_func=None):
    """모든 의존성 체크 결과 리스트 반환.

    각 요소: (label, status, msg, gate, version)
    label: "ytdlp" | "ffmpeg" | "node" | "bgutil" | "pot"
    status: "OK" | "FETCH" | "WARN" | "SKIP" | "FAIL"
      - FETCH: 첫 실행 — 의존성이 아직 없고 곧 수급한다 (정상 흐름)
      - FAIL : 수급 대상인데 없다 (장애)
    msg: "vX.Y.Z at <path>" | "" (FETCH는 공백) | "not installed" | "<reason>"
    version: 순수 버전 (R3 — `" at "` split 없이 소비자가 읽는다)
    log_func(msg): POT readiness 판정 근거를 raw 스택으로 반환 (단일 호출).

    [캐시 없음 v3.12.7] 60초 캐시를 제거했다. 목적이었던 중복 subprocess는
    L0 최적화로 이미 0회가 되었고, 기동 경로는 판독을 위해 매번 풀 판정한다.
    """
    return _check_deps_uncached(log_func)


def _check_deps_uncached(log_func=None):
    """모든 의존성 체크 결과 리스트 반환 (캐시 없는 버전).

    L0 Fast-Path: manifest에 기록된 검증 결과 + 파일 실존 확인으로 판정한다.
    정상 기동에서 subprocess를 띄우지 않는다 (0회).
    subprocess fallback은 manifest 미기록·파일 소실 때에만 실행된다.

    [엣지케이스 로깅] 비정상 경로만 F12(log_f12_net)에 근거를 남긴다.
    - manifest 미등록   → "no manifest record"
    - 파일 소실         → "file gone" (is_error)
    - resolver 예외     → "resolver error" (is_error)
    정상 경로는 조용하다 — 성공은 기본값이므로 로그할 이유가 없다.
    """
    from pathlib import Path

    from minint.infra.paths import get_writable_base
    from minint.infra.provisioning.manifest import ProvisionManifest
    from minint.infra.provisioning.verdict import Gate, State

    # Manifest 한 번만 로드 (성능 최적화)
    base_path = Path(get_writable_base())
    manifest = ProvisionManifest.load(base_path)

    # ── [ADR-018] Verdict → (status, msg, Gate) — 배선 지점 하나 ──────────
    #
    # [왜 이 함수를 두는가]
    # 종전엔 `_check_binary`(ytdlp)와 `_resolve_component`(ffmpeg/node/bgutil)이
    # **각자 다른 문자열**을 만들어 같은 질문에 답했다. 그래서 UPDATE(구버전)가
    # "not installed"로 뭉개졌다 — 사용자는 "설치 안 됨"을 보며 재설치를
    # 기대하지만 실제로는 돌아가고 있다.
    #
    # 이제 둘 다 Verdict를 읽고 **이 함수 하나**를 거쳐 상태를 만든다.
    # 판정 종류가 늘어나도 배선은 여기로만 온다.
    #
    # [Gate는 enum이다 — ADR-018] 여기서 문자열을 만들지 않는다. 반환은
    # `Gate` enum이고, 문자열 변환은 `emit_component` 경계에서만 한다.
    def _verdict_to_status(v) -> tuple[str, str, object, str]:
        """Verdict → `(status, msg, Gate, version)`.

        [R3] 버전은 구조로 별도 전달 — 소비자가 `" at "` split으로
        버전을 뜯지 않는다. msg 합성은 표시용으로 유지한다.

        [status 매핑 — 사용자가 보는 사실]
            READY      → "OK"                      구동 준비
            UPDATE     → "OK" + " (update avail)"  구동 가능, 갱신 권고
            DAMAGE     → "FAIL" + 결손 목록        게이트 차단
            FIRST_RUN  → _missing_status()         곧 수급 (설계된 상태)

        [UPDATE를 OK로 두는 이유]
        구버전이어도 **실행된다.** "not installed"로 내리면 사용자가 수백 MB의
        재수급을 겪는다. 실행 가능성과 갱신 필요성을 **다른 신호**로 분리한다.

        [UPDATE 표기를 msg에 넣는 이유 — 정직한 선택]
        상태 문자는 TUI용이고 enum을 싣지 못한다. UPDATE만 `(update avail)`
        을 붙인다. **판정은 Gate가 담당**하므로 이 문자열은 표시용일 뿐이고,
        소비자가 이를 파싱해서는 안 된다(ADR-018 §경계 원칙).

        [DAMAGE의 msg — 무엇이 없는지]
        결손 파일명을 그대로 실린다. "설치 안 됨"만으로는 원인을 알 수 없고,
        진단할 사람이 없다(ADR-013 §47).
        """
        if v.state is State.READY:
            return "OK", f"{v.recorded_version} at {v.install_path}", v.gate, v.recorded_version or ""

        if v.state is State.UPDATE:
            note = "update available" if v.expected_version else "path changed"
            return "OK", f"{v.recorded_version} at {v.install_path} ({note})", v.gate, v.recorded_version or ""

        if v.state is State.DAMAGE:
            if v.missing:
                detail = ", ".join(v.missing[:3])
                if len(v.missing) > 3:
                    detail += f" (+{len(v.missing) - 3})"
                msg = f"incomplete install: {detail}"
            else:
                msg = "incomplete install"
            # [문구 계약 — 유지] file gone은 **루트가 사라졌다**는 뜻이다.
            # 구성원만 없는 결손(incomplete)과 구분해야 소비자가 알 수 있다.
            # 둘을 같은 문자열로 뭉개면 "재다운로드"와 "파일 복구"가 같은
            # 행동으로 보인다.
            if v.missing == (v.install_path or "?",):
                log_f12_net(
                    f"[{v.component}] file gone ({v.install_path})", is_error=True
                )
            else:
                log_f12_net(
                    f"[{v.component}] DAMAGE — missing: {v.missing}", is_error=True
                )
            return "FAIL", msg, v.gate, ""

        # FIRST_RUN — 곧 수급한다. 설계된 상태지 장애가 아니다.
        # [문구 계약 — 유지] no manifest record / not installed를 그대로 쓴다.
        # 다른 소비자가 이 문자열에 걸려 있다. 상태 구분은 F12 로그가 담당한다.
        log_f12_net(f"[{v.component}] FIRST_RUN — no manifest record")
        return _missing_status(), "not installed", v.gate, ""

    def _verdict_of(name: str) -> object:
        """deps + registry + 산출물 → Verdict (구성원까지 정확하게)."""
        from minint.infra.provisioning.verdict import verdict_from_manifest

        return verdict_from_manifest(manifest, name, base_path)

    # 공통 헬퍼: manifest에서 버전 읽기 + 파일 실존 확인
    def _check_binary(name: str) -> tuple:
        """의존성 하나를 Verdict로 판정 (L0 Fast-Path, subprocess 0회).

        Returns: (status, msg) — 판정은 `_verdict_to_status`가 변환한다.
        """
        v = _verdict_of(name)
        status, msg, _gate = _verdict_to_status(v)
        return status, msg

    results = []

    # 1. yt-dlp (ADR-017: Verdict 단일 경로)
    # L0 Fast-Path: deps + registry + 산출물만 본다 (subprocess 0회).
    #
    # [ADR-017으로 줄어든 것] 종전엔 status가 3갈래로 갈렸다
    # (OK / FAIL / not installed) 각각 다른 문자열을 직접 만들었다.
    # 지금은 Verdict 하나를 읽고 `_verdict_to_status`가 변환한다.
    # 그래서 UPDATE(구버전)가 not installed로 뭉개지지 않는다.
    #
    # [P3-15a 계약 유지] 여기서 `--version` probe를 하지 않는다.
    # 게다가 이 기기에서 그 probe는 11.7초다(ADR-015). 12초를 써서
    # None을 돌려주는 게 전부였고, ADR-017에서 probe 자체를 폐기했다.
    label = "ytdlp"
    results.append((label,) + _verdict_to_status(_verdict_of(label)))

    def _resolve_component(label, resolve, version_of, probe):
        """resolver 경로 + manifest 버전을 합쳐 (OK|미설치, msg, verdict) 반환.

        세 컴포넌트(ffmpeg/node/bgutil)가 같은 모양이던 분기를 하나로 모은다:
          1. resolver가 준 경로의 실존 확인
          2. manifest에 기록된 버전 사용 (설치 시 검증 완료된 SSOT)
          3. manifest에 버전이 없을 때만 probe()로 실제 버전 확보

        [엣지케이스] 실패·예외만 F12에 남기고 정상 경로는 조용하다.
        [verdict] 소비자가 status 문자열을 파싱하지 않도록 발행자가 사실을
        실어 준다 — "ok"(준비) / "block"(게이트를 막는 결함).

        [ADR-017 배선 — 이 함수는 더 이상 판정하지 않는다]
        종전엔 여기서 status 문자열을 직접 만들었고, 같은 질문에 ytdlp 쪽과
        **다른 답**을 냈다. 이제 Verdict를 읽고 `_verdict_to_status`로
        변환한다. 판정 로직은 `provisioning/verdict.py` **한 곳**에만 있다.

        [이 함수가 남는 역할 — 두 가지뿐]
          1. `resolve()` 로 **실제 파일 경로**를 얻는다 (deps의 상대경로가
             아니라 resolver가 아는 실제 위치 — Cellar처럼 깊이 파인 경우)
          2. deps에 버전이 **없을 때만** 실행해 버전을 확보한다 (fallback)

        [무결성은 여기서 보지 않는다] `verdict.classify`가 본다. 이중 판정이
        두 판정의 갈라짐(ADR-013 §48)을 부른다.

        [intact 인자 제거 — v3.13.0 P3-8]
        종전엔 `intact=` 인자로 컴포넌트마다 다른 기준을 넘겼다. 그 결과
        **판정 단위가 두 개**가 됐다:
            manifest.is_stale (SSOT)  : ffmpeg bin/ffmpeg + bin/ffprobe
            updater (intact=None)     : 디렉터리 존재만
        `ffmpeg/bin/ffprobe`만 지우면 한쪽은 재수급, 다른 쪽은 정상이었다(실측).
        `intact=None`을 넘긴 근거 — ffmpeg은 정적 링크라 companion
        라이브러리가 없다 — 는 틀렸다. ffmpeg/ffprobe는 짝이다.
        """
        try:
            path = resolve()
        except Exception as e:  # noqa: BLE001 — resolver 실패는 미설치로 기록
            log_f12_net(f"[{label}] resolver error: {type(e).__name__}: {e}", is_error=True)
            return _missing_status(), "not installed", Gate.BLOCK, ""
        if not path or not Path(path).exists():
            log_f12_net(f"[{label}] not found in app cache", is_error=True)
            return _missing_status(), "not installed", Gate.BLOCK, ""

        rec = manifest.components.get(label)
        if rec and rec.version:
            # deps에 버전이 있다 — Verdict가 deps 기준으로 판정한다.
            return _verdict_to_status(_verdict_of(label))

        # 파일은 있으나 deps 미기록 — 상태는 FIRST_RUN이지만 **실제로는
        # 돌 수 있다.** 여기서 실행해 버전을 확보해 기록을 채운다.
        # (이 fallback이 없으면 고아 바이너리가 영영 "미설치"로 남는다)
        log_f12_net(f"[{label}] manifest record missing -> probe for version")
        ver = probe(path)
        if not ver:
            return _missing_status(), "not installed", Gate.BLOCK, ""
        return "OK", f"{version_of(ver)} at {path}", "ok", str(ver)

    # 2. ffmpeg — 앱 전용 격리 캐시 단일 참조
    from minint.infra.components_registry import ffmpeg_exe

    def _probe_ffmpeg(path):
        return _ffmpeg_version_of(path)

    results.append(("ffmpeg",) + _resolve_component(
        "ffmpeg", ffmpeg_exe, lambda v: v, _probe_ffmpeg,
    ))

    # 3. node — 포터블 런타임. probe_version=False로 subprocess 없이 경로만 해석하고
    #    버전은 manifest에서 읽는다. probe는 manifest 미기록 시에만 쓰인다.
    from minint.infra import pot_provider_service as pot_provider

    def _probe_node(path):
        return pot_provider.node_major_version(path)

    # [SSOT v3.13.0 P3-8] 정합성은 `_resolve_component`이 `manifest.component_intact`
    # (node → bin/node + lib/node_modules/npm/package.json)를 부른다. 종전의
    # `_node_intact` 로컬 함수는 **삭제했다** — 같은 사실을 두 곳에서 따로
    # 판정하는 구조였고, `bundled_npm_ok`(4개 후보 레이아웃)과 표(1개 경로)가
    # 어긋날 수 있었다. 표가 단일 기준이다.
    results.append(("node",) + _resolve_component(
        "node",
        lambda: pot_provider.node_exe(probe_version=False),
        lambda v: f"v{str(v).lstrip('v').split('.')[0]}",
        _probe_node,
    ))

    # 4. bgutil 소스코드 무결성 검증 (네트워크 완전 차단 - 로컬 파일 확인만)
    #
    # [v3.13.0] 판정 결과를 4-튜플 끝에 붙인다 — (label, status, msg, verdict).
    # verdict는 소비자가 status 문자열을 파싱하지 않도록 하는 **발행자의 사실**:
    #   "ok"      준비 완료
    #   "rebuild" 설치돼 있으나 재구성 필요(빌드 산출물 없음/스테일)
    #   "block"   게이트를 막는 결함(미설치)
    # 종전엔 ("bgutil","WARN","build needed")만 주고 소비자가
    # `status in ("OK","SKIP","WARN")`로 통과시켰다 — 그래서 F12에
    # "build needed" 다음 줄에 "Environment ready"가 찍혔다.
    try:
        from minint.infra.node_provider_service import node_exe
        from minint.infra.pot_server_service import built_server_js

        exe = node_exe(probe_version=False)
        if not exe:
            results.append(("bgutil", _missing_status(), "node missing", Gate.BLOCK, ""))
        else:
            js = built_server_js()
            if js:
                results.append(("bgutil", "OK", f"built at {js}", Gate.OK, ""))
            else:
                # 빌드 없음 = 결함. 게이트를 닫고 재빌드로 넘긴다.
                results.append(("bgutil", "WARN", "build needed", Gate.REBUILD, ""))
    except Exception:  # noqa: BLE001 — bgutil 검사 예외 시 REBUILD 게이트 처리
        results.append(("bgutil", "WARN", "check error", Gate.REBUILD, ""))

    # 5. PO token 서버 - liveness가 아니라 readiness 판정
    try:
        from minint.infra.po_client import server_ping
        from minint.infra.pot_server_service import pot_readiness
        if server_ping():
            results.append(("pot", "OK", "running", Gate.OK, ""))
        else:
            ready, reason = pot_readiness(log_func=log_func)
            if ready:
                results.append(("pot", "SKIP", "standby", Gate.OK, ""))
            else:
                results.append(("pot", "SKIP", reason or "not ready", Gate.REBUILD, ""))
    except Exception:  # noqa: BLE001 — POT 서버 준비도 검사 예외 시 REBUILD 게이트 처리
        results.append(("pot", "SKIP", "unknown", Gate.REBUILD, ""))

    return results


def verify_deps_integrity() -> tuple[bool, list[str]]:
    """런타임 의존성 무결성 검증 — 주요 deps 존재/실행 가능 여부 확인.

    [ADR-019] 판정 기준은 `component_intact()`(무결성 SSOT)다.
    L0 Fast-Path: 해석기 + 구성원 존재 확인으로 subprocess 없이 끝낸다.
    해시·실행 검증은 `Verifier`가 **수급 직후** 1회 수행한다 —
    여기서 매 기동마다 하면 ffmpeg 21MB + node 113MB 읽기로 190ms 이상 든다.
    """
    # 캐시 확인 — TTL 내면 캐시된 결과 반환 (중복 검증 방지)
    now = time.time()
    if _DEPS_INTEGRITY_CACHE["result"] is not None and (now - _DEPS_INTEGRITY_CACHE["timestamp"]) < _DEPS_INTEGRITY_TTL:
        return _DEPS_INTEGRITY_CACHE["result"]

    from pathlib import Path

    from minint.infra import components_registry as components
    from minint.infra import pot_provider_service as pot_provider
    from minint.infra.provisioning.manifest import (
        component_intact,
        missing_members,
    )

    missing = []

    # [ADR-019] 컴포넌트 → 실행 파일 해석기 표.
    #   해석기 = "정확히 어디에 있어야 하는가"
    #   component_intact = "그 패키지가 온전한가" (무결성 SSOT)
    # 함수 안에서 정의하면 호출부마다 재생성되고 순환 참조가 생기므로
    # 모듈 수준에 둔다. 지연 import라 순환은 없다.
    def _res_ffmpeg():
        return components.ffmpeg_exe()

    def _res_node():
        return pot_provider.node_exe(probe_version=False)

    def _res_ytdlp():
        # [ADR-016] yt-dlp는 **파이썬 패키지**다. 바이너리가 아니다.
        # 종전엔 `yt_dlp_path()`(실행 파일 탐색)를 썼는데 onefile→
        # 패키지 전환 때 이 계약이 갱신되지 않았다. 그 결과 정상 상태에서
        # `yt-dlp (not installed)`가 떴다 — 판정 기준이 존재하지 않는
        # 파일을 찾고 있었다.
        #
        # 해석은 `ytdlp_inprocess`에 위임한다(ADR-016 단일 출처). 여기서
        # 경로를 다시 만들면 진실이 두 곳에 놓인다(ADR-018).
        from minint.infra.ytdlp import inprocess as ytdlp_inprocess

        return ytdlp_inprocess.package_entry()

    resolvers = {"ffmpeg": _res_ffmpeg, "node": _res_node, "ytdlp": _res_ytdlp}

    def _check_binary(name: str, component_name: str) -> bool:
        """[ADR-019] manifest는 **무결성 증거가 아니다** — 실행 경로로 판정한다.

        [결함 — 실측 2026-09-30, 자가치유 매트릭스]
        종전엔 manifest의 `install_path`에 `exists()`만 물었다. 그런데 그 값은
        **디렉터리**다:
            ffmpeg → "ffmpeg"     node  → "node"     ytdlp → "yt-dlp"
        그래서 `ffmpeg/bin/`(ffmpeg·ffprobe 실행 파일)을 통째로 지워도
        `ffmpeg/` 폴더가 남아 `exists()`가 True였다. 즉:
            - DEPS 판정 = 정상 (틀림)
            - 게이트 = 열림 (틀림)
            - 자가치유 = **발동 안 함** (bin이 없는 ffmpeg으로 앱이 돈다)
        드라이버가 "삭제 후에도 판정=True"를 잡아내기 전까지 이건 안 보였다.

        [왜 "폴더가 있으면 정상"은 논리가 아니다]
        파일이 있다는 건 아무것도 증명하지 않는다. 실행 파일이 있어야
        "쓸 수 있는 패키지"다. 그 기준은 이미 `component_intact()`가
        갖고 있으므로 **여기서 판정을 발명하지 않는다.**

        [해법 — 해석기 + SSOT 판정]
        해석기(`ffmpeg_exe()`/`node_exe()`)가 "정확히 어디에 있어야 하는가"를
        주고, `component_intact()`가 "그 패키지가 온전한가"를 판정한다.
        해석기가 None이면(설치 전)만 여기서 실패로 본다.
        """
        # 해석기: 컴포넌트별 실제 실행 파일 경로
        resolver = resolvers.get(name)
        exe = None
        if resolver is not None:
            try:
                exe = resolver()
            except Exception as e:  # noqa: BLE001 — 해석 실패는 미설치로
                log_f12_net(
                    f"{name} resolve failed: {type(e).__name__}: {e}", is_error=True
                )
                exe = None
        if not exe or not Path(exe).exists():
            return False
        # 무결성: 디렉터리가 아니라 패키지 구성원으로 판정
        return component_intact(name, Path(exe))

    # 1~3. yt-dlp / ffmpeg / node — 같은 판정 경로.
    #
    # [ADR-019] 종전엔 판정 실패마다 "not found in cache" 같은 **무의미한**
    # 문구를 냈다. 폴더는 있는데 실행 파일이 없는 경우를 구분하지 못했다.
    # 이제 `missing_members()`로 **어떤 구성원이 없었는지**를 말한다 —
    # F12에서 원인을 바로 안다(진단과 판정이 같은 표를 쓰므로 어긋나지 않는다).
    for _name, _label in (
        ("ytdlp", "yt-dlp"),
        ("ffmpeg", "ffmpeg"),
        ("node", "node"),
    ):
        try:
            if _check_binary(_name, _label):
                continue
            # 왜 실패했는지 실루엣을 만든다
            _exe = resolvers[_name]()
            if not _exe or not Path(_exe).exists():
                missing.append(f"{_label} (not installed)")
                continue
            gone = missing_members(_name, Path(_exe))
            if gone:
                missing.append(f"{_label} (missing: {', '.join(gone)})")
            else:
                # 구성원은 있는데 판정이 False면 기준 불일치 — 원인을 남긴다
                missing.append(f"{_label} (integrity check failed)")
                log_f12_net(
                    f"{_label} component_intact=False at {_exe} — spec mismatch",
                    is_error=True,
                )
        except Exception as e:  # noqa: BLE001
            missing.append(f"{_label} (check error: {e})")

    # 4. bgutil 소스코드 무결성 검증
    try:
        from minint.infra.pot_server_service import server_installed_ver
        if not server_installed_ver():
            missing.append("bgutil (not installed)")
    except Exception as e:  # noqa: BLE001
        missing.append(f"bgutil (check error: {e})")

    result = (len(missing) == 0, missing)
    # 캐시 저장
    _DEPS_INTEGRITY_CACHE["timestamp"] = time.time()
    _DEPS_INTEGRITY_CACHE["result"] = result
    return result


_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _cli_base(label):
    """라벨 → 실제 CLI 명령 배열 (없으면 None). F12 상세 로그용 원문 실행.

    [v3.8.0 격리] 실행체 해석은 앱 전용 저장소 단일 경로로 일원화:
    - ytdlp: dev/frozen 공통 — OS 표준 경로(%LOCALAPPDATA%/Minint/bin/ 등)에
      설치된 yt-dlp 바이너리 직접 실행. 시스템 PATH의 yt-dlp는 절대 참조하지 않는다.
    - ffmpeg/node/npm: components.ffmpeg_exe / pot_provider.node_exe·npm_exe
      (writable_base 격리 캐시) 단일 참조 — shutil.which 폴백 철폐.
    """
    if label == "ytdlp":
        # dev/frozen 공통: OS 표준 경로에 설치된 yt-dlp 바이너리 직접 실행
        from minint.infra.ytdlp.binary import yt_dlp_path
        p = yt_dlp_path()
        return [p] if p else None
    if label == "ffmpeg":
        try:
            from minint.infra.components_registry import ffmpeg_exe
            p = ffmpeg_exe()
        except Exception as e:  # noqa: BLE001 — 해석기 실패는 None (도구 없음으로 간주)
            log_f12_net(f"ffmpeg exe resolve failed: {type(e).__name__}", is_error=True)
            p = None
        return [p] if p else None
    if label == "node":
        try:
            from minint.infra import pot_provider_service as pot_provider
            p = pot_provider.node_exe()
        except Exception as e:  # noqa: BLE001 — 해석기 실패는 None (도구 없음으로 간주)
            log_f12_net(f"node exe resolve failed: {type(e).__name__}", is_error=True)
            p = None
        return [p] if p else None
    if label == "npm":
        try:
            from minint.infra import pot_provider_service as pot_provider
            p = pot_provider.npm_exe()
        except Exception as e:  # noqa: BLE001 — 해석기 실패는 None (도구 없음으로 간주)
            log_f12_net(f"npm exe resolve failed: {type(e).__name__}", is_error=True)
            p = None
        return [p] if p else None
    return None


def _cli_env(label):
    """npm 시스 스크립트가 'env node'로 node를 찾도록 PATH 보강 (npm만)."""
    if label != "npm":
        return None
    try:
        from minint.infra import pot_provider_service as pot_provider
        node = pot_provider.node_exe()
    except Exception as e:  # noqa: BLE001 — node 해석 실패는 PATH 미보강 (npm 미사용 경로)
        log_f12_net(f"npm PATH resolve failed: {type(e).__name__}", is_error=True)
        node = None
    if not node:
        return None
    env = os.environ.copy()
    ndir = os.path.dirname(node)
    env["PATH"] = ndir + os.pathsep + env.get("PATH", "")
    return env


def cli_raw(label, *args, timeout=15):
    """실제 CLI를 실행해 '터미널에서 친 것과 동일한 원문 출력'을 반환.

    반환: (cmdline, output) — 도구 없으면 (None, None), 실행 예외면
    (cmdline, "[Type] msg"). 출력은 stdout+stderr 합본 원문 전체.

    [레이어 원칙] 수집층은 절대 절단하지 않는다. 원문은 history에 전량
    기록되며, F12 적재 시점의 절취는 호출부(truncate_for_full_log)가 담당.
    수집에서 자르면 원본이 영구 소실되어 복원 불가.
    """
    cmd = _cli_base(label)
    if not cmd:
        return None, None
    full_cmd = cmd + list(args)
    env = _cli_env(label)
    try:
        proc = subprocess.run(
            full_cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env=env,
            check=False,  # PLW1510: CLI 원문 수집 — 실패도 (cmdline, 원문)으로 반환 계약
            **spawn_kwargs(),
        )
    except Exception as e:  # noqa: BLE001 — CLI 실행 실패도 (cmdline, 원문) 반환 계약
        return " ".join(full_cmd), f"[{type(e).__name__}] {e}"
    out = ((proc.stdout or "") + (proc.stderr or "")).strip()
    if not out:
        return " ".join(full_cmd), None
    return " ".join(full_cmd), out


from minint.core.text_parser import (
    truncate_for_full_log as truncate_for_full_log,
)


def _parse_ffmpeg_version_text(text: str):
    """ffmpeg 버전 출력 텍스트에서 버전 문자열 추출 (표준 버전 또는 git snapshot N-xxx 등)."""
    if not text:
        return None
    import re
    # 1) 표준 첫 줄 — 숫자 코어
    m = re.search(r"ffmpeg version\s+(\d+(?:\.\d+)+)", text)
    if m:
        return m.group(1)
    # 2) git snapshot 첫 줄 (예: ffmpeg version N-126826-gc0e8b139fd-20260924 ...)
    m = re.search(r"ffmpeg version\s+([^\s,]+)", text)
    if m:
        return m.group(1)
    # 3) configuration 줄 폴백 — --prefix=…/ffmpeg/9.0.1_1
    m = re.search(r"ffmpeg[/\\\-](\d+(?:\.\d+){1,2})(?![0-9.])", text)
    return m.group(1) if m else None


def _ffmpeg_version_from_text(text: str):
    """ffmpeg 출력 원문에서 버전 추출 (B7/D-F6 — 경로/원문 혼동 금지)."""
    return _parse_ffmpeg_version_text(text)


def _ffmpeg_version_of(exe, timeout=3):
    """실행 파일 경로에서 `ffmpeg -version` 실행 후 버전 추출 (B7/D-F6)."""
    if not exe:
        return None
    try:
        out = subprocess.run(
            [exe, "-version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,  # PLW1510: returncode!=0 → None 반환 계약 (아래 분기)
            **spawn_kwargs(),
        )
        if out.returncode != 0:
            return None
        text = (out.stdout or out.stderr or "")
        return _parse_ffmpeg_version_text(text)
    except Exception as e:  # noqa: BLE001 — 버전 파싱 실패는 None (미확인으로 간주)
        log_f12_net(f"ffmpeg version parse failed: {type(e).__name__}", is_error=True)
        return None

def _exe_suffix():
    return ".exe" if sys.platform == "win32" else ""

def _download_to(url, dest, timeout=120):
    """Download url to dest file. Returns True on success."""
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp, open(dest, "wb") as f:
            shutil.copyfileobj(resp, f)
        return True
    except Exception as e:  # noqa: BLE001 — 다운로드 실패는 False (다음 미러/재시도)
        log_f12_net(f"download failed: {url} [{type(e).__name__}]", is_error=True)
        return False

def _get_pypi_whl_url(pypi_name):
    """PyPI에서 최신 whl 다운로드 URL을 조회. 실패 시 None."""
    try:
        with urllib.request.urlopen(_PYPI_API.format(pkg=pypi_name), timeout=10) as resp:
            data = json.load(resp)
        urls = data.get("urls") or []
        # manylinux/macosx/windows whl 우선순호
        preferred = [f for f in urls if "whl" in f.get("filename", "")]
        if preferred:
            return preferred[0].get("url")
    except Exception as e:  # noqa: BLE001 — whl 메타 조회 실패는 None (업데이트 스킵)
        log_f12_net(f"pypi whl lookup failed: {pypi_name} [{type(e).__name__}]", is_error=True)
    return None

def _extract_from_whl(whl_path, dest_dir):
    """whl 파일(zip)을 dest_dir에 안전하게 해제.

    [v3.13.0] 무방호 `extractall` → `safe_archive.safe_extract_zip`.
    whl은 외부(PyPI)에서 받아오므로 경로 탈출 시 오버레이 바깥 —
    즉 사용자 홈·설정 파일 — 에 쓰기가 가능하다. 방어선은
    `infra/safe_archive.py` 한 곳에 있고, 예외는 OSError 하위라
    아래 `except Exception`이 그대로 받는다.
    """
    from minint.infra.archiver import safe_extract_zip

    try:
        safe_extract_zip(whl_path, dest_dir)
        return True
    except Exception as e:  # noqa: BLE001 — whl 해제 실패는 False (업데이트 스킵)
        log_f12_net(f"whl extract failed: {whl_path} [{type(e).__name__}]", is_error=True)
        return False

def _frozen_upgrade_ytdlp(channel="stable"):
    """yt-dlp 업그레이드: yt_dlp_binary.upgrade_yt_dlp()에 위임.

    dev/frozen 공통: venv(site-packages, uv 소유)는 절대 건드리지 않는다.
    yt-dlp 바이너리는 OS 표준 경로(%LOCALAPPDATA%/Minint/bin/ 등)에 직접 교체.
    """
    from minint.infra.ytdlp.binary import upgrade_yt_dlp
    return upgrade_yt_dlp(channel)

def _extract_pylib_whl(whl_path, pylib_root, prefix):
    """yt-dlp 컴포넌트 폴더에 whl 해제 + 구 dist-info 정리 (순수·테스트 가능).

    [ADR-016] 함수 이름은 `pylib`을 남겼지만 **경로만 남은 이름**이다.
    실제로는 `config.yt_dlp_package_dir()`(= `writable_base()/yt-dlp/`)를
    받는다. 이름을 바꾸면 `executor.py`의 호출부와 함께 바뀌어야 하고,
    지금은 **호출부가 1곳**이라 이름을 바꾸는 것보다 주석으로 남기는 게
    정직하다. 다음 수급 계층 정리 때 함께 바꾼다.

    venv(site-packages, uv 소유)는 절대 건드리지 않는다. 해제 후
    `ytdlp_inprocess.bootstrap()`이 컴포넌트 폴더를 sys.path 선두에 올린다.
    prefix: "yt_dlp-" — 구 dist-info(glob) 스캔용.
    """
    import zipfile
    keep_dist = None
    try:
        with zipfile.ZipFile(whl_path) as zf:
            # [정확 판정] whl(zip)에는 디렉터리 엔트리가 없다 — 파일 경로의
            # 첫 세그먼트로 dist-info 이름을 얻어야 한다. (과거 "…/"
            # endswith 판정은 항상 None이 되어 구 dist-info 정리가
            # 통째로 스킵 → 버전 메타데이터가 옛 값으로 남아 무한 업데이트)
            for name in zf.namelist():
                if name.startswith(prefix) and ".dist-info/" in name:
                    keep_dist = name.split("/", 1)[0]
                    break
        # [v3.13.0] 실제 해제는 `_extract_from_whl`이 safe_archive로 한다.
        # 여기는 dist-info 이름 판정(메타데이터 읽기)만 담당 — 해제 책임이
        # 두 곳에 나뉘지 않게.
        if not _extract_from_whl(whl_path, pylib_root):
            return False
        if keep_dist:
            import glob
            for old in glob.glob(os.path.join(pylib_root, f"{prefix}*.dist-info")):
                if os.path.basename(old) != keep_dist:
                    shutil.rmtree(old, ignore_errors=True)
        return True
    except Exception as e:  # noqa: BLE001 — 오버레이 해제 실패는 False (업데이트 스킵)
        log_f12_net(f"overlay extract failed: {whl_path} [{type(e).__name__}]", is_error=True)
        return False


def _overlay_root():
    """인앱 업데이트 해제 대상 — yt-dlp 컴포넌트 폴더.

    [ADR-016] `.pylib` → `yt_dlp_package_dir()`(= `writable_base()/yt-dlp/`).
    이전의 오버레이 경로 함수를 참조하고 있어서, 여기를 고치지 않으면
    `ImportError`가 나고 잡혀 **빈 문자열**을 돌려준다 — 해제가 엉뚱한
    곳(빈 문자열)에 시도되며 조용히 실패한다.

    venv는 uv 소유 → 손대지 않는다. 부트스트랩이 이 경로를 sys.path 선두에
    두므로 오버레이가 항상 우선 적용된다.
    """
    try:
        from minint.core.config import yt_dlp_package_dir

        return os.path.abspath(yt_dlp_package_dir())
    except Exception as e:  # noqa: BLE001 — 경로 해석 실패는 "" (sys.path 미삽입)
        log_f12_net(f"overlay root resolve failed: {type(e).__name__}", is_error=True)
        return ""


def _refresh_overlay_sys_path():
    try:
        path = _overlay_root()
        if not path:
            return
        if path not in sys.path:
            sys.path.insert(0, path)
        import importlib

        importlib.invalidate_caches()
    except Exception as e:  # noqa: BLE001 — 캐시 무효화 실패는 무시 (다음 import 시 갱신)
        log_f12_net(f"overlay sys.path refresh failed: {type(e).__name__}", is_error=True)




def upgrade_packages(packages, channel="stable"):
    """직접 다운로드 방식으로 패키지 업데이트 (Dev/Frozen 통합).

    [v3.4.0 변경] 해제 대상은 프로젝트 오버레이(.pylib/) -- venv(site-packages,
    uv 소유)는 절대 건드리지 않는다. 요약 문자열에 "(overlay)" 표기.
    이유: 포터블 빌드와 Dev에서 동일한 코드 경로를 타야 디버깅이 가능.
    pip install은 빌드 시에만 사용 (PyInstaller 번들 시점).

    Returns (returncode, output tail). Worker thread only.
    """
    # yt-dlp: Dev/Frozen 통합 - 직접 다운로드 (yt_dlp_binary 위임)
    if "yt-dlp" in packages:
        return _frozen_upgrade_ytdlp(channel)
