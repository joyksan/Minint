"""pot_manager — 하위 호환성 re-export shim (v4.0.0 Phase 3).

설계 철학 §3 원칙 3(네이밍 순도)에 따라 POTManager는 POTCoordinator로 공식 승격되었습니다.
기존 임포트 경로의 100% 하위 호환성을 유지하기 위해 본 모듈에서 re-export합니다.
"""
from __future__ import annotations

from minint.control.pot_coordinator import (
    POTCoordinator,
    _POTWorker,
    _provision_ffmpeg_sync,
)
from minint.control.pot_coordinator import (
    POTCoordinator as POTManager,
)

__all__ = [
    "POTCoordinator",
    "POTManager",
    "_POTWorker",
    "_provision_ffmpeg_sync",
]