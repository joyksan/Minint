"""POTCoordinator ffmpeg 수급 경로 회귀 방지 테스트 (Task 5.2).

[ADR-020 / 가드레일 §3-37 준수]
- _POTWorker 실객체를 생성하고 _heal_missing()을 missing=["ffmpeg"] 상태로 실제 실행한다.
- inspect.getsource 매칭이나 자작 Mock View를 금지하고, 수급 계층 경계(bridge)만 교체한다.
- ensure_ffmpeg 삭제 후 신규 bridge.provision_component_sync 경로로 정상 회복되는지 검증한다.
"""
from minint.control.pot_coordinator import _POTWorker


def test_pot_worker_heal_missing_ffmpeg_success(monkeypatch):
    """_heal_missing() 실행 시 ffmpeg 수급 성공 케이스 검증."""
    worker = _POTWorker(mode="prewarm")
    worker.missing = ["ffmpeg"]

    notes = []
    worker._note = lambda ev, to_tui=False, is_err=False: notes.append((ev, to_tui, is_err))

    # bridge.provision_component_sync 모의
    from minint.infra.provisioning.executor import ProvisionResult
    fake_result = ProvisionResult(component="ffmpeg", success=True, version="7.0")
    
    from minint.infra.provisioning import bridge
    monkeypatch.setattr(bridge, "provision_component_sync", lambda comp, log_func=None: fake_result)

    worker._heal_missing()

    # 성공 시 emit_component("DEPS", "OK", "FFMP", "ffmpeg restored", component_id="ffmpeg") 발행 확인
    assert any(
        getattr(ev, "scope", "") == "FFMP" and getattr(ev, "status", "") == "OK"
        for ev, to_tui, is_err in notes
    ), f"ffmpeg 복구 성공 이벤트 미발행: {notes}"
    # 복구 성공은 슬롯만 닫는다 — TUI 줄 없음, F12 증거 유지
    restored = [
        ev for ev, _, _ in notes if getattr(ev, "msg", "") == "ffmpeg restored"
    ]
    assert restored, "restored 이벤트가 없다"
    assert all(getattr(ev, "close_slot", False) for ev in restored)


def test_pot_worker_heal_missing_ffmpeg_failure(monkeypatch):
    """_heal_missing() 실행 시 ffmpeg 수급 실패 케이스 검증 (FfmpegErr 코드 및 표준 에러)."""
    worker = _POTWorker(mode="prewarm")
    worker.missing = ["ffmpeg"]

    notes = []
    worker._note = lambda ev, to_tui=False, is_err=False: notes.append((ev, to_tui, is_err))

    # bridge 실패 모의
    from minint.infra.provisioning.executor import ProvisionResult
    fake_result = ProvisionResult(component="ffmpeg", success=False, error="network timeout")

    from minint.infra.provisioning import bridge
    monkeypatch.setattr(bridge, "provision_component_sync", lambda comp, log_func=None: fake_result)

    worker._heal_missing()

    # 실패 시 표준 에러 emit_error_standard("DEPS", "FFMP", ...) 발행 확인
    assert any(
        getattr(ev, "scope", "") == "FFMP" and is_err is True
        for ev, to_tui, is_err in notes
    ), f"ffmpeg 복구 실패 에러 이벤트 미발행: {notes}"
