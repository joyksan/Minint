"""프로비저닝 단일 진입 — 동시 호출을 직렬화한다 (P3-7).

[근본 — 실측 재현 2026-09-29]
동일 컴포넌트를 **서로 다른 스레드의 두 경로가 동시에** 수급했다:

    UpdateWorker(500ms)  _do_upgrade → ProvisioningManager().ensure_all()
                                     └─ downloads/node 에 다운로드 중
    POTManager(700ms)    _repair_broken_runtimes → ensure_node_runtime()
                                          └─ downloads/node 에 다운로드 중

    [03:08:48] downloaded node -> downloads/node (47.6 MB)   ← UpdateWorker
    [03:08:48] downloaded node -> downloads/node (47.6 MB)   ← POTManager (중복)
    [03:08:55] provision complete: node (updated)              ← 1차 성공
    [03:09:06] extracting node (tar.gz) -> …/downloads/node   ← 2차
    [03:09:06] install failed: FileNotFoundError: …/downloads/node

같은 파일 경로를 두 작업자가 쓰는데 **잠금이 없다.** `ProvisioningManager`는
호출마다 새로 만들어지고, `bridge._run_sync`는 ThreadPoolExecutor로 다른
스레드에서 돌리므로 서로의 존재를 몰라在同一 파일을 덮어쓴다.

[왜 committer 정리로 안 되는가]
P3-5에서 `Committer.commit()`을 "자기 호출이 만든 컴포넌트만 정리"로
좁혔지만, 두 호출이 **같은 컴포넌트(node)** 를 다룬다면 여전히 겹친다.
같은 경로를 쓰는 두 작업자가 있으면 정리 규칙으로는 해결되지 않는다.

[해법 — 동시 호출 직렬화]
프로비저닝은 한 번에 한 경로만 돌게 한다. 두 번째 호출자는 **큐에서
기다렸다가** 판정한다. 기다리는 동안 첫 번째가 컴포넌트를 복구하면
두 번째는 `resolve()`에서 이미 신선함(또는 `stale_only`면 건너뜀)을 보고
**중복 다운로드 자체를 하지 않는다.** 경합이 창(window)이 아니라
순서 문제로 바뀐다.

[배타성의 범위]
프로세스 전역 단일 잠금이다. 앱이 하나이므로 충분하고, 컴포넌트별
세분화는 하지 않는다 — 두 호출자가 같은 컴포넌트를 다룰 수 있으므로
컴포넌트 단위 잠금은 경합을 막지 못한다.
"""
import threading
import time
from contextlib import contextmanager

# 프로시저 전역 수급 직렬화 잠금.
# [왜 RLock이 아니라 Lock인가] 재진입이 필요 없다. 같은 스레드가 두 번
# 잠그는 경로는 설계상 존재하지 않아야 한다(그것 자체가 버그다).
# 재진입을 허용하면 자기 작업을 "다른 작업자의 것"으로 착각해 기다린다.
_LOCK = threading.Lock()

# 대기 허용 상한 — 무한 대기 금지.
# [값 근거] 최대 컴포넌트가 4개이고 node 47.6MB가 최대다. 순차 수급
# 시 합성 대역폭(실측 25~45 MB/s)에서 4개 전체는 10초 안쪽이므로
# 120초는 "무한 대기"를 "느린 다운로드"로 오판하지 않는 상한이다.
# 초과하면 **양보한다**(예외) — 잠금 없이 진입하지 않는다.
MAX_WAIT_SEC = 120.0


class ProvisioningBusy(RuntimeError):
    """다른 스레드가 수급 중이고 대기 상한을 넘겼다.

    [F-06] 종전엔 이 상황에서 "그래도 진입"했다. 잠금을 잡지 않은 채
    임계 구역에 들어가면 이 모듈이 존재하는 이유(동시 쓰기 차단)가
    사라진다 — 상한을 넘긴 드문 경우에만 재현되는, 가장 찾기 어려운
    종류의 버그다. 이제 호출부가 **양보**를 결정한다.
    """


@contextmanager
def provisioning_lock(timeout: float = MAX_WAIT_SEC):
    """프로비저닝 전역 배타 구간.

    Args:
        timeout: 최대 대기 초.

    Yields:
        대기한 초. 0이면 경합이 없었다.

    Raises:
        ProvisioningBusy: 상한 안에 잠금을 얻지 못했다. **임계 구역에
            진입하지 않는다** — 호출부는 이 호출을 "양보"로 처리하고,
            실제 수급은 잠금을 쥔 쪽의 결과를 기다린다.
    """
    start = time.monotonic()
    acquired = _LOCK.acquire(timeout=timeout)
    waited = time.monotonic() - start
    if not acquired:
        from minint.foundation.diagnostics import raw_log_handler as raw_log
        from minint.foundation.diagnostics.log_event import LogEvent

        raw_log.raw(
            "DEPS",
            LogEvent(
                stage="DEPS",
                status="WARN",
                scope="LOCK",
                msg=f"provisioning lock wait exceeded {timeout:.0f}s — yielding",
                is_error=True,
                audit_only=True,
            ),
        )
        raise ProvisioningBusy(
            f"provisioning lock not acquired within {timeout:.0f}s"
        )
    if waited > 0.5:
        from minint.foundation.diagnostics import raw_log_handler as raw_log
        from minint.foundation.diagnostics.log_event import LogEvent

        raw_log.raw(
            "DEPS",
            LogEvent(
                stage="DEPS",
                status="WAIT",
                scope="LOCK",
                msg=f"provisioning lock contention waited {waited:.1f}s",
                audit_only=True,
            ),
        )
    try:
        yield waited
    finally:
        _LOCK.release()


def is_busy() -> bool:
    """다른 스레드가 프로비저닝 중인가.

    **순수 술어다** — 로그를 남기지 않는다. 이름을 `is_*`로 지으면서
    부작용을 넣으면 호출자가 "재시도하면 로그가 쌓인다"를 못 예측한다.
    로그가 필요하면 호출부가 낸다.
    """
    return _LOCK.locked()
