"""Sync Bridge - 비동기 ProvisioningManager를 동기 컨텍스트에서 호출.

기존 동기 함수(components.ensure_ffmpeg, node_provider.ensure_node_runtime 등)가
ProvisioningManager(async)를 직접 호출할 수 있게 하는 어댑터.

로그 버스 정책: 모든 동작은 raw_log -> LogEvent 단일 경로.

[v3.11.0] 이벤트 루프 재사용: asyncio.run() 대신 기존 루프가 있으면 재사용,
없으면 새로 생성. 중첩 호출 시 안전하게 동작. 생성한 루프는 사용 후 close로 정리.
"""
import asyncio

from minint.infra.provisioning.installer import ProvisioningManager, ProvisionResult


def _run_sync(coro) -> object:
    """코루틴을 동기적으로 실행하며 루프 생명주기 관리.

    - 실행 중인 루프가 있으면 ThreadPoolExecutor를 통해 격리된 스레드에서 asyncio.run 실행
    - 없으면 asyncio.run으로 안전하게 단독 실행
    """
    try:
        running_loop = asyncio.get_running_loop()
    except RuntimeError:
        running_loop = None

    if running_loop and running_loop.is_running():
        import concurrent.futures
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            return pool.submit(asyncio.run, coro).result()
    else:
        return asyncio.run(coro)


async def _provision_one(component, log_func, channel, force):
    # [v3.13.0 P3-7] 단일 컴포넌트 heal도 같은 전역 잠금을 탄다.
    # `ensure_all`(UpdateWorker)과 경합하지 않으려면 **여기도** 잠가야
    # 한다 — 하나만 잠그면 다른 쪽이 그대로 겹친다.
    from minint.infra.provisioning.lock import (
        ProvisioningBusy,
        provisioning_lock,
    )

    try:
        with provisioning_lock():
            mgr = ProvisioningManager(log_func=log_func)
            plans, unresolved = await mgr.resolve(stale_only=not force, channel=channel)
            target = [p for p in plans if p.component == component]
            if not target:
                if component in unresolved:
                    # 미해석을 "이미 최신"으로 오인하면 heal이 조용히 성공한다.
                    return ProvisionResult(
                        component=component, success=False, error="no mirror resolved")
                return None  # 이미 최신 — 앞선 호출이 복구했을 수 있음
            results = await mgr.provision(target)
            await mgr.commit(target, results)
            return results[0] if results else None
    except ProvisioningBusy:
        # 다른 주체가 수급 중 — 이 호출은 양보한다(None = "할 일 없음").
        # 잠금 없이 진입하면 동시 쓰기가 재현되므로 그 선택지는 없다.
        return None


def provision_component_sync(
    component: str,
    log_func=None,
    channel: str = "stable",
    force: bool = False,
) -> ProvisionResult | None:
    """단일 구성요소 동기 수급 - 기존 동기 코드에서 호출.

    Args:
        component: 구성요소명 (yt-dlp, ffmpeg, node, bgutil)
        log_func: 로그 콜백 (LogEvent 수신)
        channel: stable / nightly
        force: 이미 최신이어도 강제 재수급

    Returns:
        ProvisionResult (성공/실패) 또는 None (수급 대상 없음 = 이미 최신)
    """
    return _run_sync(_provision_one(component, log_func, channel, force))


def provision_all_sync(
    log_func=None,
    channel: str = "stable",
    stale_only: bool = True,
) -> list[ProvisionResult]:
    """전체 구성요소 동기 수급 — 잠금을 못 잡으면 빈 목록(양보)."""
    from minint.infra.provisioning.lock import ProvisioningBusy

    async def _run():
        mgr = ProvisioningManager(log_func=log_func)
        return await mgr.ensure_all(stale_only=stale_only, channel=channel)

    try:
        return _run_sync(_run())
    except ProvisioningBusy:
        return []


def repair_runtime_fault(fault) -> bool:
    """런타임 결함 1건을 수급으로 복구 — heal·재시도 경로가 공유하는 단일 정책.

    component가 지정되면 그 하나만, 아니면 stale 전체를 다시 받는다.
    `log_func=None`은 의도적이다: 수급 자체는 조용하고, 개시·마감 추적은
    호출부가 F12에 남긴다.
    """
    if fault.component:
        result = provision_component_sync(fault.component, log_func=None, force=True)
        return result is None or bool(getattr(result, "success", False))
    results = provision_all_sync(log_func=None, stale_only=True)
    return bool(results) and all(
        bool(getattr(result, "success", False)) for result in results
    )


def resolve_all_sync(
    channel: str = "stable",
    stale_only: bool = False,
) -> list:
    """전체 구성요소 플랜 조회 (다운로드 없이) — 잠금을 못 잡으면 빈 목록."""
    # [v3.13.0 P3-7] 판정도 직렬화한다 — 앞선 수급이 끝나기 전에
    # 판정하면 그 결과(manifest 갱신)를 반영 못 한다.
    from minint.infra.provisioning.lock import (
        ProvisioningBusy,
        provisioning_lock,
    )

    async def _run():
        with provisioning_lock():
            mgr = ProvisioningManager()
            plans, _unresolved = await mgr.resolve(stale_only=stale_only, channel=channel)
            return plans

    try:
        return _run_sync(_run())
    except ProvisioningBusy:
        return []
