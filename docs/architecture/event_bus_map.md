# 이벤트 배전반 — v4.0.0 아키텍처 (READY 판정 전까지)

> 2026-10-01 소스 대조. `docs/architecture/core_pipeline_architecture.md`가 **계층과 책임**을 다루는 것과
> 별개로, 이 문서는 **이벤트(시그널·버스)의 발행점과 구독점**만 다룬다.
> 계층도의 import 관계는 여기 그리지 않는다.

> [v4.0.0 실측 — 2026-10-01]
> 루트 `main.py`(57줄)는 부트스트랩 전용이며 시그널 중계 코드를 갖지 않는다.
> 500ms/700ms 타이머(`singleShot` 500/700ms, 1초 워치독 폴링)의 소유자는
> `StartupCoordinator`다(§변경 사항 참조). `MainWindow`는
> `update_check_due`/`integrity_check_due`/`watchdog_poll` 신호만 구독한다.
> 아래 배선도의 `main.py` 박스는 역사적 표기이며, 실제 배선 중심은
> `minint/ui/main_window.py`(3,658줄, X-2a/b 분할 후)다.
> `_POTWorker`는 `workers/` 소속이 아니라 `minint/control/pot_coordinator.py`
> 내부 클래스다(`pot_coordinator.py:41`, `POTCoordinator`는 `:557`).
> `control/pot_manager.py`는 re-export shim이다. `workers/` 디렉터리에는
> `pot_manager.py`가 존재하지 않는다.
> 도표의 `pot_manager (POTWorker)` 행은 `control/pot_coordinator.py`로 읽는다.

> [v4.0.0 변경 사항]
>
> - **EventBus 도입** (`core/event_bus.py`): 제어 신호용 Pub/Sub 버스 신설. Qt Signal 하드와이어링 단계적 제거 중.
> - **StartupCoordinator**가 기동 타이머(500ms/700ms/1초 폴링) 소유권 회수. `MainWindow`는 `update_check_due`/`integrity_check_due`/`watchdog_poll` 신호만 구독.
> - **Controller → View 직접 연결 제거**: `spawn_worker`의 `finished_all.connect(v.on_download_finished)` 제거, `DownloadFinished` 이벤트 버스로 발행. MainWindow가 `_on_bus_download_finished`로 구독.
> - **Verifier 단일 진입점**: `executor._verify_host_ffmpeg`가 `components._verify_ffmpeg` 대신 `Verifier.verify_binary` 위임. ffmpeg 검증 경로 단일화.

## 실측 스냅샷 (v4.0.0)

`minint/` 전수 grep 기준 (`__pycache__` 제외).

| 대상 | 명령 | 개수 |
| --- | --- | ---: |
| 시그널 정의 | `grep -rn '= Signal('` | **41** |
| 시그널 발행 | `grep -rn '\.emit('` | **54** |
| 시그널 구독 | `grep -rn '\.connect('` | **91** |
| EventBus 이벤트 타입 | `grep -c '@dataclass'` (core/event_bus.py) | **13** |

Qt 자체 시그널(`clicked`, `timeout`, `textChanged`)과 `raw_log` 버스 발행은
Qt 시그널이 아니므로 §3·§4에서 별도로 다룬다.

## 1) 배전반 지도 — 계층 × 신호 계열

**계열 정의**

| 계열 | 뜻 | 선종 |
| --- | --- | --- |
| **의존성(기동/수급)** | 앱 기동 게이트로 수렴하는 신호. deps·heal·READY·pot 상태 | 굵은 점선 `==>` |
| **일반(비즈니스)** | 사용자 액션에서 시작하는 신호. 분석·다운로드·UI 입력 | 실선 `-->` |
| **버스** | `raw_log` 버스 → Qt 시그널 변환(스레드 경계) | 실선 + 별도 표 |

```text
┌───────────────────────────────────────────────────────────┐
│                     [ L4 · View · ui ]                    │
│                                                           │
│ ┌───────────────┐                   ┌───────────────┐ │
│ │  action_bar   │                   │  main_window  │ │
│ │ (입력→시그널). │                   │ (EventBus+raw_log 구독/워치독/타이머) │ │
│ └───────┬───────┘                   └───────▲───────┘ │
└─────────┼───────────────────────────────────│─────────┘
          │ URL/다운/ESC                      │ 이벤트 구독
          ▼                                   │ (ready 등)
┌─────────┴───────────────────┴───────────────────┴─────────┐
│                       [ L0 · Entry ]                      │
│ ┌───────────────────────────────────────────────────────┐ │
│ │ main.py (부트스트랩 전용 / 장면 실행)                    │ │
│ └───────┬───────────────────────────────────────▲───────┘ │
└─────────┼───────────────────────────────────────│─────────┘
          │ 부트스트랩만                              │
          ▼
┌─────────┴───────────────────┴───────────────────┴─────────┐
│                 [ L3 · Control & Workers ]                                   │
│                                                                            │
│ [ Control (상태 제어) ]                   [ Workers (백그라운드 작업) ]        │
│ ├─ startup_coordinator                     ├─ update_worker              │
│ │  (READY 게이트/기동 타이머/표기 SSOT)       │  (deps 검사/일괄 수급/EventBus 발행)         │
│ ├─ startup_state                           ├─ pot_coordinator (POTWorker)│
│ │  (deps_ok & pot_ready)                   │  (감지 → heal → 재검사/EventBus 발행)       │
│ ├─ pot_coordinator                         ├─ analyze_worker             │
│ │  (POT 수명주기/누락 중계/EventBus 발행)     │  (yt-dlp URL 분석)             │
│ └─ controller                              └─ downloader                 │
│    (다운로드 세션 머신/EventBus 발행)        (배치 다운로드/EventBus 발행)                │
└─────────┬───────────────────────────────────────┬─────────┘
          │ 인프라 제어                           │ 실행/검사
          ▼                                       ▼
┌─────────┴───────────────────────────────────────┴─────────┐
│                 [ L2 · Pipeline / Infra ]                 │
│                                                           │
│ ├─ provisioning/* (plan → executor → verifier)            │
│ ├─ components_registry.py (ffmpeg/node 수급 위임)         │
│ ├─ updater.py     (check_deps 판정)                        │
│ └─ pot_server_service.py / node_provider_service.py       │
└─────────┬─────────────────────────────────────────────────┘
          │ 시스템 로깅 및 상태 통지
          ▼
┌─────────┴─────────────────────────────────────────────────┐
│                       [ L1 · Core ]                       │
│                                                           │
│ ├─ diagnostics/log_emitter_service.py (emit_component/..) │
│ ├─ diagnostics/raw_log_handler.py     (history ⊇ F12 ⊇ TUI)│
│ ├─ diagnostics/log_event.py   (ready / blocking / ..)     │
│ └─ event_bus.py   (제어 신호 Pub/Sub 버스)                  │
└───────────────────────────────────────────────────────────┘
```

```mermaid
flowchart TD
    %% --- 스타일 정의 ---
    classDef L0 fill:#f1f5f9,stroke:#475569,stroke-width:2px,color:#0f172a,font-weight:bold
    classDef L4 fill:#e0f2fe,stroke:#0284c7,stroke-width:2px,color:#0c4a6e
    classDef L3 fill:#dcfce7,stroke:#16a34a,stroke-width:2px,color:#14532d
    classDef L2 fill:#fef08a,stroke:#ca8a04,stroke-width:2px,color:#713f12
    classDef L1 fill:#f3e8ff,stroke:#9333ea,stroke-width:2px,color:#4c1d95

    subgraph "L4 · View · ui"
        ACT[ "components/action_bar.py<br/>(입력 → 시그널)" ]:::L4
        MW[ "main_window.py<br/>(EventBus+raw_log 구독/워치독/타이머/헤더 인라인)" ]:::L4
    end

    subgraph "L0 · Entry"
        MAIN[ "main.py<br/>(부트스트랩 전용 / 장면 실행)" ]:::L0
    end

    subgraph "L3 · Control & Workers"
        SC[ "control/startup_coordinator<br/>(READY 게이트/기동 타이머/표기 SSOT)" ]:::L3
        SS[ "control/startup_state<br/>(deps_ok & pot_ready)" ]:::L3
        PM[ "control/pot_coordinator<br/>(POT 수명주기/누락 중계/EventBus 발행)" ]:::L3
        MC[ "control/controller<br/>(다운로드 세션 상태 머신/EventBus 발행)" ]:::L3

        UW[ "workers/updater<br/>(deps 검사/일괄 수급/EventBus 발행)" ]:::L3
        PW[ "control/pot_coordinator._POTWorker<br/>(감지 → heal → 재검사/EventBus 발행)" ]:::L3
        AW[ "workers/analyzer<br/>(yt-dlp URL 분석)" ]:::L3
        DW[ "workers/downloader<br/>(배치 다운로드/EventBus 발행)" ]:::L3
    end

    subgraph "L2 · Pipeline / Infra"
        PROV[ "infra/provisioning/*<br/>(plan → executor → verifier)" ]:::L2
        COMP[ "infra/components_registry.py<br/>(ffmpeg/node 수급 위임)" ]:::L2
        UPD[ "infra/updater.py<br/>(check_deps 판정)" ]:::L2
        PSRV[ "infra/pot_server_service.py<br/>(POT 서버 / node 런타임)" ]:::L2
    end

    subgraph "L1 · Core"
        EMI[ "core/diagnostics/log_emitter_service.py<br/>(emit_warn / progress)" ]:::L1
        RAW[ "core/diagnostics/raw_log_handler.py<br/>(history ⊇ F12 ⊇ TUI)" ]:::L1
        EVT[ "core/diagnostics/log_event.py<br/>(ready / blocking)" ]:::L1
        BUS[ "core/event_bus.py<br/>(제어 신호 Pub/Sub 버스)" ]:::L1
    end

    %% --- 1. Top-Down 흐름 (실선: 레이어를 아래로 밀어냄) ---
    ACT -->| "URL/다운/ESC" | MAIN

    MAIN ==>| "update_check_due" | SC
    MAIN ==>| "integrity_check_due" | SC
    MAIN ==>| "watchdog_poll" | SC

    MAIN ==>| "ensure_ready(prewarm)" | PM
    MAIN ==>| "report_deps/upgrade" | SC

    PW -->| "missing_detected" | PM
    PM -->| "missing/status_changed" | SC
    SS -->| "can_emit_ready" | SC
    AW -->| "result/error" | MC
    DW -->| "finished_all" | MC

    MAIN --> UPD
    MAIN -->| "raw_log 구독" | RAW
    PW --> PROV
    PM --> COMP
    COMP --> EMI
    EMI --> RAW
    RAW --> EVT

    %% --- 2. Bottom-Up 콜백 (점선: 레이어 팽창 및 가로 배치 방지) ---
    UW -.->| "DepsChecked/DepsFailed/UpgradeDone" | BUS
    PM -.->| "DepsMissing/PotProgress/PotFinished" | BUS
    SC -.->| "StartupUnlocked" | BUS
    MC -.->| "AnalyzeResult/AnalyzeError/AnalyzeActivity" | BUS
    PSRV -.->| "probe/spawn" | PM

    %% --- 3. EventBus → View (v4.0.0 신설) ---
    BUS -.->| "DownloadFinished (E13)" | MW
    BUS -.->| "TaskCardEvent seed/refresh/finalize/remove (E14, X-1)" | MW

    %% --- 4. View 업데이트 신호 (Qt Signal) ---
    SC -.->| "ready_emitted/ui_unlocked" | MW
    MC -.->| "canceled/skip" | MW
```

## 2) 읽는 법 — 이 배선이 지키는 계약

**READY는 `StartupCoordinator` 단독 권한이다.** `UpdateWorker`와 `POTManager`는
사실(버전 요약·상태 토큰·의존성 이름)만 올리고, 문구는 상위가 만든다. 판정이
두 곳에 있으면 뒤처진 쪽이 승자처럼 내보낸다 — 2026-10-01 실측 결함이 정확히
그것이었다(`Environment ready`가 heal보다 먼저 나감).

**두 계열은 교차하지 않는다.** 의존성 신호는 기동 게이트로 수렴하고, 일반
신호는 사용자 액션에서 시작한다. 의존성 신호가 뷰로 직접 내려가면 게이트를
우회한다.

**deps 검사는 heal 이전, READY는 heal 이후다.** v4.0.0에서는
`HealthAuditor`가 subprocess 없이 디스크 사실을 수집하고,
`StartupStateResolver`가 상태를 결정하며, `DependencyOrchestrator`가 복구를
조율한다. `POTProvisioner`는 source/node_modules/build fingerprint가 바뀐
경우에만 `npm ci --omit=dev && tsc`를 수행하고, `POTManager`는 서버 lifecycle만
소유한다.

self-healing 진행은 독립 HUD가 아니라 raw `LogEvent`의 TUI/F12 이원 투영으로
표시한다. 복구 대상이 n개이면 aggregate 2줄과 컴포넌트 n줄의 n+2 슬롯을
사용하고, 정상 POT prewarm은 `HEAL` 완료 이벤트를 발행하지 않는다.

## 3) 시그널 인벤토리 — 발행점 → 구독점 (전수, v4.0.0)

열의 `파일:라인`은 모두 소스 대조값이다. `릴레이`는 `.emit`가 아니라
signal-to-signal `.connect`로 통과시키는 지점이다.

| # | 시그널 | 발행 지점 | 구독 지점 | 계열 |
| --- | --- | --- | --- | --- |
| 1 | `UpdateWorker.check_done(list)` | `updater.py:71,242` | `main_window.py:1270` | deps |
| 2 | `UpdateWorker.deps_failed(list)` | `updater.py:241` | `main_window.py:1274` | deps |
| 3 | ~~`UpdateWorker.stale_found(list)`~~ | **제거(X-BUS-2 #7)** — 버스 `StaleFound`만 | — | (폐기) |
| 4 | `UpdateWorker.upgrade_done(bool,str)` | `updater.py:69,344,358` | `main_window.py:1347,1378` | deps |
| 5 | ~~`UpdateWorker.work_tick()`~~ | **제거(2026-10-01)** | — | (폐기) |
| 6 | `_POTWorker.finished_signal(bool,str,str)` | `pot_coordinator.py:116` | `pot_coordinator.py:649` | deps |
| 7 | `_POTWorker.heartbeat()` | **미발행** (Signal 정의:50, emit 없음) | `pot_coordinator.py:657` → `pot_work_tick` | deps |
| 8 | `_POTWorker.missing_detected(list)` | `pot_coordinator.py:87` | `pot_coordinator.py:652` (+버스 `:655`) | deps |
| 9 | ~~`POTManager.missing_detected(list)`~~ | **제거(X-BUS-2 #4)** — 버스 `DepsMissing` 직행 | — | (폐기) |
| 10 | ~~`POTManager.pot_status_changed(str)`~~ | **제거(X-BUS-2 #5)** — 버스 `PotStatus`만 | — | (폐기) |
| 11 | `POTManager.pot_finished(bool,str,str)` | `pot_coordinator.py:709` | `startup_coordinator.py:67`, `main_window.py:194` | deps |
| 12 | `POTManager.pot_work_tick()` | **간접 발행** (`heartbeat` relay, Signal 정의:562) | `main_window.py:197` | deps |
| 13 | ~~`StartupCoordinator.ready_emitted(str,bool,str)`~~ | **제거(X-BUS-2 #9)** — READY 표기는 raw 버스 | — | (폐기) |
| 14 | ~~`StartupCoordinator.ui_unlocked()`~~ | **제거(X-BUS-2 #8)** — 버스 `StartupUnlocked` 단독 | — | (폐기) |
| 15 | ~~`StartupCoordinator.pot_status_changed(str)`~~ | **제거(X-BUS-2 #6)** — `_on_pot_status`는 표기만 | — | (폐기) |
| 16 | ~~`MediaController.analyze_result_ready(dict)`~~ | **제거(X-BUS-2 #1)** — 버스 `AnalyzeResult` 직행 | — | (폐기) |
| 17 | ~~`MediaController.analyze_error_occurred(object)`~~ | **제거(X-BUS-2 #2)** — 버스 `AnalyzeError` 직행 | — | (폐기) |
| 18 | ~~`MediaController.analyze_activity()`~~ | **제거(X-BUS-2 #3)** — 버스 `AnalyzeActivity` 직행 | — | (폐기) |
| 19a | `MediaController.canceled_changed(bool)` | `controller.py:_set_canceled` | **인자 구독** — `spawn_worker`가 DownloadWorker에 넘김 (`.connect` 아님) | 일반 |
| 19b | `MediaController.skip_changed(bool)` | `controller.py:_set_skip` | **인자 구독** — DownloadWorker `skip_signal` | 일반 |
| 19c | ~~`MediaController.analyzing_changed(bool)`~~ | **제거(X-BUS-2 #10)** — 소비처 0 (읽기는 `state.analyzing`) | — | (폐기) |
| 20 | `AnalyzeWorker.result_ready(dict)` | `analyzer.py:260,335,423` | `controller.py:_emit_bus_analyze_result` (X-BUS-2 후 버스 직행) | 버스 |
| 21 | `AnalyzeWorker.error_occurred(object)` | `analyzer.py:252,256,432,452` | `controller.py:_emit_bus_analyze_error` (X-BUS-2 후 버스 직행) | 버스 |
| 22 | `AnalyzeWorker.activity()` | `analyzer.py:107,140,176` | `controller.py:_emit_bus_analyze_activity` (X-BUS-2 후 버스 직행) | 버스 |
| 23 | `DownloadWorker.finished_all(int,int)` | `downloader.py:196`, `finalizer_handler.py:122` | `controller.py:285` | 일반 |
| 24a | `ActionBar.url_changed(str)` | `action_bar.py:192` | `main_window.py:731` | 일반 |
| 24b | `ActionBar.analyze_triggered(str,bool)` | `action_bar.py:221` | `main_window.py:732` | 일반 |
| 24c | `ActionBar.download_requested()` | `action_bar.py:110` (`returnPressed`) | `main_window.py:733` | 일반 |
| 24d | `ActionBar.esc_requested()` | `action_bar.py:146` | `main_window.py:734` | 일반 |
| 24e | `ActionBar.load_txt_requested(str)` | `action_bar.py:233,243` | `main_window.py:735` | 일반 |
| 25a–e | ~~`HeaderBar.*` 5종~~ — C-DEAD-UI에서 모듈 삭제 (main_window 헤더 인라인) | — | — | (폐기) |
| 26a | `GuiLogBridge.tui_signal(object,bool,bool)` | `main_window.py:144` (버스 구독) | `main_window.py:808` `QueuedConnection` | 버스 |
| 26b | `GuiLogBridge.full_signal(object,bool)` | `main_window.py:145` (버스 구독) | `main_window.py:809` `QueuedConnection` | 버스 |

### EventBus 이벤트 (v4.0.0 신설)

| # | 이벤트 | 발행 지점 | 구독 지점 | 계열 |
| --- | --- | --- | --- | --- |
| E1 | `DepsChecked(stale, env_summary)` | `updater.py:258` | `startup_coordinator.py:258` | deps |
| E2 | `DepsFailed(labels)` | `updater.py:257` | `startup_coordinator.py:259` | deps |
| E3 | `StaleFound(stale)` | `updater.py:276` | `main_window.py:490` 구독 | deps |
| E4 | `UpgradeDone(ok, summary)` | `updater.py:374` | `startup_coordinator.py:260` | deps |
| E5 | `PotStatus(status)` | `pot_coordinator.py:667,717` | `startup_coordinator.py:266` 구독 | deps |
| E6 | `PotFinished(ok, msg, env_summary)` | `pot_coordinator.py:718` (Qt Signal `:709` 병렬 유지) | `startup_coordinator.py:261` | deps |
| E7 | `PotProgress()` | 삭제됨 (발행·정의 0건) | — | deps |
| E8 | `DepsMissing(names)` | `pot_coordinator.py:618` | `startup_coordinator.py:262` | deps |
| E9 | `StartupUnlocked()` | `startup_coordinator.py:404` | **미구독** | deps |
| E10 | `AnalyzeResult(payload)` | `controller.py:151` | `main_window.py:223` | 일반 |
| E11 | `AnalyzeError(error)` | `controller.py:162` | `main_window.py:224` | 일반 |
| E12 | `AnalyzeActivity()` | `controller.py:171` | `main_window.py:225` | 일반 |
| E13 | `DownloadFinished(success, fail)` | `controller.py:294` | `main_window.py:221` | 일반 |
| E14 | `TaskCardEvent(op, task_id, batch_id, pick_open)` | `control/card_events.py` (starter/retrier/coordinator/analyzer) | `main_window.py` `_on_bus_task_card` | 일반 |

> **실측 교정 (2026-10-13, W-18).** E3·E5 구독 확인, E7 삭제 확인:
> - **E3 `StaleFound`**: `main_window.py:490` 구독 (`_on_bus_stale_found`).
> - **E5 `PotStatus`**: `startup_coordinator.py:266` 구독 (`on_bus_pot_status`).
> - **E7 `PotProgress`**: 정의·발행 모두 소멸 — 행 유지(기록용).
> - **진짜 미구독**: **E9** 1건 (`StartupUnlocked`).
>
> 구 기록 (2026-10-06): E3·E5·E7·E9 미구독 — E3·E5는 이후 구독 연결됨.
>
> **주의: §3 시그널 인벤토리의 `파일:라인`은 2026-10-01 기준이며, 코드 성장으로 인해 현재 라인 번호와 차이가 있을 수 있다.**
> 주요 오차: `updater.py` ±1, `main_window.py` +13~+14, `startup_coordinator.py` +109, `controller.py` +2~+40.

### 이중 정의 시그널

`missing_detected`와 `pot_status_changed`는 **워커와 매니저에 같은 이름으로 두 번**
정의된다(워커 내부 신호 → 매니저 릴레이 신호). 배전반에서 층을 구분해야 하는 이유다.

| 이름 | 워커 계층 | 매니저/코디네이터 계층 |
| --- | --- | --- |
| `missing_detected(list)` | `pot_coordinator.py:55` (_POTWorker) | `pot_coordinator.py:569` (POTCoordinator) |
| `pot_status_changed(str)` | 정의 없음 (_POTWorker에 없음) | `pot_coordinator.py:559` (POTCoordinator), `startup_coordinator.py:47` (StartupCoordinator) |

## 4) 로그 버스 — 시그널이 아닌 통로

`raw_log`는 Qt 시그널이 아니다. bounded queue + 포함관계 버스이며, 모든 계층의
워커 스레드 로그가 여기를 지나 GUI 스레드로 넘어온다.

| 발행 함수 | 위치 | 역할 |
| --- | --- | --- |
| `raw(tag,msg,to_tui,...)` | `core/diagnostics/raw_log_handler.py:253` | 단일 진입. history=전량, F12=전량, TUI=`to_tui=True`만 |
| `log_f12_net(msg,...)` | `core/diagnostics/raw_log_handler.py:325` | 네트워크·수급 원문 (TUI 차단) |
| `log_f12_cli(cmd,out,...)` | `core/diagnostics/raw_log_handler.py:289` | CLI 원문 (TUI 차단) |

포함관계 계약: **"F12가 안 받는 로그"는 존재하지 않는다.** 진행 이벤트
(`is_progress=True`)만 F12 적재에서 제외된다 — 같은 틱이 초마다 쌓이면
진단 가치가 무의미해지기 때문.

## 5) 모듈 책임과 관심사 (v4.0.0)

| 모듈 | 계층 | 책임 | 알리는 방식 |
| --- | --- | --- | --- |
| `main.py` | L0 | 부트스트랩 전용, 장면 실행만 | — |
| `core/event_bus.py` | L1 | **제어 신호용 Pub/Sub 버스** (v4.0.0 신설) | `emit`/`on` API |
| `control/startup_coordinator.py` | L3 | READY 게이트 + 기동 표기 SSOT + **기동 타이머 소유**(500/700ms singleShot, 1초 폴링) | `ready_emitted`·`ui_unlocked`·`raw_log`·EventBus 구독 |
| `control/startup_state.py` | L3 | 기동 상태 단일 공급원(RLock, 플래그 조합) | `can_emit_ready()` 등 |
| `control/gate_state.py` | L3 | 게이트·워치독 무장/해제·POT 재시도 상태(Qt 무의존 컨테이너) | 반환값만(시그널 없음) |
| `control/pot_coordinator.py` (`pot_manager.py`는 re-export shim) | L3 | POT 수명주기, 누락 감지 중계, heal 워커 스폰·회수 | `pot_*`·`missing_detected`·EventBus 발행(DepsMissing/PotProgress/PotFinished) |
| `control/controller.py` | L3 | 다운로드 세션 상태 머신, URL 검증 게이트, 워커 생명주기 | `analyze_*`·`canceled/skip/analyzing`·EventBus 발행(AnalyzeResult/AnalyzeError/AnalyzeActivity/DownloadFinished) |
| `workers/updater.py` | L3 | deps 검사·일괄 수급, 판정 플래그(`blocking`/`rebuild`) | 4종 시그널 + EventBus 발행(DepsChecked/DepsFailed/UpgradeDone) |
| `pot_coordinator.py` `_POTWorker` (`:41`) | L3 | heal 감지 → 진행바 수급 → probe, heal 후 deps 재검사 | 3종 시그널 (heartbeat은 정의만, emit 없음) |
| `workers/analyzer.py` | L3 | yt-dlp URL 분석(경량/딥), 추출 우회 | 3종 시그널 |
| `workers/downloader.py` | L3 | 배치 다운로드 오케스트레이션(평탄화·분기·마감) | `finished_all` + EventBus 발행(DownloadFinished) |
| `infra/provisioning/*` (18) | L2 | 수급 파이프라인(plan→resolver→executor→verifier→committer) | `raw_log`·진행 콜백 |
| `infra/components_registry.py` | L2 | ffmpeg/node 개별 수급, `ProgressBar` heal 진행 | `ProgressBar`→`raw_log` |
| `infra/updater.py` | L2 | `check_deps()` 판정(verdict enum) | 반환값·`raw_log` |
| `infra/pot_server_service.py`·`node_provider_service.py` | L2 | POT 서버 수명주기, node 런타임 요구 충족 | `raw_log`·프로브 결과 |
| `ui/main_window.py` | L4 | 버스 구독(EventBus+raw_log), 워치독 판정(_poll_watchdogs), 분석 타이머 | 시그널 구독 → UI 갱신 |
| `ui/pick_controller.py` | L4 | ENTRY/포맷 선택기 로직 (X-2a, MainWindow에서 이관, 상태는 win) | win delegate → controller |
| `ui/enrich_controller.py` | L4 | TXT enrich 워커 수명주기 (X-2b, 동 패턴) | win delegate → controller |
| `ui/task_card_console.py` | L4 | 카드 시드/갱신/마감 배선 + 존재 원장(`_CardLedger`, E-4'') | TaskCardEvent 해소 지점 |
| `control/card_events.py` | L3 | 카드 조작 발행 헬퍼 (X-1, `emit_card`/`pick_open_of`) | TaskCardEvent 발행 |
| `core/diagnostics/progress_bar.py` | L1 | **진행 바 정본**(`pct`/`bar_frac`/`speed`, msg는 상태 토큰) | `emit_progress`→`raw_log` |
| `ui/components/action_bar.py` | L4 | 사용자 입력 → 시그널 | 5종 시그널 |
| `core/diagnostics/raw_log_handler.py` | L1 | 단일 진실 버스(history⊇F12⊇TUI) | 자체 구독(큐) |
| `core/diagnostics/log_event.py` | L1 | `LogEvent` DTO(판정 플래그 포함) | 데이터만 |
| `core/diagnostics/log_emitter_service.py` | L1 | `emit_component`/`emit_warn`/`emit_progress` 라벨링 SSOT | `LogEvent` 반환 |
| `core/event_bus.py` | L1 | **제어 신호용 EventBus** (Pub/Sub) | `emit`/`on` API |
| `pipeline/*` (17) | L2 | 대상 분류·평탄화·다운로드 진행 틱·마감 | `raw_log`·콜백 |

## 6) 표기 SSOT — 누락 WARN이 상위에서 나오는 이유

2026-10-01 교정. 감지 지점이 표기를 직접 만들면 의존성이 늘 때마다 문구가
갈린다. 실제로 그렇게 되었고, 그 결과 주황 WARN이 아니었고 TUI에서 아예 사라졌다.

| 단계 | 계층 | 책임 |
| --- | --- | --- |
| ① 감지 | `_POTWorker._detect_missing()` | `self.missing`에 **이름만** (`ffmpeg`/`node`/`ytdlp`/`bgutil`) |
| ② 중계 | `POTManager.missing_detected` | 신호 전달만 — 문구 없음 |
| ③ 발산 | `StartupCoordinator._on_missing_detected()` | `_MISSING_LABEL` 표로 **표준 WARN 1줄**(주황), `to_tui=True` |
| ④ heal | `_POTWorker._heal_missing()` | `ProgressBar` 진행 바로 실제 수급 |
| ⑤ 완료 | `ffmpeg restored`(동일 `component_id` → 제자리 갱신) → READY | |

**감지와 heal이 분리된 이유.** 한 함수면 WARN이 진행 바 **뒤**에 와서
"무엇이 손상됐는지"가 먼저 보이지 않는다. 계약은 이 순서다:

```
헤드로그 → 의존성 누락 WARN(주황) → heal 진행 바 → READY
```

**`emit_error_standard`/`emit_error_warn`이 `component_id`를 받는 이유.**
`_note`의 TUI 게이트는 `component_id`/`is_progress` presence로 통과를 다시는데,
표준 에러 헬퍼가 이걸 받을 수 없어서 누락 WARN이 F12에만 남고 TUI에서
사라졌다(실측). 헬퍼가 진행 속성을 받아야 게이트를 통과한다.

## 7) 진행 표기 규격

진행 바의 정본은 `core/diagnostics/progress_bar.py` 하나다. 최초 수급·heal·update가 모두
같은 정본을 쓴다 — 별도 형식을 만들면 수급과 heal이 화면에서 달라지고
어느 쪽이 표준인지 모른다.

| 항목 | 규격 |
| --- | --- |
| `msg` | 상태 토큰만: `starting` / `downloading` / `verifying` / `completed` / `failed` |
| 수치(%) | `pct` 필드 |
| 바 길이 | `bar_frac` 필드 (0.0~1.0) |
| 속도 | `speed` 필드 |
| 동일 행 갱신 | `component_id` 동일 |
| 단계 전환 | `ProgressBar.phase(msg)` — 바 하나, 토큰만 교체 |

수치를 `msg`에 박아넣으면 소비자가 표기로 추측하게 된다(§12-48). 그래서
`"downloading X — 42% (3MB/7MB)"` 같은 형식은 금지된다.

## 8) 리뷰 기록

작성 후 소스 대조로 실제 오류 2건을 잡아 바로잡았다. 같은 실수를 반복하지
않기 위해 남긴다.

| 발견 | 오류 | 정정 |
| --- | --- | --- |
| 1차 | `MediaController.analyze_*` 3종을 `.emit`로 적었으나 실제로는 **릴레이 `.connect`**(`controller.py:132-134`) | 표에 `(릴레이)` 표기 |
| 2차 | `ActionBar.*`·`HeaderBar.*` 와일드카드로 뭉뚱그려 13개 개별 신호가 드러나지 않음. 3개는 누락 | 19a~26b로 행 분할, 전수 대조 무누락 |
| 3차 | `work_tick` 구독처를 "폴백 타이머 연장 경로"라고 **추측**했으나 실제 구독자 0건 | 의도 추적 후 **제거**(§8.3) |
| 3차 | `control/gate_state.py`를 모듈 책임 표에서 누락 | 행 추가(Qt 무의존, 시그널 없음) |

### 8.3 `UpdateWorker.work_tick` 제거 (의도 추적 결과)

**의도.** 폴백 타이머(`_fallback_timer`) 연장이 목적이었다. 폴백 타이머는
v3.8.1에서 완전히 제거됐다(`main_window.py:264-267` 주석). 그때 **슬롯만**
지우고 Signal 정의와 `_tick()` 발행 호출을 남겨뒀다.

**후계 회로.** v4.0.0 Phase 2에서 게이트 워치독 타임아웃 판정은 `_poll_watchdogs()`(main_window.py:423, 1초 폴링)에서 분석 워치독만 처리하도록 축소되었다. `_on_analysis_timeout()`이 실제 후계 함수이며, `_on_gate_timeout()`은 코드에 존재하지 않는다(2026-10-01 기준). `pot_work_tick`(POT)만 이 회로에 연결돼 있었고
`work_tick`(UpdateWorker)만 빠져 있었다 — 그래서 구독자 0건이었다.

**판단.** 폴백 타이머 연장이 목적이고 그 회로가 사라졌으므로 **제거가 맞다.**
정의(`work_tick`)·발행(`_tick` 호출)·계약 테스트를 함께 걷어냈다. 구독자 없는
하트비트는 다음 사람이 "폴백 타이머 연장 신호인가?" 하고 되살릴 미끼가 된다.

**남긴 것.** `_had_action()`은 `_tick`이 유일한 호출부였지만 판정 로직 자체는
유효하다(`_provision_cb`의 "요약 결론" 축약에 쓰임). 그래서 **함수는 유지**하고
docstring에 용도를 명시했다.
