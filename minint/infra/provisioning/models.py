"""Structured provisioning outcomes shared across worker boundaries."""

from __future__ import annotations

from dataclasses import dataclass

from minint.infra.provisioning.executor import ProvisionResult


@dataclass(frozen=True)
class ComponentUpdateResult:
    component: str
    success: bool
    action: str
    error: str | None = None

    @classmethod
    def from_provision(cls, result: ProvisionResult) -> ComponentUpdateResult:
        return cls(
            component=result.component,
            success=result.success,
            action=result.action,
            error=result.error,
        )

    @property
    def changed(self) -> bool:
        return self.action in {"install", "update"}
