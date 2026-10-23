"""ProvisioningManager — 외부 라이브러리 수급/검증/커밋 단일 오케스트레이터.

로그 버스 정책 (HANDOVER §5-21):
- 모든 앱 동작은 raw_log.raw() → LogEvent 단일 경로
- Qt 시그널은 결과/제어/브리지에만 사용 (log_full/log_concise 시그널 금지)
- 발행자가 라벨과 to_tui 결정
- history ⊇ full ⊇ TUI (큐 2048, 버퍼 4096 유한)

리팩토링(v3.11.0): Planner/Executor/Committer로 책임 분리
- Planner: resolve 단계 (최신 버전/URL/sha256 조회 → 플랜 생성)
- Executor: provision 단계 (다운로드 → 추출/설치 → 검증)
- Committer: commit 단계 (manifest 저장 + overlay/PATH 갱신)
"""
from pathlib import Path

from minint.foundation import config
from minint.infra.provisioning.committer import Committer
from minint.infra.provisioning.executor import Executor, ProvisionResult
from minint.infra.provisioning.planner import Planner, ProvisionPlan


class ProvisioningManager:
    """단일 파사드 — Planner/Executor/Committer를 조합하여 resolve → download → verify → commit 수행."""

    def __init__(self, log_func=None):
        self.base_dir = Path(config.writable_base())
        self.log = log_func
        self.planner = Planner(self.base_dir, log_func)
        self.executor = Executor(self.base_dir, log_func)
        self.committer = Committer(self.base_dir, log_func)

    async def resolve(self, stale_only: bool = False, channel: str = "stable") -> tuple[list[ProvisionPlan], list[str]]:
        """모든 구성요소에 대해 최신 버전 확인 + 플랜 생성 (Planner 위임).

        `(plans, unresolved)` — 미해석 컴포넌트를 플랜 0건과 구분한다.
        """
        return await self.planner.resolve(stale_only=stale_only, channel=channel)

    async def provision(self, plans: list[ProvisionPlan]) -> list[ProvisionResult]:
        """플랜 실행: 다운로드 → 추출/설치 → 검증 (Executor 위임)."""
        return await self.executor.provision(plans)

    async def commit(self, plans: list[ProvisionPlan], results: list[ProvisionResult]) -> None:
        """manifest 갱신 + 오버레이/환경변수 리로드 (Committer 위임)."""
        self.committer.commit(plans, results)

    async def ensure_all(self, stale_only: bool = True, channel: str = "stable") -> list[ProvisionResult]:
        """전체 프로비저닝: resolve → download → verify → commit.

        [v3.13.0 P3-7] **프로세스 전역 직렬화.** 같은 컴포넌트를
        `UpdateWorker`와 `POTManager` heal이 서로 다른 스레드에서 동시에
        수급했고, 서로의 존재를 몰라 `downloads/<component>`를 덮어썼다
        (실측: `install failed: FileNotFoundError: …/downloads/node`).
        잠그는 지점이 **두 곳**이어야 한다:
          ① 여기 — 전체 수급(`UpdateWorker` 경로)
          ② `bridge.provision_component_sync` — 단일 컴포넌트 heal
             (`ensure_ffmpeg`/`ensure_node_runtime` 경로)
        대기한 쪽은 `resolve()`를 **잠금이 잡힌 뒤에** 다시 보므로,
        앞선 호출이 복구했다면 중복 다운로드 없이 스킵된다.
        """
        from minint.infra.provisioning.lock import provisioning_lock

        with provisioning_lock():
            return await self._ensure_all_locked(stale_only=stale_only, channel=channel)

    async def _on_progress(self, component: str, downloaded: int, total: int, speed_bps: float = 0.0, eta_sec: float = 0.0):
        """Executor의 진행률 콜백 위임 — 테스트/브리지 호환용."""
        self.executor._on_progress(component, downloaded, total, speed_bps, eta_sec)

    async def _ensure_all_locked(self, stale_only: bool = True, channel: str = "stable") -> list[ProvisionResult]:
        """잠금 구간 내부 — `ensure_all`의 실제 구현.

        [판정 불가 ≠ 할 일 없음] 미해석 컴포넌트는 **실패 결과**로 환산해
        돌려준다. 종전엔 플랜 0건으로 뭉개 "all components up-to-date"를
        발행했고, 호출부는 빈 결과를 성공으로 읽어 `deps_error_msg`를 지운 뒤
        아무것도 설치하지 않고 READY를 열었다.
        """
        plans, unresolved = await self.resolve(stale_only=stale_only, channel=channel)

        if not plans and not unresolved:
            self._emit(
                "DEPS", "SKIP", "DEPS", "all components up-to-date",
                component_id="deps_SUMMARY", is_progress=False,
            )
            return []

        results: list[ProvisionResult] = []
        if plans:
            update_comps = [p.component for p in plans if p.is_update]
            install_comps = [p.component for p in plans if not p.is_update]
            if update_comps and install_comps:
                action_summary = f"updating {', '.join(update_comps)}, installing {', '.join(install_comps)}"
            elif update_comps:
                action_summary = f"updating {', '.join(update_comps)}"
            else:
                action_summary = f"installing {', '.join(install_comps)}"

            self._emit(
                "DEPS", "RUN", "DEPS", f"provisioning {len(plans)} components ({action_summary})",
                component_id="deps_SUMMARY", is_progress=False,
            )

            results = await self.provision(plans)
            await self.commit(plans, results)

        if unresolved:
            results += [
                ProvisionResult(component=name, success=False, error="no mirror resolved")
                for name in unresolved
            ]

        ok_count = sum(1 for r in results if r.success)
        fail_count = len(results) - ok_count
        if fail_count == 0:
            self._emit(
                "DEPS", "DONE", "DEPS", f"provisioned {ok_count} components ready",
                component_id="deps_SUMMARY", is_progress=False,
            )
        else:
            fail_names = [r.component for r in results if not r.success]
            self._emit(
                "DEPS", "FAIL", "MAIN",
                f"deps fail ({', '.join(fail_names)}) (check logs, press ENTER to retry)",
                component_id="deps_SUMMARY", is_progress=False, is_error=True,
            )

        return results

    def _emit(self, stage, status, scope, msg, is_status=False, is_error=False,
              component_id: str | None = None, is_progress: bool = False, to_tui: bool | None = None):
        """raw_log 버스 단일 경유 — 본체는 committer.emit_provisioning_event."""
        from minint.infra.provisioning.committer import emit_provisioning_event

        emit_provisioning_event(
            stage, status, scope, msg, is_status=is_status,
            is_error=is_error, component_id=component_id,
            is_progress=is_progress, to_tui=to_tui)
