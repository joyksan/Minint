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

    def test_is_busy_has_no_side_effect(self, monkeypatch):
        """[행위] 순수 술어다 — 호출해도 로그가 남지 않는다."""
        from minint.foundation.diagnostics import raw_log_handler as raw_log

        seen = []
        monkeypatch.setattr(
            raw_log, "raw", lambda *a, **k: seen.append((a, k)))
        assert plock.is_busy() is False
        with plock.provisioning_lock():
            assert plock.is_busy() is True
        assert seen == [], f"is_busy()가 로그를 남긴다: {seen!r}"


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

    def _inside_lock_spy(self, monkeypatch):
        """resolve를 가로채 잠금 안 여부를 기록한다 — 계획 없음(무부작용)."""
        from minint.infra.provisioning.installer import ProvisioningManager

        inside = []

        async def spy(self, *a, **kw):
            inside.append(plock.is_busy())
            return [], []

        monkeypatch.setattr(ProvisioningManager, "resolve", spy)
        return inside

    def test_single_component_bridge_takes_the_lock(self, monkeypatch):
        """[행위] heal 경로도 잠금 안에서 판정한다 — UpdateWorker와 겹치지 않게."""
        from minint.infra.provisioning import bridge

        inside = self._inside_lock_spy(monkeypatch)
        res = bridge.provision_component_sync("node", log_func=lambda *a, **k: None)
        assert res is None, "계획 없음 — 앞선 호출이 복구했거나 이미 최신이다"
        assert inside == [True], (
            f"잠금 밖에서 판정했다: {inside} — 다운로드가 동시 실행될 수 있다"
        )

    def test_provision_all_sync_reaches_the_lock(self, monkeypatch):
        """[행위] 전체 수급은 잠금 있는 경로(ensure_all→resolve)를 거친다."""
        from minint.infra.provisioning import bridge

        inside = self._inside_lock_spy(monkeypatch)
        assert bridge.provision_all_sync(log_func=lambda *a, **k: None) == []
        assert inside and all(inside), (
            f"잠금 있는 경로를 거치지 않는다: {inside}"
        )

    def test_resolve_all_sync_takes_the_lock(self, monkeypatch):
        """[행위] 판정도 잠금을 탄다 — 앞선 수급과 동시에 판정하면 안 된다."""
        from minint.infra.provisioning import bridge

        inside = self._inside_lock_spy(monkeypatch)
        assert bridge.resolve_all_sync() == []
        assert inside == [True], (
            f"잠금 밖에서 판정했다: {inside} — 앞선 수급 결과를 반영 못 한다"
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


class TestTimeoutYieldsInsteadOfEntering:
    def test_waiter_does_not_enter_without_the_lock(self):
        """[F-06] 대기 상한을 넘기면 **진입하지 않는다**.

        종전엔 "그래도 진입한다"였다 — 잠금을 잡지 않은 채 임계 구역에
        들어가면 이 모듈이 막으려는 동시 쓰기(같은 `downloads/<comp>`를
        두 스레드가 덮어쓰기)가 그대로 재현된다. 상한을 넘긴 드문
        경우에만 나므로 가장 찾기 어려운 종류의 버그다.
        """
        release = threading.Event()
        entered = threading.Event()
        holder_entered = threading.Event()
        caught = []

        def holder():
            with plock.provisioning_lock():
                holder_entered.set()
                release.wait(timeout=3)

        def waiter():
            try:
                with plock.provisioning_lock(timeout=0.05):
                    entered.set()
            except plock.ProvisioningBusy as e:
                caught.append(str(e))

        t1 = threading.Thread(target=holder)
        t2 = threading.Thread(target=waiter)
        t1.start()
        holder_entered.wait(timeout=3)
        t2.start()
        t2.join(timeout=3)
        release.set()
        t1.join(timeout=5)

        assert not entered.is_set(), "잠금 없이 임계 구역에 진입했다"
        assert caught, "양보 신호(ProvisioningBusy)가 없다"

    def test_bridge_yields_instead_of_raising(self, monkeypatch):
        """브리지는 양보를 예외가 아니라 None(할 일 없음)으로 바꾼다."""
        from minint.infra.provisioning import bridge
        from minint.infra.provisioning import lock as _lock

        class _BusyLock:
            def acquire(self, timeout=None):
                return False

            def release(self):
                pass

            def locked(self):
                return True

        monkeypatch.setattr(_lock, "_LOCK", _BusyLock())
        assert bridge.provision_component_sync("node") is None
        assert bridge.provision_all_sync() == []
        assert bridge.resolve_all_sync() == []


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
