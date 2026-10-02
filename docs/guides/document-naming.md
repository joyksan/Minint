# DOCUMENT_NAMING_CONVENTION

> **목적**: 프로젝트 내 모든 문서의 생명주기(Lifecycle)와 독자(Audience)에 따른 명명 규칙 및 폴더 배치 표준을 정의합니다.
> **기본 철학**: 영구적으로 보존되는 지식(`docs/`)과 현재 진행 중인 실무 컨텍스트(`tasks/`)를 철저히 분리하여, 프로젝트가 커지더라도 문서를 쉽게 탐색하고 관리할 수 있도록 합니다.

---

## 1. 프로젝트 루트 (Root Directory)

프로젝트 최상위 디렉터리에는 프로젝트의 '상태'와 '대문' 역할을 하는 파일만 배치합니다.

| 파일명 | 용도 | 설명 |
| :--- | :--- | :--- |
| `README.md` | 프로젝트 대문 | 신규 개발자 및 사용자가 가장 먼저 읽는 개요 문서 |
| `CHANGELOG.md` | 버전별 변경 이력 | 배포된 버전(`vX.X.X`) 단위의 기능 추가, 버그 수정 내역 기록 |
| `TODO.md` | 단기 목표 및 백로그 | 프로젝트 전체의 굵직한 진행 목표 및 해결 과제 |

---

## 2. `docs/` — 영구적 공식 문서 (Permanent Docs)

시스템이 존재하는 한 계속 유지 및 갱신되는 문서입니다. 언제 누가 보더라도 직관적이어야 하며 검색과 정렬이 쉬워야 합니다.

* `docs/HANDOVER.md`: 프로젝트 전체 인덱스 및 대문 (Navigation Map)

### 2.1. `decisions/` (ADR: 아키텍처 결정 기록)

* **규칙**: `[순번]-[행위]-[주제].md` (Kebab-case)
* **설명**: 기술적 결정의 역사를 순차적으로 누적합니다. 반드시 세 자리 숫자로 시작하여 자동 정렬되게 만듭니다.
* **예시**:
  * `001-use-ytdlp-for-download.md`
  * `002-extract-event-bus.md`

### 2.2. `guides/` (정책, 가이드라인, 매뉴얼)

* **규칙**:
  * **핵심 정책/필독 문서**: `UPPER_SNAKE_CASE.md` (대문자로 작성하여 눈에 띄게 강조)
  * **일반 매뉴얼/튜토리얼**: `kebab-case.md`
* **예시**:
  * `LOGGING_POLICY.md`, `DEVELOPMENT_GUARDRAILS.md`, `TESTING_GUIDE.md` (핵심 정책)
  * `release-and-cicd.md`, `commit-message-guide.md` (일반 매뉴얼)

### 2.3. `architecture/` (아키텍처 및 설계도)

* **규칙**: `[주제]_architecture.md` 또는 `[주제]_map.md` (Snake_case)
* **설명**: 시스템의 전체 구조, 의존성 흐름, 다이어그램 등을 보관합니다.
* **예시**:
  * `core_pipeline_architecture.md`, `ui_and_signal_map.md`
  * `event_bus_map.md`, `deps_integrity_flow.md`

### 2.4. `archive/` (구버전 문서 보관소)

* **규칙**: `[폐기된 버전/날짜]-원문서명.md`
* **설명**: 더 이상 유효하지 않은 옛날 문서들을 모아두는 곳입니다. '언제까지 유효했던 문서인지' 맥락을 보존합니다.
* **예시**:
  * `[v3.0.0]architecture.md`
  * `[20260909]legacy_audit.md`

---

## 3. `tasks/` — 진행형/휘발성 실무 문서 (Volatile/Active Tasks)

현재 진행 중인 작업 컨텍스트와 AI 에이전트와의 협업 내역을 관리합니다. 작업의 스코프(버전/날짜)와 도메인 식별이 가장 중요합니다.

### 3.1. `active/` (현재 진행 중인 작업 플랜)

* **규칙**: `[마일스톤/버전]작업명_plan.md`
* **설명**: 현재 묶여있는 배포 단위나 작업 단위를 꺾쇠(`[]`)로 명시하여 스코프를 제한합니다.
* **예시**:
  * `[v4.0.0]rename_plan.md`
  * `[Phase5]ui_refactoring_plan.md`

### 3.2. `directions/` (AI 기술 지시서 및 프롬프트)

* **규칙**: `DIR-[YYYYMMDD]-[도메인]-[순번].md`
* **설명**: 지시가 내려진 시점과 타겟 도메인(ARCH, UI, CORE 등)을 명시하는 공식 실무 지시 포맷입니다.
* **예시**:
  * `DIR-20261002-ARCH-01.md`
  * `DIR-20261004-UI-02.md`

### 3.3. `reports/` (감사, 테스트, 버그 리포트)

* **규칙**: `[YYYYMMDD]_[도메인/주제]_REPORT.md` (Upper_Snake_Case)
* **설명**: 리포트는 '언제' 측정된 결과인지가 가장 중요하므로 발행 날짜를 접두사로 필수로 붙입니다.
* **예시**:
  * `20261002_TEST_AUDIT_REPORT.md`
  * `20261003_DEPENDENCY_SCAN_REPORT.md`

### 3.4. `archive/` (완료된 태스크 보관소)

* **규칙**: 완료 시점의 문서명(`active/` 등에서의 명칭)을 그대로 이동하여 보존합니다.
* **설명**: 작업이 끝난 플랜과 지시서, 리포트들이 레거시 문서들과 섞이지 않도록 `tasks/` 하위에 별도로 보관합니다.
* **예시**:
  * `[v4.0.0]architecture_module_layout_plan.md`
