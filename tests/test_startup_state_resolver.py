from pathlib import Path

from minint.foundation import config
from minint.infra import updater
from minint.infra.provisioning.auditor import ComponentHealth, HealthReport
from minint.infra.provisioning.manifest import ComponentRecord, ProvisionManifest
from minint.infra.provisioning.state_resolver import StartupStateResolver
from minint.infra.provisioning.verdict import State


def _healthy(name: str) -> HealthReport:
    return HealthReport(name, ComponentHealth.HEALTHY, Path(name))


def test_no_manifest_components_is_first_run():
    state = StartupStateResolver().resolve(
        manifest_exists=False, component_count=0
    )

    assert state is State.FIRST_RUN


def test_missing_user_config_does_not_change_ready_manifest():
    state = StartupStateResolver().resolve(
        manifest_exists=True,
        component_count=1,
        reports=(_healthy("ytdlp"),),
    )

    assert state is State.READY


def test_missing_or_corrupt_artifact_is_damage():
    report = HealthReport("ffmpeg", ComponentHealth.CORRUPTED, Path("ffmpeg"))

    state = StartupStateResolver().resolve(
        manifest_exists=True, component_count=1, reports=(report,)
    )

    assert state is State.DAMAGE


def test_recorded_version_mismatch_is_update():
    state = StartupStateResolver().resolve(
        manifest_exists=True,
        component_count=1,
        reports=(_healthy("ytdlp"),),
        recorded_versions={"ytdlp": "2026.10.03"},
        expected_versions={"ytdlp": "2026.10.04"},
    )

    assert state is State.UPDATE


def test_entrypoint_state_ignores_missing_user_config(tmp_path, monkeypatch):
    manifest = ProvisionManifest()
    manifest.update_component(
        ComponentRecord(
            name="ytdlp",
            version="2026.10.04",
            source="pypi",
            mirror="pypi",
            install_path="yt-dlp",
            verified_at=1.0,
            verify_version="2026.10.04",
        )
    )
    (tmp_path / "yt-dlp").mkdir()
    manifest.save(tmp_path)
    monkeypatch.setattr(config, "writable_base", lambda: str(tmp_path))

    assert updater.is_first_run() is False
