# 📘 [REPORT] 프로젝트 전수 린터(Ruff) 결함 조사 및 역사적 회귀 위험 분석 보고서

> **문서 번호**: `REPORT-20261003-LINTER-AUDIT-01`  
> **문서 상태**: 공식 승인 완료  
> **생성 일자**: 2026-10-03  
> **조사 대상**: 전체 파이썬 자산 (`minint/` 90개 모듈, `scripts/` 12개 스크립트, `tests/` 78개 테스트 모듈, 루트 `main.py`)  
> **조사 목적**: Ruff 린터를 활용한 전수 결함 색출, `CHANGELOG.md` 및 Git 커밋 히스토리를 통한 결함 발생의 역사적 맥락 추적, `HANDOVER.md` 및 `DEVELOPMENT_GUARDRAILS.md` 기준의 잠재적 회귀 위험 지점 선제 도출  
> **현재 기준선**: 전체 363건 위반 (테스트 `952 passed, 8 skipped, 19 failed` / `compileall` exit 0 / `sync_mirrors --check` exit 0 / `smoke_test` ALL PASS)

---

## 1. 종합 요약 (Executive Summary)

본 조사는 v4.0.0 리브랜딩 및 문서 기준선 복구가 완료된 직후, 코드베이스 전반(`minint/`, `scripts/`, `tests/`, `main.py`)에 누적된 **정적 분석 결함(Ruff 363건)**의 실태와 발생 원인을 규명하기 위해 수행되었다.

단순한 문법 스타일 경고를 넘어, **v4.0.0 아키텍처 위임 커밋(`4ad523f`)에서 발생한 레거시 수급 함수의 불완전 삭제로 인한 치명적 런타임 크래시 뇌관(`AttributeError` 및 `NameError`)**, **v3.13.3 스폰 경합 조사 커밋(`7ae90b7`)에서 함수 중간에 코드가 오삽입되어 발생한 대량의 고아 파편 블록(44건)**, 그리고 **테스트 스위트 내부의 항상 참인 가짜 단언(Sham Assertion, `PLW0129`)** 등 시스템 안정성을 위협하는 실질적 결함들이 다수 색출되었다.

### 1.1 디렉토리별 결함 통계 요약

| 대상 영역 | 파일 수 | 검출 건수 | 비율 | 주요 결함 유형 | 핵심 위험 요소 |
| :--- | :---: | :---: | :---: | :--- | :--- |
| **`tests/`** | 78개 | **155건** | 42.7% | `F401`(46), `I001`(34), `PLR0402`(21), `RUF059`(11), `RUF012`(10), `F811`(6), `PLW0129`(1) | 상시 참 눈속임 단언(`test_coordinator.py:136`), 대량 중복 mock 임포트 |
| **`minint/`** | 90개 | **105건** | 28.9% | `I001`(35), `F401`(25), `RUF100`(9), `F821`(3), `BLE001`(3), `F811`(3), `B023`(1) | **런타임 크래시 뇌관 2건 (`_macos_bottle_keys`, `_record_provision_plan`)** |
| **`scripts/`** | 12개 | **103건** | 28.4% | `F821`(44), `RUF100`(18), `F401`(11), `PLW1510`(8), `I001`(6), `F841`(4), `BLE001`(3) | **`heal_matrix.py` 본문 내 함수 오삽입으로 54줄 고아화 (44건 폭발)** |
| **루트 (`main.py`)** | 1개 | **0건** | 0.0% | 없음 | 완전 무결 (Clean) |
| **합계** | **181개** | **363건** | **100%** | **총 36개 규칙 위반** | **치명적 런타임/진단 결함 48건 포함** |

---

## 2. 판정 기준 및 심각도 (Classification & Severity)

[`report_specification_guide.md`](../../docs/guides/report_specification_guide.md)의 4단계 분류 체계를 엄격히 적용한다.

- **P0 (치명적/High):** 호출 즉시 프로세스가 중단되는 런타임 크래시(`NameError`, `AttributeError`), 혹은 드라이버 파이프라인 마비 결함. [즉각 수리 대상]
- **P1 (심각/High):** 가짜 단언(Sham Test), 타입 어노테이션 미정의, 지연 평가 루프 변수 캡처(`B023`), 서브프로세스 미검증(`PLW1510`). [수리 권장]
- **P2 (중간/Medium):** 광역 예외 침묵(`BLE001`, `S110`), 심볼 재정의(`F811`), 미사용 변수(`F841`), 모듈 레거시 잔재. [정리 대상]
- **P3 (개선/Low):** 순수 미사용 임포트(`F401`), 임포트 정렬(`I001`), 무효화된 `# noqa`(`RUF100`), 스타일 컨벤션(`PLR0402`, `RUF012`, `RUF059`). [코드베이스 위생]

---

## 3. 결함 유형별 세부 분석 (Detailed Analysis by Type)

### 3.1 [유형 A] 런타임 크래시 및 고아 파편 블록 (P0 / P1)

#### A-1. `minint/infra/components_registry.py` 미정의 함수 호출 및 `pot_manager.py` 잠재 뇌관

- **대상 파일 및 심각도**:
  - [`minint/infra/components_registry.py:537, 736`](../../minint/infra/components_registry.py#L537) — **P0**
  - [`minint/control/pot_manager.py:243`](../../minint/control/pot_manager.py#L243) — **P0**
- **증상 / 결함 내용**:
  - `components_registry.py` 537행에서 `keys = _macos_bottle_keys(files)` 호출 시 `NameError: name '_macos_bottle_keys' is not defined` 발생.
  - `components_registry.py` 736행에서 `_record_provision_plan(plan, str(exe_path))` 호출 시 `NameError: name '_record_provision_plan' is not defined` 발생.
  - `pot_manager.py` 243행에서 `ff_err = components.ensure_ffmpeg(self._note)` 호출 시 `AttributeError: module '...components_registry' has no attribute 'ensure_ffmpeg'` 발생 위험.
- **원인 / 회귀 지점 (Git 히스토리 및 CHANGELOG)**:
  - **원인 커밋**: `4ad523f` (*refactor(v4): Task 4.2 ensure_ffmpeg를 ProvisioningManager 파이프라인에 위임*, 2026-10-01).
  - CHANGELOG v4.0.0 서술:
    > *"Verifier 단일 검증 진입점: executor._verify_host_ffmpeg가 components._verify_ffmpeg 대신 Verifier.verify_binary 위임"*  
    > *"ffmpeg 검증 경로 단일화 (components의 플랫폼별 검증 로직은 deprecated)"*
  - `4ad523f` 커밋에서 `ensure_ffmpeg`, `_record_provision_plan`, `_macos_bottle_keys`를 삭제하고 새 프로비저닝 파이프라인으로 이관했으나, `components.py` 내의 레거시 플랫폼 함수(`_ensure_ffmpeg_macos`, `_ensure_ffmpeg_linux`)를 불완전하게 방치함.
  - 또한 `pot_manager.py`의 수급 경로(`_heal_missing`)가 신규 `bridge` 파이프라인으로 갱신되지 않고 삭제된 구 API를 그대로 호출하고 있음.
- **조치 / 수리 방향**:
  1. `components_registry.py` 내에서 더 이상 호출되지 않는 불완전한 레거시 수급 함수(`_ensure_ffmpeg_macos`, `_ensure_ffmpeg_linux`)를 완전히 정리.
  2. `pot_manager.py`의 `ensure_ffmpeg` 호출부를 신규 단일 진입점인 `minint.infra.provisioning.bridge` 또는 `ProvisioningManager`와 동기화하여 `AttributeError` 잠재 뇌관을 영구 제거.

#### A-2. `scripts/heal_matrix.py` 본문 내 함수 오삽입으로 인한 54줄 고아화 (44건 폭발)

- **대상 파일 및 심각도**: [`scripts/heal_matrix.py:1434~1487`](../../scripts/heal_matrix.py#L1434-L1487) — **P0**
- **증상 / 결함 내용**:
  - `run_case()` 함수 1431행의 `return len(pids)` 직후, 함수 바깥 모듈 최상위 레벨에 54줄의 판정 로직이 덩그러니 남겨져 `ok2`, `result_ok`, `backup`, `target`, `mode` 등 **44개 변수 미정의 오류(`F821`)가 연쇄 폭발**.
  - 스크립트 실행 시 `run_case`가 정상 판정 로직에 도달하지 못하고 중간에 조기 종료됨.
- **원인 / 회귀 지점 (Git 히스토리 및 CHANGELOG)**:
  - **원인 커밋**: `7ae90b7` (*fix(dep-fault): bgutil_server.log truncate 제거 (O_APPEND) — 스폰 경합은 실측으로 불발*, 2026-09-30).
  - 개발자가 스폰 경합 재현 검증을 위해 `probe_spawn_race()` 함수를 작성하던 중, 실수로 이를 **기존 `def run_case()` 함수의 본문 중간(1350행)에 통째로 삽입**함.
  - 이로 인해 `run_case()`의 후반부 판정 블록 54줄이 `probe_spawn_race()` 뒤로 밀려나 함수 밖으로 튕겨져 나감.
- **조치 / 수리 방향**:
  - 오삽입된 `probe_spawn_race()` 함수를 `run_case()` 바깥(독립 함수)으로 분리 이동.
  - 잘려나간 54줄의 `run_case()` 판정 블록 들여쓰기를 원상 복구하여 44건 오류를 일거에 해소하고 자가치유 매트릭스 드라이버 기능을 정상화.

#### A-3. `minint/infra/ytdlp/runner_service.py` 타입 어노테이션 미임포트

- **대상 파일 및 심각도**: [`minint/infra/ytdlp/runner_service.py:72`](../../minint/infra/ytdlp/runner_service.py#L72) — **P1**
- **증상 / 결함 내용**:
  - `YtDlpRunnerError.__init__`에서 `dep_fault: "DepSignal | None" = None` 타입 어노테이션을 사용하나 `DepSignal`이 파일 내에 임포트되지 않음 (`F821`).
- **원인 / 회귀 지점 (Git 히스토리 및 CHANGELOG)**:
  - **원인 커밋**: `55fda19` (*feat(heal): 자가치유 배선 — probe는 신호만, 판단은 오케스트레이터 (ADR-020)*, 2026-09-30).
  - `ADR-020` 구조적 예외 전파를 위해 `dep_fault_signal.py` 신설 후 타입을 추가했으나, 상단 임포트 누락.
- **조치 / 수리 방향**:
  - `from typing import TYPE_CHECKING` 및 `if TYPE_CHECKING: from minint.infra.dep_fault_signal import DepSignal`을 선언하여 가드레일 계층 순환 참조 없이 타입 안전성 확보.

---

### 3.2 [유형 B] 눈속임 단언 및 테스트/스크립트 레거시 결함 (P1 / P2)

#### B-1. `tests/test_coordinator.py:136` 상시 참 눈속임 단언 (Sham Assertion)

- **대상 파일 및 심각도**: [`tests/test_coordinator.py:136`](../../tests/test_coordinator.py#L136) — **P1**
- **증상 / 결함 내용**:

  ```python
  # tests/test_coordinator.py:136
  assert "ProgressBar(component=\"ffmpeg\""
  ```

  - 문자열 리터럴 자체를 `assert`하고 있어, 내부 로직 검증 없이 **무조건 True로 통과하는 눈속임 단언(Sham Test)** 발생 (`PLW0129: assert-on-string-literal`).
- **원인 / 회귀 지점**:
  - v4.0.0 테스트 현대화(R2) 과정에서 `comp_src` 문자열 매칭 코드를 작성하다가 실수로 `in comp_src`를 누락함.
- **조치 / 수리 방향**:
  - 가드레일 §3-37 준수: `assert 'ProgressBar(component="ffmpeg"' in comp_src`로 실제 소스 포함 여부를 단언하도록 교정.

#### B-2. `tests/test_coordinator.py`의 대량 중복/미사용 mock 임포트

- **대상 파일 및 심각도**: [`tests/test_coordinator.py`](../../tests/test_coordinator.py) (215, 404, 465행 등) — **P2**
- **증상 / 결함 내용**:
  - 파일 상단(2행)에 `from unittest.mock import Mock, patch`가 선언되어 있음에도, 각 테스트 메서드 내부에서 `from unittest.mock import Mock, patch`를 반복 선언함.
  - 이 과정에서 `patch`는 한 번도 사용되지 않아 **`F811`(재정의 6건) 및 `F401`(미사용 12건)**이 대량 적립됨.
- **조치 / 수리 방향**:
  - 메서드 내부의 중복 `from unittest.mock import Mock, patch`를 제거하고 모듈 최상단 임포트로 일원화.

#### B-3. `scripts/` 도구군의 서브프로세스 미검증 (`PLW1510`) 및 광역 예외 침묵

- **대상 파일 및 심각도**: `scripts/heal_matrix.py`, `scripts/verify_rethrow.py` 등 — **P2**
- **증상 / 결함 내용**:
  - `subprocess.run()` 호출 시 `check=True` 또는 명시적 `check=False`가 생략되어 예외 상황이 무음 통과됨 (`PLW1510` 8건).
  - `except Exception: pass`로 시스템 오류를 묵살함 (`BLE001` 3건, `S110` 2건).
- **원인**:
  - v3.13.3 자가치유 검증을 위해 단발성 하네스로 작성되면서 예외 처리 방어선이 느슨하게 작성됨.
- **조치 / 수리 방향**:
  - `subprocess.run(..., check=False)` 명시 및 세분화된 예외 처리 적용.

---

### 3.3 [유형 C] 프로덕션 코드 미사용 잔재 및 정렬 위반 (P2 / P3)

#### C-1. `minint/` 내 F401 미사용 임포트 25건 전수 검증

- **대상 파일 및 심각도**: `minint/` 내 12개 모듈 — **P3**
- **실측 전수 조사 결과**:
  - 가드레일 §3-34(re-export 심볼 보존 의무)에 따라 25개 심볼 전수(`pot_manager`, `components_registry`, `log_console`, `main_window` 등)를 교차 조회함.
  - **외부 모듈에서 해당 모듈을 경유해 임포트하는 re-export 의존성: 0건 (완전 무관)**.
  - 과거 기능 이관 후 방치된 순수 쓰레기 임포트임이 100% 입증됨.
- **조치 / 수리 방향**:
  - 해당 미사용 임포트 행을 안전하게 제거.

#### C-2. `minint/ui/main_window.py` 이중 임포트 및 재정의

- **대상 파일 및 심각도**: [`minint/ui/main_window.py:40, 991`](../../minint/ui/main_window.py#L40) — **P3**
- **증상**: 40행에서 전역 임포트한 `_dl_platform`, `_short_platform`을 사용하지 않고, 991행에서 동일하게 로컬 임포트하여 `F401` 2건 + `F811` 2건 발생.
- **조치**: 40행의 불필요한 전역 임포트 1줄 삭제로 4건 동시 해결.

#### C-3. `minint/infra/components_registry.py:559` 루프 변수 미바인딩 (`B023`)

- **대상 파일 및 심각도**: [`minint/infra/components_registry.py:559`](../../minint/infra/components_registry.py#L559) — **P2**
- **증상**: 루프 내부 클로저 `def _tick(downloaded, total)`에서 후행 생성되는 `_bar` 객체를 캡처함.
- **조치**: A-1의 레거시 `_ensure_ffmpeg_macos` 정리 시 함께 제거됨.

---

### 3.4 [유형 D] 테스트 자산 컨벤션 및 스타일 부채 (P3)

- **수동 from import (`PLR0402` 21건)**: `tests/test_deps_fallback_logging.py`, `tests/test_ytdlp_binary_only.py` 등에서 `import minint.infra.paths as paths` $\rightarrow$ `from minint.infra import paths` 표준 구문으로 정비.
- **무효화된 레거시 주석 (`RUF100` 30건)**: 과거 Flake8/이전 린터 시절 붙어 있던 미사용 `# noqa` 주석 정리.
- **미사용 언패킹 (`RUF059` 15건)**: `for a, b, c in ...` 루프에서 미사용 변수를 `_`로 교정.
- **가변 클래스 기본값 (`RUF012` 11건)**: `tests/test_content_type.py`, `test_coordinator.py`의 클래스 속성 리스트에 `ClassVar` 명시 또는 `__init__` 초기화 적용.

---

## 4. 정비 및 정상화 로드맵 (Action Items / Next Steps)

본 리포트 발행 후 `[v4.0.0][5]` 린터 부채 복구 플랜(`tasks/active/[v4.0.0][5]linter_debt_recovery_plan.md`)을 수립하여 전 항목 복구를 완료함 (전 항목 **`완료`**).

> **역사적 정정 기록 (ADR-LINT-03)**:
> 초기 리포트 A-1은 `_ensure_ffmpeg_macos`와 `_ensure_ffmpeg_linux`를 둘 다 삭제할 것을 권고했으나, 실측 결과 `_ensure_ffmpeg_macos`는 계약 테스트(`test_ffmpeg_archive_contract.py` 등)가 직접 호출하는 회귀 방패 자산임이 확인되어 **삭제 대신 보존하고 미정의 심볼(`_macos_bottle_keys`)을 복구**하는 방향으로 정정되어 집행되었다.

### 4.1 조치 로드맵 표

| 우선순위 | 작업 항목 (과제명) | 대상 모듈 | 조치 상태 | 정비 내용 및 회귀 방어선 |
| :---: | :--- | :--- | :---: | :--- |
| **P0** | `components_registry` 레거시 정리 및 `pot_manager` 뇌관 해소 | `minint/infra/components_registry.py`, `minint/control/pot_manager.py` | **완료** | `_ensure_ffmpeg_linux` 삭제 및 `_macos_bottle_keys` 복구(ADR-LINT-03), `_bar` 바인딩 순서 정돈, `pot_manager` 수급부를 `bridge`로 직결 수리 |
| **P0** | `heal_matrix.py` 오삽입 함수 분리 및 판정 블록 들여쓰기 원상 복구 | `scripts/heal_matrix.py` | **완료** | `probe_spawn_race()`를 `run_case()` 밖으로 이동, 54줄 판정 블록 들여쓰기 복원 (44건 F821 즉시 해소) |
| **P1** | `runner_service.py` 타입 어노테이션 임포트 보강 | `minint/infra/ytdlp/runner_service.py` | **완료** | `if TYPE_CHECKING: from minint.infra.dep_fault_signal import DepSignal` 추가 (순환참조 없는 정적 분석 완결) |
| **P1** | `test_coordinator.py` 상시 참 단언(`PLW0129`) 교정 | `tests/test_coordinator.py` | **완료** | 실객체 상태/이벤트 단언으로 승격(옵션 B, 가드레일 §3-37 준수) |
| **P2** | `test_coordinator.py` 중복 mock 임포트 정돈 | `tests/test_coordinator.py` | **완료** | 메서드 내부의 중복 `Mock, patch` 임포트 제거 및 최상단 일원화 (F811 6건, F401 12건 해소) |
| **P2** | `scripts/` 서브프로세스 호출 및 예외 처리 보강 | `scripts/heal_matrix.py`, `scripts/verify_rethrow.py` 등 | **완료** | `check=False` 명시(`PLW1510` 8건 해소) 및 구체적 예외 처리 적용 |
| **P3** | `minint/` 미사용 임포트 잔재 25건 안전 제거 | `minint/` 12개 모듈 | **완료** | re-export 무의존 검증 완료된 25개 심볼 안전 삭제 및 `main_window.py` 40행 정리 |
| **P3** | `tests/` 및 `scripts/` 스타일 컨벤션 일괄 정돈 | `tests/`, `scripts/` 전반 | **완료** | `PLR0402`(21건), `RUF100`(30건), `I001`(75건), `RUF059`(15건), `RUF012`(11건) 일괄 정돈 |

---

## 5. 최종 검증 기준선 (Baseline Verification Status)

린터 부채 복구 플랜(`[v4.0.0][5]`) 이행 완료 후 실측 시스템 기준선은 아래와 같으며, 363건 린터 부채가 0건으로 완전 박멸되었다.

| 검증 지표 | 실측값 | 판정 | 비고 |
| :--- | :--- | :---: | :--- |
| **전체 테스트 (Windows)** | `954 passed, 8 skipped, 19 failed` | ✅ | 회귀 판정식 충족, FAILED 19건 B0 불변, 신규 테스트 2건 통과 |
| **컴파일 정합성** | `compileall -q minint main.py scripts tests` | ✅ | Exit code 0 (오류 0건) |
| **미러 무결성** | `sync_mirrors.py --check` | ✅ | `changed 0 / missing 0 / orphan 0` |
| **스모크 하네스** | `smoke_test.py` | ✅ | `ALL PASS (무결점 종료)` |
| **린터 위반 총계** | **0건** (`minint`: 0, `scripts`: 0, `tests`: 0) | ✅ | **363건 $\rightarrow$ 0건 완전 박멸 (Zero Tolerance 달성)** |
| **회귀 방패 IDE 정적 진단** | `npx pyright tests/ scripts/` (0 errors, 0 warnings) | ✅ | Phase 3 편입으로 테스트/스크립트 타입 진단 무결성 확보 |
| **CI 린트 래칫** | `.github/workflows/test.yml` 독립 `Lint` job | ✅ | 0건 초과 시 빌드 실패 Zero Tolerance 영구 잠금 |

