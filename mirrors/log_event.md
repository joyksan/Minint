##### log_event.py - 구조화된 로그 이벤트 (v3.4.0)
"""raw_log 버스의 단일 진실 데이터 구조.

[계약 v3.4.0 — 4칸 미니멀 포맷]
- 발행자는 행동 근원(raw() 호출점)에서 LogEvent를 동봉해 전송한다.
  라벨링(stage/status/scope)은 태어난 곳에서 결정된다.
- SPEC 컬럼 폐지: spec 필드는 deprecated — 렌더러가 [spec] 태그로 MSG에 흡수.
  새 발행점에서 spec= 전달 금지.
- 채널 포함관계: history=전량, F12(full)=전량(⊇TUI), TUI(concise)=to_tui 선택.
  → "F12가 안 받는 로그"는 존재하지 않는다.
- 콘텐츠 정규식(is_tui_line) 라우팅 제로 — 렌더링 책임은 구독자(View)에게.
"""
import time
from dataclasses import dataclass, field

# 허용 STAGE 8종 / STATUS 10종 — 이외 값 발행 금지.
#
# [FETCH 편입 v3.12.7] 의존성 수급 대기 상태. 의미는 "아직 없지만 곧 받는다".
#   - 첫 실행: 의존성이 없는 것이 설계 의도 → FETCH (흰색)
#   - 수급 실패: 받아야 했는데 못 받음 → FAIL (빨강)
# 게이트는 FETCH도 차단한다(입력 잠금 유지) — 표기만 중립적이다.
#
# executor.py가 이미 FETCH를 발행하고 있었으나 여기 없었기에
# 비표준 값으로 남아 있었다. 이번에 정식 편입해 계약을 맞추고,
# 흰색 렌더링을 의식적으로 명시한다(별도 색상 상수 없음).
STAGES = ("SYS", "DEPS", "ANAL", "DL", "LIVE", "MERG", "BATCH", "POT")
STATUSES = (
    "READY", "RUN", "OK", "DONE", "SKIP", "WARN", "FAIL", "ABORT", "END", "FETCH",
)


@dataclass(slots=True)
class LogEvent:
    """구조화된 로그 이벤트."""
    stage: str = "SYS"
    status: str = "OK"
    scope: str = "-"
    speed: str = "-"
    pct: float = None
    bar_frac: float = None
    msg: str = ""
    is_status: bool = False
    is_error: bool = False
    # msg가 이미 표시 완성형(컬럼 포맷·원문)일 때 True — 뷰는 재포맷하지 않는다
    rendered: bool = False
    timestamp: str = field(default_factory=lambda: time.strftime("[%H:%M:%S]"))
    # 갱신형 로그의 소유 컴포넌트와 진행 중/마감 상태를 운반한다.
    component_id: str | None = None
    is_progress: bool = False


def safe_log_msg(obj) -> str:
    """LogEvent 또는 임의 객체에서 안전하게 문자열 메시지 추출.

    중첩된 LogEvent(msg 필드가 또 다른 LogEvent인 경우) 방어를 포함한다.
    """
    if isinstance(obj, LogEvent):
        msg = obj.msg
        if isinstance(msg, LogEvent):
            return str(msg)
        return str(msg) if msg is not None else ""
    return str(obj)
