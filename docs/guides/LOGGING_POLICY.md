# LOGGING_POLICY.md — Minint 로그 정책 및 작성 가이드 (v4.0.0)

> **상위 인덱스**: [HANDOVER.md](../HANDOVER.md)  
> **관련 문서**: [DEVELOPMENT_GUARDRAILS.md](DEVELOPMENT_GUARDRAILS.md) │ [core_pipeline_architecture.md](../architecture/core_pipeline_architecture.md) │ [ui_and_signal_map.md](../architecture/ui_and_signal_map.md)  
> **관련 플랜**: [`[v4.0.0][9]single_emit_dual_projection_logging_plan.md`](../../tasks/archive/[v4.0.0][9]single_emit_dual_projection_logging_plan.md) (완료·archive) · [`[v4.0.0][12]pixel_rendered_format_picker_plan.md`](../../tasks/active/[v4.0.0][12]pixel_rendered_format_picker_plan.md) (후속 UI 계획)
> **근거 리포트**: [`20261004_APP_LOGGING_SYSTEM_AUDIT_REPORT.md`](../../tasks/reports/20261004_APP_LOGGING_SYSTEM_AUDIT_REPORT.md)

---

## 1. 단일 발행-이원 투영 (Single Emit, Dual Projection)

Minint v4.0.0은 발행자가 수동으로 채널을 분기하던 구형 방식을 폐기하고, 단일 이벤트 발행 시 중앙 디스패처가 속성에 따라 TUI 콘솔과 F12/파일 채널로 자동 분기하는 **단일 발행-이원 투영** 아키텍처를 채택한다.

```text
history = 파일 전량 ⊇ F12(full) = (is_progress=False 전량) ⊇ TUI(concise) = (not audit_only ∧ level != "DEBUG")
```

- **단일 진입점**: 모든 발행자는 오직 `raw_log.raw(LogEvent)` 1회만 호출한다.
- **자동 투영 판정 (`to_tui=None`)**: `raw()`의 `to_tui` 기본값은 `None`이며, 디스패처가 이벤트 속성에 따라 채널을 자동 판정한다.
  - **F12 및 영구 파일 로그 (`to_f12`)**: `not event.is_progress` (진행률 틱 외에는 audit_only 포함 모든 이벤트 100% 영구 보존).
  - **TUI 콘솔 (`to_tui_resolved`)**: `to_tui is None`일 때 `(not event.audit_only) and (event.level != "DEBUG")`.
  - 명시적 `to_tui=True/False`는 하위 호환 및 강제 오버라이드용으로만 지원한다.
- 콘텐츠 정규식이나 문자열 판정 기반의 뷰 라우팅은 엄격히 금지한다.
- **방법론 (생산 시점 세그먼트 발행)**: 인라인 하이라이트가 필요하면 발행 시점에
  `(text, style_role)` 세그먼트(`LogEvent.spans`)로 텍스트와 역할을 확정해 넘긴다.
  파일/F12 채널은 `text`만 이어 붙여 순수 텍스트로 기록하고, TUI는 `style_role`을
  보고 테마 색상을 입힌다. 렌더러는 완성된 `msg` 문자열을 정규식·슬라이싱·`isdigit()`
  등으로 다시 쪼개어 의미를 추론하지 않는다.
- **TUI는 로그가 아니라 HUD다**: 에러도 TUI에는 상태 한 줄(간결 원인)만 남기고,
  원인·근거는 `detail`로 F12/파일에 격리한다. TUI가 원인을 말하기 시작하면 F12의 존재 이유가 사라진다.

### 1.1 진행률 하트비트는 TUI 전용 (v3.12.7)

**`is_progress=True` 이벤트는 F12에 적재하지 않는다.** 구현은 `core/raw_log.py`의 `to_f12 = not event.is_progress` 단 1곳에서 통제된다.

| 구분 | TUI (콘솔 뷰) | F12 (상세 로그 뷰) 및 파일 |
| --- | --- | --- |
| **목적** | 지금 진행 상황의 실시간 시각 피드백 | CLI / Network / 예외 **원문 감사** 보관 |
| **갱신 방식** | `component_id`로 제자리 덮어쓰기 (In-place) | append-only 누적 |
| **판독성** | 컴포넌트당 1줄, 현재 진행률 명확 | 4개 바가 뒤섞이지 않고 상태 전이만 기록 |

- 의존성은 병렬로 다운로드된다(`ParallelDownloader`, `max_concurrent=5`). 0.15초 간격의 하트비트가 F12에 쌓이면 컴포넌트 간 로그가 뒤섞여 F12의 본래 목적인 "원문 감사"가 불가능해진다.
- **무엇이 그대로 남는가**:
  - TUI: 진행률 바 전문 (컴포넌트별 제자리 갱신)
  - F12 / 파일: `HTTP GET`/`resolved`/`extracting`/`$ cmd --version`/`verified` 원문
  - F12 / 파일: `is_progress=False`인 상태 전이 (`ytdlp installed`, `download failed`, 마감 요약)

### 1.2 TUI Zero Redundancy (무중복성) 정책 (v4.0.0)

GUI 위젯(헤더 레이블, 설정 다이얼로그, URL 입력창 등)에 이미 실시간으로 반영되는 정보와 백그라운드 내부 작업은 **TUI 콘솔 발행을 전면 배제(`audit_only=True`)**하고 F12 콘솔 및 영구 파일 로그(`logs/minint_*.log`)에만 투영한다.

- **TUI 배제 대상 (감사 전용)**:
  - 설정 변경 저장 (`CFG`): `set download_path=...`, `set container=mp4`
  - 쿠키 소스 로드/선택 (`COOK`): `browser cookie active: chrome`
  - 다운로드 폴더 변경 (`PATH`): `download dir set: C:\Downloads`
  - 일괄 TXT 로드 (`TXT`): `loaded 12 urls from list.txt`
  - 임시 파일 정리 (`CLEAN`): `purged 3 temporary artifacts`
  - 락 경합 대기 (`LOCK`): `waiting for concurrent provisioning...`
  - 앱 정상 종료 마커 (`MAIN`): `application shutdown completed (0ms)`
- **TUI 표출 대상**: 오직 사용자에게 지금 파이프라인에서 무슨 일이 일어나고 있는지(작업 시작, 진행률 바, 분석 결과, 완료 선언, 비치명적 경고, 실패 원인)만 극도로 콤팩트하게 전달한다.

### 1.3 저장 전량성(Storage)과 뷰 갱신(View)의 분리

- **영구 기록 (File/Storage)**: 모든 CLI 명령어, 표준 출력/에러, 네트워크 트랜잭션, 트레이스백은 단 한 줄의 누락 없이 파일(`logs/minint_*.log`)에 순차 append된다.
- **화면 표시 (GUI View)**: F12 창(`VerboseLogWindow`)과 내부 버퍼는 진행률 틱을 수천 줄의 새 줄로 개행하지 않는다. `component_id`가 부여된 진행 틱은 뷰 계층에서 반드시 제자리 갱신으로 처리된다.

### 1.4 포맷 선택기 라이프사이클의 채널 분리

- 포맷 선택기는 메인 TUI 콘솔 viewport 내부에서만 표시되며, 별도 모달 창을
  생성하지 않는다.
- 사용자가 선택을 확정하거나 취소했다는 라이프사이클 원문은 F12와 파일 로그에
  남기고, 메인 TUI에는 별도의 성공/취소 로그를 추가하지 않는다.
- 확정 결과는 `analysis-stream-spec` component를 제자리 갱신해 분석 카드의
  두 번째 줄에 표시한다. 새 로그 행을 추가해 분석 카드를 세 줄로 늘리지 않는다.
- 후속 픽셀 캔버스 전환에서도 이 채널 계약은 유지하며, 렌더링 방식 변경이
  로그 라우팅 판정을 바꾸지 않는다.

---

## 2. 고정 칼럼 로그 규격

### 2.1 기본 포맷

```text
TUI : TAG      │ MSG
F12 : [HH:MM:SS] STAGE STATUS SCOPE   MSG
```

- `TIMESTAMP`: `[HH:MM:SS]` 10자 고정, 말단 렌더러에서 1회만 단일 스탬프 생성.
- **F12 전주 토큰 (2026-10-09, TAG 9자 — 2026-10-13)**: F12 창과 영구 로그 파일에는 `STAGE(5) STATUS(5) TAG(9)` 토큰이 전주된다 —
  `[13:49:20] DEPS  FAIL  YT-DLP    download failed`. 발행의 53%가 F12 전용이라 창에 어휘가 없으면
  "어느 단계·무슨 상태"를 알 수 없었다(`log_emitter.f12_token`). 대괄호 없음 — 폭 패딩 + 공백 정렬.
- `STAGE`/`STATUS`: F12/파일 전용 어휘(§2.2·§2.3). TUI 미렌더.
- `TAG`: 8자 고정 좌측 정렬. 표시명 풀네임(`YOUTUBE`·`CHZZK`·`YT-DLP`·`FFMPEG`·`BGUTIL`…) — `TAG_DISPLAY`(§2.4).
  STAGE/STATUS는 TUI에서 렌더하지 않는다 (F12/파일 전용 어휘로 격하, 2026-10-09).
- 열 나눔에 글리프 기호(`│`·`[]`)를 쓰지 않는다 — 고정폭 패딩 계약으로 정렬한다.
- `MSG`: 가변 텍스트, 폭 예산 초과 시 오른쪽(tail)을 절단하고 `…`를 끝에 붙임 (TUI 기준 최대 55자 내외 권장).
- `SPEC` 컬럼 폐지: 미디어/버전 메타데이터는 MSG 전두부 태그(`[1080p30]`, `[v2026.8.19]`)로 흡수.
- 빈 MSG에는 꼬리 구분자(`│`)를 출력하지 않음.

**컬럼 오프셋 (실측 기준)**:
```text
[13:49:20] ANAL    OK      YT      [ 침착맨 ] · 침착맨의 고요한 침묵 VOD
0123456789012345678901234567890123456789
          ^STAGE   ^STATUS  ^SCOPE  ^MSG
```
`TAG[0:9]` · gap[9:12] · `MSG[12:]`

### 2.2 STAGE 값 (8종 — F12/파일 전용 어휘)

- `SYS`: 시스템 생명주기 및 환경 관리
- `DEPS`: 의존성 검증, 수급 및 무결성 체크
- `ANAL`: 메타데이터 및 스트림 분석
- `DL`: 다운로드 파이프라인
- `LIVE`: 실시간 스트림 녹화
- `MERG`: 스트림 믹싱 및 컨테이너 변환 (FFmpeg)
- `BATCH`: 배치 파일 및 다중 작업 처리
- `POT`: PO Token 서버 및 Provider 생명주기

### 2.3 STATUS 값 (10종 — F12/파일 전용 어휘, 색은 verdict)

- `READY`: 준비 완료 및 사용자 입력 대기
- `RUN`: 단위 작업 진행 중 (대기 및 큐잉 포함)
- `FETCH`: 의존성 수급 진행 중 (첫 실행 게이트 — 흰색 렌더링)
- `OK`: 단위 작업 성공
- `DONE`: 전체 시퀀스 정상 종료
- `SKIP`: 조건 미충족에 따른 건너뛰기
- `WARN`: 비치명적 경고 (자동 재시도 또는 폴백 가동) — **주황 전용**. `degraded`/`rebuild` 플래그를 동반해야 한다(§5.1).
  플래그 없이 `WARN`를 쓰면 흰색으로 렌더되어 태그가 색을 거짓말한다(2026-10-09 실측: WARN 14행 중 흰색 9행).
  흰색 고지는 `READY`/`SKIP`/`OK` 중 사실에 맞는 것을 쓴다.
- `FAIL`: 단위/전체 작업 실패
- `ABORT`: 사용자 명시적 취소 (ESC 등)
- `END`: 스트림 세션 정상 종료

> `WAIT`는 독립 STATUS로 추가하지 않고 `RUN` 또는 `WARN`으로 수용함.

### 2.4 TAG 값 (정식 집합, 8자 규격 — `TAG_DISPLAY` SSOT)

| 역할 | TAG 표시명 | 원값 | 브랜드색 |
| --- | --- | --- | --- |
| **SITE** | `YOUTUBE`, `CHZZK`, `TWITCH`, `TIKTOK`, `NAVER`, `AFREECA`, `FACEBOOK`, `BILIBILI` | `YT`, `CHZ`/`CHZZK`, `TW`, `TIKT`, `NAV`, `AFTV`, `FB`, `BILI` | 유튜브 `#FF5252`(톤다운, 순수 `#FF0000`) · 치지직 `#00E59A`(톤다운, 순수 `#00FFA3`) · 트위치 `#9146FF` · 틱톡 `#25F4EE` · 네이버 `#03C75A` · SOOP `#0080FF` · 빌리빌리 `#FB7299` · 페북 `#1877F2` |
| **SITE (예외)** | `IG`, `X`, `FACEBOOK` 등 | 그대로 | 흰색 — 8자 상한 초과(`INSTAGRAM` 9자), 브랜드 무색, 또는 근접충돌(SOUP-FB Δ28) |
| **ENGINE** | `YT-DLP`, `FFMPEG`, `BGUTIL`, `NODE`, `POT` | `YTDL`, `FFMP`, `BGUT`, `NODE`, `POT` | 흰색 — 브랜드색은 SITE 8종만 |
| **JOB** | `LIVE`, `HEAL`, `SETUP` | 그대로 | 흰색 |
| **SYS/감사** | `(blank)`(원값 `MAIN` 포함), `RAW`, `NET`, `TXT` 등 | 그대로 | 흰색 — F12 전용이 대다수 |

- 색 규칙: 브랜드색은 태그 토큰에만, verdict 중립줄에만. 에러줄은 태그 브랜드 유지 + 본문 빨강, 복구줄은 전행 주황이 덮어쓴다.
- 미등록 scope는 앞 8자로 절단되므로, 신규 scope는 반드시 위 표(`TAG_DISPLAY`)에 등록 후 사용해야 한다.
- **브랜드 1회 (작업 블록)**: 하나의 작업은 브랜드 태그를 한 번만 낸다.
  opener(분석 타이틀·▪ 배치줄)가 브랜드를 맡고, 스펙·진행·경고·결론 등
  후속줄은 `is_continuation=True` 선언으로 TAG를 비운다. 렌더러가 이전 줄을
  읽어 묶는 추론은 금지 — 발행자가 선언한다(§12-48). F12/파일 토큰은 유지.

### 2.5 의존성 self-healing 투영 계약 (v4.0.0 목표)

- 정상 POT prewarm은 `POT │ OK │ POT │ server staged` 의미를 유지한다. `HEAL`
  scope는 실제 손상 복구에만 사용한다.
- 수급(첫수급·치유·갱신) 진행은 **HUD 블록 하나**에 모인다. 브랜드 헤더
  바로 아래에 진행 1줄(바)이 시드되고, 완료는 컴포넌트당 스탬프 1줄로
  그 **위**에 쌓인다. 배치가 끝나면 바는 사라지고 스탬프만 남는다.
  진행 줄을 카드 위/아래에 끼워 넣지 않는다 — 꼬리는 카드 아래다.
- 같은 컴포넌트의 progress 이벤트는 새 로그 줄을 무한 생성하지 않고
  `component_id` 기준 기존 슬롯을 제자리 갱신한다.
- 성공 마감(에러 아님)은 슬롯을 화면에서 제거한다 — 잔류하지 않는다.
  실패 마감은 빨강으로 확정해 남긴다. F12·파일에는 전량 남는다.
- TUI에는 `msg` 요약만, F12/영구 로그에는 `detail` 원문을 보낸다.
- 독립적인 Healing HUD/팝업 위젯은 사용하지 않는다.

---

## 3. 진행률 바 조판 규격

### 3.1 확정 진행률 바 (Sleek Dash & Head)

```text
<GAUGE> · <PCT>% · <SPEED> · <NM> · <MSG>
```

- **순서**: `GAUGE → PCT → SPEED → NM → MSG`
- `GAUGE`: **고정 16블록** (Sleek Dash & Head 프레임리스) — **선두 배치**
  - Filled `━` (U+2501) · Head `╸` (U+2578) · Empty `┈` (U+2508)
  - 예: `━━━━━━━╸┈┈┈┈┈┈┈┈` (65%)
  - **색상 토큰 (`spans`)**:
    - `bar_filled`: `#E5E5E5`
    - `bar_head`: `#00D8B4` (시그니처 민트)
    - `bar_empty`: `#383838` (다크 딤 트랙)
- `PCT`: 3폭 숫자 + `%` = **총 4폭** 우측 정렬 (`0%`, `65%`, `100%`)
- `SPEED`: 짧으면 **8폭** 우측 정렬 (`12.4M/s`), 길면 절단 없이 그대로 (`0.10 MB/s`) — 앞자리 슬라이스 금지. `M/s` 형식(공백 없음) 통일
- `NM`: 다운로드량(`47.6/47.6 MB`) — DEPS 경로 전용, 14폭 우측 정렬
- **원칙**: 발행자는 수치를 `LogEvent` 필드(`pct`, `speed`, `bar_frac`)로만 실어 보내고, 조립은 렌더러가 단일 지점에서 수행한다 (`spans` 보존 파이프라인 필수).

### 3.2 불확정 바운싱 펄스 바 (Bouncing Pulse Bar)

총량(전체 파일 크기나 종료 시점)을 사전에 알 수 없는 무기한 진행 작업(예: 실시간 라이브 스트림 녹화, Node.js 빌드, npm 패키지 컴파일 등)에 적용하는 활동성 인디케이터 규격.

```text
<BOUNCE_GAUGE> · <SPEED> · <MSG>
```

- **SSOT 함수**: `minint.foundation.diagnostics.log_emitter_service.make_bouncing_bar(step: int, width: int = 16, block_size: int = 4) -> str`
- **글리프 규격**:
  - Track `─` (U+2500) 위를 4블록 펄스 헤드 `━` (U+2501)가 왕복(Bounce) 이동.
  - 고정 폭: 16블록 (`span = width - block_size = 12`, 왕복 주기 24틱).
  - 예시: `───━━━━─────────` (step에 따라 좌우로 유려하게 이동)
- **조판 원칙**:
  - 분모가 존재하지 않으므로 백분율 왜곡 방지를 위해 `pct`와 `bar_frac`는 `None`으로 비워두고, `msg` 전두부에 게이지 문자열로 직접 조립하여 전송한다.
  - TUI 콘솔 제자리 갱신(`component_id` 지정 및 `is_progress=True`)을 통해 단일 행 내에서 왕복 애니메이션을 실현한다.
  - **애니메이션 주기**: 100ms 간격으로 스텝 갱신 (왕복 24스텝이 약 2.4초에 걸쳐 부드럽고 매끄럽게 핑퐁). 네트워크 청크 수신 지연과 무관하게 독립 타이머 주기로 갱신하여 멈춤 없는 생동감 보장.
  - **취소(Abort) 보존 정책**: 취소 시에도 펄스 바 행을 단순 텍스트로 밀어버리지 않고 바 자체를 보존하며 `<BOUNCE_GAUGE> · user canceled` 형태로 갱신한다.
  - **재시작(Resume) 정책**: 유저가 다운로드를 재개할 때는 슬롯을 재생성하지 않고 동일 행에서 step 0부터 다시 펄스를 출발시킨다.
  - **녹화물 충돌 방지 정책**: 이전 부분 녹화 파일이 디스크에 존재할 경우 같은 라이브를 재녹화하더라도 이전 파일을 덮어쓰지 않고 `(1)`, `(2)` 접미사(`broadcast (1).mp4`)를 붙여 이전 결과물을 영구 보존한다.
  - **라이브 세션 결론 통계 규격 (유튜브/치지직 단일 통합 규격 — 안 3 확정)**:
    - 동일 라이브 스트림에 대해 유저가 중단·재개·완주를 거치는 전체 세션 동안 통계(`partial_saved`, `fail`, `success`)를 누적 관리한다.
    - **스트림 정상 종료 완주 (무중단)**: `end live stream (success: 1)`
    - **스트림 종료 저장 실패**: `end live stream (fail: 1)`
    - **유저 명시적 중단 (1회)**: `finished (partial saved: 1)`
    - **재개 후 다시 중단 (2회)**: `finished (partial saved: 2)`
    - **재개 후 중단인데 실패 섞임**: `finished (partial saved: 2 fail: 1)`
    - **중단(3회) 후 재개하여 스트림 종료 완주**: `end live stream (partial saved: 3 fail: 1)`
  - **결론 슬롯 5단계 생명주기 및 조판 규격 (단어 중복 배제 + 세이브 수치 투영)**:
    ```text
    1. 최초 녹화 시작 (시드)     : in progress...
    2. 유저 명시적 중단 (Abort)  : finished (partial saved: 1)
    3. 다운로드 재개 (재시작 시드): restarting... (partial saved: 1)
    4. 네트워크 청크 수신 개시   : in progress... (partial saved: 1)
    5. 방송 최종 종료 (완주)     : end live stream (partial saved: 1)
    ```
    - 상단 진행 행에 이미 `━━━━──────────── · recording`이 존재하므로 하단 슬롯에 `recording` 단어를 중복하지 않고 `in progress...` 단일 어휘를 유지한다.
    - 재시작 즉시 이전 세이브/실패 건수를 투영하여 사용자에게 명확한 진행 상황을 전달한다.
  - **초기 시드 0% 빈 바 완전 배제**: 치지직 및 유튜브 라이브 모두 시작 첫 프레임부터 `make_bouncing_bar(0) · recording`으로 펄스바를 즉시 시딩하여 빈 bar(`┈┈┈┈ · 0%`) 플래시를 원천 차단한다.

---

## 4. URL 분석 결과 마감 규격: Clean 2-Line (v4.0.0)

과거 v3.13.0의 난잡한 3줄 마감(`AVAIL` 독립 노출, FourCC 내부 코드 노출)을 폐기하고, 아스키 컬럼 구분자(`│`) 기반의 **Clean 2-Line 규격**으로 일원화한다.

```text
[13:41:49] ANAL │ OK    │ YT    │ [ 침착맨 ] · 침착맨의 고요한 침묵 VOD (12 videos)
                │       │       │ 1080p60 · 13.0M │ AV1 (1080p60)   │ OPUS (160k)     │ VOD
```

| 라인 | STAGE │ STATUS │ SCOPE | MSG 구성 및 조판 규칙 |
| :---: | :---: | :---: | :---: | :--- |
| **1행** | `ANAL` | `OK` | `YT`/`CHZ` | `[채널명] · 영상 제목` (단일 영상)<br>`[채널명] · 재생목록 제목 (N videos)` (재생목록) |
| **2행** | (공백) | (공백) | (공백) | `is_continuation=True` 적용하여 앞단 헤더 공백 처리.<br>`{해상도·비트레이트} │ {비디오코덱} │ {오디오코덱} │ {미디어종류}`<br>• FourCC 코드(`avc1...`, `mp4a...`) 생략하고 표준 약어(`AV1`, `VP9`, `H264`, `OPUS`, `AAC`) 표기<br>• 종류별 색: VOD 파랑·SHORTS 주황·LIVE 민트·Playlist 연보라·CLIP/AUDIO slate (2026-10-09)<br>• 가용성(`public` 등) 표기 폐지 — 기본값은 정보가 아니고 제한은 쿠키 팝업+에러가 알림<br>• 대괄호 남발 배제 |

- 분석 진행 중 1행: `ANAL │ RUN │ <PLAT> │ analyzing...` 단일 문구 유지.
- 2행 스펙 줄 조판 원칙: 비디오/오디오 스트림 태그(`[399 AV1 311k]`, `[251-0 OPUS 129k]`)는
  UI 렌더러가 정규식으로 코덱 번호를 판별하지 않으며, `format_analysis_card()` 단계에서
  포맷 ID와 일반 텍스트가 분리된 토큰 튜플(`spans`)로 발행된다. 렌더러는 역할 매핑만 수행한다.
- 수동 포맷 선택 모드(`pick_format=True`) 활성화 시에도 TUI 콘솔 버퍼에 텍스트를 덤프하지 않으며, **Qt 네이티브 픽셀 오버레이(`FormatPickerOverlay`)**가 독립 위젯으로 렌더링된다. 선택 확정 시 2행의 스펙만 실시간 갱신되어 콘솔 텍스트 오염을 0%로 유지한다.

---

## 5. 구조화된 `LogEvent` 스키마 및 작성 9대 철칙

### 5.1 `LogEvent` 스키마 SSOT (`minint/core/diagnostics/log_event.py`)

```python
@dataclass(slots=True)
class LogEvent:
    stage: str = "SYS"
    status: str = "OK"
    scope: str = "-"
    msg: str = ""
    detail: str = ""           # [v4.0.0] F12/파일 전용 원문 트레이스/CLI출력/HTTP헤더 보관
    # [2026-10-06] TUI 인라인 토큰 하이라이트용 구조화 세그먼트 (문자열 역파싱 방지).
    # 형식: ((text, style_role), ...) — 예: (("[", "struct"), ("399", "format_id"), (" AV1 311k]", "value")).
    # 파일/F12은 text만 이어 붙이고, TUI는 style_role → 테마 색상 매핑으로 단순 투영한다.
    spans: tuple[tuple[str, str], ...] | None = None
    level: str = "INFO"        # [v4.0.0] 로그 심각도: DEBUG / INFO / WARN / ERROR
    audit_only: bool = False   # [v4.0.0] TUI 배제, F12 및 영구 파일 전용 감사 로그 플래그
    rendered: bool = False     # 표시 완성형 문자열 플래그
    timestamp: str = ...       # [HH:MM:SS]
    component_id: str | None = None
    is_progress: bool = False  # 진행률 틱 플래그 (F12 적재 배제)
    is_status: bool = False    # 제자리 갱신 플래그
    is_continuation: bool = False  # 직전 줄의 연속 facet 플래그 (헤더 공백화)
    is_error: bool = False
```

### 5.2 신규 기능 개발 시 로그 작성 9대 철칙

1. **로그 발행 단일 진입점 (Single Entry Point)**:
   - 모든 로그는 반드시 `raw_log.raw(LogEvent)` 단일 버스를 통해서만 발행한다.
   - `log_history.log()` 직접 호출, UI 위젯 직접 조작, 워커 스레드 임의 시그널 신설을 엄금한다.
2. **4컬럼 규격 및 정식 어휘 엄격 준수**:
   - `[HH:MM:SS] STAGE │ STATUS │ SCOPE │ MSG` 포맷을 준수한다.
   - 허용된 STAGE(8종), STATUS(10종), 정식 SCOPE 집합을 반드시 사용한다.
3. **`msg`와 `detail`의 엄격한 분리**:
   - `msg`는 TUI 4컬럼 폭 예산(55자 내외)에 맞춘 콤팩트한 1줄 요약으로 유지한다.
   - 수백 줄에 달하는 subprocess CLI 전체 출력, stderr, HTTP 헤더, 파이썬 트레이스백은 반드시 `detail` 필드에 동봉하여 F12/파일로 격리한다.
4. **TUI Zero Redundancy 준수 (`audit_only=True`)**:
   - UI 위젯에 이미 표시되는 정보(설정 저장, 쿠키 소스 로드, 다운로드 폴더 변경, TXT 로드)나 백그라운드 작업(클리너, 락 대기, 앱 종료)은 반드시 `audit_only=True`로 발행한다.
5. **철저한 영문 미니멀 규격 (No Korean in TUI)**:
   - TUI 콘솔 출력에 한글 문장형 텍스트를 출력하는 것을 엄금한다. 모든 상태와 메시지는 정형화된 영문 미니멀 어휘(`heal failed`, `already intact`, `provisioning ready` 등)로 작성한다.
6. **1타임스탬프 1정보 (Single Information per Line)**:
   - 한 줄에 콤마로 연결된 긴 배열 덤프를 금지하며, 독립된 이벤트로 발행한다.
7. **에러 로그 표준 규격 (`<간결 원인> → <진행/액션>`)**:
   - 포맷: `[HH:MM:SS] STAGE │ STATUS │ SCOPE │ <간결 원인> → <진행/액션>`
   - 저수준 예외 원문은 TUI에서 배제하고 `detail` 필드로 격리한다.
   - TUI 전용 액션 문구(`check logs (F12)` 등)는 F12/파일 문구와 분리한다.
     같은 `msg`를 양 채널에 그대로 투영하면 F12에서 "F12를 확인하라"는 자기지시문이
     튀어나오는 잔재가 된다. 액션 문구는 TUI 스팬(`spans`) 또는 TUI 전용 발행으로 싣고,
     F12/파일에는 원문·근거를 남긴다.
8. **앱 종료 시 무지연 마커 (Zero Delay Exit Marker)**:
   - 앱 종료 시 화면 지연(sleep) 없이 `raw_log.raw(LogEvent(stage="SYS", status="END", scope="MAIN", msg="application shutdown completed", audit_only=True))`를 0ms 즉시 flush 기록한다.
9. **렌더러 역추론 금지 및 세그먼트 발행 원칙 (No Reverse-Parsing in View)**:
   - 렌더링 계층(`ConciseLogConsole` 등)에서 완성된 `msg` 문자열을 정규식, 슬라이싱,
     `isdigit()` 등으로 다시 쪼개어 서식을 추론하는 행위를 엄금한다.
     실측 반례: 스펙 줄 `[251-0 OPUS 129k]` — `fid.isdigit()` 판정이 하이픈 포함 ID를
     탈락시켜 라벤더 강조가 동작하지 않았다 (`minint/ui/log_console.py` `_spec_id_segments`).
   - 포맷 ID, 지표값, 구조 기호 등 인라인 하이라이트가 필요하면 발행 계층(예: `media.py`)에서
     `spans: tuple[tuple[str, str], ...]` 형태로 텍스트와 역할(Role)을 확정하여 `LogEvent`에 실어 보낸다.
   - 디스패처/렌더러는 전달받은 세그먼트의 의미를 재검증하지 않고 매핑된 테마 색상으로 단순 투영만 수행한다.

---

## 6. 외부툴 설정 규칙

- **설정 fit 규칙 (`client_opts`)**:
  - 모든 외부툴 가변 설정은 `foundation.config.default_config()` 키가 유일한 스위치임.
  - 새 키 추가 시: (1) `default_config` 기본값 (2) `_apply_*` 헬퍼 (3) `dialogs/settings.py` UI 3점 세트 동시 반영.

---

## 7. 앱 전수 로깅 실측 기준선 및 교정 이력

### 7.1 Zero Redundancy 감사 로그 정규화 규격표

| # | 감사 영역 | 발생 컴포넌트 | 정규화된 단일 발행 규격 | 투영 채널 |
| :-: | :--- | :--- | :--- | :---: |
| 1 | **설정 변경 저장** | `SettingsDialog._apply_change` | `SYS │ OK │ CFG │ set {k}={v}` (`audit_only=True`) | F12 + File |
| 2 | **쿠키 소스 활성화** | `CookieSelectDialog.accept` | `AUTH │ OK │ COOK │ cookie source active: {label}` (`audit_only=True`) | F12 + File |
| 3 | **다운로드 폴더 변경** | `MainWindow` | `SYS │ OK │ PATH │ download dir set: {name}` (`audit_only=True`) | F12 + File |
| 4 | **일괄 TXT 로드** | `MainWindow` | `BATCH │ OK │ TXT │ loaded {n} urls from {filename}` (`audit_only=True`) | F12 + File |
| 5 | **임시 파일 자동 정리** | `cleaner.py` | `DISK │ OK │ CLEAN │ purged {n} temporary artifacts` (`audit_only=True`) | F12 + File |
| 6 | **프로비저닝 락 대기** | `provisioning_lock.py` | `DEPS │ RUN │ LOCK │ provisioning lock contention waited {n}s` (`audit_only=True`) | F12 + File |
| 7 | **앱 정상 종료 마커** | `MainWindow.closeEvent` | `SYS │ END │ MAIN │ application shutdown completed` (`audit_only=True`) | F12 + File |

### 7.2 한글 로그 15건 영문 미니멀 규격 교정 완료 이력 (v4.0.0 플랜 [9] 반영)

| # | 발생 파일 및 라인 | 기존 한글 로그 (위반) | 교정 완료된 영문 규격 | 표준 포맷 (4컬럼) | 상태 |
| :-: | :--- | :--- | :--- | :---: | :---: |
| 1 | `youtube_vod.py:211` | `f"{label} 자가치유 실패"` | `heal failed` | `DL │ FAIL │ HEAL` | **교정 완료** |
| 2 | `youtube_vod.py:219` | `f"{label} 이미 정상"` | `already intact` | `DL │ OK │ HEAL` | **교정 완료** |
| 3 | `youtube_vod.py:234` | `"전체 자가치유 실패"` | `all provisioning failed` | `DL │ FAIL │ HEAL` | **교정 완료** |
| 4 | `youtube_vod.py:239` | `f"전체 자가치유 완료 ({len(ok)}건)"` | `provisioning ready ({len(ok)})` | `DL │ OK │ HEAL` | **교정 완료** |
| 5 | `youtube_vod.py:249` | `f"{label} 자가치유 실패"` | `component heal failed` | `DL │ FAIL │ HEAL` | **교정 완료** |
| 6 | `youtube_vod.py:254` | `f"{label} 자가치유 완료"` | `component ready` | `DL │ OK │ HEAL` | **교정 완료** |
| 7 | `youtube_vod.py:302` | `f"{sig.component} 자가치유 시작"` | `healing started` | `DL │ WARN │ HEAL` | **교정 완료** |
| 8 | `youtube_vod.py:402` | `"봇 차단 — 순정 폴백 소진"` | `bot blocked — fallback exhausted` | `DL │ WARN │ YT` | **교정 완료** |
| 9 | `youtube_vod.py:405` | `f"다운로드 실패: {err}"` | `download failed: {err_summary}` | `DL │ FAIL │ YT` | **교정 완료** |
| 10 | `chzzk.py:47` | `f"HTTP 다운로드 실패: {ex}"` | `http stream error: {ex_name}` | `DL │ FAIL │ CHZ` | **교정 완료** |
| 11 | `chzzk.py:60` | `f"Chzzk API 분석 실패: {ex}"` | `api parse failed: {ex_name}` | `ANAL │ FAIL │ CHZ` | **교정 완료** |
| 12 | `chzzk.py:75` | `f"완료: {os.path.basename(out_path)}"`| `completed: {basename}` | `DL │ OK │ CHZ` | **교정 완료** |
| 13 | `chzzk.py:80` | `"HTTP 다운로드 실패"` | `stream download failed` | `DL │ FAIL │ CHZ` | **교정 완료** |
| 14 | `dispatch.py:54` | `f"지원하지 않는 콘텐츠 종류: {item.kind}"`| `unsupported content kind: {kind}` | `DL │ SKIP │ -` | **교정 완료** |
| 15 | `dispatch.py:75` | `f"디스패치 예외: {ex}"` | `dispatch error: {ex_name}` | `DL │ FAIL │ -` | **교정 완료** |
