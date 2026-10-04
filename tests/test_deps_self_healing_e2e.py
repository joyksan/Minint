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
