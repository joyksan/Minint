from minint.infra.provisioning.auditor import ComponentHealth, HealthReport
from minint.infra.provisioning.channel_transition import (
    ChannelTransitionAction,
    decide_stable_transition,
    record_stable_channel,
)
from minint.infra.provisioning.manifest import ComponentRecord, ProvisionManifest


def _nightly_record(version: str = "2026.10.04") -> ComponentRecord:
    return ComponentRecord(
        name="ytdlp",
        version=version,
        source="github",
        mirror="github",
        install_path="yt-dlp",
        verified_at=1.0,
        verify_version=version,
        channel="nightly",
    )


def _report(tmp_path, health=ComponentHealth.HEALTHY):
    return HealthReport("ytdlp", health, tmp_path / "yt-dlp")


def test_matching_healthy_nightly_record_only_switches_channel(tmp_path):
    decision = decide_stable_transition(
        _nightly_record(), "2026.10.04", _report(tmp_path)
    )

    assert decision.action is ChannelTransitionAction.RECORD_CHANNEL_SWITCH


def test_missing_artifact_requires_stable_provision(tmp_path):
    decision = decide_stable_transition(
        _nightly_record(), "2026.10.04",
        _report(tmp_path, ComponentHealth.MISSING),
    )

    assert decision.action is ChannelTransitionAction.PROVISION_STABLE


def test_corrupt_artifact_requires_stable_provision(tmp_path):
    decision = decide_stable_transition(
        _nightly_record(), "2026.10.04",
        _report(tmp_path, ComponentHealth.CORRUPTED),
    )

    assert decision.action is ChannelTransitionAction.PROVISION_STABLE


def test_newer_stable_version_requires_provision(tmp_path):
    decision = decide_stable_transition(
        _nightly_record("2026.10.03"), "2026.10.04", _report(tmp_path)
    )

    assert decision.action is ChannelTransitionAction.PROVISION_STABLE


def test_channel_switch_persists_without_replacing_version(tmp_path):
    manifest = ProvisionManifest()
    manifest.update_component(_nightly_record())

    decision = record_stable_channel(
        manifest, tmp_path, "2026.10.04", _report(tmp_path)
    )

    loaded = ProvisionManifest.load(tmp_path)
    assert decision.action is ChannelTransitionAction.RECORD_CHANNEL_SWITCH
    assert loaded.get_record("ytdlp").channel == "stable"
    assert loaded.get_record("ytdlp").version == "2026.10.04"
    assert loaded.get_record("ytdlp").provenance.trigger == "channel_transition"
    assert loaded.get_record("ytdlp").provenance.action == "RECORD_CHANNEL_SWITCH"


def test_failed_transition_preserves_nightly_manifest(tmp_path):
    manifest = ProvisionManifest()
    manifest.update_component(_nightly_record())
    manifest.save(tmp_path)

    decision = record_stable_channel(
        manifest,
        tmp_path,
        "2026.10.04",
        _report(tmp_path, ComponentHealth.CORRUPTED),
    )

    loaded = ProvisionManifest.load(tmp_path)
    assert decision.action is ChannelTransitionAction.PROVISION_STABLE
    assert loaded.get_record("ytdlp").channel == "nightly"
