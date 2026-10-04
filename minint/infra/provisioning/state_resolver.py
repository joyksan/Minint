"""Startup dependency state resolution from manifest and disk facts."""

from __future__ import annotations

from dataclasses import dataclass

from minint.infra.provisioning.auditor import ComponentHealth, HealthReport
from minint.infra.provisioning.verdict import State


@dataclass(frozen=True)
class StartupStateResolver:
    """Resolve startup meaning without probing external processes."""

    def resolve(
        self,
        *,
        manifest_exists: bool,
        component_count: int,
        reports: tuple[HealthReport, ...] = (),
        expected_versions: dict[str, str] | None = None,
        recorded_versions: dict[str, str] | None = None,
    ) -> State:
        if component_count == 0:
            return State.FIRST_RUN

        if any(report.health is not ComponentHealth.HEALTHY for report in reports):
            return State.DAMAGE

        expected_versions = expected_versions or {}
        recorded_versions = recorded_versions or {}
        if any(
            component in recorded_versions
            and component in expected_versions
            and recorded_versions[component] != expected_versions[component]
            for component in set(recorded_versions) | set(expected_versions)
        ):
            return State.UPDATE

        if not manifest_exists:
            return State.DAMAGE
        return State.READY
