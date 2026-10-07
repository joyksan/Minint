"""minint/infra/watchdog.py - 단일 진실 시간(monotonic) 기반 구독형 워치독.

모든 타임아웃 상수와 하트비트 판정을 이 모듈로 집중해
15초 폴백/45초 분석/120초 게이트 등 산재한 매직 넘버를 단일 출처로 관리한다.

[설계]
- time.monotonic() 단일 진실 (시스템 시계 변경 영향 없음)
- 스레드 안전: Lock으로 _last_heartbeat / _grace_used 보호
- 주입 가능한 clock 파라미터로 단위 테스트에서 시간 조작 가능
- 워커는 heartbeat() 호출, 감시자는 check_timeout() 폴링
- QObject 상속으로 Qt 시그널/슬롯 연결 지원 (MainWindow 워치독 연동)
"""
import threading
import time
from collections.abc import Callable

from PySide6.QtCore import QObject, Slot

# ── 상수 단일 출처 (HANDOVER §3 표와 동기화) ───────────────────────────
FALLBACK_TIMEOUT_SEC = 15.0   # 기동 폴백 (READY 강제 개방)
FALLBACK_GRACE_SEC = 3.0      # 폴백 유예 1회 (Followup-4)
GATE_TIMEOUT_SEC = 900.0      # [결함 4 수리] POT 빌드 최대 15분(900초) 고려 상향
ANALYSIS_TIMEOUT_SEC = 45.0   # AnalyzeWorker 타임아웃
# [D2] 분석 절대 상한 — trickle heartbeat 무한 연장 차단. heartbeat와 무관하게
# 무장 후 이 시간이 지나면 만료된다 (grace도 무시 — 절대이므로).
ANALYSIS_DEADLINE_SEC = 90.0


class LivenessWatchdog(QObject):
    """단일 진실 시간 기반 워치독 — 워커 하트비트로 수명 연장, Grace 1회 지원.

    QObject 상속으로 Qt 시그널/슬롯 직접 연결 가능.
    스레드 안전: Lock으로 _last_heartbeat / _grace_used 보호.
    """

    __slots__ = ("_born", "_clock", "_grace_used", "_last_heartbeat", "_lock",
                 "deadline_sec", "grace_sec", "timeout_sec")

    def __init__(
        self,
        timeout_sec: float,
        grace_sec: float = 0.0,
        clock: Callable[[], float] | None = None,
        parent: QObject | None = None,
        deadline_sec: float | None = None,
    ):
        super().__init__(parent)
        self.timeout_sec = float(timeout_sec)
        self.grace_sec = float(grace_sec)
        self.deadline_sec = float(deadline_sec) if deadline_sec else 0.0
        self._clock = clock or time.monotonic
        self._lock = threading.Lock()
        self._last_heartbeat = self._clock()
        self._born = self._last_heartbeat
        self._grace_used = False

    @Slot()
    def heartbeat(self) -> None:
        """워커 진행 틱(yt-dlp 콜백, download 진행 등)에서 호출해 수명을 연장한다.

        Qt 슬롯으로 호출 가능 — 워커 스레드에서 시그널로 안전하게 연결됨.
        """
        with self._lock:
            self._last_heartbeat = self._clock()
            self._grace_used = False

    def check_timeout(self) -> bool:
        """타임아웃 만료 여부 판정. Grace 1회 적용 시 False 반환 후 grace 소진.

        [D2] 절대 상한(deadline)이 있으면 heartbeat와 무관하게 만료된다.
        trickle progress가 45초를 영원히 리셋하던 결함 차단.
        """
        now = self._clock()
        with self._lock:
            if self.deadline_sec > 0 and now - self._born >= self.deadline_sec:
                return True
            elapsed = now - self._last_heartbeat
            if elapsed <= self.timeout_sec:
                return False
            if self.grace_sec > 0 and not self._grace_used:
                # 1회 유예: last_heartbeat를 'timeout - grace' 시점으로 이동
                self._last_heartbeat = now - self.timeout_sec + self.grace_sec
                self._grace_used = True
                return False
            return True

    def elapsed(self) -> float:
        """마지막 하트비트 이후 경과 시간 (조회용)."""
        with self._lock:
            return self._clock() - self._last_heartbeat

    def remaining(self) -> float:
        """타임아웃까지 남은 시간 (음수면 이미 만료)."""
        with self._lock:
            return self.timeout_sec - (self._clock() - self._last_heartbeat)

    def reset(self) -> None:
        """하트비트와 동일 — last_heartbeat=now, grace 복구 + 절대 상한 재무장."""
        with self._lock:
            self._last_heartbeat = self._clock()
            self._born = self._last_heartbeat
            self._grace_used = False