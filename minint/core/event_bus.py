"""event_bus — 제어 신호용 애플리케이션 이벤트 버스 (v4.0.0 Phase 1 & Phase 2 정화).

[raw_log와 뭐가 다른가]
- `raw_log`는 **로그 버스**다: LogEvent를 history/F12/TUI로 라우팅한다.
- 이 버스는 **제어 버스**다: "deps 검사 끝남", "POT 준비됨", "READY 발산" 같은
  상태 전이 신호를 전달한다. LogEvent를 만들지 않고, 화면에 그리지 않는다.
- 로그 버스와 제어 버스를 합치면 "표시가 판정이 된다"(§12-48). 그래서 둔다.

[스레드 및 디스패처 모델]
- 본 모듈은 Framework-Agnostic(순수 Python 표준 라이브러리)으로 유지된다.
- Qt GUI 환경에서는 `control.event_bridge.QtEventBridge` 어댑터를 `set_dispatcher()`로
  주입하여 Qt의 `QueuedConnection`을 통해 메인 UI 스레드 이벤트 루프에서 안전하게 실행된다.
- 헤드리스 환경 또는 디스패처 미주입 시에는 즉시 동기 방식으로 안전하게 전달된다.
- 발행자는 구독자를 모른다. 구독자는 버스만 본다. MainWindow 같은 중앙
  라우터가 `.connect()`로 1:1 배선하지 않는다.

[사용법]
    bus.emit(DepsChecked(ok=True, summary="..."))
    bus.on(DepsChecked, handler)

이벤트는 dataclass 불변 객체다. 문자열 토큰 금지 — 필드 이름이 계약이다.
"""
from __future__ import annotations

from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass, field
from enum import Enum

# ── 제어 이벤트 정의 (불변 dataclass) ──────────────────────────────


@dataclass(frozen=True)
class DepsChecked:
    """UpdateWorker deps 검사 완료. stale 목록은 후속 upgrade 판단용 데이터다.

    `unknown`은 최신 버전을 조회하지 못한 컴포넌트다(오프라인·API 장애).
    '갱신 없음'과 구분해야 오프라인 기동이 근거 없이 '최신'으로 둔갑하지 않는다.
    """

    stale: tuple = ()
    env_summary: str = ""
    unknown: tuple = ()


@dataclass(frozen=True)
class DepsFailed:
    """deps 검사 실패. 라벨 목록만 싣는다 — 문구는 Coordinator가 만든다."""

    labels: tuple = ()


@dataclass(frozen=True)
class StaleFound:
    """PyPI 조회 결과. 게이트와 무관하게 뒤따르는 정보다."""

    stale: tuple = ()


@dataclass(frozen=True)
class UpgradeDone:
    """일괄 수급 완료 — READY 합성 판정은 changed/failed 구조 필드로 (B6)."""

    ok: bool = False
    summary: str = ""
    changed: int = 0
    failed: int = 0


@dataclass(frozen=True)
class PotStatus:
    """POT 상태 토큰. raw 버스 로그용이 아니라 상태 전이 판단용이다."""

    status: str = ""


class PotState(str, Enum):
    """POT 모드 열거 (B6/C-F7) — `"ready" in msg` 문자열 역추론 제거용 SSOT.

    값은 기존 토큰 문자열과 동일해 Qt Signal·버스 페이로드 계약이 유지된다.
    """

    UNKNOWN = "unknown"
    IDLE = "idle"
    PREWARM = "prewarm"
    GATE = "gate"
    STARTING = "starting"
    RUNNING = "running"
    STANDBY = "standby"
    STAGED = "staged"
    READY = "ready"
    FAILED = "failed"


@dataclass(frozen=True)
class PotFinished:
    """POT prewarm/gate 완료. Coordinator가 READY 게이트에 쓴다."""

    ok: bool = False
    msg: str = ""
    env_summary: str = ""


@dataclass(frozen=True)
class DepsMissing:
    """누락 의존성 이름 목록. 표준 WARN 문구는 Coordinator가 만든다."""

    names: tuple = ()


@dataclass(frozen=True)
class StartupUnlocked:
    """READY 발산 — UI 잠금 해제. 발산은 Coordinator 단독 권한이다."""


@dataclass(frozen=True)
class AnalyzeResult:
    """분석 성공. View 렌더링용 데이터 운반체다."""

    payload: dict = field(default_factory=dict)


@dataclass(frozen=True)
class AnalyzeError:
    """분석 실패. 분류된 오류 사건 — 문자열 파싱 금지."""

    error: object = None


@dataclass(frozen=True)
class AnalyzeActivity:
    """분석 진행 하트비트. 무페이로드 — 분석 워치독 연장에만 쓴다."""


@dataclass(frozen=True)
class HealStarted:
    """dep 치유 시작 — HUD 팝업 시드용 (컴포넌트명 운반)."""

    component: str = ""


@dataclass(frozen=True)
class HealFinished:
    """dep 치유 종료 — HUD 팝업 제거용."""


@dataclass(frozen=True)
class DownloadFinished:
    """배치 다운로드 완료."""

    success_count: int = 0
    fail_count: int = 0


@dataclass(frozen=True)
class TaskCardEvent:
    """카드 view 조작 요청 (X-1 소유 역전) — op만 싣고 객체는 view가 해소.

    control은 task_id/batch_id + pick_open만 싣는다. task/batch 객체·
    console·spans는 view(main_window 구독자)가 task_manager에서 해소한다.
    op: seed | refresh | finalize | remove.
    """

    op: str = ""
    task_id: str = ""
    batch_id: str = ""
    pick_open: bool = False


# ── 버스 본체 ─────────────────────────────────────────────────────

_EVENT_TYPES: tuple = (
    DepsChecked,
    DepsFailed,
    StaleFound,
    UpgradeDone,
    PotStatus,
    PotFinished,
    DepsMissing,
    StartupUnlocked,
    AnalyzeResult,
    AnalyzeError,
    AnalyzeActivity,
    HealStarted,
    HealFinished,
    DownloadFinished,
    TaskCardEvent,
)


class EventBus:
    """제어 신호용 Pub/Sub 버스. 발행자는 구독자를 모른다."""

    def __init__(
        self, dispatcher: Callable[[Callable, object], None] | None = None
    ) -> None:
        self._subs: dict[type, list[Callable]] = {t: [] for t in _EVENT_TYPES}
        self._dispatcher: Callable[[Callable, object], None] | None = dispatcher

    def set_dispatcher(
        self, dispatcher: Callable[[Callable, object], None] | None
    ) -> None:
        """외부 이벤트 디스패처 어댑터(예: QtEventBridge.dispatch)를 주입한다."""
        self._dispatcher = dispatcher

    def on(self, event_type: type, handler: Callable) -> Callable:
        """구독 등록. 해제용으로 handler를 그대로 돌려준다."""
        subs = self._subs.get(event_type)
        if subs is None:
            raise ValueError(f"unknown event type: {event_type!r}")
        if handler not in subs:
            subs.append(handler)
        return handler

    def off(self, event_type: type, handler: Callable) -> None:
        """구독 해제. 없으면 조용히 넘긴다."""
        subs = self._subs.get(event_type)
        if subs is None:
            return
        with suppress(ValueError):
            subs.remove(handler)

    def emit(self, event: object) -> None:
        """발행. 디스패처가 설정되어 있으면 디스패처에 위임하고, 없으면 동기 전달한다."""
        if type(event) not in self._subs:
            raise ValueError(f"unknown event type: {type(event)!r}")
        if self._dispatcher is not None:
            self._dispatcher(self._deliver, event)
        else:
            self._deliver(event)

    def emit_sync(self, event: object) -> None:
        """동기 발행. 테스트·동일 스레드 보고용 — 운영 경로는 emit()을 쓴다."""
        if type(event) not in self._subs:
            raise ValueError(f"unknown event type: {type(event)!r}")
        self._deliver(event)

    def _deliver(self, event: object) -> None:
        for handler in tuple(self._subs.get(type(event), ())):
            handler(event)

    @property
    def subscriber_counts(self) -> dict[str, int]:
        """디버깅용 구독자 수 스냅샷."""
        return {t.__name__: len(h) for t, h in self._subs.items()}


# 프로세스 전역 기본 버스. 테스트는 직접 EventBus()를 만들어 격리한다.
_default_bus = EventBus()


def get_bus() -> EventBus:
    """기본 버스 반환."""
    return _default_bus


def emit(event: object) -> None:
    """기본 버스에 발행."""
    _default_bus.emit(event)


def on(event_type: type, handler: Callable) -> Callable:
    """기본 버스에 구독."""
    return _default_bus.on(event_type, handler)
