# core_pipeline_architecture.md — 핵심 아키텍처 및 파이프라인 명세

> **상위 인덱스**: [HANDOVER.md](../HANDOVER.md)  
> **관련 문서**: [ui_and_signal_map.md](ui_and_signal_map.md) │ [DEVELOPMENT_GUARDRAILS.md](../guides/DEVELOPMENT_GUARDRAILS.md) │ [LOGGING_POLICY.md](../guides/LOGGING_POLICY.md)

---

## 1. 6대 계층 구조 (Layered Architecture)

v4.0.0 아키텍처 개편을 통해 시스템은 단방향 의존성 흐름을 갖는 6대 계층으로 정돈되었습니다.

```text
[Layer 5: UI Layer] (minint/ui/)
  └── MainWindow, Dialogs, Theme, LogConsole, Components (ActionBar)
       │ (Qt Signals & Direct Call)
       ▼
[Layer 4: Control Layer] (minint/control/)
  └── StartupCoordinator, MediaController, StartupState, POTManager, GateState
       │ (Worker Thread Spawning & Coordination)
       ▼
[Layer 3: Worker Layer] (minint/workers/)
  └── DownloadWorker, AnalyzeWorker, UpdateWorker
       │ (Context passing & Pipeline Invocation)
       ▼
[Layer 2: Pipeline Layer] (minint/pipeline/)
  └── target_downloader/ (dispatch, flatten, error, naming, options) — 사이트 구현은 sites/ 소유 (M2b-3)
  └── progress_emitter_service, live_recorder_handler, finalizer_handler, dl_context
       │         ┌─ [Site Plugins] (minint/sites/) — M1~M6, 유일한 사이트 지식 보유처
       │         │   protocol, registry, youtube, chzzk, generic, twitch (M5a)
       │         │   youtube_vod, chzzk_downloader, chzzk_api (M2b-3 이전)
       ├─────────┤
       │         └─ [Media] (minint/media/) — M3~M5, 미디어 종류 추상화
       │             kinds, variant, container (M2a 이전), fetch (M5b)
       ▼
[Layer 1: Core Domain] (minint/core/)
  └── event_bus, media, media_tables, cookies, content_type, playlist
  └── task_model (needs_pot·_is_same_batch 단일 출처)
       │
       ▼
[Layer 0: Infra Layer] (minint/infra/)
  └── po_client, watchdog, node_provider_service, pot_server_service, pot_provider_service, components_registry, updater, archiver, cleaner, os_platform, paths
  └── provisioning/ (planner, executor, committer, bridge, installer, manifest, resolver, verifier, downloader, verdict, lock, orchestrator, state_resolver, auditor, pot_provisioner, models, channel_transition)
  └── ytdlp/ (binary, inprocess, logger_bridge, runner_service)
       │
       ▼
[Layer -1: Foundation] (minint/foundation/) — W-16 승격, design_philosophy §1.1 참조
  └── diagnostics/ (log_event, log_history, raw_log_handler, error_log_handler, log_emitter_service, progress_bar)
  └── config, text_parser, speed_window, site_detector, file_utils
```

### 1.1 계층별 단방향 의존성 규칙 (W-16 foundation 승격 반영)

- **상위 → 하위 단방향 참조**: UI → Control → Workers → Pipeline → Core → Infra → Foundation 순서로만 의존성이 흘러야 함. Foundation은 전 계층이 하향 참조한다.
- **Core 계층의 순수성**: `core/`는 비즈니스 로직의 중심으로, `infra/`나 `ui/` 등 하위/구현 세부 계층을 런타임에 역참조하지 않음 (2026-10-17: `cookies.py` → `infra/ytdlp/` 이관으로 lazy 1건까지 소거 — `tests/test_layering.py`가 역참조 0을 강제).
- **Infra → UI 역참조 0건**: 시스템 프로비저닝이나 외부 툴 연동 계층이 UI 위젯이나 렌더러를 직접 참조하는 결함은 차단됨 (`foundation/diagnostics/progress_bar.py`로 뷰 비의존 격리).
- **Loose Coupling (EventBus)**: 전역 상태 전달 및 모듈 간 통신은 `core/event_bus.py`의 13종 도메인 이벤트를 매개로 수행하여 결합도를 최소화함.

---

## 2. 계층별 모듈 현황 (v4.0.0 실측 107개 계층 모듈 기준선 — 2026-10-05)

> 모듈 수는 `minint/{ui,control,workers,pipeline,core,infra}` 아래의 Python 파일을
> `__init__.py` 포함으로 집계한 현재 소스 기준이다. `minint/__init__.py`는 계층
> 외 루트 패키지 파일이므로 107개에 포함하지 않는다.

### 2.1 UI 계층 (`minint/ui/`, 18개 모듈)

| 모듈 경로 | 주요 클래스/함수 | 책임 및 역할 |
| --- | --- | --- |
| `ui/__init__.py` | 패키지 선언 | UI 서브패키지 노출 |
| `ui/main_window.py` | `MainWindow` (3,658줄, X-2a/b) | 메인 윈도우 UI 조립, 이벤트 루프 연결, `_GuiLogBridge` 중계 |
| `ui/task_card_console.py` | 카드 배선 + `_CardLedger` | 3줄 카드 시드/갱신/마감, 존재 원장 (E-4'') |
| `ui/dialogs/` | 패키지 Facade (`__init__.py` 재수출) | 단일 모듈→8파일 패키지, 구 임포트 경로 100% 호환 |
| `ui/dialogs/settings.py` | `SettingsDialog` | 사용자 설정 대화상자 |
| `ui/dialogs/cookie.py` | `CookieSelectDialog`, `CookieViewerDialog` | 쿠키 선택·조회 대화상자 |
| `ui/dialogs/countdown.py` | `ActionCountdownDialog` | 동작 카운트다운 확인 대화상자 |
| `ui/dialogs/notice.py` | `ExitConfirmDialog`, `TuiNoticeDialog` | 종료 확인·알림 대화상자 |
| `ui/dialogs/deps_provisioning.py` | `DepsProvisioningDialog` | 의존성 수급 진행 대화상자 |
| `ui/dialogs/verbose_log.py` | `VerboseLogWindow` | F12 상세 로그 팝업 창 |
| `ui/dialogs/custom_combo.py` | `CustomComboBox` | 고정폭 콤보박스 위젯 |
| `ui/theme.py` | `Theme`, `apply_theme` | QSS 스타일시트, 모노스페이스 폰트, 팔레트 단일 진실 |
| `ui/log_console.py` | `ConciseLogConsole` | 메인 TUI 콘솔 조판(E-3 직삽), ANSI 컬러 렌더링 |
| `ui/log_mirror.py` | `VerboseLogWindow` | F12 상세 로그 팝업 창, 원문 append 및 제자리 갱신 |
| `ui/tui_grid.py` | `TuiGridOverlay` | TUI 문자열 그리드 조판 및 픽셀/컬럼 매핑 보조 |
| `ui/components/__init__.py` | 컴포넌트 선언 | ActionBar 재수출 Facade |
| `ui/components/action_bar.py` | `ActionBar` | 다운로드/분석/취소 버튼 및 URL 입력창 바인딩 위젯 |
| `ui/pick_controller.py` | `PickController` | ENTRY/포맷 선택기 로직 (X-2a) |
| `ui/components/format_picker_overlay.py` | `FormatPickerOverlay` | 콘솔 viewport 내부 포맷 선택 lifecycle, 선택 ID signal, 분석 stream spec 제자리 갱신 연결 |

### 2.2 제어 계층 (`minint/control/`, 9개 모듈)

| 모듈 경로 | 주요 클래스/함수 | 책임 및 역할 |
| --- | --- | --- |
| `control/__init__.py` | 제어 패키지 선언 | 제어 모듈 재수출 |
| `control/controller.py` | `MediaController` | 워커 스레드 스폰, 취소/스킵 제어, 입력 상태 머신 관리 |
| `control/startup_coordinator.py` | `StartupCoordinator` | 기동 게이트 오케스트레이션, 단계별 상태 보고 취합, READY 발산 |
| `control/startup_state.py` | `StartupState` | READY 게이트 단일 진실 공급원 (`can_emit_ready` 멱등성 보장) |
| `control/pot_manager.py` | `POTManager` (re-export shim, 실체는 `POTCoordinator`) | 구 임포트 경로 호환용 재수출 (pot_coordinator.py:1-22) |
| `control/pot_coordinator.py` | `POTCoordinator` | PO Token 서버 수명주기, 토큰 캐시, 백그라운드 프리웜 통제 |
| `control/event_bridge.py` | `QtEventBridge` | EventBus→Qt QueuedConnection 스레드 안전 디스패치 (`_dispatch_signal`) |
| `control/gate_state.py` | `GateState` | UI 입력 가능 여부 및 의존성/POT 준비 상태 평가 |
| `control/integrity_notice.py` | `show_integrity_alert` | 배포판 페이로드 무결성 손상 경고 조판 |
| `control/card_events.py` | `emit_card`/`pick_open_of` | 카드 조작 발행 (X-1, TaskCardEvent) |
| `control/download_coordinator.py` | `DownloadCoordinator` | 다운로드 수명주기 (X-1: ui import 0) |
| `control/analyze_coordinator.py` | `AnalyzeCoordinator` | 분석 오케스트레이션 (X-1: ui import 0) |

### 2.3 워커 계층 (`minint/workers/`, 4개 모듈)

| 모듈 경로 | 주요 클래스/함수 | 책임 및 역할 |
| --- | --- | --- |
| `workers/__init__.py` | 워커 선언 | 워커 모듈 재수출 Facade |
| `workers/downloader.py` | `DownloadWorker` | 비동기 다운로드 실행 QThread (로그 시그널 0건, EventBus 경유) |
| `workers/analyzer.py` | `AnalyzeWorker` | 비동기 메타데이터 분석 QThread (yt-dlp 순정 단일 호출) |
| `workers/updater.py` | `UpdateWorker` | 의존성 백그라운드 검사 및 프로비저닝 수행 QThread |

### 2.4 파이프라인 계층 (`minint/pipeline/`, 17개 모듈)

| 모듈 경로 | 주요 클래스/함수 | 책임 및 역할 |
| --- | --- | --- |
| `pipeline/__init__.py` | 파이프라인 선언 | 파이프라인 진입점 재수출 |
| `pipeline/dl_context.py` | `DownloadContext` | 다운로드 트랜잭션 상태를 담는 불변 Dataclass |
| `pipeline/classifier_service.py` | `ItemClassifier` | 미디어 항목 사전 분류 및 규격 단일 출처 (OCP) |
| `pipeline/fault_interceptor.py` | `RuntimeFaultInterceptor` | 런타임 예외 중 의존성 결함만 선별해 복구 오케스트레이터로 에스컬레이션 |
| `pipeline/live_recorder_handler.py` | `LiveRecorderHandler` | 치지직/외부 실시간 HLS 스트림 FFmpeg 캡처 및 리먹싱 |
| `pipeline/finalizer_handler.py` | `FinalizerHandler` | 작업 완료/실패 마감 처리 및 단일 TUI 요약 발행 |
| `pipeline/progress_emitter_service.py` | `ProgressEmitterService` | yt-dlp 훅을 TUI/F12 LogEvent 규격으로 변환/중계 |
| `pipeline/target_downloader/__init__.py` | 다운로더 패키지 선언 | dispatch·공유 플러밍 Facade (M6: sites 소유물 shim 삭제) |
| `pipeline/target_downloader/dispatch.py` | `download_target` | registry 핸들러 위임 라우팅 (M1) |
| `pipeline/target_downloader/options.py` | yt-dlp 옵션 조립 | 포맷·병합·쿠키 옵션 (핸들러 도메인 전달, M2b-1) |
| `pipeline/target_downloader/naming.py` | `sanitize_filename` | 파일명 새니타이징 및 번호 매기기 정책 |
| `pipeline/target_downloader/flatten.py` | `flatten_playlist` | 재생목록 및 다중 타깃 평탄화 |
| `pipeline/target_downloader/error.py` | `handle_dl_error` | 다운로드 예외 정규화 및 분류 |
| `sites/` | 사이트 플러그인 | M1~M6 유일 지식 보유처 (표 §1 참조) |
| `media/` | 미디어 추상화 | M3~M5 kinds·variant·container·fetch |

### 2.5 코어 도메인 계층 (`minint/core/`, 11개 모듈)

| 모듈 경로 | 주요 클래스/함수 | 책임 및 역할 |
| --- | --- | --- |
| `core/__init__.py` | 코어 선언 | 코어 도메인 진입점 재수출 |
| `foundation/config.py` | `default_config`, `APP_VERSION` | 설정 기본값(21개 키), 경로 계약 SSOT |
| `core/client_opts.py` | `apply_client_opts` | yt-dlp 런타임 옵션 빌더 및 병렬 단편화 설정 SSOT |
| `core/event_bus.py` | `EventBus` | 제어 신호용 Pub/Sub 이벤트 버스 (13종 Event, X-1 TaskCardEvent) |
| `core/media.py` | `MediaFormat`, `FormatSelector` | 비디오/오디오 코덱 랭킹 및 포맷 품질 판정 |
| `core/batch_query.py` | 배치 데이터 조회 | ui→core 이관 순수 함수 (X-1b) |
| `core/media_library.py` | `MediaRecord`, `load_library` | 다운로드 아카이브 라이브러리 스키마 및 원자적 영속화 (`library.json` SSOT) |
| `core/download_archive.py` | `DownloadArchive` | 완료 ID 영속 아카이브 (sqlite 무제한, 안1) |
| `core/media_tables.py` | `format_picker_lines`, `format_analysis_card` | 포맷/ENTRY 선택 표 순수 문자열 조판 (R-8) |
| `core/task_model.py` | `DownloadTask`, `TaskState` | 개별 다운로드 태스크 도메인 모델·상태 |
| `core/url_normalizer.py` | `normalize_target_url` | URL 정규화 및 플레이리스트 의도 해소 순수 함수 |
| `core/chzzk_client.py` | — | M2b-2 이전 → `sites/chzzk_api.py` |
| `core/site_detector.py` | — | W-16 이전 → `foundation/site_detector.py` |
| `core/content_type.py` | `detect_content_type` | VOD / 클립 / 라이브 / 재생목록 콘텐츠 종류 식별 |
| `core/speed_window.py` | — | W-16 이전 → `foundation/speed_window.py` |
| `core/text_parser.py` | — | W-16 이전 → `foundation/text_parser.py` |
| `core/diagnostics/__init__.py` | — | W-16 이전 → `foundation/diagnostics/` (이하 동일) |
| `foundation/diagnostics/log_event.py` | `LogEvent`, `STAGE`, `STATUS` | 4컬럼 로그 표준 봉투 데이터클래스 및 규격 상수 SSOT |
| `foundation/diagnostics/log_history.py` | `LogHistory` | 메모리 링 버퍼 및 디스크 로그 파일 기록기 |
| `foundation/diagnostics/raw_log_handler.py` | `RawLogHandler`, `raw` | 전체 로그 수신 및 TUI/F12 분기 디스패처 단일 진입점 |
| `foundation/diagnostics/error_log_handler.py` | `emit_error_standard` | 표준화된 4컬럼 에러 로그 포맷팅 및 발행 |
| `foundation/diagnostics/log_emitter_service.py` | `format_log_line` | 16블록 선두 게이지 및 TUI 콘솔 문자열 조판기 |
| `foundation/diagnostics/progress_bar.py` | `render_bar` | Sleek Dash & Head 프레임리스 게이지 바 렌더링 헬퍼 |

### 2.6 인프라 계층 (`minint/infra/`, 37개 모듈)

| 모듈 경로 | 주요 클래스/함수 | 책임 및 역할 |
| --- | --- | --- |
| `infra/__init__.py` | 인프라 선언 | 인프라 진입점 재수출 |
| `infra/po_client.py` | `server_ping` | bgutil PO Token 서버 대상 표준 라이브러리 HTTP 핑 클라이언트 |
| `infra/watchdog.py` | `ProcessWatchdog` | 장기 실행 프로세스 및 좀비 프로세스 감시/회수 |
| `infra/node_provider_service.py` | `ensure_node` | 외부 의존성 Node.js 런타임 수급 및 실행 파일 경로 제공 |
| `infra/pot_server_service.py` | `POTServerService` | bgutil 서버 다운로드, 빌드, 프로세스 스폰, 락 관리 |
| `infra/pot_provider_service.py` | `POTProviderService` | POT 모듈 재수출 호환 Facade |
| `infra/components_registry.py` | `ComponentsRegistry` | FFmpeg, Node 등 외부 바이너리 레지스트리 및 경로 해석 |
| `infra/updater.py` | `check_deps`, `is_first_run` | 의존성 패키지 무결성 및 업데이트 상태 판정 |
| `infra/archiver.py` | `extract_archive` | ZIP/TAR 아카이브 무결성 검증 기반 안전 전개 |
| `infra/cleaner.py` | `cleanup_on_startup` | 기동/종료 시 임시 파일 및 수급 잔여물 정리 |
| `infra/dep_fault_signal.py` | `DepSignal`, `analyze` | 외부 바이너리 실행 장애 및 결함 상태 진단 판정 |
| `infra/os_platform.py` | `get_platform_info` | OS/아키텍처 판별 및 플랫폼 전용 플래그(`CREATE_NO_WINDOW` 등) |
| `infra/paths.py` | `writable_base`, `server_home` | 앱 캐시, 설정, 런타임 자산 경로 단일 출처 |
| `infra/payload_manifest.py` | `verify_deployment` | 배포판 SHA-256 자가 증명 및 손상 진단 |
| `infra/ytdlp/cookies.py` | `get_browser_cookies` | OS 브라우저 쿠키 추출 (yt-dlp 위임) — core에서 이관 (L1→L2 역참조 소거) |
| `infra/provisioning/__init__.py` | 프로비저닝 선언 | 의존성 프로비저닝 Facade |
| `infra/provisioning/planner.py` | `Planner` | 다운로드 대상 컴포넌트 릴리스 API 조회 및 계획 수립 |
| `infra/provisioning/executor.py` | `Executor` | 병렬 다운로드 실행 및 실시간 진행률 발행 |
| `infra/provisioning/committer.py` | `Committer` | 임시 폴더에서 운영 경로로의 원자적 파일 교체 |
| `infra/provisioning/bridge.py` | `ProvisioningBridge` | 프로비저닝 콜백과 시스템 로그 버스 간의 중계 |
| `infra/provisioning/installer.py` | `Installer` | 바이너리 퍼미션(chmod) 부여 및 배치 완료 처리 |
| `infra/provisioning/manifest.py` | `ProvisionManifest` | 설치된 외부 바이너리 버전 및 감사 기록 저장 |
| `infra/provisioning/resolver.py` | `Resolver` | 플랫폼별 최적 다운로드 URL 및 아키텍처 매핑 |
| `infra/provisioning/verifier.py` | `Verifier` | SHA-256 해시 대조 및 바이너리 실행 가능성 검증 |
| `infra/provisioning/downloader.py` | `ParallelDownloader` | 비동기 청크 기반 대역폭 통제 멀티 다운로더 |
| `infra/provisioning/verdict.py` | `Verdict`, `State` (5값), `Gate` (3값) | 의존성 상태·게이트 판정 (READY/FIRST_RUN/UPDATE/DAMAGE/FAILED_LOCK · OK/REBUILD/BLOCK) |
| `infra/provisioning/orchestrator.py` | `DependencyOrchestrator` | 수급 생애주기 오케스트레이션 (resolve→download→verify→commit) |
| `infra/provisioning/state_resolver.py` | `StartupStateResolver` | 기동 상태 판정 (manifest·HealthReport·설정 조합) |
| `infra/provisioning/auditor.py` | `HealthAuditor` | 디스크 존재·크기·플랫폼 형식 감사 (판정 없이 사실 수집) |
| `infra/provisioning/pot_provisioner.py` | `POTProvisioner` | POT 소스→빌드 2단계 중 빌드 소유 (`ensure()` — npm ci/tsc) |
| `infra/provisioning/models.py` | `ComponentUpdateResult` | 프로비저닝 결과 데이터 모델 |
| `infra/provisioning/channel_transition.py` | `ChannelTransitionDecision` | 안정 채널 전이 판정·기록 |
| `infra/provisioning/lock.py` | `FileLock` | 동시 수급 방지용 프로세스 파일 락 |
| `infra/ytdlp/__init__.py` | yt-dlp 패키지 선언 | yt-dlp 서브패키지 노출 Facade |
| `infra/ytdlp/inprocess.py` | `extract_info`, `download` | `import yt_dlp`를 독점 수행하는 유일한 인프로세스 실행 브리지 |
| `infra/ytdlp/runner_service.py` | `RunnerService` | yt-dlp in-process 우선 실행기 (inprocess import 1차, CLI 폴백) |
| `infra/ytdlp/binary.py` | `ensure_ytdlp_binary` | 포터블 whl 패키지 배치 및 sys.path 주입 |
| `infra/ytdlp/logger_bridge.py` | `YTDLPLoggerBridge` | yt-dlp 내부 훅 신호를 시스템 EventBus로 변환 |

---

## 3. 3계층 우회 파이프라인 (Three-Layer Bypass Pipeline)

YouTube 차단 회피는 yt-dlp 순정 로직을 최우선 존중하고, 앱 레벨의 불필요한 수동 클라이언트 로테이션을 완전히 배제합니다. 3계층으로 구성되며 상위 계층은 하위가 **실제로 차단되었을 때만** 가동됩니다.

```text
[요청 시작]
   │
   ▼
[Layer 1: 순정 네이티브 모드 (기본, 항상 가동)]
   ├── player_client="auto" 단일 호출 → yt-dlp 순정 체인 완전 위임
   ├── EJS JS 솔버(node) 자동 실행 + 쿠키 기반 인증 클라이언트 우선
   └── 공개 영상 & 멤버십: 1080p+Opus 즉시 성공 ✅
   │
   ├── (실패 시: 연령제한 또는 봇 체크/포맷 상실 마커 감지)
   ▼
[Layer 2: POT 서버 기동 (조건부 가동)]
   ├── bgutil 서버(Node.js 기반) 가동 및 PO Token / visitorData 획득
   └── 토큰 캐싱 및 프리웜 상태 확정
   │
   ▼
[Layer 3: PO Token 주입 재시도 (최종 보루, 1회만)]
   ├── player_client="auto" 호출에 획득한 PO Token 주입
   └── 연령제한/봇체크 우회 후 1080p+ 분리 포맷(bv*+ba) 확보 ✅
```

### 3.1 분석 및 다운로드 단계별 동작 상세

| 단계 | Layer 1 (순정) | Layer 2 (POT) | Layer 3 (재시도) |
| ------ | ---------------- | --------------- | ------------------ |
| **분석** (`AnalyzeWorker`) | `auto` 단일 호출 → 순정 로테이션 + EJS | `age_limit>0` 시 POT 기동 | 토큰 주입 후 재분석 (1회) |
| **다운로드** (`download_youtube_vod`) | `auto` 단일 호출 → 순정 로테이션 | 봇체크/포맷상실 시 POT 기동 | 토큰 주입 후 재다운로드 (1회) |
| **라이브 프리체크** | `auto` 단일 호출 | — | — |

- **순정 위임 원칙**: 앱에서 클라이언트를 임의 강제하지 않음 (`cfg["yt_player_client"]` 및 수동 선택 드롭다운 완전 제거). 임의 지정 시 yt-dlp 내부의 정상 폴백 체인이 훼손됨.
- **멤버십 영상 처리**: 멤버십 영상은 Layer 1에서 브라우저 쿠키와 EJS 솔버로 즉시 해결되므로 POT 게이트에서 제외됨.

---

## 4. 렌더링 엔진 정책 (Rendering Engine Policy)

Minint는 **PySide6 (Qt 엔진)**을 기반으로 모노스페이스 Flat TUI를 조판합니다.

- **Qt 엔진 유지 근거**: 모노스페이스 폰트 강제 제어, 유니코드 블록(━, ╸, ┈) 픽셀 단위 칼정렬, OS 레벨 마우스/클립보드 지원을 충족함.
- **프레임워크 비의존 핵심 로직**: 미디어 포맷 분석(`media.py`), 콘솔 조판기(`log_emitter_service.py`), 다운로드 파이프라인(`target_downloader/`)은 Qt UI 프레임워크와 무관한 순수 Python으로 유지되어 향후 헤드리스 CLI나 웹 대시보드로 손쉽게 확장 가능함.
- **동일 라인 제자리 갱신 (In-Place Overwrite)**: `DL │ RUN` 및 `LIVE │ RUN` 틱 로그는 매 틱마다 새 줄을 만들지 않고 커서 조작을 통해 마지막 줄을 제자리 갱신함.
