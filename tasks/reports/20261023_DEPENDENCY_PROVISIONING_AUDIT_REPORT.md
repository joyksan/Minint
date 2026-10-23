# 의존성 수급 아키텍처 결함 및 TUI 표기 정합성 감사 리포트 (2026-10-23)

> **문서 상태**: 공식 감사 완료 (2026-10-23)  
> **조사 대상**: `minint/control/` (StartupCoordinator, POTCoordinator), `minint/workers/` (UpdateWorker), `minint/infra/provisioning/` (Orchestrator, Committer, Executor, Lock), `minint/infra/ytdlp/inprocess.py`, `minint/ui/` (MainWindow, ActionBar)  
> **조사 목적**: 의존성 수급 시 `environment ready` 조기 발산 원인 규명, TUI 허위/모순 선언 전수조사, 런타임 레이스 및 아키텍처 근본 모순 식별  
> **기준선**: 2,408 passed, 23 skipped, ruff clean (2026-10-23 기준선, 본 감사 중 코드 변경 0건)

---

## 1. 종합 요약 (Executive Summary)

본 감사는 Minint v4.0.0의 의존성 수급(Provisioning) 및 기동 시퀀스를 정적 코드 분석과 AST 계층 대조를 통해 전수 검증했습니다.  
검증 결과, **"로컬 파일만 존재하면 즉시 사용 가능(usable)으로 간주해 입력을 풀자"는 초기 기동 철학(ADR-017/018)**과 **"수급이 진행 중이면 완전한 준비가 아니므로 마감 시점에 정직하게 합성하자"는 TUI 3줄 압축 계약**이 정면 충돌하고 있음을 확인했습니다.

이로 인해 **PyPI에 최신 버전이 존재하는 정상 기동 시 `environment ready`가 TUI에 먼저 출력되고 뒤늦게 백그라운드 수급 프로그레스 바가 뜨는 표기 역전**, **수리가 시작되기도 전에 `update failed`를 허위 선언하는 결함**, **수급 완료 후에도 메모리의 구버전 모듈을 계속 실행하는 in-process 캐시 단절**, **기동 수리 후 런타임 자愈가 영구 차단되는 결함** 등 5건의 핵심 결함이 실측되었습니다.

### 전수조사 결함 분류 요약

| # | 결함 항목 | 심각도 | 영향 받는 컴포넌트 | 핵심 증상 |
|---|---|:---:|---|---|
| **F-01** | `environment ready` 조기 발산 및 TUI 마감 증발 | **P0** | `workers/updater.py`<br>`control/startup_coordinator.py` | PyPI 신버전 존재 시 `environment ready` 선출력 후 뒤늦게 수급 시작, 수급 완료 메시지 유실 |
| **F-02** | 수리 착수 시점의 허위 `update failed` 에러 선언 | **P0** | `control/startup_coordinator.py:412` | 결손 감지 시 `report_upgrade(False)` 호출로 수리 시작 전에 TUI 빨간색 에러 선언 |
| **F-03** | 런타임 자愈(Self-Healing) 영구 차단 버그 | **P0** | `infra/provisioning/orchestrator.py:50` | 기동 시 수리를 1회라도 수행하면 `repair_attempted`가 리셋되지 않아 다운로드 중 결함 복구 거부 |
| **F-04** | In-Process `yt_dlp` 런타임 모듈 핫스왑 누락 | **P1** | `infra/ytdlp/inprocess.py`<br>`infra/provisioning/committer.py` | 백그라운드 whl 수급이 끝나도 메모리상의 구버전 모듈 계속 실행 (`reset_cache` 미호출) |
| **F-05** | First-Run EventBus 허위 `components missing` 주입 | **P1** | `workers/updater.py:230` | 첫 실행 시 Qt Signal과 달리 EventBus `DepsFailed`에 `first_run` 가드가 누락되어 결함 기록 |
| **F-06** | 수리/수급 주체 이원화 및 락(120s) 강제 진입 | **P2** | `control/pot_coordinator.py`<br>`infra/provisioning/lock.py` | `_POTWorker._heal_missing()`과 `ProvisioningManager`의 중복 수급 구조 및 락 타임아웃 강제 통과 |

---

## 2. 결함 세부 분석 (Detailed Analysis)

### [F-01] `environment ready` 조기 발산 및 TUI 마감 증발 (P0)

* **대상 파일**: `minint/workers/updater.py:222-250`, `minint/control/startup_coordinator.py:375-412, 751-778`
* **실측 현상**:
  PyPI에 최신 `yt-dlp`가 배포되어 있는 환경에서 기동 시:
  ```text
  00:49:01  SYS    READY   MAIN    environment ready         ← PyPI 조회 끝나기 전에 출력 (입력 언락)
  00:49:03  DEPS   RUN     YTDL    update 2026.08 to 2026.10 (wait)  ← 2초 뒤 뒤늦게 수급 시작
  00:49:04  DEPS   FETCH   YTDL    ━━━━━━╸━━━━━━ 45% · 12.4M/s       ← 프로그레스 바 실행
  (수급 완료 후 아무런 완료 안내 메시지 없음)                         ← 마감 표기 증발
  ```
* **근본 원인**:
  1. `UpdateWorker._do_check()`가 로컬 L0 디스크 감사([`check_deps()`](file:///Users/jskim/dev/Minint/minint/infra/updater.py))가 끝나자마자 `check_done` 시그널과 `DepsChecked` 이벤트를 즉시 발행함.
  2. 느린 네트워크 I/O인 PyPI 버전 조회([`outdated_packages()`](file:///Users/jskim/dev/Minint/minint/infra/updater.py))는 시그널 발행 '이후' 백그라운드로 실행됨.
  3. `check_done`을 수신한 `StartupCoordinator`는 `deps_ok = True`로 세팅하고 `_POTWorker(prewarm)`를 기동함.
  4. 로컬 POT prewarm(스테이징)은 수십 밀리초 만에 끝나 `pot_ready = True`(`staged`)를 보고함.
  5. `StartupCoordinator._try_emit_ready()`는 `can_emit_ready() == True`로 평가하여 즉시 `environment ready`를 TUI에 출력하고 `StartupUnlocked`로 URL 입력을 허용함.
  6. 이후 PyPI 조회가 끝나 `StaleFound` -> `UpdateWorker(upgrade=True)`가 기동되어 파일을 덮어쓰기 시작함.
  7. 수급 완료 시 `report_upgrade`가 불리지만, 이미 `ready_emitted == True`이므로 `can_emit_ready()`가 `False`를 반환해 TUI 마감 합성(`update 1 components provisioned, ready`)이 침묵 드랍됨.
* **치명성**:
  사용자가 `environment ready`를 보고 즉시 URL을 입력해 다운로드를 누르면, 백그라운드 수급기가 `yt-dlp` 폴더를 `rmtree`하고 whl을 푸는 작업과 사용자의 실행 프로세스가 동일 경로에서 충돌함 (`FileNotFoundError`, `PermissionError`).

---

### [F-02] 수리 착수 시점의 허위 `update failed` 에러 선언 (P0)

* **대상 파일**: `minint/control/startup_coordinator.py:412`, `minint/control/startup_coordinator.py:637-646`
* **실측 현상**:
  ffmpeg 등의 컴포넌트가 손상/삭제된 상태에서 기동 시:
  ```text
  00:49:01  DEPS   WARN    SETUP   restoring components — ffmpeg
  00:49:01  SYS    FAIL    MAIN    update failed (check logs (F12))  ← 수리 시작 전에 허위 에러!
  00:49:03  DEPS   FETCH   FFMP    ━━━━━━╸━━━━━━ 60% · 25.1M/s
  00:49:05  SYS    READY   MAIN    heal 1 components provisioned, ready
  ```
* **근본 원인**:
  [`startup_coordinator.py:412`](file:///Users/jskim/dev/Minint/minint/control/startup_coordinator.py#L412):
  ```python
  self.report_upgrade(not getattr(win, "_deps_failed", []), "")  # 수리 필요 없으면 즉시 완료
  ```
  `win._deps_failed`에 손상 컴포넌트가 있으면 `not getattr(...)`는 **`False`**가 됨.  
  결과적으로 `self.report_upgrade(False, "")`가 즉시 호출됨.  
  `report_upgrade`는 실패 보고를 받자마자 642번째 줄에서 `raw_log.raw("startup", emit_error_standard("SYS", "MAIN", "update failed", ...), to_tui=True)`를 발행하여 TUI에 빨간색 에러를 확정 출력함.
* **조치 방향**:
  `report_upgrade`는 수리가 '완료'되었을 때 결과를 보고하는 슬롯임. 수리가 불필요할 때만 `if not win._deps_failed: self.report_upgrade(True, "")`로 닫아야 하며, 실패 시 조기 호출해서는 안 됨.

---

### [F-03] 런타임 자愈(Self-Healing) 영구 차단 버그 (P0)

* **대상 파일**: `minint/infra/provisioning/orchestrator.py:50, 65, 137-150`
* **실측 코드**:
  ```python
  # minint/infra/provisioning/orchestrator.py:50
  def begin_repair(self, startup_state: State) -> bool:
      ...
      self.repair_attempted = True  # 기동 시 수리 플래그 세움
      return True

  # minint/infra/provisioning/orchestrator.py:65
  def handle_runtime_fault(self, fault: object, repair: ...) -> bool:
      if self.state is LifecycleState.FAILED_LOCK or self.repair_attempted:
          self._transition(LifecycleState.FAILED_LOCK, "runtime fault repair already attempted")
          return False  # 이미 시도된 것으로 간주하고 자愈 즉시 거부!
  ```
* **근본 원인**:
  기동 시 누락/손상 복구를 거친 인스턴스는 `complete_repair()`를 통과해도 `self.repair_attempted`가 `False`로 리셋되지 않음.  
  그 결과, 다운로드 파이프라인(`fault_interceptor.py`, `live_recorder_handler.py`)에서 런타임 의존성 결함(ffmpeg crash 등)이 발생했을 때 오케스트레이터가 "기동 시 이미 수리했음"을 이유로 런타임 복구를 영구 거부(`return False`)함.

---

### [F-04] In-Process `yt_dlp` 런타임 모듈 핫스왑 누락 (P1)

* **대상 파일**: `minint/infra/ytdlp/inprocess.py:54, 132-157, 168-173`, `minint/infra/provisioning/committer.py:252-280`
* **실측 내용**:
  `inprocess.py`는 `_LOADED`와 `_MODULE` 모듈 전역 변수로 `yt_dlp`를 1회 로드 후 캐싱함.
  ```python
  # minint/infra/ytdlp/inprocess.py:134
  if _LOADED and _MODULE is not None:
      return _MODULE
  ```
  `committer.py`는 whl 패키지 교체 후 `importlib.invalidate_caches()`만 호출하고 `inprocess.reset_cache()`나 `sys.modules` 정리를 수행하지 않음.  
  결과적으로 백그라운드 업데이트가 성공했다고 TUI에 표시되어도, 현재 실행 중인 프로세스는 메모리에 이미 올라간 구버전 `yt_dlp`를 계속 실행함.

---

### [F-05] First-Run EventBus 허위 `components missing` 주입 (P1)

* **대상 파일**: `minint/workers/updater.py:220-235`
* **원인 코드**:
  ```python
  if not first_run:
      self.deps_failed.emit(gate_failures)  # Qt Signal은 정상 가드됨
  self.check_done.emit([])
  try:
      _bus_mod.emit(_bus_mod.DepsFailed(labels=tuple(gate_failures)))  # 가드 누락!
  ```
  주석에는 `first_run=True일 때는 deps_failed를 전송하지 않는다`고 명시해두고 Qt Signal만 가드하고 EventBus는 무조건 발행함. 첫 실행 시 `StartupCoordinator.deps_error_msg`에 불필요한 결함 문자열이 기록됨.

---

### [F-06] 수리/수급 주체 이원화 및 락(120s) 강제 진입 (P2)

* **대상 파일**: `minint/control/pot_coordinator.py:214-280`, `minint/infra/provisioning/lock.py:85-100`
* **근본 원인**:
  `_POTWorker`가 자체적으로 `_heal_missing()`을 내장하여 `node`, `ytdlp`, `bgutil`, `ffmpeg` 수급을 별도로 수행함.  
  이로 인해 `UpdateWorker`와 `_POTWorker`가 동시에 동일 파일 경로를 수급하는 경합이 발생했고, 이를 땜질하기 위해 `lock.py`를 도입했으나 120초 타임아웃 경과 시 락 획득 없이 `# 그래도 진입한다`라며 임계 구역으로 통과시켜 동시 쓰기 위험이 잔존함.

---

## 3. 아키텍처 근본 모순 분석 (The Architectural Antinomy)

```mermaid
flowchart TD
    subgraph "Legacy Philosophy (ADR-017/018)"
        L1["로컬 파일 존재 확인"] --> L2{"usable == True?"}
        L2 -->|YES| L3["Gate.OK 판정"]
        L3 --> L4["체감 속도 우선: 즉시 READY 발산"]
    end

    subgraph "Conflict (Collision Point)"
        L4 -.->|충돌: 준비 완료 선언 후 파일 덮어쓰기| C1["TUI 역전 & 파일 쓰기 충돌"]
        R1["백그라운드 PyPI 조회 (1~2초)"] --> R2{"최신본 존재?"}
        R2 -->|YES| R3["UpdateWorker 수급 시작"]
        R3 --> C1
    end

    subgraph "TUI Contract (UI 3-Line Synthesis)"
        T1["환경 감사 완료"] --> T2{"수급 발생 여부"}
        T2 -->|수급 있음| T3["update/heal {summary}, ready 단일 합성"]
        T2 -->|수급 없음| T4["environment ready 단일 표기"]
    end

    C1 -.->|마감 신호 드랍| T3
```

이 아키텍처 결함의 핵심은 **"기동 게이트 판정"과 "의존성 갱신 라이프사이클"이 서로 다른 시간축(Time-Axis)을 달리면서도 단 하나의 플래그(`ready_emitted`)에 의존하고 있다는 점**입니다.  
`can_emit_ready()`는 오직 로컬 검사만 보고 문을 열어버리고, 뒤따르는 백그라운드 수급은 그 문이 열렸는지 닫혔는지 상관없이 파일시스템을 갈아엎습니다.  
따라서 수급과 기동 판정은 **철저히 하나의 직렬화된 파이프라인(Strict Serial Gateway)**으로 수렴되어야만 모든 모순이 해소됩니다.

---

## 4. 조치 로드맵 (Action Items)

| 우선순위 | 작업 코드 | 과제명 | 대상 파일 | 조치 내용 |
| :---: | :---: | :--- | :--- | :--- |
| **P0** | **ACT-01** | Line 412 조기 에러 제거 | `control/startup_coordinator.py` | `report_upgrade` 무조건 호출 제거, 미실패 시에만 `True` 전달 |
| **P0** | **ACT-02** | 기동 시퀀스 전면 직렬화 | `workers/updater.py`<br>`control/startup_coordinator.py` | PyPI 조회 완료 및 수급 종료 시점까지 `ready` 발산 지연 (A안 적용) |
| **P0** | **ACT-03** | 런타임 자愈 플래그 복원 | `infra/provisioning/orchestrator.py` | `complete_repair()` 완료 시 `repair_attempted = False` 리셋 |
| **P1** | **ACT-04** | In-Process yt-dlp 캐시 리셋 | `infra/provisioning/committer.py`<br>`infra/ytdlp/inprocess.py` | 수급 커밋 직후 `inprocess.reset_cache()` 연동 |
| **P1** | **ACT-05** | First-Run EventBus 가드 보강 | `workers/updater.py` | EventBus `DepsFailed`에 `if not first_run:` 조건문 추가 |
| **P2** | **ACT-06** | POTWorker 수리 단일화 | `control/pot_coordinator.py` | `_heal_missing()` 독자 수급 루프를 제거하고 단일 채널로 통합 |
| **P2** | **ACT-07** | 액션바 에러 바인딩 | `ui/components/action_bar.py` | `update_state`의 `has_deps_error` 매개변수를 실제 비활성화에 연결 |

---

> **결론**: 본 리포트에서 적시된 결함들은 개별 패치로는 표기 역전과 동시성 충돌을 막을 수 없으며, **[Plan A: 엄격한 직렬 게이트(Strict Serial Provisioning Gateway)]**를 통해 기동 시퀀스를 단일 진실 파이프라인으로 재정렬해야 완전히 해결됩니다.

