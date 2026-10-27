"""gate_state — 분석 워치독 무장/해제와 POT 재시도 상태.

[Task 4-2] MainWindow(1667행)의 분석 워치독 플래그 + POT 재시도 상태를
통합 컨테이너로 이전 — 상태 변수 개별 초기화 금지(§6) 준수.

Thin Wrapper 금지(§6) 준수: MainWindow 메서드는 이 모듈 함수에 위임하는
호환 바인딩만 유지하며, 무장/해제 판정 로직의 실체는 여기에 존재한다.

Qt 무의존 — LivenessWatchdog 인스턴스는 MainWindow.__init__에서 생성해
주입받는다 (테스트 주입 가능).
"""
from __future__ import annotations

from enum import Enum
from typing import Any


class AppState(str, Enum):
    """앱 상태 머신 단일화 — 문자열 리터럴 대신 Enum 사용으로 타입 안전성 확보."""

    STARTUP = "STARTUP"
    IDLE = "IDLE"
    RUNNING = "RUNNING"
    ANALYZING = "ANALYZING"
    PICKING = "PICKING"


class GateState:
    """분석 워치독 무장/해제 + POT 재시도 상태 컨테이너.

    무장/해제 동작은 메서드다 — 모듈 함수에 컨테이너를 넘기던 형태에서
    접기 (U-NOTE-GATE/C-6). Qt 무의존은 유지 (순수 컨테이너 + watchdog 추상).
    """

    def __init__(self, analysis_watchdog: Any):
        # 분석 워치독 — AnalyzeWorker 무페이로드 하트비트 연장
        self.analysis_watchdog = analysis_watchdog
        self.analysis_active = False
        # POT 봇 체크 재시도 상태 (URL당 1회 계약)
        self.pot_retry_pending: bool = False
        self.pot_retry_url: str | None = None
        self.pot_retry_done: set[str] = set()

    def arm_analysis(self) -> None:
        """분석 워치독 무장 — reset + active 플래그 설정."""
        self.analysis_watchdog.reset()
        self.analysis_active = True

    def disarm_analysis(self) -> None:
        """분석 워치독 해제 — active 플래그 해제 (성공·실패·취소·만료 시)."""
        self.analysis_active = False

    def schedule_retry(self, url: str) -> bool:
        """봇 체크 재시도 스케줄 — URL당 1회 계약. 이미 스케줄됐으면 False."""
        if self.pot_retry_pending:
            return False
        if not url or url in self.pot_retry_done:
            return False
        self.pot_retry_done.add(url)
        self.pot_retry_url = url
        self.pot_retry_pending = True
        return True

    def consume_retry(self) -> str | None:
        """재시도 대기 URL 회수 — pending 해제 후 URL 반환, 없으면 None."""
        url = self.pot_retry_url
        self.pot_retry_pending = False
        self.pot_retry_url = None
        return url
