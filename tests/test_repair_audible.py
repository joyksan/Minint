"""D3: repair 재수급 개시/마감 F12 추적."""

from types import SimpleNamespace
from unittest.mock import MagicMock


def _worker(monkeypatch):
    import minint.workers.analyzer as az

    # [왜 __new__를 버렸나] 초기화를 건너뛰면 shiboken 베이스가 없어
    # `heal_started.emit()`(수리 개시 신호)이 "Signal source has been deleted"로
    # 죽는다. 수리 경로가 신호를 얻게 된 뒤 대역이 낡았다 — 정식 생성자로.
    w = az.AnalyzeWorker("https://youtu.be/abcDEFghijk", {}, deep=False)
    calls = []
    monkeypatch.setattr(
        "minint.foundation.diagnostics.raw_log_handler.log_f12_net",
        lambda *a, **k: calls.append((a, k)),
    )
    return w, calls


def test_repair_logs_begin_and_retry(monkeypatch):
    """heal 개시 1줄 + 재추출 마감 1줄."""
    w, calls = _worker(monkeypatch)
    w._extract_youtube = MagicMock(side_effect=[ValueError("dep gone"), {"ok": True}])
    w._dependency_orchestrator = SimpleNamespace(
        handle_runtime_fault=lambda fault, rep: True,
    )
    import minint.workers.analyzer as az
    monkeypatch.setattr(
        az, "RuntimeFaultInterceptor",
        lambda fn: SimpleNamespace(intercept=lambda e: True),
    )
    out = w._extract_with_repair(w.target_url)
    assert out == {"ok": True}
    texts = [str(a[0][0]) for a in calls]
    assert any("heal before retry" in t for t in texts), f"개시 누락: {texts}"
    assert any("retrying extraction" in t for t in texts), f"마감 누락: {texts}"


def test_no_repair_no_retry_log(monkeypatch):
    """1회 성공이면 무음 (불필요 로그 없음)."""
    w, calls = _worker(monkeypatch)
    w._extract_youtube = MagicMock(return_value={"ok": True})
    out = w._extract_with_repair(w.target_url)
    assert out == {"ok": True}
    assert calls == [], f"불필요 로그: {calls}"
