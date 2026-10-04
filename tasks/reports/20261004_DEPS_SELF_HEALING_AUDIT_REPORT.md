# 20261004_DEPS_SELF_HEALING_AUDIT_REPORT.md — 의존성 자가수급 및 자가치유 아키텍처 실측 감사 보고서

> **문서 상태**: 공식 감사 완료 (Doubt-Driven Adversarial Review)  
> **작성 일자**: 2026-10-04  
> **조사 대상**: 의존성 자가수급/치유 파이프라인 전수 (`minint/infra/provisioning/`, `minint/infra/updater.py`, `minint/infra/dep_fault_signal.py`, `minint/workers/updater.py`, `minint/control/pot_coordinator.py`, `minint/ui/main_window.py`, `minint/pipeline/target_downloader/youtube_vod.py`, `minint/core/config.py`)  
> **조사 목적**: Pre-flight 검증, 첫 실행, 모듈 업데이트, 런타임 예외 판정, 자가치유(Self-healing) 실패 원인, `is_first_run` 판정 모순 및 땜질식 코드 스멜 전수 실측 규명  
> **기준선/스택**: Python 3.12.14 + PySide6 6.11.0 + yt-dlp + FFmpeg + Node.js 22+ (Minint v4.0.0)

---

## 1. 종합 요약 (Executive Summary)

본 보고서는 Minint v4.0.0의 의존성(yt-dlp, FFmpeg, Node.js, bgutil POT Server) 자가수급 및 자가치유 파이프라인을 `/doubt` 스킬(Doubt-Driven Development)을 적용하여 적대적 실측(Adversarial Audit)한 결과입니다.

실측 결과, **첫 실행(`FIRST_RUN`)과 정상 설치본의 백그라운드 업데이트(`UPDATE`)는 정상 동작**하고 있으나, **설치된 의존성이 손상(`DAMAGE`)되었을 때 이를 복구하는 자가치유 메커니즘은 5대 핵심 결함으로 인해 구조적으로 마비되어 동작하지 않는 상태**임이 규명되었습니다. 

또한 심층 토론을 통해 **`is_first_run()` 판정이 `dl_config.json` 단일 파일에 의존하여 설정 초기화 시 의존성 장부가 증발하고 재다운로드가 강제되는 설계 결함**과, **로그 문자열 검색(`_had_action`) 및 버전 하드코딩 등 시스템 곳곳에 방치된 땜질식 구현**이 전수 확인되었습니다.

### 전수조사 통계 및 결함 요약표

| 영역 | 대상 모듈 | 심각도 | 결함 핵심 요약 |
| :--- | :--- | :---: | :--- |
| **기동 시 복구 파이프라인** | `minint/ui/main_window.py` | **P0 (치명적)** | 두 번째 기동 이후 의존성 손상 시 `_deps_failed`로 게이트만 잠그고 **수급 워커를 재실행하지 않아 앱이 영구 락다운됨** |
| **POT 워커 손상 감지** | `minint/control/pot_coordinator.py` | **P0 (치명적)** | `_detect_missing()`의 조건문 버그(`if node and not bundled_npm_ok:`)로 인해 **Node.js 부재 시 감지 불가** 및 `ytdlp`/`bgutil` 누락 |
| **첫 실행 판정 기준 모순** | `minint/infra/updater.py`, `core/config.py` | **P1 (심각)** | `dl_config.json` 존재 여부만으로 첫 실행을 판정하여, **사용자가 설정 초기화 시 의존성 장부(`deps`) 증발 및 불필요한 첫 실행 모드 진입** 발생 |
| **게이트 판정 규격 불일치** | `minint/infra/updater.py` | **P1 (심각)** | `_resolve_component`가 문자열 `"block"`을 반환하여 `UpdateWorker`의 `g is Gate.BLOCK` 검사가 **무조건 False**로 실패함 |
| **런타임 치유 범위 협소성** | `youtube_vod.py`, `dep_fault_signal.py` | **P1 (심각)** | 자가치유 훅이 오직 `youtube_vod` 1곳에만 존재하며, `bgutil`/`node` 오류는 일반 비즈니스 에러로 오판되어 무시됨 |
| **2단계 컴파일 파이프라인 단절** | `youtube_vod.py`, `pot_server_service.py` | **P2 (중간)** | 문서(`deps_architecture.md`)와 달리 런타임 heal 시 bgutil 소스만 다운로드하고 **`npm ci + tsc` 빌드(`main.js` 생성)를 실행하지 않음** |
| **땜질식 구현 및 하드코딩** | `workers/updater.py`, `infra/` 전역 | **P2 (중간)** | TUI 로그 문자열 영단어 검색(`_had_action`), 폴백 버전 하드코딩(`2024.12.19`, `1.3.2`, `v22.23.2`) 등 취약한 로직 산재 |

---

## 2. 판정 기준 및 심각도 (Classification & Severity)

- **P0 (High/치명적):** 즉시 수리 대상. 의존성 손상 시 자가치유가 불가능하여 앱이 멈추거나 영구 잠금 상태에 빠지는 결함.
- **P1 (High/심각):** 규격 위반 및 사용자 기능 제한. 설정 초기화 시 데이터 유실, 특정 오류가 무시되거나 치유 훅이 누락되는 결함.
- **P2 (Medium/중간):** 설계 문서와 실제 코드 간의 불일치, 2단계 파이프라인 누락, 땜질식 문자열 파싱 로직.
- **P3 (Low/개선):** 하드코딩된 폴백 버전 정리 등 유지보수성 리팩토링 대상.

---

## 3. 상황별 작동 방식 전수 실측 분석

### 3.1 사용자 첫 실행 (FIRST_RUN)
- **판정 경로**: `config.CONFIG_FILE`(`dl_config.json`) 부재 → `is_first_run() == True`.
- **동작 흐름**:
  1. `UpdateWorker._do_check()`: 검사 결과 로그를 은닉하고 `DEPS │ RUN │ SETUP │ first launch - fetching dependencies` 1줄 선언.
  2. `MainWindow._on_update_check_done()`: `is_first_run()` 분기를 타고 `_start_first_run_provisioning()` 실행.
  3. `UpdateWorker(upgrade=True)` → `ProvisioningManager.ensure_all(stale_only=True)`: 4대 컴포넌트(`ytdlp`, `ffmpeg`, `node`, `bgutil`) 병렬 다운로드 및 설치.
  4. 설치 완료 후 `_POTWorker`가 `ensure_node_server()`를 호출하여 `npm ci` + `tsc` 컴파일(`server/build/main.js` 생성).
  5. `StartupCoordinator`가 `deps_ok` + `upgrade_done` + `pot_ready`를 검증하고 최종 `READY`를 발산하여 정상 기동.
- **평가**: ✅ **정상 동작** (단, 후술할 설정 초기화 시의 판정 왜곡 문제 존재)

### 3.2 각 모듈(4가지) 백그라운드 업데이트 (UPDATE)
- **판정 경로**: 기존 설치본이 존재하므로 L0 게이트는 `Gate.OK` (UPDATE는 `usable` 판정).
- **동작 흐름**:
  1. 기동 즉시 `Gate.OK`로 UI 입력이 열려 사용자는 대기 없이 다운로드 작업 가능.
  2. 백그라운드에서 PyPI / GitHub / nodejs.org 최신 버전 대조 후 `stale_found` 시그널 발행.
  3. `UpdateWorker(upgrade=True)`가 백그라운드에서 신규 버전을 다운로드하고 원자적 디렉터리 교체(`_swap_dir`) 수행.
  4. 커밋: yt-dlp는 `Committer._refresh_overlay()`로 `sys.path[0]` 및 import 캐시 갱신, FFmpeg/Node는 `PATH` 갱신, bgutil은 `rebuild=True`로 재컴파일.
- **평가**: ✅ **정상 동작**

### 3.3 의존성 손상 시 시나리오별 대응 방식

#### [시나리오 1] `server/build/main.js` 손상 / 부재
- **구동 전 (Pre-flight)**:
  - `updater.check_deps()`: `built_server_js()`가 `None`이므로 `Gate.REBUILD` 판정 → 게이트 잠금.
  - `_POTWorker`: `built_server_js()`가 없으므로 `ensure_node_server(rebuild=False)` 트리거 → `npm ci` + `tsc` 재실행으로 `main.js` 재생성 후 `READY` 발산.
- **🚨 잠재 맹점**: `updater.verify_deps_integrity()`는 `built_server_js()`를 보지 않고 `.version` 파일만 확인하므로, 이 함수를 단독 호출할 경우 `main.js` 부재를 정상으로 오판함.

#### [시나리오 2] 파이썬 패키지(yt-dlp) 일부 파일 손상
- **구동 전 (Pre-flight)**:
  - 5대 마커(`__init__.py`, `YoutubeDL.py`, `extractor`, `networking`, `utils`) 중 하나라도 결손되면 `component_intact()`가 `False`를 내어 `State.DAMAGE` / `Gate.BLOCK`.
  - 5대 마커 외의 세부 모듈 누락은 기동 전 L0 검사를 통과함.
- **구동 중 (Runtime)**:
  - 누락 모듈 호출 시 `ImportError` 또는 `RecursionError` 발생.
  - `dep_fault_signal.analyze()`가 확정 신호(`exc:ImportError`)로 판정.
  - `youtube_vod._heal_dependency()`가 `provision_component_sync("ytdlp", force=True)`를 호출해 whl 재다운로드 및 재전개 후 다운로드 1회 재시도.

#### [시나리오 3] 0바이트 파일 (`ffmpeg.exe` 또는 `node.exe`가 0바이트)
- **구동 전 (Pre-flight) — ⚠️ 맹점**:
  - `is_file()`은 **0바이트를 `True`로 통과**시킴. L0 비용 계약(subprocess 0회) 때문에 기동 시에는 `--version`을 실행하지 않으므로 **구동 전 검사는 0바이트 손상을 전혀 잡지 못하고 통과시킴**.
- **구동 중 (Runtime)**:
  - `ffmpeg.exe` 0바이트 실행 시 OS 레벨 `OSError: [Errno 8] Exec format error` (`ENOEXEC`) 발생 (Windows 실측: `errno=8`, `winerror=193`).
  - `dep_fault_signal`의 `_EXEC_BROKEN`에 매칭되어 `youtube_vod._heal_dependency`가 트리거됨 → 바이너리 재수급.

#### [시나리오 4] 서버 빌드는 살아있는데 `node`와 `bgutil` 소스만 손상
- **구동 전 (Pre-flight)**:
  - `node`가 없으면 `node_exe()`가 `None`이므로 `bgutil`도 `node missing`으로 `Gate.BLOCK` 처리되어야 하나, 후술할 결함 2로 인해 `_POTWorker`가 `node` 복구를 시도조차 하지 않음.

---

## 4. 결함 유형별 세부 분석 (Detailed Analysis by Type)

### [P0] 결함 1: 기동 시 의존성 손상(`DAMAGE`) 복구 파이프라인의 완전한 단절

- **대상 파일**: [`minint/ui/main_window.py:1318-1336`](file:///c:/dev/ChzzkTube/minint/ui/main_window.py#L1318-L1336)
- **증상**: 첫 실행 이후 앱을 사용하다가 의존성 파일(FFmpeg, Node.js, yt-dlp 등)이 삭제되거나 손상된 상태로 앱을 켜면, `deps fail` 에러가 발생한 뒤 **수급/복구 워커가 전혀 실행되지 않고 앱이 영구적으로 입력 잠금(Lockdown) 상태에 머무름**.
- **원인 코드 실측**:
  ```python
  # minint/ui/main_window.py 라인 1318~1336
  if is_first_run():
      self._start_first_run_provisioning()
      return

  self._stale_updates = False
  self._retire_qthread(self.update_worker)

  env_summary = getattr(self.update_worker, "env_summary", "") or ""
  if getattr(self, "_deps_failed", []):
      # [버그] 게이트를 닫기만 하고, 복구 워커(UpdateWorker upgrade=True)를 
      # 시작하는 코드가 어디에도 없음!
      self._startup_coord.report_deps(
          False, "deps fail: " + ", ".join(self._deps_failed),
          summary=env_summary,
      )
  else:
      self._startup_coord.report_deps(True, "deps ok", summary=env_summary)

  self._startup_coord.report_upgrade(True, "")
  ```
- **분석**:
  `is_first_run()`이 `False`인 상태에서 `_deps_failed`가 감지되면, `report_deps(False)`로 게이트만 잠그고 복구 워커를 호출하지 않습니다. `_on_stale_found` 역시 `not installed`나 `DAMAGE` 항목은 무시하므로, **손상된 의존성을 다시 내려받는 작업자가 시스템에 존재하지 않는 상태**가 됩니다.

---

### [P0] 결함 2: `_POTWorker._detect_missing()`의 조건문 버그 및 컴포넌트 누락

- **대상 파일**: [`minint/control/pot_coordinator.py:224-237`](file:///c:/dev/ChzzkTube/minint/control/pot_coordinator.py#L224-L237)
- **증상**: `node` 실행 파일 자체가 없거나 0바이트로 깨졌을 때, `_POTWorker`가 이를 누락으로 인식하지 못하고 복구 작업을 건너뜀. 또한 `ytdlp`와 `bgutil`은 아예 검사 대상에서 빠져 있음.
- **원인 코드 실측**:
  ```python
  # minint/control/pot_coordinator.py 라인 227~237
  def _detect_missing(self):
      # node — 바이너리는 있으나 npm이 없는 '부분 손상'
      node = node_exe(probe_version=False)
      if node and not bundled_npm_ok(node):  # [치명적 버그: node가 None이면 실행 불가!]
          self.missing.append("node")

      # ffmpeg — deps가 파일 없음으로 보고했으면 여기서 받는다.
      if not components.ffmpeg_exe():
          self.missing.append("ffmpeg")
  ```
- **분석**:
  `if node and not bundled_npm_ok(node):`로 작성되어 있어, `node`가 존재하지 않아 `node_exe()`가 `None`을 반환하면 조건문이 `False`가 되어 `self.missing.append("node")`가 실행되지 않습니다. 즉, **"Node 바이너리는 있는데 npm만 깨졌을 때"만 복구하고, "Node 바이너리 자체가 통째로 없을 때"는 아무것도 하지 않는 역설적 버그**입니다. 또한 `ytdlp`와 `bgutil`은 아예 검사 항목에 없습니다.

---

### [P1] 결함 3: 첫 실행 판정(`is_first_run`)의 구조적 모순 (설정 초기화 시 파탄)

- **대상 파일**: [`minint/infra/updater.py:71`](file:///c:/dev/ChzzkTube/minint/infra/updater.py#L71), [`minint/core/config.py:396-402`](file:///c:/dev/ChzzkTube/minint/core/config.py#L396-L402)
- **증상**: 사용자가 설정을 초기화하기 위해 `dl_config.json`을 삭제했을 때, **의존성 장부(`deps`)가 영구 증발**하고, 디스크에 이미 존재하는 수백 MB의 의존성을 무시한 채 **불필요한 첫 실행 프로비저닝(`_start_first_run_provisioning`)이 강제 가동**됨.
- **원인 코드 실측**:
  ```python
  # minint/infra/updater.py 라인 71
  def is_first_run() -> bool:
      return not os.path.exists(config.CONFIG_FILE) # dl_config.json 존재 여부만 확인!
  ```
- **분석**:
  v3.12.7에서 `deps` 레지스트리를 사용자 설정 파일(`dl_config.json`)의 최상위 키로 통합했습니다. 이로 인해:
  1. 사용자가 단순히 UI 설정을 리셋하려고 `dl_config.json`을 지우면, **기존 의존성 버전/해시 장부(`manifest.components`)가 통째로 삭제**됩니다.
  2. `is_first_run() == True`가 되어 이미 디스크에 존재하는 FFmpeg, Node.js 등을 재다운로드하려 시도하며, 고아 바이너리와 원자 교체 충돌이 발생합니다.
  3. **"사용자 선호 설정(User Preference)"**과 **"시스템 의존성 상태(System State)"**가 단일 파일에 결합되어 SRP(단일 책임 원칙)를 심각하게 위반하고 있습니다.

---

### [P1] 결함 4: `updater.py`의 Gate Enum vs 문자열 `"block"` 타입 불일치 버그

- **대상 파일**: [`minint/infra/updater.py:429, 432`](file:///c:/dev/ChzzkTube/minint/infra/updater.py#L429-L432) vs [`minint/workers/updater.py:101`](file:///c:/dev/ChzzkTube/minint/workers/updater.py#L101)
- **증상**: FFmpeg이나 Node 등이 캐시에 없을 때 `blocking` 리스트 집계에서 누락되어 게이트 판정의 일관성이 파괴됨.
- **원인 코드 실측**:
  ```python
  # minint/infra/updater.py 라인 429, 432
  if not path or not Path(path).exists():
      log_f12_net(f"[{label}] not found in app cache", is_error=True)
      return _missing_status(), "not installed", "block"  # 문자열 리터럴 반환!
  ```
  ```python
  # minint/workers/updater.py 라인 101
  blocking = [lb for lb, g in gates.items() if g is Gate.BLOCK]
  ```
- **분석**:
  ADR-018 규격(Gate enum 단일 사용)을 위반하고 `updater.py` 내부에서 레거시 문자열 `"block"`을 반환하고 있습니다. Python에서 `"block" is Gate.BLOCK`은 **무조건 `False`**이므로, `blocking` 리스트에 포함되지 않는 결함이 발생합니다.

---

### [P1] 결함 5: 런타임 자가치유(`_heal_dependency`)의 극단적인 협소성 (Narrow Scope)

- **대상 파일**: [`minint/pipeline/target_downloader/youtube_vod.py:260`](file:///c:/dev/ChzzkTube/minint/pipeline/target_downloader/youtube_vod.py#L260), [`minint/infra/dep_fault_signal.py:311`](file:///c:/dev/ChzzkTube/minint/infra/dep_fault_signal.py#L311)
- **증상**: 유튜브 VOD 다운로드 중단 외의 모든 상황(치지직 다운로드, 유튜브 라이브 녹화, 초기 URL 분석 단계)에서 의존성 결함 발생 시 자가치유가 전혀 작동하지 않고 즉시 크래시/실패 처리됨.
- **분석**:
  `_heal_dependency`가 `youtube_vod.py` 단 한 곳에만 존재하며, `dep_fault_signal.py` 역시 `bgutil`이나 `node` 오류(POT 서버 다운으로 인한 403 / Bot Detection 등)를 일반 비즈니스 에러로 간주하여 치유 대상에서 제외하고 있습니다.

---

### [P2] 결함 6: 문서와 구현의 불일치 — POT Server 2단계 치유(컴파일) 누락 (Ghost Spec)

- **대상 파일**: [`minint/pipeline/target_downloader/youtube_vod.py:175-214`](file:///c:/dev/ChzzkTube/minint/pipeline/target_downloader/youtube_vod.py#L175-L214) vs [`docs/architecture/deps_architecture.md:164-168`](file:///c:/dev/ChzzkTube/docs/architecture/deps_architecture.md#L164-L168)
- **증상**: 런타임에 bgutil 결함이 발생하여 heal을 수행해도 소스 zip만 풀리고 `main.js` 컴파일이 돌지 않아 POT 서버가 살아나지 못함.
- **원인 코드 실측**:
  문서에는 *"heal_matrix와 youtube_vod 모두 2단계(npm ci + tsc)를 명시적으로 잇는다"*라고 선언되어 있으나, 실제 `youtube_vod._provision_sync` 코드에는 `ensure_node_server`를 호출하는 로직이 전무합니다.

---

### [P2] 결함 7: 땜질식 문자열 파싱(`_had_action`) 및 버전 하드코딩

- **대상 파일**: [`minint/workers/updater.py:317-328`](file:///c:/dev/ChzzkTube/minint/workers/updater.py#L317-L328), [`minint/infra/` 전역](file:///c:/dev/ChzzkTube/minint/infra/)
- **증상**: 시스템 작업 여부를 사람이 읽는 로그 텍스트의 특정 단어 매칭으로 눈대중 판정하며, 곳곳에 구버전 하드코딩이 방치됨.
- **코드 실측**:
  ```python
  # minint/workers/updater.py 라인 317~328
  @staticmethod
  def _had_action(tui_line):
      text = safe_log_msg(tui_line)
      verb = ("downloading", "fetching", "installing", "extracting",
              "reinstalling", "reconfiguring", "brew install")
      return any(v in text.lower() for v in verb)
  ```
  ```python
  # 하드코딩된 폴백 버전들
  node_provider_service.py:33: _NODE_FALLBACK_VER = "v22.23.2"
  pot_server_service.py:77:    _SERVER_FALLBACK_VER = "1.3.2"
  ytdlp/binary.py:24:          _YTDLP_FALLBACK_VER = "2024.12.19" # 2024년 구버전!
  executor.py:201:             _HOST_FFMPEG_CANDIDATES = (Path("/opt/homebrew/bin/ffmpeg"), Path("/usr/local/bin/ffmpeg"))
  ```
- **분석**:
  로그 텍스트 포맷이 변경되면 `_had_action`이 오동작하며, API 실패 시 2024년 구버전 yt-dlp로 폴백하여 n-sig 챌린지 실패로 인한 다운로드 전멸을 유발합니다.

---

## 5. 정비 및 정상화 로드맵 (Action Items)

| 우선순위 | 작업 항목 | 대상 모듈 | 조치 계획 | 상태 |
| :---: | :--- | :--- | :--- | :---: |
| **P0** | 손상된 의존성 복구 워커 트리거 배선 | `minint/ui/main_window.py` | `_on_update_check_done`에서 `_deps_failed` 존재 시 `UpdateWorker(upgrade=True)`를 실행하여 자동 재수급 연결 | **대기** |
| **P0** | `_POTWorker._detect_missing` 조건문 및 컴포넌트 전수 교정 | `minint/control/pot_coordinator.py` | `not node or not bundled_npm_ok(node)`로 수정하고, `ytdlp` 및 `bgutil` 무결성 검증 추가 | **대기** |
| **P1** | `is_first_run` 판정 기준 분리 및 SRP 준수 | `minint/infra/updater.py`, `core/config.py` | 설정(`settings.json`)과 의존성 장부(`deps_state.json`)를 분리하고, 실제 디렉터리 무결성 기준으로 첫 실행 판정 | **대기** |
| **P1** | `updater.py` Gate Enum 반환 통일 | `minint/infra/updater.py` | 문자열 `"block"`, `"ok"` 반환부를 `Gate.BLOCK`, `Gate.OK`로 전면 교체 | **대기** |
| **P1** | 런타임 `_heal_dependency` 공용화 및 파이프라인 전면 확대 | `minint/pipeline/` 전역 | `youtube_live.py`, `chzzk.py` 등 모든 다운로드 실행 경계로 `_heal_dependency` 확장 | **대기** |
| **P2** | bgutil heal 시 2단계 `ensure_node_server` 빌드 연결 | `youtube_vod.py`, `provisioning/bridge.py` | bgutil 수급 완료 시 `ensure_node_server`를 트리거하여 `main.js` 컴파일 보장 | **대기** |
| **P2** | `_had_action` 문자열 눈대중 파싱 및 하드코딩 제거 | `workers/updater.py`, `infra/` 전역 | 불리언 상태 플래그 기반 추적으로 교체하고, 폴백 버전 관리 일원화 | **대기** |

---

## 6. 결론

본 감사를 통해 현재 Minint의 자가치유 파이프라인이 정상 작동하지 않는 근본적인 원인은 **"첫 실행과 일반 업데이트"에만 초점이 맞춰져 있고, "기존 설치본의 사후 손상(`DAMAGE`) 발생 시 재수급 파이프라인으로 전환하는 연결 고리"가 `main_window.py`에서 누락되었기 때문**임이 명확히 규명되었습니다.

또한 사용자 설정 초기화 시 의존성 장부가 함께 날아가는 아키텍처 결합 문제와 곳곳에 방치된 땜질식 구현을 해결하기 위해, 위 로드맵에 따른 **의존성 수급/치유 파이프라인 전면 리팩토링 및 ADR 제정이 시급**합니다.
