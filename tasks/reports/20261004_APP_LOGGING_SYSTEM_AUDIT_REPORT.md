# [Audit Report] Minint 앱 전수 로깅 시스템 정밀 감사 보고서

> **문서 번호**: `REPORT-20261004-LOGGING-AUDIT-01`  
> **감사 일자**: 2026-10-04  
> **감사 대상**: `minint/` 전체 코드베이스 (223개 로그 호출 지점 및 이벤트 버스 전수)  
> **참조 규격**:  
> - [`docs/guides/LOGGING_POLICY.md`](../../docs/guides/LOGGING_POLICY.md) (듀얼 채널 및 §3 진행률 바 조판 규격)  
> - [`docs/architecture/design_philosophy.md`](../../docs/architecture/design_philosophy.md) (설계 철학 §10 듀얼 채널 관측성)  
> - [`tasks/ideas/v4_refactoring_and_future_milestones_idea.md`](../ideas/v4_refactoring_and_future_milestones_idea.md) (사용자 정의 로깅 원칙)  

---

## 1. 감사 개요 및 핵심 설계 철학 3원칙

본 감사는 v4.0.0 대규모 비즈니스 로직 리팩토링 착수 전, 앱의 모든 관측성(Observability) 자산을 전수 실측하고 기준선을 고정하기 위해 수행되었다.  
사용자께서 명시하신 **차세대 로깅 시스템의 핵심 3대 철학**을 감사 잣대로 삼는다:

1. **원칙 1: 앱의 모든 행동은 로그에 기록되어야 한다 (No Silent Operations)**  
   - 사용자의 클릭, 설정 변경, 쿠키 적용, 내부 락 대기, 서브프로세스 기동/종료, 캐시 삭제 등 **앱의 모든 상태 전이와 동작은 단 1건도 조용히(Silent) 넘어가선 안 된다.**
2. **원칙 2: TUI 전용 발행, F12 전용 발행의 분기 폐지 (Single Emit, Dual Projection)**  
   - 발행 지점에서 `to_tui=False`나 `to_tui=True`로 갈라치기하는 안티패턴을 철폐한다.
   - **발행자는 오직 단일 Event(원천 데이터)만 버스에 발행**하며, 버스와 렌더러가 TUI에는 미니멀 조판(STAGE/STATUS/SCOPE/MSG)으로, F12에는 원문(Full Trace)으로 투영한다.  
   - 오직 초당 수십 회 쏟아지는 `is_progress=True`(진행률 틱)만 F12 로그 범람 방지를 위해 격리 필터링된다.
3. **원칙 3: TUI 로그는 철저한 영문 미니멀화 (Strict Minimal English)**  
   - TUI 콘솔에 장황한 한글 텍스트나 문장형 로그 출력을 영구 금지한다.
   - 단정하고 절제된 영문 키워드 조합(`STAGE │ STATUS │ SCOPE │ MSG`)으로 인지 부하를 최소화한다.

---

## 2. 실측 통계 요약 (Executive Statistics)

```text
┌────────────────────────────────────────────────────────────────────────┐
│ Minint 전체 로그 호출 지점 정밀 실측 통계                              │
├──────────────────────────────────────┬─────────────────────────────────┤
│ 총 로그 호출 지점 (Total Call Sites)  │ 223 개                          │
│ ├─ to_tui=False (F12 편향 / TUI 은폐)│  70 개 (31.4%) ⚠️ 심각          │
│ ├─ to_tui=True (TUI 편향 강제 발행)  │  48 개 (21.5%)                  │
│ ├─ to_tui 생략 (기본값 / LogEvent)   │  94 개 (42.2%)                  │
│ └─ log_f12_net (F12 직결 단독 로깅)  │  88 개 (F12 독점 누락)          │
├──────────────────────────────────────┼─────────────────────────────────┤
│ 한글 문자열 포함 로그 (원칙 3 위반)    │  15 건 ❌ (youtube_vod, chzzk)  │
│ event_bus.py 제어 이벤트 배선 상태   │ 13개 중 10개 미사용 (76.9% 고아)│
│ 침묵하는 앱 동작 (Silent Operations) │   7대 영역 식별                 │
└──────────────────────────────────────┴─────────────────────────────────┘
```

---

## 3. [영역 1] 현재 앱의 전수 로그 목록 (발행점·구독점·역사적 배경)

`minint/` 내 223개 로그 발행 지점을 도메인 생명주기별로 집대성한 전수 목록이다.

### 3.1 시스템 초기화 및 기동 의존성 (`INIT`, `DEPS`, `SYS`)

| 파일 및 라인 | 발행 형태 | STAGE / STATUS / SCOPE | MSG 패턴 | 구독점 및 소비 경로 | 역사적 배경 및 목적 |
| :--- | :--- | :---: | :--- | :--- | :--- |
| `control/startup_coordinator.py:138` | `raw_log.raw` | `DEPS │ WARN │ <SCOPE>` | `<cause> — restoring...` | TUI + F12 + history | v3.12.7: 누락 의존성 감지 시 주황색 경고 고지 (순서 계약 보장) |
| `control/startup_coordinator.py:151` | `raw_log.raw` | `SYS │ READY/WARN │ MAIN`| `Environment ready` | TUI + F12 + history | 2026-10-01: UpdateWorker 단독 READY 발산 구조 결함 교정 |
| `control/startup_coordinator.py:245` | `raw_log.raw` | `SYS │ FAIL │ MAIN` | `update failed → check logs (F12)` | TUI + F12 + history | 의존성 일괄 수급 실패 시 사용자 유도 |
| `workers/updater.py:66` | `raw_log.raw` | `DEPS │ FAIL │ DEPS` | `deps check crashed: {e}` | TUI + F12 + history | UpdateWorker 검사 루프 크래시 방어 |
| `workers/updater.py:260` | `raw_log.raw` | `DEPS │ RUN │ PYPI` | `[stale] {label} {cur} -> {latest}` | F12 + history (`to_tui=False`) | PyPI 신규 릴리즈 발견 시 백그라운드 기록 |
| `workers/updater.py:351` | `raw_log.raw` | `DEPS │ OK │ DEPS` | `{len(ok)} provisioned components ready` | F12 + history (`to_tui=False`) | 프로비저닝 성공 컴포넌트 목록 수렴 |
| `workers/updater.py:354` | `raw_log.raw` | `DEPS │ FAIL │ <COMP>` | `{error} → check logs (F12)` | TUI + F12 + history | 특정 컴포넌트 설치 실패 시 단독 에러 표출 |
| `infra/provisioning/installer.py:118`| `raw_log.raw` | `DEPS │ RUN │ PROV` | `provisioning {comp} ({step}/{total})` | TUI + F12 + history | 일괄 바이너리 수급 진행 상태 표출 |
| `infra/provisioning/lock.py:76` | `raw_log.raw` | `DEPS │ WAIT │ LOCK` | `provisioning_lock acquired by {holder}` | F12 전용 (`to_tui=False`) | 멀티스레드 락 경합 진단용 (ADR-020) |
| `infra/provisioning/planner.py:76` | `raw_log.raw` | `DEPS │ RUN │ PLAN` | `planning binary resolution for {comp}` | F12 전용 (`to_tui=False`) | GitHub/PyPI 릴리즈 에셋 매칭 디버깅 |

---

### 3.2 POT 서버 및 자가치유 (`POT`, `HEAL`)

| 파일 및 라인 | 발행 형태 | STAGE / STATUS / SCOPE | MSG 패턴 | 구독점 및 소비 경로 | 역사적 배경 및 목적 |
| :--- | :--- | :---: | :--- | :--- | :--- |
| `control/pot_manager.py:46` | `raw_log.raw` | `POT │ FAIL │ POT` | `POT worker crashed: {e}` | F12 전용 (`to_tui=False`) | POT 워커 스레드 비정상 종료 기록 |
| `control/pot_manager.py:295` | `raw_log.raw` | `POT │ RUN/OK/FAIL │ POT`| `server staging... / server running` | F12 + TUI (FAIL만) | POT 토글 계약: 시동→가동→lazy 대기 전환 기록 |
| `infra/pot_server_service.py:120~350` (33개 지점) | `raw_log.raw` | `POT │ FAIL/WARN │ POT`| `assign_to_job_object / kill_tree / read_log error...` | F12 전용 (`to_tui=False`) | Windows Job Object, 포트 점유 해제, 좀비 프로세스 수거 실패 등 저수준 시스템 콜 예외 격리 |
| `infra/po_client.py:45, 80` | `raw_log.raw` | `POT │ FAIL │ POT` | `probe_server / fetch_po_token error: {e}` | F12 전용 (`to_tui=False`) | 127.0.0.1:4416 토큰 HTTP 요청 실패 감사 |
| `pipeline/target_downloader/youtube_vod.py:211~254` | `emit_event` | `DL │ OK/FAIL │ HEAL` | `자가치유 실패 / 완료` ❌ | TUI + F12 | ADR-020 런타임 결함 감지 및 자가 수급 복구 분기 (한글 잔존) |
| `pipeline/target_downloader/youtube_vod.py:302` | `emit_event` | `DL │ WARN │ HEAL` | `{sig.component} 자가치유 시작` ❌ | TUI + F12 | 결함 신호(yt-dlp/ffmpeg 손상) 수신 즉시 TUI 고지 |

---

### 3.3 미디어 포맷 분석 (`ANAL`)

| 파일 및 라인 | 발행 형태 | STAGE / STATUS / SCOPE | MSG 패턴 | 구독점 및 소비 경로 | 역사적 배경 및 목적 |
| :--- | :--- | :---: | :--- | :--- | :--- |
| `workers/analyzer.py:173` | `raw_log.raw` | `ANAL │ RUN │ MAIN` | `--- [format analysis start] {url} ---`| F12 + history | 포맷 분석 루프 진입점 분기 마커 |
| `ui/main_window.py:1128` | `raw_log.raw` | `ANAL │ OK │ YT/CHZ` | `[채널명] · 제목` (1줄차) | TUI + F12 | v3.13.0 ANAL 마감 3줄 스펙 (무엇을 받는가) |
| `ui/main_window.py:1149` | `raw_log.raw` | `ANAL │ OK │ AVAIL` | `[vod] [public]` (2줄차) | TUI + F12 | 미디어 접근 가용성 표출 |
| `ui/main_window.py:1191` | `raw_log.raw` | `ANAL │ OK │ YT/CHZ` | `[1080p60] · 13.0M · [AV1] · [OPUS]` | TUI + F12 | 화질/코덱 최종 요약 (3줄차) |
| `ui/main_window.py:1637` | `emit_event` | `ANAL │ FAIL │ <PLAT>` | `err.summary()` | TUI + F12 | 분석 실패 원인 고지 (봇 차단, 비공개, 네트워크) |
| `ui/main_window.py:1643` | `raw_log.raw` | `ANAL │ FAIL │ -` | `err.detail` | F12 전용 (`to_tui=False`) | 저수준 파서 트레이스백 보존 |

---

### 3.4 다운로드, 실시간 녹화, 리먹싱 (`DOWN`, `LIVE`, `MUX`, `DL`)

| 파일 및 라인 | 발행 형태 | STAGE / STATUS / SCOPE | MSG 패턴 | 구독점 및 소비 경로 | 역사적 배경 및 목적 |
| :--- | :--- | :---: | :--- | :--- | :--- |
| `pipeline/progress_emitter_service.py:149` | `emit_dl` | `DOWN │ RUN │ <PLAT>` | `━╸┈ · 65% · 12.4M/s · {msg}` | TUI (`is_status=True`) | LOGGING_POLICY §3 16블록 진행률 바 렌더링 |
| `pipeline/live_recorder_handler.py:121` | `raw_log.raw` | `LIVE │ RUN │ CHZ` | `relay starting (ffmpeg)` | TUI + F12 | 치지직 라이브 FFmpeg 릴레이 프로세스 스폰 |
| `pipeline/live_recorder_handler.py:141` | `raw_log.raw` | `LIVE │ ABORT │ CHZ` | `stream canceled by user` | TUI + F12 | 사용자 취소(ESC) 시 실시간 녹화 중단 고지 |
| `pipeline/live_recorder_handler.py:282` | `raw_log.raw` | `LIVE │ RUN │ CHZ` | `━╸┈ · recorded {bytes}` | TUI (`is_status=True`) | 실시간 라이브 수급량 인라인 제자리 갱신 |
| `pipeline/finalizer_handler.py:56, 74` | `raw_log.raw` | `DL │ FAIL │ <PLAT>` | `summary / cause → action` | TUI + F12 | 리먹싱/후처리 실패 시 표준 에러 고지 |
| `pipeline/finalizer_handler.py:108` | `raw_log.raw` | `DL │ OK │ <PLAT>` | `download completed: {out_file}` | TUI + F12 | 다운로드 및 리먹싱 완전 완료 선언 |

---

## 4. [영역 2] 침묵하는 앱 동작 (Silent Operations) 전수 식별 목록

앱의 모든 행동이 기록되어야 한다는 **원칙 1**을 위반하여, 사용자 몰래 실행되거나 상태 전이가 유실되는 **7대 침묵 지점**이다:

```mermaid
flowchart LR
    S1["1. 설정 저장 (SettingsDialog)"] -->|로그 누락| SILENT["침묵 지점 (Silent Operations)"]
    S2["2. 쿠키 로드/선택 (CookieSelectDialog)"] -->|로그 누락| SILENT
    S3["3. 클립보드 링크 감지 (_check_clipboard)"] -->|로그 누락| SILENT
    S4["4. 다운로드 포맷 수동 선택 세부 스펙"] -->|F12 편향| SILENT
    S5["5. 임시 파일 및 캐시 자동 삭제 (Cleaner)"] -->|완전 무음| SILENT
    S6["6. 앱 종료 시퀀스 및 프로세스 킬"] -->|종료 마커 부재| SILENT
    S7["7. 락 경합 대기 시간 (provisioning_lock)"] -->|TUI 미표출| SILENT
```

1. **설정 변경 저장 (`SettingsDialog.accept`)**:
   - `main_window.py:866`에서 오직 `download_path` 변경만 1줄(`path → ...`) 기록하고, **해상도 상한, 선호 코덱(H.264/AV1/VP9), 컨테이너 포맷(MP4/MKV), 자동 업데이트 On/Off 등 핵심 설정값 변경은 일체 침묵**함.
2. **쿠키 파일 로드 및 활성화 (`CookieSelectDialog.accept`)**:
   - 브라우저 쿠키(Chrome, Edge, Firefox) 선택이나 넷스케이프 텍스트 파일 로드 시, **어떤 브라우저/프로필이 활성화되었는지 로그가 전혀 남지 않음.** (사용자는 쿠키가 먹혔는지 알 수 없음)
3. **클립보드 URL 자동 감지 (`_check_clipboard`)**:
   - 앱 활성화 시 클립보드에서 유효한 미디어 링크를 자동 감지하여 입력 필드에 채울 때 아무 로그도 발행되지 않음.
4. **수동 포맷 선택 세부 사양 (Format Pick)**:
   - 사용자가 목록에서 선택한 비디오 스트림(`v_id`)과 오디오 스트림(`a_id`)의 상세 코덱/비트레이트 사양이 TUI에 요약되지 않고 단순 문자열로만 지나감.
5. **임시 파일 및 캐시 자동 정리 (`infra/cleaner.py`)**:
   - 다운로드 완료 또는 취소 후 `.part`, `.ytdl`, `.tmp` 잔여물을 삭제할 때, 실패 예외만 잡고 **성공 시 몇 개의 임시 파일을 정리했는지 완전 무음(Silent) 처리**됨.
6. **앱 라이프사이클 종료 마커 (Graceful Exit)**:
   - 사용자가 창을 닫을 때 백그라운드 워커와 POT 서버를 죽이는 단계에서 `log_history` 파일에 **`[SYS] Application shutdown initiated / completed` 종료 마커가 기록되지 않음.**
7. **자가치유 락 경합 대기 (`provisioning_lock`)**:
   - 한 스레드가 프로비저닝 중일 때 다른 스레드가 락을 기다리는 상황이 TUI에 표출되지 않아, 사용자 눈에는 "앱이 멈춘 것처럼" 보임.

---

## 5. [영역 3] 중복 발행 및 TUI/F12 갈라치기(`to_tui`) 실태 단속

### 5.1 `to_tui=False` (70건)의 구조적 병폐
- **현상**: 개발자가 "이 에러/상태는 TUI에 띄우기엔 너무 복잡하다"고 임의 판단하여 `to_tui=False`를 지정함 (전체 로그의 31.4%).
- **부작용**:
  - 실제 다운로드나 자가 치유가 왜 지연되는지 사용자는 TUI에서 알 길이 없음.
  - F12 창을 열어야만 보이는 구조로 인해 일반 사용자는 "앱이 멈추거나 먹통이 되었다"고 오인함.
- **철학적 위반**: **"TUI 전용, F12 전용 발행은 없다. 하나의 발행으로 TUI(미니멀 조판)와 F12(원문)를 출력한다." (원칙 2 위반)**

### 5.2 `log_f12_net` (88건)의 F12 독점 문제
- `minint/core/diagnostics/raw_log_handler.py`의 `log_f12_net()` 함수는 TUI를 거치지 않고 오직 F12와 파일 히스토리에만 직결됨.
- 네트워크 재시도나 봇 우회 시도(PO 토큰 요청 등)가 TUI에 단 1줄의 상태 갱신도 주지 못하는 원인임.

### 5.3 단일 발행-이원 투영(Single Emit, Dual Projection) 아키텍처 수립

```text
[개선 전: 발행자가 채널을 제각각 결정 — 파편화]
Publishers ──(to_tui=False)──> F12 / File Only (TUI 은폐)
           ──(to_tui=True)───> TUI Only (F12에 조판 깨진 문자열 적재)

[개선 후: 발행자는 사실(Event)만 단일 발행 — 정규화]
Publisher ──(단일 raw_log.raw(event))──► RawDispatcher
                                              │
                      ┌───────────────────────┴───────────────────────┐
                      ▼                                               ▼
         [TUI Projection (Concise)]                       [F12 Projection (Full)]
         - STAGE │ STATUS │ SCOPE │ MSG                  - 타임스탬프 원문 전체
         - Sleek Dash & Head 16블록 바                    - CLI 인자, HTTP 헤더 전량
         - 영문 미니멀 1줄 자동 압축                      - Exception Traceback 포함
```

---

## 6. [영역 4] 배선 단절 및 고아 이벤트/함수 전수 분석

### 6.1 `minint/core/event_bus.py` 제어 이벤트 13종 배선 실측표

| 이벤트 클래스명 | `emit` 호출 지점 (발행) | `on` 구독 지점 (수신) | 배선 판정 | 조치 방안 |
| :--- | :---: | :---: | :---: | :--- |
| `DepsChecked` | `event_bus.py`, `test_event_bus.py` | 2건 (테스트 전용) | ⚠️ 반쪽 배선 | 프로덕션 `UpdateWorker`와 배선 필요 |
| `DepsFailed` | **0건** | **0건** | ❌ **고아 (Orphan)** | `UpdateWorker` 실패 시 발행 연동 |
| `StaleFound` | **0건** | **0건** | ❌ **고아 (Orphan)** | PyPI 버전 검사 시 발행 연동 |
| `UpgradeDone` | **0건** | **0건** | ❌ **고아 (Orphan)** | 일괄 수급 완료 시 발행 연동 |
| `PotStatus` | **0건** | **0건** | ❌ **고아 (Orphan)** | `POTCoordinator` 상태 전이 시 발행 연동 |
| `PotFinished` | 1건 (테스트) | 1건 (테스트) | ⚠️ 테스트 전용 | `StartupCoordinator` READY 게이트 연동 |
| `PotProgress` | **0건** | **0건** | ❌ **고아 (Orphan)** | 자가치유 HUD 하트비트 연동 |
| `DepsMissing` | **0건** | **0건** | ❌ **고아 (Orphan)** | 자가치유 HUD 1줄차 경고 연동 |
| `StartupUnlocked` | 1건 (테스트) | 1건 (테스트) | ⚠️ 테스트 전용 | UI 잠금 해제 단일 신호 연동 |
| `AnalyzeResult` | **0건** | **0건** | ❌ **고아 (Orphan)** | `AnalyzeWorker` 성공 시 발행 연동 |
| `AnalyzeError` | **0건** | **0건** | ❌ **고아 (Orphan)** | `AnalyzeWorker` 실패 시 발행 연동 |
| `AnalyzeActivity`| **0건** | **0건** | ❌ **고아 (Orphan)** | 분석 워치독 연장 연동 |
| `DownloadFinished`| **0건** | **0건** | ❌ **고아 (Orphan)** | 미디어 탐색기 라이브러리 커밋 연동 |

> **감사 결론**: v4.0.0 Phase 1에서 선언된 13개 이벤트 중 **무려 10개(76.9%)가 프로덕션 코드에서 배선이 끊긴 고아 상태**다.  
> `event_bus.py`를 순수 파이썬으로 정화하는 Phase 2 작업 시, 이 고아 이벤트들을 실제 워커 및 HUD와 물리적으로 연결해야 한다.

---

## 7. [영역 5] 한글/영문 혼용 실태 및 영문 미니멀 규격 교정표 (원칙 3)

TUI 콘솔에 노출되는 한글 하드코딩 로그 15건의 전수 목록과 **교정 대상 영문 미니멀 규격** 대조표이다:

| # | 발생 파일 및 라인 | 현재 한글 로그 (위반) | 정규화된 영문 미니멀 규격 (교정안) | STAGE / STATUS / SCOPE |
| :-: | :--- | :--- | :--- | :---: |
| 1 | `youtube_vod.py:211` | `f"{label} 자가치유 실패"` | `heal failed` | `DL │ FAIL │ HEAL` |
| 2 | `youtube_vod.py:219` | `f"{label} 이미 정상"` | `already intact` | `DL │ OK │ HEAL` |
| 3 | `youtube_vod.py:234` | `"전체 자가치유 실패"` | `all provisioning failed` | `DL │ FAIL │ HEAL` |
| 4 | `youtube_vod.py:239` | `f"전체 자가치유 완료 ({len(ok)}건)"` | `provisioning ready ({len(ok)})` | `DL │ OK │ HEAL` |
| 5 | `youtube_vod.py:249` | `f"{label} 자가치유 실패"` | `component heal failed` | `DL │ FAIL │ HEAL` |
| 6 | `youtube_vod.py:254` | `f"{label} 자가치유 완료"` | `component ready` | `DL │ OK │ HEAL` |
| 7 | `youtube_vod.py:302` | `f"{sig.component} 자가치유 시작"` | `healing started` | `DL │ WARN │ HEAL` |
| 8 | `youtube_vod.py:402` | `"봇 차단 — 순정 폴백 소진"` | `bot blocked — fallback exhausted` | `DL │ WARN │ YT` |
| 9 | `youtube_vod.py:405` | `f"다운로드 실패: {err}"` | `download failed: {err_summary}` | `DL │ FAIL │ YT` |
| 10| `chzzk.py:47` | `f"HTTP 다운로드 실패: {ex}"` | `http stream error: {ex_name}` | `DL │ FAIL │ CHZ` |
| 11| `chzzk.py:60` | `f"Chzzk API 분석 실패: {ex}"` | `api parse failed: {ex_name}` | `ANAL │ FAIL │ CHZ` |
| 12| `chzzk.py:75` | `f"완료: {os.path.basename(out_path)}"`| `completed: {basename}` | `DL │ OK │ CHZ` |
| 13| `chzzk.py:80` | `"HTTP 다운로드 실패"` | `stream download failed` | `DL │ FAIL │ CHZ` |
| 14| `dispatch.py:54` | `f"지원하지 않는 콘텐츠 종류: {item.kind}"`| `unsupported content kind: {kind}` | `DL │ SKIP │ -` |
| 15| `dispatch.py:75` | `f"디스패치 예외: {ex}"` | `dispatch error: {ex_name}` | `DL │ FAIL │ -` |

---

## 8. 감사 종합 결론 및 향후 조치 제안

1. **로깅 단일성 회복**:
   - 발행 지점의 `to_tui=False` / `to_tui=True` 갈라치기 118건을 점진 폐지하고, `raw_log.raw(event)` 단일 발행 체계로 통일.
2. **침묵 지점 해소**:
   - 설정 저장, 쿠키 적용, 락 대기, 임시 파일 삭제에 대한 영문 미니멀 1줄 로그(`CFG OK`, `COOKIE OK`, `LOCK WAIT`, `CLEAN OK`) 표준화.
3. **고아 이벤트 10종 실배선**:
   - `core/event_bus.py` 순수 파이썬 정화(Phase 2) 및 자가 치유 HUD(Phase 4) 실장 시 미사용 이벤트 전수 연동.
4. **한글 로그 15건 전수 박멸**:
   - `youtube_vod.py` 및 `chzzk.py`의 한글 문자열을 위 표의 영문 미니멀 표준 규격으로 일괄 교정.

본 감사 보고서는 향후 전개될 `[v4.0.0][7]` 플랜 및 후속 로깅 리팩토링의 **절대적 기준선(SSOT)**으로 기능한다.
