# LOGGING_POLICY.md — ChzzkTube 로그 정책 및 작성 가이드

> **상위 인덱스**: [HANDOVER.md](../HANDOVER.md)  
> **관련 문서**: [DEVELOPMENT_GUARDRAILS.md](DEVELOPMENT_GUARDRAILS.md) │ [core_pipeline_architecture.md](../architecture/core_pipeline_architecture.md) │ [ui_and_signal_map.md](../architecture/ui_and_signal_map.md)

---

## 1. 포함관계 및 채널 격리

```text
history = 전량 ⊇ F12(full) = 전량 ⊇ TUI(concise) = to_tui=True만
```

- F12가 받지 않는 로그는 존재하지 않는다 (진행률 하트비트 예외 제외).
- TUI 노출은 발행자의 `to_tui` 1비트가 유일한 기준이다.
- 콘텐츠 정규식이나 문자열 판정 기반 라우팅은 금지한다.

### 1.1 예외: 진행률 하트비트는 TUI 전용 (v3.12.7)

**`is_progress=True` 이벤트는 F12에 적재하지 않는다.** 구현은 `core/raw_log.py`의 `to_f12 = not event.is_progress` 한 곳에만 있다.

| 구분 | TUI | F12 |
|---|---|---|
| 목적 | 지금 진행 상황의 실시간 피드백 | CLI/Network **원문** 보관 |
| 갱신 방식 | `component_id`로 제자리 덮어쓰기 | append-only 누적 |
| 판독 | 컴포넌트당 1줄, 어느 것인지 명확 | 4개 바가 섞여 어느 것인지 불명 |

- 의존성은 **병렬**로 내려받는다(`ParallelDownloader`, `max_concurrent=5`). 0.15초 간격 하트비트가 F12에 쌓이면 어느 컴포넌트인지 알 수 없는 채 4벌이 섞여 F12의 본래 목적(원문 감사)을 가린다.
- **무엇이 그대로 남는가**:
  - TUI: 진행률 전문 (컴포넌트별 제자리 갱신) — 손실 없음
  - F12: `HTTP GET`/`resolved`/`extracting`/`$ cmd --version`/`verified` 원문
  - F12: `is_progress=False`인 상태 전이 (`ytdlp installed`, `download failed`)
- **금지**: 진행률 라인을 F12에 "중복 없이 1줄"만 남기는 것. 버퍼 치환 최적화일 뿐 F12 정합성 위반을 해결하지 못한다.

### 1.2 저장 전량성(Storage)과 뷰 갱신(View)의 분리

- **영구 기록 (File/Storage)**: 모든 CLI 명령어와 결과, 네트워크 트랜잭션은 단 한 줄의 누락 없이 파일(`logs/chzzktube_*.log`)에 순차 append됨.
- **화면 표시 (GUI View)**: F12 창(`VerboseLogWindow`)과 내부 버퍼(`_full_log_buf`)는 '전량 기록'을 이유로 진행률 틱을 수천 줄의 새 줄로 개행하지 않음. `component_id`가 부여된 진행 틱은 뷰 계층에서 반드시 **동일 라인 제자리 갱신(In-place Overwrite)**으로 처리함.

---

## 2. 고정 칼럼 로그 규격

### 2.1 기본 포맷

```text
[HH:MM:SS] STAGE │ STATUS │ SCOPE │ MSG
```

- `TIMESTAMP`: `[HH:MM:SS]` 10자 고정, 말단 렌더러에서 1회만 단일 스탬프 생성
- `STAGE`: 5자 고정 좌측 정렬
- `STATUS`: 5자 고정 좌측 정렬
- `SCOPE`: 5자 고정 좌측 정렬
- `MSG`: 가변 텍스트, 폭 예산 초과 시 오른쪽(tail)을 절단하고 `…`를 끝에 붙임 (TUI 기준 최대 55자 내외 권장)
- `SPEC` 컬럼 폐지: 미디어/버전 메타데이터는 MSG 전두부 태그(`[1080p30]`, `[v2026.8.19]`)로 흡수
- 빈 MSG에는 꼬리 구분자(`│`)를 출력하지 않음

**컬럼 오프셋 (실측 기준)**:
```text
[13:49:20] ANAL    OK      AVAIL   [vod] [public]
0123456789012345678901234567890123456789
          ^STAGE   ^STATUS  ^SCOPE    ^MSG
```
`STAGE[11:16]` · `STATUS[19:24]` · `SCOPE[27:32]` · `MSG[35:]`

### 2.2 STAGE 값 (8종, 5자 규격)

- `SYS`: 시스템 생명주기
- `DEPS`: 의존성 검증 및 무결성 체크
- `ANAL`: 메타데이터/스트림 분석
- `DL`: 다운로드 파이프라인
- `LIVE`: 실시간 녹화
- `MERG`: 스트림 믹싱/컨테이너 변환
- `BATCH`: 배치 처리
- `POT`: PO Token 서버

> `MEDIA`, `CHZ`, `CK`, `API`는 독립 STAGE로 추가하지 않고 `MERG`, `ANAL`, `SYS` 등으로 흡수.

### 2.3 STATUS 값 (10종, 5자 규격)

- `READY`: 준비 완료/입력 대기
- `RUN`: 진행 중(대기/큐잉 포함)
- `FETCH`: 의존성 수급 중 (첫 실행 게이트)
- `OK`: 단위 작업 성공
- `DONE`: 전체 시퀀스 정상 종료
- `SKIP`: 건너뛰기
- `WARN`: 비치명적 경고
- `FAIL`: 작업 실패
- `ABORT`: 사용자 취소
- `END`: 스트림 세션 종료

> `WAIT`는 독립 STATUS로 추가하지 않고 `RUN`으로 통합함. `FETCH`는 첫 실행 시 "곧 받는다"는 중립 상태로 표시(흰색).

### 2.4 SCOPE 값 (정식 집합, 5자 규격)

| 축 | 정식 허용 값 |
| --- | --- |
| **외부 엔진** | `YTDL`, `STRE`, `FFMP`, `NODE`, `POT` |
| **플랫폼** | `YT`, `CHZ`, `TW`, `TIKT`, `IG`, `X`, `BILI`, `AFTV` |
| **시스템** | `MAIN`, `RAW`, `QUEUE`, `DISK`, `SETUP` |
| **분석 속성** | `AVAIL` (미디어 종류 + 가용성) |

- 미등록 scope는 `_short_platform()`로 축약되어 잘리므로(예: `MEDIA` → `MEDI`), 신규 scope는 정식 집합에 등록 후 사용해야 함.
- `POT`은 SCOPE로도 쓰이나, POT 게이트 진단은 F12 전용으로 격리됨. TUI에 남는 가용성은 `AVAIL` 줄 하나뿐임.

---

## 3. 진행률 바 조판 규격

```text
<GAUGE> · <PCT>% · <SPEED> · <NM> · <MSG>
```

- **순서**: `GAUGE → PCT → SPEED → NM → MSG`
- `GAUGE`: **고정 16블록** (Sleek Dash & Head 프레임리스) — **선두 배치**
  - Filled `━` (U+2501) · Head `╸` (U+2578) · Empty `┈` (U+2508)
  - 예: `━━━━━━━╸┈┈┈┈┈┈┈┈` (65%)
- `PCT`: 3폭 숫자 + `%` = **총 4폭** 우측 정렬 (`0%`, `65%`, `100%`)
- `SPEED`: **8폭** 우측 정렬 (`12.4M/s`, `980.2K/s`) — `M/s` 형식(공백 없음) 통일
- `NM`: 다운로드량(`47.6/47.6 MB`) — DEPS 경로 전용, 14폭 우측 정렬
- **원칙**: 발행자는 값을 `LogEvent` 필드로만 실어 보내고(`pct`, `speed`, `bar_frac`), 렌더러가 한 곳에서 조립함.

---

## 4. ANAL 마감 3줄 스펙 (v3.13.0)

```text
[13:41:47] ANAL   │ RUN   │ YT    │ analyzing...
[13:41:49] ANAL   │ OK    │ YT    │ [채널명] · 제목...
[13:41:49]        │       │       │ [vod] [public]
[13:41:49]        │       │       │ [2160p24] · 13.0M · [AV1] (av01.0.12M.08) · [OPUS]
```

| # | SCOPE | MSG | 내용 |
| --- | --- | --- | --- |
| 1 | `YT`/`CHZ` | `[채널명] · 제목` | 무엇을 받는가 (재생목록은 `(N playlists)` 접미) |
| 2 | `AVAIL` | `[vod] [public]` | 어떤 종류인가 + 누구에게 열려 있는가 |
| 3 | `YT`/`CHZ` | `[2160p24] · 13.0M · [AV1] (…) · [OPUS]` | 어떤 화질인가 |

- `ANAL RUN`은 사전 추정 없이 `analyzing...` 단일 문구로 통일.
- 재생목록/채널은 1번 줄에 개수가 있으므로 `AVAIL`을 생략하여 **2줄**로 마감.
- 치지직은 `[clip]` 또는 `[vod]` 하나만 담음.

---

## 5. 신규 기능 개발 시 로그 작성 8대 철칙

1. **로그 발행 단일 진입점 (Single Entry Point)**:
   - 모든 로그는 반드시 `core/raw_log.py`의 `raw_log.raw()` 단일 버스를 통해서만 발행.
   - `log_history.log()` 직접 호출 금지. UI 위젯 직접 `append()` 금지. 워커 스레드에 신규 로그 시그널 추가 금지.
2. **4컬럼 규격 및 상수 엄격 준수 (`LogEvent` SSOT)**:
   - `[HH:MM:SS] STAGE │ STATUS │ SCOPE │ MSG` 포맷 준수.
   - 표준 STAGE(8종), STATUS(10종), SCOPE 정식 집합 준수.
3. **TUI vs F12 채널 격리 및 전량 보존 계약 (Storage vs View)**:
   - 메인 TUI(`to_tui=True`): 사용자 중심 핵심 상태 및 완료 마일스톤 (최대 55자 내외).
   - F12/파일(`to_tui=False`): CLI 실행문, HTTP 헤더, 트레이스백 전량 영구 보존.
4. **1타임스탬프 1정보 (Single Information per Line)**:
   - 한 줄에 콤마로 연결된 긴 배열 덤프 금지. 라벨별 개별 줄 발행.
5. **제자리 갱신형 및 다중 컴포넌트 로그 (`is_status`, `component_id`, `is_progress`)**:
   - 지속적인 틱은 `is_status=True`로 최하단 덮어쓰기.
   - 병렬 컴포넌트는 `component_id`와 `is_progress=True` 부여.
   - 마감 시 `is_progress=False`, `is_status=False`, `status="OK"`로 히스토리 확정.
6. **에러 로그 표준 규격 (`emit_error_standard` / `emit_error_warn`)**:
   - 포맷: `[HH:MM:SS] STAGE │ STATUS │ SCOPE │ <간결 원인> → <진행/액션>`
   - 저수준 예외 원문은 TUI에서 배제하고 F12/히스토리로 격리.
7. **워커 스레드 타입 가드 (`safe_log_msg`)**:
   - `LogEvent` 객체를 안전하게 문자열로 다루기 위해 `chzzktube.core.diagnostics.log_event.safe_log_msg(obj)` 경유.
8. **실패 및 마감 로그 단일 발행 원칙**:
   - 배치 작업 중 루프 내부에서 즉시 TUI 실패를 난사하지 않고, 수집 후 `finalizer.finalize()`에서 단 1회 발행.

---

## 6. 외부툴 래퍼 및 설정 규칙

- **외부툴 래퍼 강제 (`tool_log.py`)**:
  - yt-dlp Python API → `tool_log.make_ytdlp_logger()`
  - subprocess(stderr) → `tool_log.pump()`
  - CLI 일괄 → `tool_log.run_cli()` + `truncate_for_full_log`
- **설정 fit 규칙 (`client_opts`)**:
  - 모든 외부툴 가변 설정은 `config.default_config()` 키가 유일한 스위치임.
  - 새 키 추가 시: (1) `default_config` 기본값 (2) `_apply_*` 헬퍼 (3) `dialogs.py` UI 3점 세트 동시 반영.
