"""Explicit channel-transition decisions for dependency records."""

from __future__ import annotations

import time
from dataclasses import dataclass, replace
from enum import Enum
from pathlib import Path

from minint.infra.provisioning.auditor import ComponentHealth, HealthReport
from minint.infra.provisioning.manifest import (
    AcquisitionProvenance,
    ComponentRecord,
    ProvisionManifest,
)
from minint.infra.updater import is_version_equal


class ChannelTransitionAction(Enum):
    NOOP = "noop"
    RECORD_CHANNEL_SWITCH = "record_channel_switch"
    PROVISION_STABLE = "provision_stable"


@dataclass(frozen=True)
class ChannelTransitionDecision:
    action: ChannelTransitionAction
    reason: str


def decide_stable_transition(
    record: ComponentRecord | None,
    stable_version: str,
    artifact: HealthReport,
) -> ChannelTransitionDecision:
    """Choose channel-only recording or stable provisioning."""
    if record is None:
        return ChannelTransitionDecision(
            ChannelTransitionAction.PROVISION_STABLE, "no manifest record"
        )
    if record.channel == "stable" and is_version_equal(record.version, stable_version):
        return ChannelTransitionDecision(ChannelTransitionAction.NOOP, "already stable")
    if (
        record.channel == "nightly"
        and artifact.health is ComponentHealth.HEALTHY
        and is_version_equal(record.version, stable_version)
    ):
        return ChannelTransitionDecision(
            ChannelTransitionAction.RECORD_CHANNEL_SWITCH,
            "stable artifact and version already present",
        )
    if artifact.health is not ComponentHealth.HEALTHY:
        reason = f"stable artifact {artifact.health.value}"
    else:
        reason = "stable version differs"
    return ChannelTransitionDecision(ChannelTransitionAction.PROVISION_STABLE, reason)


def record_stable_channel(
    manifest: ProvisionManifest,
    base_dir: Path,
    stable_version: str,
    artifact: HealthReport,
) -> ChannelTransitionDecision:
    """Atomically persist a validated nightly-to-stable channel switch."""
    record = manifest.get_record("ytdlp")
    decision = decide_stable_transition(record, stable_version, artifact)
    if decision.action is not ChannelTransitionAction.RECORD_CHANNEL_SWITCH:
        return decision

    assert record is not None
    now = time.time()
    manifest.update_component(
        replace(
            record,
            channel="stable",
            provenance=AcquisitionProvenance(
                attempted_at=now,
                succeeded_at=now,
                trigger="channel_transition",
                action="RECORD_CHANNEL_SWITCH",
                source=record.source,
                mirror=record.mirror,
                channel="stable",
                requested_version=stable_version,
                installed_version=record.version,
                sha256=record.sha256,
            ),
        )
    )
    manifest.save(base_dir)
    return decision
