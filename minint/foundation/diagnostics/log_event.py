##### log_event.py - 구조화된 로그 이벤트 (v3.4.0)
"""raw_log 버스의 단일 진실 데이터 구조.

[계약 — TAG 단일 컬럼]
- 발행자는 행동 근원(raw() 호출점)에서 LogEvent를 동봉해 전송한다.
  라벨링(stage/status/scope)은 태어난 곳에서 결정된다.
- SPEC 컬럼 폐지: spec 인자 삭제 (X-4) — 렌더러 흡수 코드와 함께 제거.
- 채널 포함관계: history=전량, F12(full)=전량(⊇TUI), TUI(concise)=to_tui 선택.
  → "F12가 안 받는 로그"는 존재하지 않는다.
- 콘텐츠 정규식(is_tui_line) 라우팅 제로 — 렌더링 책임은 구독자(View)에게.
"""
import time
from dataclasses import dataclass, field

# 허용 STAGE 8종 / STATUS 10종 — 이외 값 발행 금지.
# FETCH는 의존성 수급 대기("곧 받는다") — 게이트는 차단하고 표기는 중립(흰색)이다.
STAGES = ("SYS", "DEPS", "ANAL", "DL", "LIVE", "MERG", "BATCH", "POT")
STATUSES = (
    "READY", "RUN", "OK", "DONE", "SKIP", "WARN", "FAIL", "ABORT", "END", "FETCH",
    "PAUSED",  # U-3 — 일시중지 RUN 위장 폐지 (F12 토큰은 "PAUSE" 5폭 절단)
)
# [v4.0.0 Plan 11] F12 3칼럼 관측성 표준 6대 계층 + 외부 스트림
LAYERS = ("CORE", "INFRA", "PIPE", "UI", "CTRL", "WORK", "EXT")

# [v4.0.0 Plan 11] 모듈 접미사 1회 안전 제거 및 표준 실무 축약어 치환 규칙
SUFFIX_STRIP: tuple[str, ...] = ("_service", "_handler", "_overlay")
WORD_ABBREVIATIONS: tuple[tuple[str, str], ...] = (
    ("_coordinator", "_coord"),
    ("_manager", "_mgr"),
    ("_provisioning", "_prov"),
    ("_registry", "_reg"),
    ("signal", "sig"),
    ("library", "lib"),
    ("window", "win"),
    ("emitter", "emit"),
    ("provider", "prov"),
    ("recorder", "rec"),
    ("detector", "det"),
    ("integrity", "integ"),
    ("manifest", "mnfst"),
    ("format", "fmt"),
)


def sanitize_module_name(name: str, max_len: int = 13) -> str:
    """모듈명에서 역할 접미사를 제거하고 표준 축약어를 적용하여 13자 고정폭 내로 안착시킨다."""
    if not name:
        return "-"
    # 단계 1: 역할 접미사 1회 안전 제거 (이름 자체가 접미사인 경우 방어)
    for suffix in SUFFIX_STRIP:
        if name.endswith(suffix) and len(name) > len(suffix):
            name = name.removesuffix(suffix)
            break
    # 단계 2: 표준 실무 축약어 치환
    for old, new in WORD_ABBREVIATIONS:
        if old in name:
            name = name.replace(old, new)
    # 단계 3: 최대 길이(13자) 초과 방어 클램프
    if len(name) > max_len:
        return name[: max_len - 1] + "…"
    return name


# TUI 헤더는 TAG 단일 컬럼 9자 — core가 소유하고 ui는 재export한다(역참조 금지).
# F12/파일 타임스탬프는 log_mirror가 직접 찍는다. blanking은 폭 유지·내용만 공백.
TUI_TIMESTAMP_CHARS = 0
TUI_COLUMN_WIDTH = 9
TUI_COLUMN_GAP = 3
TUI_HEADER_CHARS = (
    TUI_TIMESTAMP_CHARS + TUI_COLUMN_WIDTH
)  # = 9


@dataclass(slots=True)
class LogEvent:
    """구조화된 로그 이벤트."""
    stage: str = "SYS"
    status: str = "OK"
    scope: str = "-"
    speed: str = "-"
    pct: float = None
    bar_frac: float = None
    # [Task 20] 다운로드량(NM) — msg 문자열 부착 금지, 렌더러가 조립한다.
    # 종전엔 발행자가 `f"{nm:>14} · {msg}"`로 msg에 박아넣어 TUI 요약과
    # F12 원문이 뒤섞였다. 값은 필드로만 전달한다 (pct/speed/bar_frac와 동일).
    nm: str = ""
    msg: str = ""
    # [E-1b] TUI 표시용 msg — 빈 문자열이면 msg 사용. F12/파일은 msg 원문.
    # _with_title이 (원문, 캡) 쌍으로 발행한다. spans와 동시 사용 금지 (현 발행처 0건).
    tui_msg: str = ""
    is_status: bool = False
    is_error: bool = False
    # [P3-17] 상세 원문 — TUI용 msg와 **분리**되어,F12 보존용으로 실린다.
    #
    # [왜 msg에 붙이지 않는가] TUI 컬럼 폭은 55자다(§4칸 미니멀). yt-dlp
    # 예외 원문은 300자를 넘긴다. msg에 붙이면 잘려서 또 원문을 잃는다.
    # → msg는 TUI용 짧은 요약으로 유지하고, 전문은 여기에 실어
    # 소비자가 F12를 채운다. 판정이 msg가 아니라 별도 필드로 가므로
    # (§12-48) 요약이 짧아져도 무해하다.
    detail: str = ""
    # [2026-10-06] TUI 인라인 토큰 하이라이트용 구조화 세그먼트 (문자열 역파싱 방지).
    # 형식: ((text, style_role), ...) — 파일/F12은 text만 이어 붙이고,
    # TUI는 style_role → 테마 색상 매핑으로 단순 투영한다 (LOGGING_POLICY §1 방법론).
    spans: tuple[tuple[str, str], ...] | None = None
    # [v4.0.0 Plan 11] F12 3칼럼 관측성 — 계층(LAYER) 및 SRP 모듈(MODULE)
    layer: str = ""
    module: str = ""
    # [v4.0.0] 로그 심각도 레벨 — DEBUG / INFO / WARN / ERROR (기본 INFO)
    level: str = "INFO"
    # [v4.0.0 Zero Redundancy] GUI 위젯에 이미 표시되는 감사 로그 (설정 저장, 쿠키 소스,
    # 폴더 변경, TXT 로드, 임시파일 정리, 락 경합, 앱 종료) — TUI 발행 배제, F12/파일 전용
    audit_only: bool = False
    # msg가 이미 표시 완성형(컬럼 포맷·원문)일 때 True — 뷰는 재포맷하지 않는다
    rendered: bool = False
    timestamp: str = field(default_factory=lambda: time.strftime("[%H:%M:%S]"))
    # 갱신형 로그의 소유 컴포넌트와 진행 중/마감 상태를 운반한다.
    component_id: str | None = None
    is_progress: bool = False
    # 직전 줄의 연속 facet이면 헤더를 공백으로 비운다.
    # ANAL 결과 3줄(제목→종류→포맷)에만 True — 라이프사이클 단계에는 주지 않는다.
    is_continuation: bool = False
    # 새 작업 큐의 첫 줄이면 렌더 시점에 구분 개행을 보증한다.
    # 동기 separator(run_analysis 직후)와 짝을 이루는 멱등 백스톱이다 —
    # analyzing 렌더가 비동기(raw 버스 경유)라 사이에 끼는 reflow·append가
    # `_pending_blank`를 죽이면 개행이 화면에서 사라진다 (취소 후 재분석
    # 실측: 버퍼에는 있고 화면에만 없음). 렌더 시점 삽입은 마지막 항목이
    # 이미 구분자면 건너뛰므로 정확히 1줄이 보장된다. F12/파일은 무시한다.
    new_queue: bool = False

    # 판정 플래그 — 발행자가 아는 사실을 실어 보내고 소비자는 읽기만 한다(status 파싱 금지).
    # [blocking] 입력을 막는가. True면 READY 게이트가 닫힌다.
    blocking: bool = False
    # [ready] 환경이 준비됐는가 — "Environment ready"의 유일한 출처.
    ready: bool = False
    # [degraded] 동작은 하나 품질이 낮다 — 게이트는 열고 문구는 정직하게.
    degraded: bool = False
    # [rebuild] 설치됐으나 재구성 필요 — "되살릴 대상"임을 알린다.
    rebuild: bool = False
    # [verbatim] 발행자가 조판을 끝낸 텍스트 — 렌더러는 중립색으로 그대로 찍는다.
    verbatim: bool = False
    # [슬롯 닫기] 진행 슬롯 제거 전용 — 줄을 남기지 않고 사라진다.
    # finalize가 결론 전에 쏜다. 성공 슬롯 잔류(99% 동결) 방지.
    close_slot: bool = False
    # [B2] 클릭 원자 참조 (완료 파일 경로) — 역파싱 없이 조회만 한다.
    media_ref: str | None = None
    # [TaskCard] 틱 발행자가 아는 표시 제목 — hook info_dict.title 원문.
    # 제목 없는 태스크(미분석 배치 멤버)가 카드 1행을 채우는 유일한 통로다.
    # 파싱이 아니라 구조 필드다 (§12-48).
    title: str = ""
    # [원인 코드] 분류 vocabulary(ErrorCode.value) — L3 원인 표시용.
    # 문자열 역추론 금지: 판정은 발행 시점에 끝나고 소비자는 매핑만 한다.
    error_code: str = ""
    # [분석 틱 분자/분모] enrich 진행 (n/N) 구조 운반 — 문자열 역파싱 방지 (§12-48).
    # 폴링 경과초와 한 줄에 공존한다 ("analyzing... · (n/m) · Ns").
    # 둘 다 None이면 낱분석 경과초만 ("analyzing... · Ns").
    progress_n: int | None = None
    progress_m: int | None = None

    # [Per-task Log] 태스크 귀속 키 — None이면 시스템/앱 로그.
    #
    # `component_id`(렌더링 슬롯)와는 역할이 다르다. 슬롯은 TUI의 제자리 갱신
    # 주소이고, 이 필드는 **라우팅 키**다: F12(전체)와 카드 로그를 가르는
    # 유일한 기준. 값은 `raw()`가 슬롯 접두사에서 파생한다
    # (`dl_task_<id>` → `<id>`, `dl_batch_<id>` → `batch:<id>`).
    task_id: str | None = None
    # [Per-task Log] 카드의 시작/완료 표식 — 문자열 상태 파싱 없이 선언한다.
    # 진행 하트비트(is_progress)와 구분되는 **사건**이므로, True면
    # is_progress 여부와 무관하게 파일·F12·카드 로그에 모두 남는다.
    lifecycle: bool = False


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
