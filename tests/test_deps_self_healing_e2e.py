import errno
from pathlib import Path

from minint.core import config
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
