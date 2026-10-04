# [Idea Exploration] 차세대 의존성 수급 및 자가 치유(Self-Healing) 아키텍처 심층 해부 및 설계 결정안

> **문서 상태**: DRAFT (Idea Refine & Architecture Decision Proposal)  
> **작성 일자**: 2026-10-04  
> **기준선**: v4.0.0 (실측 감사 보고서 반영, 986 passed, 린트 0건)  
> **참조 문서**:  
>
> - [`tasks/reports/20261004_DEPS_SELF_HEALING_AUDIT_REPORT.md`](../reports/20261004_DEPS_SELF_HEALING_AUDIT_REPORT.md) (의존성 자가수급 및 자가치유 실측 감사 보고서)  
> - [`docs/HANDOVER.md`](../../docs/HANDOVER.md) (시스템 전역 핸드오버 및 구조)  
> - [`docs/architecture/design_philosophy.md`](../../docs/architecture/design_philosophy.md) (설계 철학 및 개발 방향성 SSOT)  
> - [`docs/architecture/deps_architecture.md`](../../docs/architecture/deps_architecture.md) (기존 의존성 아키텍처 명세)  
> - [`minint/core/config.py`](../../minint/core/config.py) (설정 및 의존성 캐시 SSOT)  
> - [`minint/infra/updater.py`](../../minint/infra/updater.py) (의존성 검증 및 설치 인프라)  
> - [`minint/ui/main_window.py`](../../minint/ui/main_window.py) (UI 기동 및 의존성 게이트웨이)  
> - [`minint/workers/updater.py`](../../minint/workers/updater.py) (백그라운드 업데이트 워커)  
> - [`minint/control/pot_coordinator.py`](../../minint/control/pot_coordinator.py) (POT 서버 생명주기 관리자)  

---

## 1. 배경 및 문제 의식 (Background & Motivation)

### 1.1 "자가 치유"라는 이름 뒤에 감춰진 땜질과 영구 잠금
Minint(구 ChzzkTube)의 설계 문서([`docs/architecture/deps_architecture.md`](../../docs/architecture/deps_architecture.md))는 시스템이 **"Zero-Setup"**과 **"Self-Healing(자가 치유)"**을 완벽하게 지원한다고 명시하고 있었다.  
사용자가 별도의 FFmpeg나 Node.js를 설치하지 않아도 앱이 스스로 디스크를 검사하고, 결함이 발견되면 런타임에 즉시 치유하여 중단 없는 다운로드 경험을 제공한다는 것이 시스템의 핵심 가치였다.

그러나 실측 감사 보고서([`tasks/reports/20261004_DEPS_SELF_HEALING_AUDIT_REPORT.md`](../reports/20261004_DEPS_SELF_HEALING_AUDIT_REPORT.md))를 통해 확인된 실상은 참담했다:
1. **자가 치유 회로의 단절**: 기동 시 의존성 손상(`DAMAGE`)이 감지되면 앱은 복구 워커를 실행하지 않고 UI의 모든 액션 게이트를 닫은 채 **영구 잠금(Lockdown)** 상태로 방치된다.
2. **첫 실행 판정의 모순**: 사용자가 설정을 초기화하겠다고 `dl_config.json`을 삭제하면, 의존성 바이너리가 디스크에 온전히 살아있음에도 의존성 버전 레지스트리가 함께 날아가며 **불필요한 첫 실행 설치 프로비저닝이 강제 트리거**된다. 반대로 바이너리가 0바이트로 깨져 있어도 설정 파일만 남아있으면 첫 실행이 아니라고 판단해 복구를 포기한다.
3. **타입 불일치와 조건문 맹점**: 반환값은 문자열 `"block"`인데 코드는 `Gate.BLOCK` Enum을 비교하여 영원히 매칭되지 않고, 필수 컴포넌트가 존재하지 않으면(`if node:`) 아예 누락 목록에서 제외해버리는 치명적 논리 오류가 잠복해 있었다.
4. **땜질식 눈대중 파싱과 하드코딩**: 백그라운드 작업의 성공 여부를 로그 텍스트 안에 `"downloading"`, `"fetching"` 같은 영문 단어가 들어있는지로 판정하고 있었으며, `2024.12.19` 같은 구버전 문자열이 코드 곳곳에 하드코딩되어 있었다.

### 1.2 토론 안건 (Discussion Agenda)
- **과연 현재 구조가 '실무적이고 우아한'가?**
  - 단 하나의 설정 파일에 UI 옵션과 시스템 바이너리 무결성 메타데이터가 뒤섞여 있는 단일 책임 원칙(SRP) 위반.
  - 디스크의 물리적 진실(Ground Truth)을 보지 않고 JSON 파일 존재 여부로 첫 실행을 가늠하는 취약한 판정.
  - 기동 전 검증(Pre-flight)과 기동 중 검증(Runtime)이 분절되어 있고, 런타임 치유는 오직 `youtube_vod.py` 한 파일에만 임베딩되어 있는 극단적 편협성.
- **우리가 지향해야 할 아키텍처는 무엇인가?**
  - **Zero-Assumption, Disk Truth First**: 디스크의 실제 바이너리 무결성을 기반으로 한 상태 판정.
  - **SRP 분리**: UI 설정(`settings.json`)과 의존성 무결성 캐시(`deps_state.json`)의 철저한 격리.
  - **Closed-Loop Self-Healing**: 손상이 감지되면 진단부터 격리, 재수급, 검증, 복구까지 끊김 없는 폐루프(Closed-Loop) 상태 머신 확립.
  - **Type-Safe & Observable**: 문자열 눈대중 파싱을 완전히 제거하고, 엄격한 Enum 및 구조화된 이벤트 버스로 추적.

---

## 2. 현재 상태의 심층 해부 (Deep-Dive Anatomical Audit)

현재 코드베이스에 존재하는 구조적 병목과 안티패턴을 8개 영역으로 정밀 해부한다.

### 2.1 [SRP 붕괴] `dl_config.json`의 이중 국적과 설정 삭제 시의 재앙
- **현상**: [`minint/core/config.py:15-37`](../../minint/core/config.py#L15-L37)에서 `dl_config.json` 하나에 UI 설정(창 크기, 다운로드 경로, 테마, 필터)과 의존성 메타데이터(`deps.ffmpeg.installed`, `deps.ytdlp.version` 등)가 한 객체로 묶여 관리됨.
- **치명적 부작용**:
  - 일반 사용자가 UI 설정 오동작이나 오염으로 인해 "설정 초기화"를 위해 `dl_config.json`을 삭제하는 일은 매우 흔함.
  - 설정 파일을 지우는 순간, 디스크 `bin/` 폴더에 수백 MB에 달하는 FFmpeg, Node.js, yt-dlp 바이너리가 멀쩡히 살아있음에도 앱은 `is_first_run() == True`로 판정함.
  - 앱 기동 시 대화 상자가 뜨며 수백 MB의 바이너리를 GitHub에서 다시 다운로드하려고 시도하거나, 기존 파일과의 덮어쓰기 충돌을 야기함.
  - 반대로 사용자가 다운로드 경로만 변경했는데도 `save_config()`가 호출되어 불필요하게 `deps` 메타데이터 전체가 I/O 동기화됨.

### 2.2 [원천적 모순] 첫 실행(`is_first_run`) 판정의 허구
- **현상**: [`minint/infra/updater.py:71`](../../minint/infra/updater.py#L71)
  ```python
  def is_first_run() -> bool:
      return not config_path().exists()
  ```
- **문제점**:
  - "첫 실행"이란 본래 **"앱이 구동에 필요한 필수 바이너리와 환경을 갖추지 못했는가?"**를 뜻해야 함.
  - 하지만 현 코드는 오직 `dl_config.json`의 파일 존재 유무만 확인하므로, **"바이너리는 없는데 설정 파일만 복사해 온 환경"**에서는 첫 실행이 아니라고 판단하여 프로비저닝을 건너뛰고, 직후 바이너리 부재로 런타임 크래시가 발생함.
  - 반대로 **"바이너리가 모두 완비된 포터블 패키지"**라도 설정 파일이 없으면 무조건 첫 실행으로 간주하여 사용자에게 불필요한 설치 안내 팝업을 띄움.

### 2.3 [배선 단절] 손상(`DAMAGE`) 감지 시의 영구 잠금(Lockdown)
- **현상**: [`minint/ui/main_window.py:1318-1336`](../../minint/ui/main_window.py#L1318-L1336)
  ```python
  if gate is Gate.DAMAGE:
      self._deps_failed = True
      self._action_gateway.report_deps(False)
      # 복구 워커 트리거 코드가 전무함!
  ```
- **문제점**:
  - `Gate.FIRST_RUN`일 때는 `_launch_first_run_provisioning()`을 통해 `UpdateWorker(upgrade=True)`를 실행함.
  - 그러나 `Gate.DAMAGE`일 때는 오직 에러 로그를 찍고 `report_deps(False)`로 액션 게이트만 걸어잠근 뒤 **어떤 복구 동작도 시도하지 않음**.
  - 사용자는 다운로드 버튼이 비활성화된 채 "의존성 손상됨" 메시지만 보게 되며, 재시작해도 똑같이 잠김 상태가 반복되는 데드록(Deadlock)에 빠짐.

### 2.4 [타입 불일치] Gate Enum vs 문자열 `"block"`
- **현상**:
  - [`minint/infra/updater.py:429`](../../minint/infra/updater.py#L429): `_resolve_component`가 `Gate.BLOCK` 대신 문자열 `"block"`을 반환.
  - [`minint/workers/updater.py:101`](../../minint/workers/updater.py#L101): 워커 내부에서 `g is Gate.BLOCK`으로 비교.
- **결과**:
  - `"block" is Gate.BLOCK`은 Python에서 항구적으로 `False`임.
  - 따라서 블록되어야 할 컴포넌트가 워커에서 무시되거나 비정상적인 제어 흐름으로 빠져나감.

### 2.5 [논리적 맹점] `_POTWorker._detect_missing()`의 역설
- **현상**: [`minint/control/pot_coordinator.py:227-237`](../../minint/control/pot_coordinator.py#L227-L237)
  ```python
  node = find_node()
  if node and not bundled_npm_ok(node):
      self.missing.append("npm-packages")
  ```
- **문제점**:
  - 만약 `node` 바이너리가 손상되어 0바이트가 되거나 삭제되어 `find_node()`가 `None`을 반환하면?
  - `if node` 조건이 `False`가 되어 하위 블록 전체가 스킵됨!
  - 즉, **Node.js가 아예 없거나 손상되었는데도 `missing`에 추가되지 않는 역설**이 발생함.
  - 게다가 이 검사 함수는 POT 서버의 핵심인 `yt-dlp`와 `bgutil`의 존재 여부는 아예 검사조차 하지 않음.

### 2.6 [런타임 편협성] `youtube_vod.py` 외 타 도메인의 무방비 노출
- **현상**: [`minint/pipeline/target_downloader/youtube_vod.py:260`](../../minint/pipeline/target_downloader/youtube_vod.py#L260)에만 `_heal_dependency`가 구현되어 있음.
- **문제점**:
  - Chzzk VOD/Clip, 치지직 라이브 녹화, 또는 URL 분석기(`Analyzer`)가 FFmpeg나 바이너리 손상을 만났을 때는 자가 치유를 트리거할 방법이 전무함.
  - YouTube 파이프라인조차도 POT 서버가 죽거나 Node.js가 응답하지 않을 때 발생하는 오류를 `is_dep_fault`로 인식하지 못하고 일반 네트워크/추출 실패로 삼켜버림.

### 2.7 [빌드 허구] 문서와 불일치하는 POT 서버 런타임 프로비저닝
- **현상**:
  - 문서: `youtube_vod._heal_dependency` 시 `ensure_node_server`가 트리거되어 `npm ci && tsc` 컴파일이 수행된다고 기술.
  - 실측: `youtube_vod._provision_sync` 내부에는 `ensure_node_server` 호출이 없으며, 오직 `ensure_bgutil`만 호출됨. `main.js`가 손상되거나 부재할 때 백그라운드 서버가 기동되지 않고 조용히 실패함.

### 2.8 [땜질식 로직 & 하드코딩] 눈대중 문자열 파싱과 구버전 고착
- **현상 1**: [`minint/workers/updater.py:129-138`](../../minint/workers/updater.py#L129-L138)
  ```python
  if any(kw in line.lower() for kw in ("downloading", "fetching", "updating", "extracting")):
      self._had_action = True
  ```
  콘솔 출력 로그에 특정 단어가 찍혔는지를 문자열로 스캔하여 업데이트 여부를 판정하는 취약한 구조.
- **현상 2**: [`minint/infra/updater.py:53-56`](../../minint/infra/updater.py#L53-L56)
  `_NODE_FALLBACK_VER = "v20.18.1"`, `_YTDLP_FALLBACK_VER = "2024.12.19"`
  오래된 버전이 하드코딩되어 네트워크 오류 시 최신 YouTube 암호화 알고리즘을 지원하지 못하는 2년 전 구버전으로 다운그레이드될 위험 상존.

---

## 3. 차세대 아키텍처 설계 원칙 (Architectural Decisions)

이상의 결함을 근본적으로 해소하기 위해 7대 아키텍처 원칙을 수립한다.

```mermaid
flowchart TD
    subgraph Storage["[원칙 1] 단일 책임 영속화 (Storage SRP)"]
        US["user_settings.json\n(순수 사용자 UI/다운로드 설정)"]
        DM["deps_state.json\n(바이너리 무결성, 해시, 버전 캐시)"]
    end

    subgraph Inspection["[원칙 2] 디스크 실측 기반 판정 (Disk Truth)"]
        HA["HealthAuditor\n(물리적 파일 존재, 비어있지 않음, 실행 무결성)"]
    end

    subgraph Orchestration["[원칙 3 & 4] 타입 안전 자가 치유 회로 (Unbroken Closed-Loop)"]
        SM["SelfHealingCoordinator\n(State Machine: HEALTHY | PROVISION | REPAIR)"]
        UW["UpdateWorker\n(Typed Result, No String Matching)"]
    end

    subgraph Interception["[원칙 5] 전역 런타임 결함 인터셉터 (Universal Interceptor)"]
        PI["PipelineFaultInterceptor\n(YouTube, Chzzk, Live, Analyzer 공통)"]
    end

    Storage --> Inspection
    Inspection --> Orchestration
    Interception --> Orchestration
    Orchestration --> UW
```

### 원칙 1: State Separation (단일 책임 영속화)
- **결정**: `dl_config.json`을 단일 파일로 유지하지 않고, 도메인 책임에 따라 물리적으로 분리한다.
  - `user_settings.json`: 사용자가 직접 조작하는 UI 테마, 기본 다운로드 경로, 자동 번호 매기기, 필터링 옵션 등. (사용자가 삭제해도 시스템 구동에 아무런 영향을 주지 않음)
  - `deps_state.json`: 각 컴포넌트(`ytdlp`, `ffmpeg`, `node`, `bgutil`, `pot_server`)의 설치 일시, 바이너리 SHA-256 해시, 검증된 버전, 최종 무결성 점검 타임스탬프.
- **효과**: 사용자가 설정을 초기화하더라도 의존성 캐시와 무결성 정보가 보존되며, 반대로 의존성을 재설치해도 사용자 설정이 초기화되지 않는다.

### 원칙 2: Zero-Assumption & Disk Truth First (디스크 실측 기반 판정)
- **결정**: `is_first_run()`을 폐기하고, 디스크 실측 기반의 `evaluate_system_health()`로 대체한다.
  - "설정 파일이 있는가?"를 보지 않는다.
  - **"앱 구동에 필요한 필수 의존성(FFmpeg, yt-dlp 등)의 실행 바이너리가 디스크에 존재하고, 크기가 0바이트가 아니며, 유효한 실행 파일(PE Header / Executable)인가?"**를 실측한다.
  - 바이너리가 모두 정상이면 설정 파일 유무와 관계없이 `SystemHealth.HEALTHY`로 즉시 진입한다.
  - 바이너리가 하나라도 없으면 `SystemHealth.MISSING_DEPENDENCIES`로 진입하여 프로비저닝을 수행한다.
  - 바이너리가 손상(0바이트, WinError 193 등)되었으면 `SystemHealth.CORRUPTED_DEPENDENCIES`로 진입한다.

### 원칙 3: Unbroken Closed-Loop Self-Healing (단절 없는 복구 회로)
- **결정**: 기동 시 `CORRUPTED_DEPENDENCIES` 감지 시 앱을 블록만 하고 방치하는 행위를 금지한다.
  - 손상이 발견되면 UI 메인 윈도우는 액션을 블록하는 동시에 **"의존성 무결성 복구 대화상자/진행 HUD"**를 자동으로 띄우고 `UpdateWorker(repair=True, targets=[corrupted_keys])`를 실행한다.
  - 복구 완료 시 실시간으로 게이트를 열고 `HEALTHY` 상태로 전이한다.
  - 네트워크 단절 등으로 복구가 불가능한 경우에만 명확한 수동 조치 가이드(오프라인 팩 다운로드 링크 등)를 제공한다.

### 원칙 4: Strongly-Typed Gate & State Machine (타입 안전성 및 문자열 파싱 근절)
- **결정**: 문자열 `"block"` 및 `_had_action`의 로그 문자열 스캔을 완전히 폐기한다.
  - `UpdateResult` 데이터클래스를 도입:
    ```python
    @dataclass(frozen=True)
    class ComponentUpdateResult:
        name: str
        status: UpdateStatus  # NOOP, UPDATED, REPAIRED, FAILED
        previous_version: str | None
        current_version: str | None
        bytes_downloaded: int
        error_message: str | None = None
    ```
  - 워커는 이 구조화된 결과를 시그널(`update_finished.emit(results)`)로 반환하며, UI와 코디네이터는 Enum 타입 검사만으로 정확한 후속 조치를 취한다.

### 원칙 5: Universal Runtime Fault Interceptor (전역 런타임 결함 인터셉터)
- **결정**: 특정 다운로더에 갇혀 있던 자가 치유를 파이프라인 전역 미들웨어로 승격한다.
  - `PipelineFaultInterceptor`: YouTube VOD뿐 아니라 치지직 VOD/클립, 실시간 라이브 녹화, URL 분석(`AnalyzerWorker`)에서 프로세스 실행 실패(WinError 193, 0바이트 실행 불가, Missing Binary, Exit Code 127 등)가 발생하면 이를 가로챈다.
  - 가로챈 결함은 `dep_fault_detected` 이벤트를 통해 중앙 `SelfHealingCoordinator`로 전달되고, 워커를 일시 정지(Pause)시킨 뒤 백그라운드 자가 치유를 수행하고 작업을 자동 재시도(Retry)한다.

### 원칙 6: Deterministic Build Assurance for POT Server (결정론적 서버 빌드)
- **결정**: POT Provider 복구 파이프라인을 2단계 빌드 머신으로 정형화한다.
  - Step 1: `bgutil` wheel 설치 및 `node` 바이너리 검증.
  - Step 2: `pot-provider` 디렉터리의 `main.js` 존재 및 크기 검증 $\rightarrow$ 부재/손상 시 `npm ci --omit=dev` 및 `npx tsc` (또는 사전 빌드된 번들 복원) 강제 실행.
  - 런타임 치유 함수(`_provision_sync`)에 이 빌드 단계를 필수 파이프라인으로 강제 배선한다.

### 원칙 7: Dynamic Resolution & Safe Fallback (동적 메타데이터 해석)
- **결정**: 코드 내 구버전 하드코딩 문자열을 안전한 동적 리졸버로 교체한다.
  - GitHub Releases API를 ETag/캐시 기반으로 조회하되, 오프라인 환경을 위해 번들된 `versions.manifest.json`을 SSOT로 활용한다.
  - 코드베이스에는 특정 날짜의 구버전 문자열을 박아두지 않고, 최소 요구 스펙(Minimum Semantic Version)만 상수로 정의한다.

---

## 4. 상세 구조 설계 (Detailed Architecture Design)

### 4.1 의존성 생명주기 상태 머신 (Mermaid)

```mermaid
stateDiagram-v2
    [*] --> Evaluating: 앱 기동 (main.py)
    
    state Evaluating {
        [*] --> CheckDiskBinaries
        CheckDiskBinaries --> ReadManifest: 바이너리 존재 및 유효
        CheckDiskBinaries --> MissingDetected: 필수 바이너리 누락
        CheckDiskBinaries --> CorruptedDetected: 0바이트 / 비정상 PE
        
        ReadManifest --> VerifyHash: 캐시된 해시 대조
        VerifyHash --> AllHealthy: 일치
        VerifyHash --> CorruptedDetected: 불일치
    }

    AllHealthy --> READY: SystemHealth.HEALTHY
    MissingDetected --> PROVISIONING: SystemHealth.MISSING
    CorruptedDetected --> REPAIRING: SystemHealth.CORRUPTED

    state PROVISIONING {
        [*] --> DownloadMissing
        DownloadMissing --> BuildPOTServer
        BuildPOTServer --> FinalVerify
    }

    state REPAIRING {
        [*] --> PurgeCorruptedFiles
        PurgeCorruptedFiles --> RedownloadSpecific
        RedownloadSpecific --> BuildPOTServerRepair
        BuildPOTServerRepair --> FinalVerifyRepair
    }

    PROVISIONING --> READY: 프로비저닝 성공
    REPAIRING --> READY: 복구 성공
    PROVISIONING --> FATAL_LOCK: 네트워크 실패 & 재시도 초과
    REPAIRING --> FATAL_LOCK: 복구 실패

    state READY {
        [*] --> Idle
        Idle --> ExecutingPipeline: 다운로드 / 녹화 요청
        ExecutingPipeline --> Idle: 정상 완료
        ExecutingPipeline --> RuntimeFaultCaught: WinError 193 / Process Crash
        RuntimeFaultCaught --> REPAIRING: 자동 전이 및 복구 후 Retry
    }

    FATAL_LOCK --> [*]: 사용자 수동 가이드 안내
```

### 4.2 파일 시스템 및 영속화 스키마 (`writable_base()`)

`writable_base()` 하위 디렉터리 레이아웃을 다음과 같이 엄격히 정돈한다:

```text
writable_base/
├── config/
│   ├── user_settings.json       # [신규] UI 테마, 사용자 옵션, 다운로드 경로 (SRP)
│   └── deps_state.json          # [신규] 의존성 무결성 캐시, 해시, 버전 기록
├── bin/
│   ├── ffmpeg.exe               # FFmpeg 실행 파일
│   ├── ffprobe.exe              # FFprobe 실행 파일
│   ├── yt-dlp.exe               # yt-dlp 실행 파일
│   └── nodejs/
│       ├── node.exe             # Node.js 실행 파일
│       └── npm.cmd / npm        # npm 스크립트
├── servers/
│   └── pot-provider/
│       ├── package.json
│       ├── tsconfig.json
│       ├── src/
│       │   └── index.ts
│       └── dist/
│           └── main.js          # 사전 빌드/컴파일된 번들
└── logs/
    └── minint.log
```

#### `deps_state.json` 스키마 정의:
```json
{
  "schema_version": 1,
  "last_audit_timestamp": "2026-10-04T18:00:00Z",
  "components": {
    "ffmpeg": {
      "path": "bin/ffmpeg.exe",
      "version": "7.0.2",
      "sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
      "verified_executable": true
    },
    "ytdlp": {
      "path": "bin/yt-dlp.exe",
      "version": "2026.09.28",
      "sha256": "4a5b6c...",
      "verified_executable": true
    },
    "node": {
      "path": "bin/nodejs/node.exe",
      "version": "v20.18.1",
      "sha256": "7d8e9f...",
      "verified_executable": true
    },
    "bgutil": {
      "type": "python_package",
      "version": "1.2.0",
      "verified": true
    },
    "pot_server": {
      "path": "servers/pot-provider/dist/main.js",
      "size_bytes": 142050,
      "verified": true
    }
  }
}
```

### 4.3 핵심 컴포넌트 인터페이스 분리

#### 1) `HealthAuditor` (디스크 실측 무결성 감사관)
- **책임**: 디스크 상의 파일 유무, 0바이트 여부, 실행 가능성(Windows PE 시그니처 / subprocess `--version` 핑)을 독립적으로 검사.
```python
class ComponentHealth(Enum):
    HEALTHY = "healthy"
    MISSING = "missing"
    CORRUPTED = "corrupted"  # 0바이트, WinError 193, 잘못된 헤더

@dataclass(frozen=True)
class HealthAuditReport:
    overall_status: SystemHealth  # HEALTHY | PROVISION_REQUIRED | REPAIR_REQUIRED
    components: dict[str, ComponentHealth]
    corrupted_paths: list[Path]
    missing_names: list[str]
```

#### 2) `SelfHealingCoordinator` (자가 치유 오케스트레이터)
- **책임**: `HealthAuditReport`를 전달받아 UI 게이트 제어, 복구 워커 구동, 재시도 제어를 전담.
- **주요 메서드**:
  - `start_preflight_audit()`: 기동 시 백그라운드 감사 수행.
  - `trigger_repair(targets: list[str])`: 결함 컴포넌트 집중 복구.
  - `handle_runtime_fault(fault: DepFaultEvent)`: 런타임 중 발생한 결함 접수 및 인라인 치유.

---

## 5. 기존 레거시와의 호환성 및 마이그레이션 전략

### 5.1 `dl_config.json` 마이그레이션 전략
- 앱 기동 시 `dl_config.json`이 감지되면:
  1. 기존 `deps` 키 데이터를 파싱하여 새 `config/deps_state.json`으로 추출 저장.
  2. 나머지 UI 및 일반 설정은 `config/user_settings.json`으로 분리 저장.
  3. 성공적으로 분리 완료 시 구 `dl_config.json`은 `config/dl_config.json.bak`으로 안전 보관 후 폐기.
- 이 과정은 무중단(Seamless)으로 이루어지며, 기존 사용자의 창 크기나 다운로드 경로가 100% 보존됨.

### 5.2 UI/UX 사용자 인터랙션 보존
- `Gate.DAMAGE` 상황에서 앱이 무반응 잠금에 빠지던 문제를 해결하여, 사용자에게 다음과 같은 명확한 UI 피드백을 제공:
  - 상태 표시줄(HUD): `[자가 치유 중] 손상된 FFmpeg(0 bytes) 바이너리를 다시 수급하고 있습니다... (35%)`
  - 복구 성공 시 즉시 `[정상] 의존성 복구 완료` 메시지와 함께 다운로드 버튼 활성화.
  - 기존 4컬럼 조판 콘솔 및 F12 감사창에 실시간 복구 이벤트가 깔끔하게 로깅됨.

---

## 6. 구현 로드맵 및 단계별 태스크 분해 (Implementation Roadmap)

```mermaid
gantt
    title 차세대 의존성 수급 및 자가 치유 아키텍처 구현 로드맵
    dateFormat  YYYY-MM-DD
    section Phase 1. 상태 분리 및 디스크 실측
    user_settings / deps_state 분리 및 마이그레이션 :p1_1, 2026-10-05, 1d
    HealthAuditor 디스크 실측 엔진 구현           :p1_2, after p1_1, 1d
    단위 테스트 및 회귀 검증                      :p1_3, after p1_2, 1d
    section Phase 2. 복구 회로 연결 및 타입 안전화
    Gate Enum 및 UpdateResult 데이터클래스 정립     :p2_1, after p1_3, 1d
    _launch_repair_provisioning 기동 회로 배선     :p2_2, after p2_1, 1d
    _POTWorker._detect_missing 논리 버그 픽스      :p2_3, after p2_2, 1d
    section Phase 3. 런타임 인터셉터 및 POT 빌드 확립
    PipelineFaultInterceptor 전역 미들웨어 도입    :p3_1, after p2_3, 1d
    POT 서버 2단계 빌드(npm ci + tsc) 보장         :p3_2, after p3_1, 1d
    치지직/라이브/분석기 연동                      :p3_3, after p3_2, 1d
    section Phase 4. 땜질 청산 및 E2E 회귀 방패
    _had_action 문자열 파싱 제거 및 이벤트화        :p4_1, after p3_3, 1d
    하드코딩 버전 제거 및 매니페스트 동적 해석      :p4_2, after p4_1, 1d
    0바이트 손상 및 오프라인 E2E 시나리오 테스트   :p4_3, after p4_2, 1d
```

### Phase 1: 상태 분리(SRP) 및 디스크 실측 판정 정상화
1. [`minint/core/config.py`](../../minint/core/config.py) 리팩토링: `user_settings.json`과 `deps_state.json` 분리.
2. `is_first_run()` 함수 폐기 및 `HealthAuditor` 구현: 0바이트 파일, PE 바이너리 실행 무결성 실측.
3. 기존 `dl_config.json`의 원자적 마이그레이터 구현.

### Phase 2: 기동 시 복구 회로 연결 및 제어 흐름 타입 안전화
1. [`minint/infra/updater.py`](../../minint/infra/updater.py)의 `"block"` 문자열 반환 버그 수정 (`Gate.BLOCK` 일원화).
2. [`minint/ui/main_window.py`](../../minint/ui/main_window.py)의 `Gate.DAMAGE` 분기에 `_launch_repair_flow()` 배선 연결 (영구 Lockdown 퇴치).
3. [`minint/control/pot_coordinator.py`](../../minint/control/pot_coordinator.py)의 `_detect_missing()` 조건문 수정 (`if not node:` 케이스 포괄 및 yt-dlp/bgutil 검증 추가).

### Phase 3: 전역 런타임 결함 인터셉터 및 POT 2단계 빌드 보장
1. 파이프라인 전역에서 활용 가능한 `PipelineFaultInterceptor` 구현 및 공통 이벤트 버스 연동.
2. `youtube_vod._provision_sync`에 POT 서버 빌드(`ensure_node_server`) 배선 추가.
3. 치지직 VOD 및 라이브 파이프라인에 바이너리 오류 감지 핸들러 부착.

### Phase 4: 땜질식 구현 청산 및 견고한 회귀 방패 구축
1. `UpdateWorker._had_action`의 키워드 스캔을 폐기하고, 서브프로세스 종료 코드 및 구조화된 `UpdateResult` 기반 상태 머신 적용.
2. `_NODE_FALLBACK_VER`, `_YTDLP_FALLBACK_VER` 하드코딩을 제거하고 중앙 버전 매니페스트 기반으로 리팩토링.
3. Windows 환경에서의 0바이트 바이너리 시뮬레이션, POT main.js 삭제 시연 등을 포함하는 자동화된 통합 테스트 스위트 경화.

---

## 7. 결론: "진정한 Self-Healing"으로의 진화

지금까지의 의존성 수급 시스템은 **"잘 작동할 때만 작동하는 것처럼 보이는"** 불안정한 가상 자가 치유였다.  
설정 파일 하나를 지웠을 뿐인데 전체 의존성을 다시 받으려 하고, 바이너리 하나가 깨졌을 뿐인데 앱 전체가 조용히 잠겨버리는 시스템은 신뢰할 수 없다.

본 설계 결정안을 통해:
1. **상태의 진실(Ground Truth)**을 설정 파일이 아닌 **디스크의 실제 바이너리**에서 찾는다.
2. 설정과 의존성을 분리하여 사용자의 사소한 설정 조작이 시스템 런타임에 영향을 주지 못하게 차단한다.
3. 손상 감지 시 방치하지 않고 즉시 복구로 이어지는 **닫힌 루프(Closed Loop)**를 완성한다.
4. 땜질식 문자열 파싱을 걷어내고, 견고한 데이터 구조와 타입 시스템으로 무결성을 수호한다.

이를 통해 Minint는 어떤 의존성 결함 상황에서도 사용자의 개입 없이 스스로 일어서는 **진정한 Zero-Setup, Self-Healing 미디어 아카이빙 플랫폼**으로 거듭날 것이다.
