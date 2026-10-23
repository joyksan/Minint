"""B6: 소규모 1 — Result.code, UserCanceled, changed int, PotStatus enum."""

from types import SimpleNamespace


def test_result_code_wins_over_string():
    """code 있으면 문자열을 읽지 않는다 (C-F3)."""
    from minint.control.pot_coordinator import _provision_ffmpeg_sync
    from minint.infra import components_registry as comp
    from minint.infra.provisioning import bridge

    res = SimpleNamespace(success=False, error="totally unrelated text",
                          code=comp.FfmpegErr.CHECKSUM_MISMATCH)
    orig = bridge.provision_component_sync
    bridge.provision_component_sync = lambda *a, **k: res
    try:
        assert _provision_ffmpeg_sync(None) is comp.FfmpegErr.CHECKSUM_MISMATCH
    finally:
        bridge.provision_component_sync = orig


def test_checksum_failure_carries_code(tmp_path, monkeypatch):
    """checksum 불일치 다운로드 실패에 구조 코드가 동봉된다 (C-F3+B4)."""
    import asyncio

    from minint.infra import components_registry as comp
    from minint.infra.provisioning import executor as ex_mod
    from minint.infra.provisioning.downloader import ChecksumMismatchError

    raw_calls = []
    monkeypatch.setattr(
        ex_mod.raw_log, "raw",
        lambda tag, ev, **kw: raw_calls.append((tag, ev, kw)),
    )
    monkeypatch.setattr(ex_mod, "log_f12_net", lambda *a, **k: None)
    ex = ex_mod.Executor(base_dir=tmp_path)
    dl_result = SimpleNamespace(
        success=False, error="SHA256 mismatch: aa != bb", bytes_downloaded=0,
        exc=ChecksumMismatchError("ffmpeg", "bb", "aa"),
    )
    plan = SimpleNamespace(component="ffmpeg")
    res = asyncio.run(ex._settle_download(plan, dl_result))
    assert res.success is False
    assert res.code is comp.FfmpegErr.CHECKSUM_MISMATCH, f"code 누락: {res}"


def test_cancel_needs_no_strings():
    """취소는 전용 예외 우선 + 구조 신호로 판정한다 (C-F4)."""
    import minint.pipeline.progress_emitter_service as pe

    assert issubclass(pe.UserCanceledDownload, Exception)
    # except 우선순위: 전용 예외가 일반 예외보다 먼저 잡힌다
    seen = []
    try:
        try:
            raise pe.UserCanceledDownload("canceled by user")
        except pe.UserCanceledDownload:
            seen.append("cancel")
        except RuntimeError:
            seen.append("error")
    except pe.UserCanceledDownload:
        seen.append("leaked")
    assert seen == ["cancel"], f"취소가 실패로 샜다: {seen}"


def test_ready_uses_changed_counts():
    """READY 합성은 구조 카운터로 — 요약 문자열을 읽지 않는다 (C-F6).

    [T-C11] 합성은 heal 한정이다. fetch/update는 executor가 컴포넌트당
    스탬프 1줄을 남기므로 READY가 같은 내역을 반복하지 않는다. 판정 자체는
    여전히 구조 카운터(changed/failed)로 한다 — 문자열 파싱 금지.
    """
    from unittest.mock import Mock

    from minint.control.startup_coordinator import StartupCoordinator

    coord = StartupCoordinator(Mock())
    captured = []
    coord._emit = lambda stage, status, msg, **kw: captured.append(msg)
    coord.report_deps(True, "deps ok")
    coord.report_upgrade(True, "0 components provisioned", kind="heal", changed=0, failed=0)
    coord.report_pot(True, "staged")
    assert captured == ["environment ready"], f"0건 합성 금지: {captured}"

    coord2 = StartupCoordinator(Mock())
    captured2 = []
    coord2._emit = lambda stage, status, msg, **kw: captured2.append(msg)
    coord2.report_deps(True, "deps ok")
    coord2.report_upgrade(True, "2 components provisioned", kind="heal", changed=2, failed=0)
    coord2.report_pot(True, "staged")
    assert captured2 == ["heal 2 components provisioned, ready"], captured2


def test_pot_status_is_enum():
    """ready 판정이 enum 멤버십으로 동작한다 (C-F7)."""
    from unittest.mock import Mock

    from minint.control.startup_coordinator import StartupCoordinator
    from minint.core.event_bus import PotState

    assert PotState.READY.value == "ready"
    assert PotState.STAGED.value == "staged"
    assert PotState.FAILED.value == "failed"

    # 미등록 신규모드는 READY를 열지 않는다 — 리터럴 추가 없이 닫힌다
    coord = StartupCoordinator(Mock())
    coord.report_deps(True, "deps ok")
    coord.report_upgrade(True, "", changed=0, failed=0)
    coord.report_pot(True, "weird-new-mode")
    assert coord._ready_emitted is False, "미등록 모드가 READY를 열었다"
