"""Committer — 프로비저닝 결과 커밋 (manifest 저장, overlay/PATH 갱신).

Executor가 완료한 결과를 받아 manifest 업데이트, yt-dlp 패키지 오버레이 리로드, PATH 추가 수행.
"""

import os
import shutil
import time
from pathlib import Path

from minint.foundation import config
from minint.foundation.diagnostics import raw_log_handler as raw_log
from minint.foundation.diagnostics.log_emitter_service import (
    emit_component,
    visibility_of,
)
from minint.foundation.errors import Boundary, guard
from minint.infra.provisioning.manifest import (
    AcquisitionProvenance,
    ComponentRecord,
    ProvisionManifest,
)

# [F6] 레거시 잔재 디렉터리 — 현행 레이아웃에서 유효하지 않은 과거 산출물.
#
# [왜 목록인가] 이름이 아니라 **알려진 잔재 목록**으로 지운다. 와일드카드로
# 쓸어내면 사용자가 넣은 파일을 지울 수 있다. 각 항목의 유래:
#   - "bgutil-ytdlp-pot-provider": F6 개명 전 설치 폴더 (F7 재수급으로 고아됨).
#     새 위치 수급 성공 시에만 지운다 — stranded 방지. 별도 처리(아래).
#   - "yt_dlp_plugins": F3 이전 직접 주입 시대의 잔재 (`clean_stale_plugin` 대상).
#   - "components/yt-dlp/yt_dlp_plugins": 같은 잔재의 구 중첩 레이아웃.
#   - "bin/yt-dlp": 구 바이너리 잔재 (ADR-016 inprocess 전환).
#   - "downloads/ffmpeg": 미해제 아카이브 잔재 (P8 실측 21MB).
#
# [넓히지 않는 것] `components/` 통째 삭제는 금지 — 빈 껍데기는 무해하고,
# 와일드카드 확대는 사용자 파일을 물을 수 있다. 아는 잎만 지운다.
_LEGACY_TRASH_LEAVES = (
    "yt_dlp_plugins",
    "components/yt-dlp/yt_dlp_plugins",
    "bin/yt-dlp",
    "downloads/ffmpeg",
)

# F6 개명 전 bgutil 설치 폴더명 — 새 위치(`bgutil/`) 수급 성공 시에만 제거.
_LEGACY_BGUTIL_DIRNAME = "bgutil-ytdlp-pot-provider"


def purge_legacy_trash(base_dir: Path, bgutil_reprovisioned: bool = False) -> list[str]:
    """레거시 잔재 디렉터리 best-effort 제거 — 제거된 상대 경로 목록 반환.

    [언제 부르는가] Committer가 manifest 저장 후 호출한다. `bgutil` 구
    폴더는 새 위치 수급 성공 때만 지운다 — 새 것 없이 옛 것을 지우면
    서버가 증발한다(stranded). 정적 잔재는 무조건 지운다: 현행 레이아웃에
    유효한 내용이 들어갈 수 없는 자리다.

    [Windows 주의] 실행 중인 서버가 구 폴더를 잡고 있으면 rmtree가
    부분 실패한다(ignore). 남은 것은 다음 commit에서 재시도된다.
    반환 목록은 F12 감사 기록용이다.
    """
    removed: list[str] = []
    base = Path(base_dir)
    for leaf in _LEGACY_TRASH_LEAVES:
        target = base / leaf
        try:
            # [디렉터리만] 파일이면 진행 중 다운로드일 수 있다
            # (`downloads/<component>`가 내려받는 중인 산출물 — 위 P3-3 참조).
            # 레거시 잔재는 전부 디렉터리 형태이므로 파일은 건드리지 않는다.
            if not target.is_dir():
                continue
            shutil.rmtree(target, ignore_errors=True)
            if not target.exists():
                removed.append(leaf)
        except OSError:
            continue  # 잠금·권한 — 다음 기회에 재시도
    if bgutil_reprovisioned:
        old = base / _LEGACY_BGUTIL_DIRNAME
        try:
            if old.is_dir():
                shutil.rmtree(old, ignore_errors=True)
                if not old.exists():
                    removed.append(_LEGACY_BGUTIL_DIRNAME)
        except OSError:
            pass
    return removed


def emit_provisioning_event(stage, status, scope, msg, is_status=False,
                            is_error=False, component_id: str | None = None,
                            is_progress: bool = False,
                            to_tui: bool | None = None,
                            pct: int | None = None, speed: str = "",
                            nm: str = "", detail: str = "",
                            spans: tuple[tuple[str, str], ...] | None = None):
    """provisioning 발행 단일 출처 (R-9) — 4 `_emit`의 본체.

    executor superset이 정본이다 (pct 클램프·detail·visibility_of).
    committer 구계약(to_tui=is_status)은 호출부가 명시 전달해 보존한다.
    """
    evt = emit_component(stage, status, scope, msg, is_status=is_status,
                         is_error=is_error, spans=spans)
    evt.component_id = component_id
    evt.is_progress = is_progress
    if detail:
        evt.detail = detail
    if pct is not None:
        evt.pct = float(min(max(pct, 0), 100))
        evt.bar_frac = min(pct / 100.0, 1.0)
    if speed:
        evt.speed = speed
    if nm:
        evt.nm = nm
    if to_tui is None:
        # [v3.13.0] status 문자열 집합 대신 공통 판정 함수.
        to_tui = visibility_of(evt)
    raw_log.raw(
        "provisioning", evt, to_tui=to_tui, is_error=is_error,
        component_id=component_id, is_progress=is_progress,
    )


class Committer:
    """commit 단계만 담당 — manifest 저장 + overlay/PATH 갱신."""

    def __init__(self, base_dir: Path, log_func=None):
        self.base_dir = base_dir
        self.log = log_func
        self.manifest = ProvisionManifest.load(base_dir)
        # [ADR-016] .pylib 대신 yt-dlp/ 컴포넌트 폴더를 오버레이 루트로 사용한다.
        self.overlay_root = Path(config.yt_dlp_package_dir())

    def _emit(self, stage, status, scope, msg, is_status=False, is_error=False,
              component_id: str | None = None, is_progress: bool = False):
        """raw_log 버스 단일 경유 — 구계약(to_tui=is_status) 유지."""
        emit_provisioning_event(
            stage, status, scope, msg, is_status=is_status,
            is_error=is_error, component_id=component_id,
            is_progress=is_progress, to_tui=is_status)


    def commit(self, plans: list, results: list) -> None:
        """manifest 갱신 + 오버레이/환경변수 리로드."""
        now = time.time()

        for plan, result in zip(plans, results):
            if result.success:
                succeeded_at = time.time()
                trigger = getattr(plan, "trigger", "update")
                self.manifest.update_component(ComponentRecord(
                    name=plan.component,
                    version=plan.version,
                    source=plan.mirror_name,
                    mirror=plan.mirror_name,
                    install_path=plan.spec.install_rel_path,
                    verified_at=now,
                    verify_version=result.version or plan.version,
                    sha256=getattr(result, "sha256", "") or (plan.expected_sha256 or ""),
                    channel=getattr(plan, "channel", "stable"),
                    # [F12] 설치 직후 내용 기준점 — 없으면 빈 dict (구 레코드 호환).
                    file_sha256=dict(getattr(result, "file_sha256", None) or {}),
                    provenance=AcquisitionProvenance(
                        attempted_at=succeeded_at,
                        succeeded_at=succeeded_at,
                        trigger=trigger,
                        action="REPAIR" if trigger == "heal" else "PROVISION",
                        source=plan.mirror_name,
                        mirror=plan.mirror_name,
                        channel=getattr(plan, "channel", "stable"),
                        requested_version=plan.version,
                        installed_version=result.version or plan.version,
                        sha256=getattr(result, "sha256", "")
                        or (plan.expected_sha256 or ""),
                    ),
                ))

        self.manifest.last_full_update = now
        self.manifest.save(self.base_dir)

        # [F6] 레거시 잔재 정리 — manifest 저장 후 (장부 정합 우선).
        # bgutil 구 폴더는 이번 commit에서 새 위치 수급에 성공했을 때만.
        bgutil_ok = any(
            getattr(plan, "component", "") == "bgutil" and getattr(result, "success", False)
            for plan, result in zip(plans, results)
        )
        for leaf in purge_legacy_trash(self.base_dir, bgutil_reprovisioned=bgutil_ok):
            self._emit("DEPS", "OK", "DISK", f"purged legacy {leaf}")

        self._refresh_overlay()
        self._refresh_path()

        downloads_dir = self.base_dir / "downloads"
        if downloads_dir.exists():
            # [v3.13.0 P3-3] **자기 호출이 만든 것만** 지운다.
            #
            # [실측으로 발견한 결함 — 2026-09-29]
            # 종전엔 `rmtree(downloads/)`로 **디렉터리 전체**를 지웠다.
            # 그런데 `downloads/`는 공유 자원이다:
            #     UpdateWorker(500ms)  ensure_all → commit()  ← 여기서 지움
            #     POTManager(700ms)    _repair_broken_runtimes → ensure_ffmpeg()
            #                            └─ 이 경로가 downloads/ffmpeg에 다운로드 중
            # 두 타이머는 200ms 간격으로 시작하므로, heal이 받은 파일이
            # 추출되기 **전에** 지워졌다. 실제 실패:
            #     install failed: FileNotFoundError:
            #     /Users/jskim/.config/minint/downloads/ffmpeg
            # 그리고 25초 동안 아무것도 복구되지 않았다.
            #
            # [왜 이 버그가 안 드러났나] 정상 경로에서는 `ensure_ffmpeg()`가
            # `ffmpeg_exe()`를 찾으면 즉시 반환해 heal이 실행되지 않는다.
            # **정말로 손상된 사용자만** 만나는 버그이며, 테스트는 tmp
            # 디렉터리에서 한 경로만 실행하므로 재현하지 못했다.
            #
            # [이름이 아니라 경로로 판정한다]
            # 첫 시도는 `rmtree(downloads/<component>)`로 지웠는데
            # **작동하지 않았다** — executor가 만드는 건 디렉터리가 아니라
            # **파일**이고(실측: `dest = base_dir/"downloads"/component`),
            # `shutil.rmtree(파일)`은 조용히 실패한다(ignore_errors=True).
            # 즉 자기 파일을 못 지우는 문제가 남았다. 그래서 파일·디렉터리
            # 양쪽을 모두 처리한다.
            for plan in plans:
                comp_path = downloads_dir / plan.component
                if comp_path.is_dir():
                    shutil.rmtree(comp_path, ignore_errors=True)
                elif comp_path.is_file():
                    comp_path.unlink(missing_ok=True)
            # 빈 껍데기만 남으면 치운다 — "이 세션이 아무것도 안 남겼다"
            try:
                if downloads_dir.is_dir() and not any(downloads_dir.iterdir()):
                    downloads_dir.rmdir()
            except OSError:
                pass  # 비어 있지 않거나 동시 생성됨 — 남겨둔다

    def _refresh_overlay(self):
        """수급 직후 **자기 경로를** sys.path 선두에 다시 올린다.

        [ADR-018 — 계층 역참조 제거]
        종전엔 `ytdlp_inprocess.bootstrap()`을 불렀다. 그 함수는
        `yt_dlp_package_dir()`로 **같은 경로를 다시 계산**해서 sys.path에 넣는다.
        즉 수급 계층(committer)이 실행 계층(ytdlp_inprocess)을 아는 결합이
        생기고, 경로 진실이 두 곳에 놓였다 — 어느 하나가 바뀌면
        갱신만 옛 경로로 가는 조용한 실패가 된다(실측으로 한 번 겪었다).

        [해법 — 경로 진실은 이 클래스가 이미 갖고 있다]
        `self.overlay_root`는 `__init__`에서 `config.yt_dlp_package_dir()`로
        계산했다. 같은 계층의 값이므로 **자기 것을 쓴다.** 실행 계층을 몰라도
        경로는 정확하다.

        [왜 이 지점에서 갱신하는가 — 실측]
        앱이 이미 켜져 있으면 `sys.path`는 기동 시점의 값이다. 수급이 끝나
        새 whl이 풀렸더라도 **import 캐시가 그 옛 상태를 들고 있다.**
        그래서 갱신이 필요하다. 갱신 책임을 가진 자는 수급을 실행한
        이 클래스다 — 로더를 아는 것이 아니라 자기 결과를 반영하는 것이다.
        """
        try:
            import importlib
            import sys

            path = self.overlay_root
            if not path.is_dir():
                return
            key = str(path)
            if key in sys.path:
                sys.path.remove(key)
            sys.path.insert(0, key)
            # [F2] 플러그인 폴더도 같은 패턴으로 갱신한다 — config 단일 출처,
            # 실행 계층 호출 없음(위 오버레이와 같은 방식). 수급 직후 같은
            # 세션에서 분석해도 플러그인이 보인다. 존재할 때만 얹는다.
            with guard(Boundary.PERSISTENCE, "committer._refresh_overlay:264"):
                plugins = Path(config.ytdlp_plugins_dir())
                if plugins.is_dir():
                    pkey = str(plugins)
                    if pkey in sys.path:
                        sys.path.remove(pkey)
                    sys.path.insert(1, pkey)
            importlib.invalidate_caches()
            # [F-04] path 갱신만으로는 이미 로드된 모듈이 옛 산출물을 계속
            # 실행한다 — 같은 세션에서 갱신 결과가 반영되도록 캐시를 비운다.
            # [ADR-018 아님] 위 계약은 *경로 진실*의 중복 금지다. 여기서는
            # 경로를 묻지 않고 "캐시를 비우라"는 사실만 알린다.
            from minint.infra.ytdlp import inprocess as ytdlp_inprocess

            ytdlp_inprocess.reset_cache()
            self._emit(
                "DEPS", "OK", "PY", f"overlay refreshed: {key}",
                component_id="deps_PY", is_progress=False,
            )
        except Exception as e:  # noqa: BLE001 — 갱신 실패는 WARN 발행 (헬이 메운다)
            self._emit(
                "DEPS", "WARN", "PY", f"overlay refresh failed: {e}",
                component_id="deps_PY", is_progress=False,
            )

    def _refresh_path(self):
        """PATH에 검증된 binary 디렉토리 추가 (SSOT)."""
        try:
            for name, rec in self.manifest.components.items():
                if name in ("ffmpeg", "node"):
                    target_path = self.base_dir / rec.install_path
                    bin_dir = target_path.parent if target_path.suffix or target_path.name in ("ffmpeg", "node") else target_path

                    if bin_dir.is_dir():
                        path_env = os.environ.get("PATH", "")
                        parts = path_env.split(os.pathsep) if path_env else []
                        bin_str = str(bin_dir)
                        if bin_str not in parts:
                            os.environ["PATH"] = os.pathsep.join([bin_str] + parts)
        except Exception as e:  # noqa: BLE001 — PATH 갱신 실패는 WARN 발행
            self._emit(
                "DEPS", "WARN", "PATH", f"PATH refresh failed: {e}",
                component_id="deps_PATH", is_progress=False,
            )
