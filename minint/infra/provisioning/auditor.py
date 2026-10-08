"""Dependency disk health facts without subprocesses."""

from __future__ import annotations

import sys
from dataclasses import dataclass
from enum import Enum
from pathlib import Path


class ComponentHealth(Enum):
    """디스크 상태 사실 어휘 (SSOT — F-ENUM: 도메인별 enum 유지).

    "healthy"가 LifecycleState와 겹쳐도 합치지 않는다. 여기는 측정 사실이고
    저기는 수리 진행 상태다 (ADR-018)."""
    MISSING = "missing"
    CORRUPTED = "corrupted"
    HEALTHY = "healthy"


@dataclass(frozen=True)
class HealthReport:
    component: str
    health: ComponentHealth
    path: Path
    reason: str = ""


class HealthAuditor:
    """Collect local artifact facts; policy and repair stay outside."""

    def audit(self, component: str, path: Path) -> HealthReport:
        path = Path(path)
        if not path.exists():
            return HealthReport(component, ComponentHealth.MISSING, path, "path missing")

        if path.is_file():
            try:
                size = path.stat().st_size
            except OSError as exc:
                return HealthReport(
                    component, ComponentHealth.CORRUPTED, path, f"stat failed: {exc}"
                )
            if size == 0:
                return HealthReport(component, ComponentHealth.CORRUPTED, path, "zero-byte file")
            if sys.platform == "win32" and path.suffix.lower() == ".exe":
                try:
                    if path.read_bytes()[:2] != b"MZ":
                        return HealthReport(
                            component, ComponentHealth.CORRUPTED, path, "invalid PE header"
                        )
                except OSError as exc:
                    return HealthReport(
                        component, ComponentHealth.CORRUPTED, path, f"read failed: {exc}"
                    )
            return HealthReport(component, ComponentHealth.HEALTHY, path)

        # [PLAN-20261005-DEPS-13 Task 1.1 / ADR-027] 디렉터리 경로 구성원 위임.
        from minint.infra.provisioning.manifest import component_intact, missing_members

        try:
            if not component_intact(component, path):
                missing = missing_members(component, path)
                detail = ", ".join(missing) if missing else "members incomplete"
                return HealthReport(
                    component, ComponentHealth.CORRUPTED, path, f"missing: {detail}"
                )
        except OSError as exc:
            return HealthReport(
                component, ComponentHealth.CORRUPTED, path, f"stat failed: {exc}"
            )

        return HealthReport(component, ComponentHealth.HEALTHY, path)
