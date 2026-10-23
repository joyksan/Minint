import errno
from pathlib import Path

from minint.foundation import config
from minint.infra import updater
from minint.infra.provisioning.auditor import ComponentHealth, HealthAuditor
from minint.infra.provisioning.manifest import ComponentRecord, ProvisionManifest
from minint.infra.provisioning.orchestrator import (
    DependencyOrchestrator,
    LifecycleState,
)
from minint.infra.provisioning.state_resolver import StartupStateResolver
from minint.infra.provisioning.verdict import State
from minint.pipeline.fault_interceptor import RuntimeFaultInterceptor


def _manifest(base: Path, install_path: str = "bin/ffmpeg") -> None:
    manifest = ProvisionManifest()
    manifest.update_component(
        ComponentRecord(
            name="ffmpeg",
            version="9.0.2",
            source="github",
            mirror="github",
            install_path=install_path,
            verified_at=1.0,
            verify_version="9.0.2",
        )
    )
    manifest.save(base)


def test_blocking_summary_is_recovery_warn_not_hard_fail(monkeypatch):
    """[PLAN-20261005-DEPS-13 Task 3.1] Gate.BLOCK TUI 요약은 복구중 WARN.

    LOGGING_POLICY §2 FAIL 차단어 예외 — 이 줄은 "장애"가 아니라
    heal이 복구하는 "복구중"이다. 게이트 차단 사실은 blocking=True
    플래그가 싣는다. F12 원문·상세행은 그대로 보존된다.
    """
    from minint.foundation.diagnostics import raw_log_handler as raw_log
    from minint.workers.updater import UpdateWorker

    captured = []

    def fake_raw(channel, event, **kwargs):
        captured.append((event, kwargs))

    monkeypatch.setattr(raw_log, "raw", fake_raw)
    monkeypatch.setattr(
        "minint.infra.updater.check_deps",
        lambda **kwargs: [
            ("ytdlp", "FAIL", "incomplete install: yt_dlp/extractor",
             __import__("minint.infra.provisioning.verdict", fromlist=["Gate"]).Gate.BLOCK,
             ""),
        ],
    )
    monkeypatch.setattr(
        "minint.infra.updater.is_first_run", lambda: False
    )

    from PySide6.QtCore import QCoreApplication

    app = QCoreApplication.instance() or QCoreApplication([])  # noqa: F841 — Qt Signal 발행에 필요
    worker = UpdateWorker(parent=None, upgrade=False, check_updates=False)
    worker.env_summary = ""
    worker._cancelled = False
    worker._do_check()

    tui_events = [ev for ev, kw in captured if kw.get("to_tui") is True]
    assert tui_events, "TUI 요약 1줄이 발행되어야 한다"
    summary = tui_events[-1]
    assert summary.stage == "DEPS"
    assert summary.status == "WARN", f"복구중은 WARN이어야 한다: {summary.status!r}"
    assert summary.scope == "SETUP"
    assert "ytdlp" in summary.msg
    # [정정] 색상 계약: blocking 플래그는 빨강 렌더. degraded가 주황.
    assert getattr(summary, "degraded", False) is True
    assert not getattr(summary, "blocking", False)


def test_orchestrator_repair_lifecycle_is_f12_only(monkeypatch):
    """[PLAN-20261005-DEPS-13 Task 3.2 정정] repair 생애주기는 F12 전용 감사.

    TUI 3줄 목표(WARN 1 + progress n + READY 1)에 aggregate 시작/완료를
    올리면 8줄 팽창이 된다. Zero Redundancy — F12 원문으로 격리한다.
    n+2 슬롯 중 aggregate 2줄은 F12에서, 컴포넌트 n줄은 progress 경로에서.
    """
    from minint.foundation.diagnostics import raw_log_handler as raw_log
    from minint.infra.provisioning.orchestrator import DependencyOrchestrator
    from minint.infra.provisioning.verdict import State

    captured = []

    def fake_raw(channel, event, **kwargs):
        captured.append((event, kwargs))

    monkeypatch.setattr(raw_log, "raw", fake_raw)

    orchestrator = DependencyOrchestrator()
    assert orchestrator.begin_repair(State.DAMAGE) is True
    orchestrator.complete_repair(True)

    heal_events = [ev for ev, kw in captured if ev.scope == "HEAL"]
    assert len(heal_events) >= 2, f"aggregate 시작+완료 2줄이 필요하다: {len(heal_events)}"
    assert heal_events[0].status == "WARN", "시작은 복구중 WARN"
    assert heal_events[-1].status == "OK", "완료는 OK"
    # TUI에는 올라가지 않는다 — F12 전용
    tui_heal = [ev for ev, kw in captured if kw.get("to_tui") is True and ev.scope == "HEAL"]
    assert tui_heal == [], f"aggregate가 TUI를 오염시켰다: {tui_heal}"


def test_zero_byte_binary_is_repaired_before_startup_ready(tmp_path):
    artifact = tmp_path / "bin" / "ffmpeg"
    artifact.parent.mkdir()
    artifact.write_bytes(b"")
    _manifest(tmp_path)

    report = HealthAuditor().audit("ffmpeg", artifact)
    assert report.health is ComponentHealth.CORRUPTED

    startup_state = StartupStateResolver().resolve(
        manifest_exists=True,
        component_count=1,
        reports=(report,),
    )
    assert startup_state is State.DAMAGE

    orchestrator = DependencyOrchestrator()

    def repair() -> bool:
        artifact.write_bytes(b"valid binary")
        return HealthAuditor().audit("ffmpeg", artifact).health is ComponentHealth.HEALTHY

    assert orchestrator.run(startup_state, repair) is LifecycleState.READY
    assert artifact.read_bytes() == b"valid binary"


def test_missing_user_config_preserves_manifest_dependency_state(tmp_path, monkeypatch):
    artifact = tmp_path / "bin" / "ffmpeg"
    artifact.parent.mkdir()
    artifact.write_bytes(b"valid binary")
    _manifest(tmp_path)
    monkeypatch.setattr(config, "writable_base", lambda: str(tmp_path))

    assert not (tmp_path / "dl_config.json").exists()
    assert updater.startup_state() is State.READY
    assert (tmp_path / "manifest.json").exists()
    assert artifact.exists()


def test_partial_package_damage_is_repaired_before_startup_ready(tmp_path, monkeypatch):
    """[PLAN-20261005-DEPS-13 Task 2.2] 부분 결손 → DAMAGE → heal → READY.

    0바이트가 아닌 구성원 결손(extractor/ 삭제)에서도 heal 배선이 동작한다.
    두 번째 시도는 FAILED_LOCK (1회 상한, ADR-026).
    """
    import shutil

    from tests.test_startup_state_partial_damage import (
        _healthy_ytdlp_tree,
        _ytdlp_manifest,
    )

    pkg = tmp_path / "yt-dlp"
    _healthy_ytdlp_tree(pkg)
    _ytdlp_manifest(tmp_path)
    monkeypatch.setattr(config, "writable_base", lambda: str(tmp_path))

    shutil.rmtree(pkg / "yt_dlp" / "extractor")
    assert updater.startup_state() is State.DAMAGE

    orchestrator = DependencyOrchestrator()

    def repair() -> bool:
        (pkg / "yt_dlp" / "extractor").mkdir(parents=True, exist_ok=True)
        return updater.startup_state() is State.READY

    assert orchestrator.run(State.DAMAGE, repair) is LifecycleState.READY
    assert updater.startup_state() is State.READY

    # 1회 상한 — 두 번째 DAMAGE는 FAILED_LOCK
    shutil.rmtree(pkg / "yt_dlp" / "extractor")
    assert updater.startup_state() is State.DAMAGE
    assert orchestrator.run(State.DAMAGE, repair) is LifecycleState.FAILED_LOCK


def test_runtime_fault_repairs_dependency_and_allows_one_retry(tmp_path):
    artifact = tmp_path / "bin" / "ffmpeg"
    artifact.parent.mkdir()
    artifact.write_bytes(b"")
    orchestrator = DependencyOrchestrator()
    retries = 0

    def repair(fault) -> bool:
        assert fault.component in {"", "ffmpeg"}
        artifact.write_bytes(b"repaired binary")
        return True

    interceptor = RuntimeFaultInterceptor(
        lambda fault: orchestrator.handle_runtime_fault(fault, repair)
    )
    fault = OSError(errno.ENOENT, "dependency missing", str(artifact))

    assert interceptor.intercept(fault) is True
    assert orchestrator.state is LifecycleState.READY

    def retry_download() -> bool:
        nonlocal retries
        retries += 1
        return artifact.read_bytes() == b"repaired binary"

    assert retry_download() is True
    assert retries == 1
    assert interceptor.intercept(fault) is False
    assert retries == 1


def test_check_uses_configured_channel_for_stale_scan(monkeypatch):
    """[v4.0.0 Strict Serial Gateway] 갱신 판정은 설정된 채널로 대조한다.

    nightly 옵션이 켜져 있으면 nightly 패키지가 "최신"의 기준이다 —
    check_done이 실어 오는 stale 목록이 그 채널의 결과여야 한다.
    """
    from minint.foundation.diagnostics import raw_log_handler as raw_log
    from minint.workers.updater import UpdateWorker

    seen_channel = []

    def fake_outdated(channel="stable"):
        seen_channel.append(channel)
        return [("ytdlp", "yt-dlp", "2026.8.1", "2026.8.19")], []

    monkeypatch.setattr(raw_log, "raw", lambda *a, **kw: None)
    monkeypatch.setattr("minint.infra.updater.check_deps", lambda **kw: [])
    monkeypatch.setattr("minint.infra.updater.is_first_run", lambda: False)
    monkeypatch.setattr("minint.infra.updater.outdated_packages", fake_outdated)

    from PySide6.QtCore import QCoreApplication

    app = QCoreApplication.instance() or QCoreApplication([])  # noqa: F841
    worker = UpdateWorker(parent=None, upgrade=False, check_updates=True,
                          channel="nightly")
    emitted = []
    worker.check_done.connect(emitted.append)
    worker._do_check()

    assert seen_channel == ["nightly"]
    assert emitted == [[("ytdlp", "yt-dlp", "2026.8.1", "2026.8.19")]], (
        "check_done이 stale 목록을 실어야 코디네이터가 수급 여부를 판단한다"
    )


def test_unknown_lookup_is_not_reported_as_up_to_date(monkeypatch):
    """[T-C11] 최신 버전 조회 실패는 '갱신 없음'이 아니다.

    오프라인 기동에서 조회 실패를 조용히 건너뛰면 check_done이 빈 stale을
    실어 오고, 코디네이터는 이를 '최신 확인 완료'로 읽어 근거 없이 READY를
    연다. 실패는 별도 목록으로 보고돼 degraded 고지로 이어져야 한다.
    """
    from minint.foundation.diagnostics import raw_log_handler as raw_log
    from minint.workers.updater import UpdateWorker

    def fake_outdated(channel="stable"):
        return [], ["ytdlp"]

    monkeypatch.setattr(raw_log, "raw", lambda *a, **kw: None)
    monkeypatch.setattr("minint.infra.updater.check_deps", lambda **kw: [])
    monkeypatch.setattr("minint.infra.updater.is_first_run", lambda: False)
    monkeypatch.setattr("minint.infra.updater.outdated_packages", fake_outdated)

    from PySide6.QtCore import QCoreApplication

    app = QCoreApplication.instance() or QCoreApplication([])  # noqa: F841
    worker = UpdateWorker(parent=None, upgrade=False, check_updates=True)
    worker._do_check()

    assert worker.unknown_updates == ["ytdlp"], (
        "조회 실패를 버리면 오프라인 기동이 '최신'으로 둔갑한다"
    )
