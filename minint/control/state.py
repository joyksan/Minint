"""control/state.py — 다운로드·분석·수급 상태의 단일 소유자.

상태는 창이 아니라 이 컨테이너가 소유한다. 변경은 메서드로만 하고,
직접 대입은 새 코드에서 금지한다. Qt 의존은 없다.
"""
from __future__ import annotations

import threading
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from minint.core.event_bus import PotState


class AppPhase(str, Enum):
    """앱 상태 머신 — 문자열 리터럴 대신 Enum 사용으로 타입 안전성 확보."""

    STARTUP = "STARTUP"
    IDLE = "IDLE"
    RUNNING = "RUNNING"
    ANALYZING = "ANALYZING"
    PICKING = "PICKING"


class Freshness(str, Enum):
    """최신 버전 판정 — UNKNOWN(오프라인)은 READY를 막지 않는다."""

    FRESH = "fresh"
    UNKNOWN = "unknown"


@dataclass(slots=True)
class PotRetry:
    """POT 봇 체크 재시도 상태 (URL당 1회 계약)."""

    pending: bool = False
    url: str | None = None
    done: set[str] = field(default_factory=set)

    def schedule(self, url: str) -> bool:
        if self.pending or not url or url in self.done:
            return False
        self.done.add(url)
        self.url = url
        self.pending = True
        return True

    def consume(self) -> str | None:
        url = self.url
        self.pending = False
        self.url = None
        return url


def _empty_extracted() -> dict:
    """분석 전/실패 시의 빈 결과 — 기존 dict 계약을 그대로 유지한다."""
    return {"info": None, "variants": []}


def _empty_live_stats() -> dict:
    """라이브 세션 누적 카운터 — 파이프라인이 dict로 직접 갱신한다."""
    return {"partial_saved": 0, "fail": 0, "success": 0}


@dataclass(slots=True)
class DownloadState:
    """다운로드 세션 상태 — 태스크/배치/큐는 TaskManager가 소유한다."""

    running: bool = False
    canceled: bool = False
    paused: bool = False
    skip: bool = False
    last_key: tuple[str, ...] | None = None
    last_seq: tuple[int, int] | None = None
    last_aborted: bool = False
    # [일시중지-재개] pause로 끝난 배치는 닫지 않는다 — 같은 URL Start가
    # 같은 슬롯을 이어받는다. abort/failed와 달리 재개가 기본값이다.
    last_paused: bool = False
    # [실패-열림] 전패로 끝난 배치는 닫지 않는다 — 같은 URL Start가 같은
    # 슬롯에 재시도한다. 성공·스킵·부분실패는 닫힘.
    last_failed: bool = False
    epoch: int = 0
    # [슬롯 세대 사용 여부] 첫 배치만 0세대 — 이후 새 배치는 항상 +1.
    # key/seq None 판정으로 첫 배치를 가리면 close 뒤 0세대로 되돌아간다.
    epoch_used: bool = False
    pending: tuple | None = None
    live_stats: dict = field(default_factory=_empty_live_stats)

    def set_running(self, value: bool) -> None:
        self.running = value

    def set_canceled(self, value: bool) -> None:
        self.canceled = value

    def set_paused(self, value: bool) -> None:
        self.paused = value

    def set_skip(self, value: bool) -> None:
        self.skip = value


@dataclass(slots=True)
class AnalysisState:
    """분석 세션 상태 — seq는 결과 적용 순서, pick_*는 포맷 선택 UI 상태."""

    analyzing: bool = False
    seq: int = 0
    extracted_seq: int = 0
    failed: bool = False
    extracted: dict = field(default_factory=_empty_extracted)
    pick_requested: bool = False
    pick_active: bool = False
    pick_targets: list = field(default_factory=list)
    started_at: float | None = None
    tick_nm: tuple | None = None

    def set_analyzing(self, value: bool) -> None:
        self.analyzing = value

    def set_picking(self, value: bool) -> None:
        self.pick_active = value


@dataclass(slots=True)
class ProvisioningState:
    """기동 수급·READY·POT 재시도 상태."""

    deps_ok: bool = False
    upgrade_done: bool = False
    pot_status: PotState = PotState.UNKNOWN
    pot_ready: bool = False
    ready_emitted: bool = False
    deps_error_msg: str = ""
    freshness: Freshness = Freshness.FRESH
    stale_updates: bool = False
    analysis_watchdog: Any = None
    analysis_active: bool = False
    pot_retry: PotRetry = field(default_factory=PotRetry)
    _lock: threading.RLock = field(default_factory=threading.RLock, repr=False)

    def set_deps(self, ok: bool) -> None:
        with self._lock:
            self.deps_ok = ok

    def set_upgrade(self, done: bool) -> None:
        with self._lock:
            self.upgrade_done = done

    def set_pot(self, status: PotState | str, ready: bool | None = None) -> None:
        with self._lock:
            try:
                self.pot_status = PotState(status)
            except ValueError:
                self.pot_status = PotState.UNKNOWN
            if ready is not None:
                self.pot_ready = ready

    def set_freshness(self, value: Freshness | str) -> None:
        with self._lock:
            self.freshness = (
                Freshness.UNKNOWN
                if value in (Freshness.UNKNOWN, Freshness.UNKNOWN.value)
                else Freshness.FRESH
            )

    def set_deps_error(self, message: str) -> None:
        with self._lock:
            self.deps_error_msg = message

    def set_stale_updates(self, stale: bool) -> None:
        with self._lock:
            self.stale_updates = stale

    def mark_ready_emitted(self) -> None:
        with self._lock:
            self.ready_emitted = True

    def set_ready_emitted(self, value: bool) -> None:
        with self._lock:
            self.ready_emitted = value

    def set_analysis_watchdog(self, watchdog: Any) -> None:
        self.analysis_watchdog = watchdog

    @property
    def pot_retry_pending(self) -> bool:
        return self.pot_retry.pending

    @pot_retry_pending.setter
    def pot_retry_pending(self, value: bool) -> None:
        self.pot_retry.pending = value

    @property
    def pot_retry_url(self) -> str | None:
        return self.pot_retry.url

    @pot_retry_url.setter
    def pot_retry_url(self, value: str | None) -> None:
        self.pot_retry.url = value

    @property
    def pot_retry_done(self) -> set[str]:
        return self.pot_retry.done

    @pot_retry_done.setter
    def pot_retry_done(self, value: set[str]) -> None:
        self.pot_retry.done = value

    def arm_analysis(self) -> None:
        if self.analysis_watchdog is not None:
            self.analysis_watchdog.reset()
        self.analysis_active = True

    def disarm_analysis(self) -> None:
        self.analysis_active = False

    def schedule_retry(self, url: str) -> bool:
        with self._lock:
            return self.pot_retry.schedule(url)

    def consume_retry(self) -> str | None:
        with self._lock:
            return self.pot_retry.consume()

    def can_emit_ready(self) -> bool:
        """READY 진리표 — deps 정합·수급 종료·POT 준비·미발산·에러 없음."""
        with self._lock:
            return (
                self.deps_ok
                and self.upgrade_done
                and self.pot_ready
                and not self.ready_emitted
                and not self.deps_error_msg
            )

    def is_ready(self) -> bool:
        with self._lock:
            return self.ready_emitted


@dataclass(slots=True)
class AppState:
    """세 도메인 상태 컨테이너 — phase는 현재 창 동작과 같은 우선순위를 쓴다."""

    download: DownloadState = field(default_factory=DownloadState)
    analysis: AnalysisState = field(default_factory=AnalysisState)
    provisioning: ProvisioningState = field(default_factory=ProvisioningState)

    def phase(self) -> AppPhase:
        if not self.provisioning.is_ready():
            return AppPhase.STARTUP
        if self.download.running:
            return AppPhase.RUNNING
        if self.analysis.analyzing:
            return AppPhase.ANALYZING
        if self.analysis.pick_active:
            return AppPhase.PICKING
        return AppPhase.IDLE
