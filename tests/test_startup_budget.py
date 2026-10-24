"""기동 성능 예산 — P-3p(verify/reap) + 기동 임계경로 (v4.0.0 Phase 6).

[계약]
- 로컬 무결성 감사는 기동 경로에 있다 → 5ms 이내여야 한다.
  해시·실행 검증은 수급 직후 1회(Verifier)이고, 기동은 L0 존재 확인만 한다.
- bgutil 고아 reap은 **종료 경로에서만** — 기동 중에 돌면 매 기동마다
  프로세스 열거 비용을 내고, 멀티 인스턴스에서 남의 서버를 죽일 수 있다.
- 웜 스타트 예산 2.0s. 임계경로는 `max(로컬, PyPI, prewarm)`이지 합이 아니다.
  오프라인 조회 실패는 '판정 실패'가 아니라 '판정 불가'(unknown)다.
"""
from __future__ import annotations

import time

import pytest

from minint.infra import updater as updater_mod
from minint.workers.updater import UpdateWorker

VERIFY_BUDGET_MS = 5.0
WARM_BUDGET_S = 2.0
# 오프라인 최악 경로 전용 예산. 소켓 타임아웃(1.5s)이 지배항이라 분산이 작다 —
# 2.0s로 두면 join 상한과 같아져 "타임아웃이 늘었다"를 잡지 못한다.
# 실측 1.505~1.552s이므로 1.8s는 회귀만 잡는 폭이다.
OFFLINE_BUDGET_S = 1.8


@pytest.fixture
def quiet_bus(monkeypatch):
    """워커가 버스로 내보내는 신호가 다른 테스트의 구독자를 깨우지 않게 한다."""
    from minint.core import event_bus as bus_mod

    monkeypatch.setattr(bus_mod, "emit", lambda *a, **k: None)


class TestLocalAuditBudget:
    def test_verify_deps_integrity_is_under_5ms(self):
        # 워밍업 1회 — 첫 호출의 import·경로 해석 비용은 예산 밖이다.
        updater_mod.verify_deps_integrity()
        times = []
        for _ in range(10):
            t0 = time.perf_counter()
            updater_mod.verify_deps_integrity()
            times.append((time.perf_counter() - t0) * 1000)
        best = min(times)
        assert best < VERIFY_BUDGET_MS, (
            f"기동 로컬 감사가 {best:.1f}ms — 해시/실행 검증이 다시 들어왔는지 확인"
        )


class TestReapIsShutdownOnly:
    def test_startup_does_not_reap(self, monkeypatch, quiet_bus):
        """[§99] 호출 지점을 세지 않고 **실행**한다 — 기동은 reap을 부르지 않는다.

        기동 중 reap이 돌면 매 기동마다 프로세스 열거 비용을 내고, 멀티
        인스턴스에서 남의 서버를 죽인다. 종료 경로 쪽은 아래
        `test_shutdown_path_reaps`가 고정한다.
        """
        from minint.infra import pot_server_service
        from minint.ui.main_window import MainWindow

        calls = []
        monkeypatch.setattr(
            pot_server_service, "reap_bgutil_orphans",
            lambda *a, **k: calls.append(1) or True)
        monkeypatch.setattr(MainWindow, "_start_update_check", lambda self: None)

        win = MainWindow()
        try:
            assert calls == [], (
                "기동 경로에서 reap이 돌았다 — 매 기동마다 프로세스 열거 + "
                "멀티 인스턴스에서 남의 서버 kill 위험"
            )
        finally:
            win.deleteLater()

    def test_shutdown_path_reaps(self, monkeypatch):
        from types import SimpleNamespace

        from minint.infra import pot_server_service
        from minint.ui.main_window import MainWindow

        calls = []
        monkeypatch.setattr(
            pot_server_service, "reap_bgutil_orphans",
            lambda *a, **k: calls.append(1) or True)

        MainWindow._terminate_pot_server(SimpleNamespace(_pot_manager=None))
        assert len(calls) == 1


class TestStartupBudget:
    def test_warm_start_under_2s(self, monkeypatch, quiet_bus):
        """PyPI가 1.2s 걸려도 기동 검사는 2.0s 안에 끝난다.

        회귀 신호: 네트워크 조회가 두 번 돌거나(합 = 2.4s), 재시도가 붙으면
        예산을 넘는다. 로컬 감사는 실제로 돈다(수 ms).
        """
        def _slow(*_a, **_k):
            time.sleep(1.2)
            return "99.0.0"

        monkeypatch.setattr(updater_mod, "latest_version", _slow)
        worker = UpdateWorker()

        t0 = time.perf_counter()
        worker._do_check()
        elapsed = time.perf_counter() - t0

        assert elapsed < WARM_BUDGET_S, f"웜 스타트 {elapsed:.2f}s — 예산 {WARM_BUDGET_S}s"
        assert worker.unknown_updates == []

    def test_offline_is_unknown_not_failure(self, monkeypatch, quiet_bus):
        """조회 실패는 '판정 불가'다 — 예산 안에서 unknown으로 남고 잠그지 않는다."""
        monkeypatch.setattr(updater_mod, "latest_version", lambda *a, **k: None)
        worker = UpdateWorker()

        t0 = time.perf_counter()
        worker._do_check()
        elapsed = time.perf_counter() - t0

        assert elapsed < WARM_BUDGET_S
        assert worker.unknown_updates == ["ytdlp"], (
            "오프라인인데 unknown이 비었다 — '최신'으로 둔갑했다"
        )

    def test_offline_worst_case_is_measured_not_inferred(self, monkeypatch, quiet_bus):
        """[실측] 진짜 오프라인의 최악은 **소켓 타임아웃 1.5s**다.

        종전 근거는 "join 상한이 2.0s니까 예산 안"이라는 추론이었다. 실제로
        재보면 다르다 — 커널이 핸드셰이크만 받고 응답하지 않는 서버에 붙이면
        소켓 타임아웃이 먼저 물고, join 상한(2.0s)은 DNS 행 방어로만 남는다.

        실측(2026-10-24, 127.0.0.1 리스너 + accept 없음): 1,505~1,552ms.
        예산 2.0s 대비 여유 0.45s — 상한이 아니라 측정이 근거여야 한다.
        """
        import socket

        srv = socket.socket()
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)  # accept()하지 않는다 → 커널 백로그에 쌓이고 응답 없음
        host, port = srv.getsockname()
        monkeypatch.setattr(
            updater_mod, "_PYPI_API",
            f"http://{host}:{port}/pypi/{{pkg}}/json",
        )
        try:
            worker = UpdateWorker()
            t0 = time.perf_counter()
            worker._do_check()
            elapsed = time.perf_counter() - t0
        finally:
            srv.close()

        assert elapsed < OFFLINE_BUDGET_S, (
            f"오프라인 기동 {elapsed:.2f}s — 예산 {OFFLINE_BUDGET_S}s. "
            "타임아웃이 늘었거나 재시도가 붙었다"
        )
        assert worker.unknown_updates == ["ytdlp"], (
            "판정 불가를 '최신'으로 둔갑시켰다"
        )
        assert worker.stale_updates == [], (
            "근거 없는 stale — 오프라인은 판정 실패가 아니다"
        )
