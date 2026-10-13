"""프로비저닝 직렬화 계약 — downloads/ 경합이 구조적으로 불가능해야 한다 (P3-7).

[실측 재현 — 2026-09-29 F12 로그]
    UpdateWorker(500ms)  _do_upgrade        → ProvisioningManager().ensure_all()
    POTManager(700ms)    _repair_broken_... → ensure_node_runtime()

    [03:08:48] downloaded node -> …/downloads/node   ← UpdateWorker
    [03:08:48] downloaded node -> …/downloads/node   ← POTManager (중복)
    [03:08:55] provision complete: node (updated)     ← 1차 성공
    [03:09:06] extracting node (tar.gz) -> …/downloads/node
    [03:09:06] install failed: FileNotFoundError: …/downloads/node

같은 경로를 두 작업자가 썼다. `ProvisioningManager`는 호출마다 새로
만들어지고 `bridge._run_sync`는 ThreadPoolExecutor로 **다른 스레드**에서
돌리므로, 서로의 존재를 알 방법이 없었다.

[왜 committer 정리로 안 되는가 — 이 테스트가 고정한다]
P3-5에서 commit 정리를 "자기 호출이 만든 컴포넌트만"으로 좁혔지만,
두 호출이 **같은 컴포넌트**(node)를 다룬다면 여전히 겹친다.
같은 경로를 쓰는 두 작업자가 있으면 정리 규칙으로는 못 막는다.
"""
import ast
import threading
import time
from pathlib import Path

import pytest

from minint.infra.provisioning import lock as plock

_REPO = Path(__file__).resolve().parent.parent


class TestLockIsProcessWide:
    def test_is_busy_is_false_when_idle(self):
        assert plock.is_busy() is False

    def test_is_busy_is_true_inside_the_lock(self):
        with plock.provisioning_lock():
            assert plock.is_busy() is True
        assert plock.is_busy() is False

    def test_is_busy_has_no_side_effect(self):
        """술어가 로그를 남기면 호출자가 재시도 횟수를 예측할 수 없다."""
        tree = ast.parse(Path(plock.__file__).read_text(encoding="utf-8"))
        for fn in tree.body:
            if isinstance(fn, ast.FunctionDef) and fn.name == "is_busy":
                called = [
                    n.func.id
                    for n in ast.walk(fn)
                    if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                ]
                assert "raw" not in called, "is_busy()가 로그를 남긴다 — 순수 술어야 한다"
                return
        raise AssertionError("is_busy를 찾지 못했다")


class TestMutualExclusion:
    def test_second_caller_waits(self):
        """두 번째 호출자는 진입하지 않고 대기한다."""
        order = []
        started = threading.Event()
        release = threading.Event()

        def first():
            with plock.provisioning_lock():
                order.append("first-in")
                started.set()
                release.wait(timeout=3)
                order.append("first-out")

        def second():
            started.wait(timeout=3)
            with plock.provisioning_lock():
                order.append("second-in")

        t1 = threading.Thread(target=first)
        t2 = threading.Thread(target=second)
        t1.start()
        t2.start()
        time.sleep(0.01)
        release.set()
        t1.join(timeout=5)
        t2.join(timeout=5)

        assert order == ["first-in", "first-out", "second-in"], (
            f"배타성이 깨졌다: {order}"
        )

    def test_four_threads_never_overlap(self):
        """네 스레드가 같은 구간에 동시에 있지 않는다."""
        overlaps = []
        active = {"n": 0}
        guard = threading.Lock()

        def worker():
            with plock.provisioning_lock():
                with guard:
                    active["n"] += 1
                    if active["n"] > 1:
                        overlaps.append(active["n"])
                time.sleep(0.005)
                with guard:
                    active["n"] -= 1

        threads = [threading.Thread(target=worker) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=5)

        assert overlaps == [], f"배타성이 깨져 동시 진입 구간이 감지되었다: {overlaps}"
        assert active["n"] == 0, f"모든 스레드가 안전하게 종료되지 않았다: {active['n']}"


class TestEveryEntryPointIsLocked:
    """[핵심] 수급 진입점 **여러 곳 모두** 잠근다 — 하나만 잠그면 겹친다."""

    def test_ensure_all_takes_the_lock(self):
        import inspect

        from minint.infra.provisioning.installer import ProvisioningManager

        src = inspect.getsource(ProvisioningManager.ensure_all)
        assert "provisioning_lock" in src, (
            "ensure_all이 잠금을 타지 않는다 — UpdateWorker 경로가 그대로 돌다"
        )

    def test_single_component_bridge_takes_the_lock(self):
        import inspect

        from minint.infra.provisioning import bridge

        src = inspect.getsource(bridge.provision_component_sync)
        assert "provisioning_lock" in src, (
            "provision_component_sync가 잠금을 타지 않는다 — heal 경로가 "
            "UpdateWorker와 겹친다 (실측 재현됨)"
        )

    def test_provision_all_sync_reaches_the_lock(self):
        """[실측으로 정정한 단언]

        첫 시도는 `provision_all_sync`가 `provisioning_lock`를 **직접**
        가져야 한다고 요구했다. 그런데 이 함수는 `ensure_all()`을 호출하고,
        그 안에 잠금이 있다 — 즉 **간접적으로 보호된다.** 잠금을 직접
        요구하면 올바른 코드도 실패한다.
        """
        import inspect

        from minint.infra.provisioning import bridge

        src = inspect.getsource(bridge.provision_all_sync)
        assert "ensure_all" in src, (
            "provision_all_sync가 잠금 있는 경로(ensure_all)를 거치지 않는다"
        )

    def test_resolve_all_sync_takes_the_lock(self):
        """[실제 구멍] `resolve_all_sync`는 잠금을 탄다.

        `ensure_all`을 거치지 않고 `mgr.resolve()`를 직접 호출한다.
        resolve는 "무엇이 필요한가"만 판정하지만 `ProvisioningManifest.save`
        경로와 겹칠 수 있고, 가장 중요한 것은 **앞선 수급이 끝나길
        기다리지 않고** 같은 시점에 판정한다는 점이다. 대기한 뒤 판정해야
        앞선 호출의 결과를 반영한다.
        """
        import inspect

        from minint.infra.provisioning import bridge

        src = inspect.getsource(bridge.resolve_all_sync)
        assert "provisioning_lock" in src, (
            "resolve_all_sync가 잠금을 타지 않는다 — 앞선 수급과 "
            "동시에 판정한다"
        )

    def test_resolve_runs_inside_the_lock(self):
        """[재현을 대체하는 결정적 검증]

        실제 네트워크 호출로 경합을 **재현**하려 하면 타이밍에 의존해
        형편없다. 대신 잠금이 없으면 무조건 실패하는 불변식을 본다:
        `resolve()`가 반드시 잠금 안에서 실행되어야 한다. resolve가
        잠금 밖이면 다운로드가 동시 실행될 수 있다.

        [실측으로 고친 함정 2개]
        ① `ProvisioningManager.resolve`를 monkeypatch 했는데 호출이 안 잡혔다.
           `ensure_all`이 `self.resolve(...)`로 부르는데 spy를 **인스턴스
           속성**으로 붙여서 아무도 안 봤다. **클래스**에 붙여야 상속된다.
        ② `ProvisioningManager(base_dir=…)`로 instantiation했는데
           `__init__`이 그런 인자를 받지 않는다 — TypeError가 나고
           `resolve`까지 도달하지 않아 spy가 조용히 빈 배열을 남겼다.
           생성자 인자를 잘못 넣으면 **테스트가 조용히 통과할 수 있다.**
        """
        import asyncio

        from minint.infra.provisioning.installer import ProvisioningManager

        inside = []
        real_resolve = ProvisioningManager.resolve

        async def spy(self, *a, **kw):
            inside.append(plock.is_busy())
            return await real_resolve(self, *a, **kw)

        ProvisioningManager.resolve = spy
        try:
            try:
                # 인자 없이 생성한다 — __init__(log_func=None)만 받는다
                asyncio.run(ProvisioningManager().ensure_all(stale_only=True))
            except TypeError:
                pytest.fail(
                    "ensure_all이 resolve에 도달하지 못했다 — "
                    "생성자 계약이 바뀌었는지 확인"
                )
            except Exception:  # noqa: BLE001, S110 — 네트워크 실패는 대상이 아니다 — 잠금 진입 여부만 본다
                pass
        finally:
            ProvisioningManager.resolve = real_resolve

        assert inside, "resolve가 호출되지 않았다 (spy가 걸리지 않았다)"
        assert all(inside), (
            f"잠금 밖에서 resolve가 실행됐다: {inside} — "
            "다운로드가 동시 실행될 수 있다"
        )


class TestTimeoutDoesNotBlockForever:
    def test_waiter_enters_after_timeout(self):
        """대기 상한을 넘어도 진입한다 — 프로비저닝을 멈추지 않는다.

        [배치의 이유] 잠금을 못 잡고 **포기**하면 의존성 미설치 상태로
        기동한다. 그건 "느린 다운로드"보다 훨씬 나쁜 상태다. 그래서
        경고만 남기고 진행한다.
        """
        release = threading.Event()
        entered = threading.Event()
        holder_entered = threading.Event()

        def holder():
            with plock.provisioning_lock():
                holder_entered.set()
                release.wait(timeout=3)

        def waiter():
            with plock.provisioning_lock(timeout=0.05):
                entered.set()

        t1 = threading.Thread(target=holder)
        t2 = threading.Thread(target=waiter)
        t1.start()
        holder_entered.wait(timeout=3)
        t2.start()
        t2.join(timeout=3)
        release.set()
        t1.join(timeout=5)

        assert entered.is_set(), "대기 상한 후에도 진입해야 한다"


def test_settle_rejects_hashless_binary():
    """[S-3] 해시 없는 BINARY는 추출 전 실패 — SERVER만 예외."""
    import asyncio
    from types import SimpleNamespace

    from minint.infra.provisioning import executor as _ex
    from minint.infra.provisioning.resolver import ComponentType

    ex = _ex.Executor.__new__(_ex.Executor)
    ex._emit = lambda *a, **k: None
    ex._active_progress = {}
    plan = SimpleNamespace(
        component="ffmpeg", expected_sha256=None,
        spec=SimpleNamespace(type=ComponentType.BINARY))
    dl = SimpleNamespace(success=True, error=None, exc=None,
                         bytes_downloaded=10, task=SimpleNamespace(dest="/tmp/x"))
    res = asyncio.run(ex._settle_download(plan, dl))
    assert res.success is False
    assert "sha256" in (res.error or "")
