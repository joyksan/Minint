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


# [v4.0.0][13] TUI 헤더 고정폭 — SSOT는 core에 있다.
#
#   STAGE(5) + gap(3) + STATUS(5) + gap(3) + SCOPE(5) = 21
#
# [v4.0.0][13 타임스탬프 제거] 종전에는 앞에 `[HH:MM:SS] `(11자)가 붙어
# 헤더가 32자였다. TUI는 **지금 이 순간 무슨 일이 일어나는지**를 보여주는
# 화면이라 절대시각 정보가 애초에 불필요했고, progress 틱마다 시각이 바뀌어
# 컬럼 앵커를 흔들었다. 그래서 TUI 헤더에서 시각을 뺀다.
#
# [F12은 유지 — 완전히 다른 조판 경로다] 타임스탬프는 상세 로그(F12)와 로그
# 파일에 그대로 남는다. F12은 `log_mirror.mirror_full_log()` 이 `time.strftime`를
# **직접 호출해** 시각을 찍고, `mirror_event_full()`은 LAYER/MODULE만 조판한다.
# 즉 TUI 포매터(`log_emitter_service`)를 공유하지 않으므로, 여기서 시각을 빼도
# F12은 무사하다. 그래서 `TUI_TIMESTAMP_CHARS` 는 이제 **0**이다.
#
# ui/log_console.py가 이 값을 import한다(core가 ui를 참조하면 계층이 뒤집힌다).
# 헤더를 공백으로 비울 때도 **길이는 그대로**여야 _render_clamp()의
# line[:5] 분리·TuiGridOverlay의 열 경계가 모두 살아 있다.
# content를 지우되 width는 지우지 않는 이유다.
# [2026-10-09] TUI는 SCOPE 단일 컬럼으로 축소 — stage/status는 F12/파일 전용.
# 왼쪽 여백 확보(폭 8)로 태그 풀네임 + 브랜드색을 둔다.
TUI_TIMESTAMP_CHARS = 0
TUI_COLUMN_WIDTH = 8
TUI_COLUMN_GAP = 3
TUI_HEADER_CHARS = (
    TUI_TIMESTAMP_CHARS + TUI_COLUMN_WIDTH
)  # = 8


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
    # [v3.13.0 BUG-26] 직전 줄의 연속 facet인가 — TUI 헤더(STAGE/STATUS/SCOPE)를
    # 공백으로 비운다.
    #
    # [v4.0.0][13] 종전에는 "타임스탬프는 남는다"는 예외가 있었으나 TUI에서
    # 시각이 제거되며 사라졌다. 남길 앵커가 없으므로 헤더 21자를 통째로 비운다.
    #
    # [사용자 지정] "로그출력된거로 판정식 세우지마. 로직에서 내보내는 시그널과
    # 플래그로 판정해" — 뷰는 이 플래그를 **표현만** 하고 판단하지 않는다.
    # 앞줄 문자열 비교도, 태그 묶음 추론도 하지 않는다(§12-43 BUG-25가 그
    # 판정식 때문에 개행이 ANAL 결과 줄 수에 종속됐었다).
    #
    # [사용 범위 — 발행자가 아는 사실]
    #   ANAL 결과 3줄: 제목 → 종류+가용성 → 포맷. 하나를 설명하는 세 facet이므로
    #   2·3번째 줄에 True를 준다. scope는 전부 플랫폼(YT/CHZ) — 3줄 모두
    #   '그 플랫폼의 메타데이터'라 하나의 scope가 정확하다.
    #   반대로 `RUN → WARN → FAIL`(CHZ 종료 라이브)은 **라이프사이클 3단계**로
    #   서로 다른 사건이다. True를 주지 않는다 — 헤더가 모두 살아야 읽힌다.
    is_continuation: bool = False

    # ── [v3.13.0] 판정 플래그 — 소비자는 status 문자열을 파싱하지 않는다 ──
    #
    # [왜 추가했나 — 실측 2026-09-28]
    #   종속성 판정이 `status in ("OK","SKIP","WARN")` 같은 **문자열 비교**로
    #   이뤄지고 있었다. 그래서 F12에 두 줄이 연달아 찍혔다:
    #       build needed          ← 실제로는 빌드 없음
    #       Environment ready     ← WARN을 성공으로 세고 출발
    #   표기(TUI 컬럼 태그)가 판정식이 되어버린 것이다 — §12-48이 금지한
    #   패턴의 확장이다. v3.13.0이 오류 분류는 ErrorCode로 근본 해결했지만,
    #   의존성 판정은 그 이전 설계가 그대로 남아 있었다.
    #
    # [계약] 이 플래그들은 **발행자가 아는 사실**이다. 소비자는 읽기만 한다.
    #   is_error가 "표시 색을 정한다"의 성격인 것과 같다 — 게이트를 열지,
    #   준비됐다고 말하지를 정하는 것은 발행자만 안다.
    #
    # [blocking] 입력을 막는가. True면 READY 게이트가 닫힌다.
    #   "곧 수급한다"는 준비가 아니다. 종전 `status in ("FAIL","FETCH")`
    #   문자열 비교가 이 한 비트로 대체된다.
    blocking: bool = False
    # [ready] 환경이 준비됐는가. TUI/F12의 "Environment ready"는 이
    #   플래그 하나에서만 나온다. 종전은 WARN까지 통과시켜 "build needed"
    #   인데도 ready가 났다.
    ready: bool = False
    # [degraded] 동작은 하지만 품질/성능이 낮다. 준비 완료와 실패 사이 —
    #   게이트는 열어두되 문구를 정직하게 한다.
    degraded: bool = False
    # [rebuild] 이미 설치돼 있으나 **재구성이 필요하다**(빌드 산출물 없음,
    #   버전 stale 등). "닫힌 게 아니라 되살릴 대상"이라는 사실을
    #   소비자에게 알린다 — 종전엔 WARN 문자열로 뭉뚱그렸다.
    rebuild: bool = False
    # [2026-10-07 verbatim 블록] 발행자가 조판을 끝낸 텍스트 — 렌더러는
    # 색·구조를 추론하지 않고 중립색으로 그대로 찍고, 그리드 오버레이는
    # 이 행을 건너뛴다. 포맷 선택 표 같은 완성 블록용 (제9원칙).
    verbatim: bool = False
    # [슬롯 닫기] 진행 슬롯 제거 전용 — 줄을 남기지 않고 사라진다.
    # finalize가 결론 전에 쏜다. 성공 슬롯 잔류(99% 동결) 방지.
    close_slot: bool = False
    # [B2] 클릭 원자 참조 (완료 파일 경로) — 블록 userData에 저장한다.
    # 종전 클릭은 렌더 텍스트 부분일치로 경로를 역추출해 동명 파일을 오매칭했다.
    # 발행자가 아는 경로를 그대로 실어 보내면 소비자는 조회만 한다(역파싱 금지).
    media_ref: str | None = None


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
