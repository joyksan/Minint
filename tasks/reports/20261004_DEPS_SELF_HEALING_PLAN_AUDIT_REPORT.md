# 20261004_DEPS_SELF_HEALING_PLAN_AUDIT_REPORT.md — 의존성 자가치유 오케스트레이션 플랜 사전 실측 감사 보고서

> **문서 상태**: 공식 플랜 사전 감사 완료 (Doubt-Driven Adversarial Review)  
> **감사 일자**: 2026-10-04  
> **감사 대상**: [`tasks/active/[v4.0.0][10]dependency_self_healing_orchestration_plan.md`](../active/%5Bv4.0.0%5D%5B10%5Ddependency_self_healing_orchestration_plan.md)  
> **선행 아이디어**: [`tasks/ideas/deps_self_healing_architecture_refactor_idea.md`](../ideas/deps_self_healing_architecture_refactor_idea.md)  
> **선행 근거 리포트**: [`tasks/reports/20261004_DEPS_SELF_HEALING_AUDIT_REPORT.md`](20261004_DEPS_SELF_HEALING_AUDIT_REPORT.md)  
> **감사 목적**: 착수 전 플랜의 전제 가정 검증, B0 실패 원인 진단 타당성, 기존 아키텍처와의 결합/중복, 기동 가드레일 준수 여부 및 엣지 케이스 전수 실측 규명  
> **최종 판정**: **조건부 반려 및 슬림화 개정 권고 (REVISE BEFORE EXECUTION)**  
> *판정 근거: 유효한 핵심 버그 진단이 포함되어 있으나, B0 실패 원인에 대한 중대한 오진(Misdiagnosis), 기존 성숙 모듈 무시로 인한 옥상옥(Over-Engineering) 신규 모듈 남발, 기동 시간 지연 및 무한 루프 위험이 내포되어 있음.*

---

## 1. 종합 요약 (Executive Summary)

본 보고서는 아직 작업에 착수하지 않은 [`tasks/active/[v4.0.0][10]dependency_self_healing_orchestration_plan.md`](../active/%5Bv4.0.0%5D%5B10%5Ddependency_self_healing_orchestration_plan.md) 플랜 문서를 대상으로, `.skills/doubt-driven-development/` 스킬을 적용하여 **"이 플랜의 무엇이 틀렸고, 어떤 가정이 과도한 확신에 기반하고 있는가?"**를 적대적(Adversarial)으로 실측 감사한 결과입니다.

실측 감사 결과, 플랜 [10]은 `updater.py`의 문자열 `"block"` 반환 버그, `pot_coordinator.py`의 `_detect_missing` 조건문 누락 등 **실제 프로덕션의 치명적인 결함을 정확히 짚어낸 훌륭한 통찰**을 포함하고 있습니다.

그러나 구현 방안과 접근법에 있어서는 **(1) B0 테스트 실패 원인의 과대 해석 및 오진**, **(2) 기존 인프라 모듈의 재발명과 과도한 레이어링(Over-Engineering)**, **(3) 기동 시간(Startup Latency) 폭증 위험**, **(4) 오프라인 환경에서의 무한 재수급 루프 위험**, **(5) 설정 파일명 변경으로 인한 광범위한 회귀 위험** 등 5가지 중대한 결함이 규명되었습니다.

따라서 본 플랜을 현 상태 그대로 착수하는 것을 보류하고, **기존 성숙 모듈을 연결하고 실측 진실에 기반한 4단계 린(Lean) 리팩토링 플랜으로 개정한 뒤 착수**할 것을 권고합니다.

---

## 2. 5대 중대 결함 및 위험 분석 (Critical Findings)

### 🔴 결함 1: B0 실패 원인의 중대한 오진 (Misdiagnosis of B0 Failures)

플랜 [10]은 아래 B0 실패들이 "의존성 아키텍처가 붕괴되어 발생한 것"으로 보고 이를 거대한 신규 모듈 도입의 근거로 삼았습니다. 그러나 실제 테스트 코드와 에러 트레이스를 실측한 결과 원인은 완전히 달랐습니다:

| 플랜 지목 테스트 | 플랜의 진단 및 해결책 | **코드 실측을 통한 실제 원인 (Ground Truth)** | 감사 평가 |
| :--- | :--- | :--- | :---: |
| **`TestDepsRegistry::test_save_preserves_user_settings`** (B0 4번) | "dl_config.json에 deps가 섞여서 생기는 SRP 문제 $\rightarrow$ user_settings.json으로 분리하여 해결" | **Windows 경로 폴백 버그**: 테스트 픽스처가 Windows에 없는 `/tmp`를 설정했기 때문에 `config.py`의 디렉터리 유효성 검사(`default_download_path()`)에 걸려 `C:\Users\...\Downloads`로 정규화되어 발생한 단순 테스트 이슈. 파일 분리와 무관하게 그대로 실패함. | **오진 (Misdiagnosis)** |
| **`TestBgutilHasOneLocation`** (B0 17번) | "main.js TypeScript 컴파일 파이프라인 누락 $\rightarrow$ npm ci && tsc 배선 강제로 해결" | **단순 경로 슬래시 정규화 불일치**: `target = ...\server\build\main.js` vs `built_server_js() = ...\server/build/main.js`. `os.path.normpath()` 하나면 즉시 통과되는 문제를 대규모 빌드 파이프라인 배선의 검증식으로 착각함. | **오진 (Misdiagnosis)** |
| **`TestNoPathDuplication`** (B0 16번)<br/>**`TestAllFourHaveOneLocation`** (B0 18번) | "의존성 경로 파편화 $\rightarrow$ DependencyOrchestrator 도입으로 해결" | **플랫폼 실행 파일 확장자 누락**: 테스트가 Windows 환경에서 `.exe` 확장자 없는 Unix 파일(`ffmpeg`, `node`)을 모킹하여 `components_registry`가 `None`을 반환한 플랫폼 픽스처 문제. | **과대 해석** |

---

### 🔴 결함 2: 바퀴의 재발명과 옥상옥(Over-Engineering) 신규 모듈 남발

플랜 [10]은 6개의 신규 프로덕션 모듈 생성을 계획하고 있습니다:

- `core/deps_manifest.py`, `provisioning/auditor.py`, `provisioning/provisioner.py`, `provisioning/orchestrator.py`, `pipeline/fault_interceptor.py`, `provisioning/models.py`

**실측 대조**:

1. **기존 프로비저닝 풀스택의 완벽한 존재 무시**:
   - [`minint/infra/provisioning/`](../../minint/infra/provisioning/)에는 이미 [`manifest.py`](../../minint/infra/provisioning/manifest.py)(`ProvisionManifest`, `ComponentRecord`), [`verifier.py`](../../minint/infra/provisioning/verifier.py), [`resolver.py`](../../minint/infra/provisioning/resolver.py), [`downloader.py`](../../minint/infra/provisioning/downloader.py), [`installer.py`](../../minint/infra/provisioning/installer.py), [`committer.py`](../../minint/infra/provisioning/committer.py), [`lock.py`](../../minint/infra/provisioning/lock.py), [`verdict.py`](../../minint/infra/provisioning/verdict.py)(`State`, `Gate`, `Verdict`)가 수천 줄에 걸쳐 정밀하게 구축되어 있습니다.
   - 기존 `ProvisionManifest`를 활용하지 않고 `core/deps_manifest.py`를 새로 만드는 것은 **코드베이스의 심각한 이중화(Duplication)**입니다.
2. **기존 런타임 결함 분석기 존재 무시**:
   - [`minint/infra/dep_fault_signal.py`](../../minint/infra/dep_fault_signal.py)에는 예외 사슬(`_exc_chain`), 0바이트 크래시, WinError 193, ENOEXEC, `component_intact()` 검증을 전담하는 `analyze_dep_fault(ex)`가 ADR-020에 따라 이미 완벽하게 구현되어 있습니다.
   - 이를 무시하고 `pipeline/fault_interceptor.py`를 처음부터 다시 짜는 것은 명백한 바퀴의 재발명입니다.

---

### 🔴 결함 3: 기동 시간(Startup Latency) 폭증 위험 (가드레일 위반)

- **플랜 내용 (Task 2.1)**:
  `HealthAuditor`가 기동 시 `subprocess --version` 핑을 돌려 각 바이너리의 실행 가능성을 실측한다.
- **실측 진실 및 가드레일 위반**:
  - [`dep_fault_signal.py:10-11`](../../minint/infra/dep_fault_signal.py#L10)의 기존 설계 결정:
    > *"매 기동 probe를 돌리지 않는다 — 261ms를 기동 비용으로 지불할 이유가 없다(전체 해시 163ms보다도 느리다 — 실측)."*
  - Windows에서 node, ffmpeg, ffprobe, python 4개 프로세스를 기동 시마다 spawn하면 프로세스 생성 비용으로 인해 기동 시간이 **최소 400ms~800ms 이상 지연**됩니다.
  - 기동 시 디스크 실측은 **파일 크기(`os.path.getsize > 0`) 및 최소 헤더 매직 넘버(`b'MZ'`) 검사**로 끝나야 하며, 무거운 subprocess probe는 런타임 결함 발생 시의 진단용으로만 제한되어야 합니다.

---

### 🔴 결함 4: 오프라인/수급 실패 시 무한 루프 및 데드락 위험

- **플랜 내용 (Task 3.1, 4.3)**:
  기동 시 `Gate.DAMAGE` 감지 시 즉시 `REPAIRING` 상태로 진입하고, 수급 완료 후 `READY`로 복귀.
- **누락된 엣지 케이스**:
  - **오프라인 환경 / GitHub API 차단 시**:
    손상 복구(`REPAIRING`)를 시도했으나 네트워크 단절로 실패하면 어떻게 되는가?
    플랜의 상태 머신 모델(`IDLE` $\rightarrow$ `EVALUATING` $\rightarrow$ `HEALTHY` | `PROVISIONING` | `REPAIRING` $\rightarrow$ `READY`)에는 **실패 터미널 상태(`FAILED` / `DEGRADED`)가 누락**되어 있습니다.
  - 이로 인해 기동 $\rightarrow$ 복구 시도 $\rightarrow$ 실패 $\rightarrow$ 다시 DAMAGE $\rightarrow$ 무한 복구 시도의 **무한 재수급 루프**에 빠질 위험이 있습니다.
  - **반드시 "최대 1회 시도 후 수동 안내 대화상자로 전환(Terminal Lock with Manual Guide)" 방어책**이 플랜에 명시되어야 합니다.

---

### 🔴 결함 5: 설정 파일명 변경(`user_settings.json`)으로 인한 파괴적 변경 위험

- **플랜 내용 (Task 1.1~1.2, ADR-021)**:
  기존 `dl_config.json`을 폐기하고 `user_settings.json`과 `deps_manifest.json`으로 분리.
- **실측 영향도**:
  - 코드베이스 전반의 수많은 단위 테스트([`test_config_state_paths.py`](../../tests/test_config_state_paths.py), [`test_manifest_history.py`](../../tests/test_manifest_history.py) 등)와 상위 모듈들이 `CONFIG_FILE = "dl_config.json"` 계약에 단단히 결속되어 있습니다.
  - 사용자가 요구한 핵심은 **"설정 초기화 시 의존성 장부가 함께 지워지지 않는 SRP 분리"**이지, 설정 파일의 이름을 바꾸는 것이 아닙니다.
  - `dl_config.json` 파일명은 그대로 유지(사용자 설정 전용)하고, 내부의 `deps` 키만 기존 [`provision_manifest.json`](../../minint/infra/provisioning/manifest.py)으로 완전히 분리 격리하는 것이 훨씬 안전하고 무회귀를 보장합니다.

---

## 3. 플랜 [10]에서 반드시 살려야 할 "진짜 결함 픽스"

플랜 [10]에 포함된 아래 항목들은 실측 결과 **100% 진짜 버그이며 즉시 해결해야 할 핵심 과제**입니다:

1. **`updater.py` 문자열 `"block"` / `"ok"` 반환 버그 픽스 (Task 4.1)**:
   - [`minint/infra/updater.py:429, 445`](../../minint/infra/updater.py#L429)에서 문자열 `"block"`을 반환하여 `TestGateIsNeverAString`을 깨뜨리는 버그 $\rightarrow$ `Gate.BLOCK` / `Gate.OK` Enum으로 즉시 교정.
2. **`pot_coordinator.py`의 `_detect_missing` 논리 오류 픽스 (Task 5.1)**:
   - [`minint/control/pot_coordinator.py:228-230`](../../minint/control/pot_coordinator.py#L228)에서 `if node and not bundled_npm_ok(node):`로 되어 있어, **Node가 아예 없을 때(`node is None`) 누락 감지가 스킵되는 치명적 버그** $\rightarrow$ `if not node or not bundled_npm_ok(node):`로 교정.
3. **`updater.py`의 `_had_action` 눈대중 로그 검색 근절 (Task 4.2)**:
   - 콘솔 출력에서 `"downloading"` 문자열을 검색하던 땜질식 구현을 구조화된 `UpdateResult` 반환으로 교체.
4. **`_YTDLP_FALLBACK_VER = "2024.12.19"` 구버전 하드코딩 제거 (Task 7.1)**.

---

## 4. 권고되는 플랜 개정 및 실행 로드맵 (Actionable Remedies)

거대 신규 모듈 6개를 만드는 대신, **기존 인프라를 연결하고 정화하는 4단계 린(Lean) 리팩토링 플랜**으로 개정할 것을 강력히 권고합니다:

```mermaid
flowchart TD
    P1["Phase 1: Gate Enum & POT 논리 픽스<br/>(updater.py 'block' 제거, pot_coordinator 'not node' 픽스)"]
    P2["Phase 2: 경로 정규화 픽스<br/>(pot_server_service built_server_js normpath 적용)"]
    P3["Phase 3: 경량 디스크 실측 & SRP 분리<br/>(0바이트 헤더 검사, dl_config.json 내 deps 키 분리)"]
    P4["Phase 4: 기동 손상 복구 회로 연결<br/>(analyze_dep_fault 재사용, 1회 시도 상한 및 HUD 안내)"]

    P1 --> P2 --> P3 --> P4
```

### 권고 단계별 상세

| 단계 | 개정된 방향 (Lean & Safe) | 관련 파일 | 기대 효과 |
| :---: | :--- | :--- | :--- |
| **Phase 1** | **Gate 타입 불변식 & POT 결함 감지 즉시 픽스** | `minint/infra/updater.py`<br/>`minint/control/pot_coordinator.py` | `TestGateIsNeverAString` 즉시 해결, Node 부재 감지 정상화 (B0 1건 해소) |
| **Phase 2** | **경로 정규화 픽스** | `minint/infra/pot_server_service.py` | `TestBgutilHasOneLocation` (`server/build/main.js`) 즉시 해결 (B0 1건 해소) |
| **Phase 3** | **디스크 실측 경량화 & SRP 분리** | `minint/core/config.py`<br/>`minint/infra/provisioning/manifest.py` | subprocess 없이 파일크기/PE헤더로 0바이트 손상 실측, `dl_config.json`에서 deps 분리 |
| **Phase 4** | **기동 시 DAMAGE 락다운 해제 및 닫힌 루프 자가 치유** | `minint/ui/main_window.py`<br/>`minint/infra/dep_fault_signal.py` | `analyze_dep_fault` 재사용, 최대 1회 복구 시도 상한 적용으로 무한 루프 방지 |

---

## 5. 결론 및 다음 단계 조치 제안

현재의 `[v4.0.0][10]` 플랜은 **문제의식은 매우 탁월하나, 진단 오류와 기존 모듈 무시로 인해 과도하게 부풀려진 상태(Over-Engineered)**입니다.  

### 제안 조치

1. 본 감사 보고서의 내용을 바탕으로 [`tasks/active/[v4.0.0][10]dependency_self_healing_orchestration_plan.md`](../active/%5Bv4.0.0%5D%5B10%5Ddependency_self_healing_orchestration_plan.md)의 구조를 **불필요한 신규 모듈 6종을 제거하고 기존 인프라를 연결하는 실속형 4단계 플랜으로 전면 개정**.
2. 개정 완료 후 승인을 거쳐 구현 작업 착수.

---

## 6. 감사 검토 및 최종 아키텍처 의사결정 기록 (Audit Resolution)

> **검토 일자**: 2026-10-04  
> **검토 주체**: Lead Architecture Team & Core Maintainer  
> **조치 상태**: **RESOLVED — 개정판 PLAN-20261004-DEPS-01 반영 완료**

감사 보고서의 지적과 프로젝트의 근본적인 엔지니어링 철학("기존 누더기 패치를 땜질하지 않고 우아하고 실무적인 아키텍처로 재작성한다")을 대조하여 다음과 같이 최종 의사결정을 확정하였다:

### 1. 감사 권고에 대한 수용/기각 판정

| 감사 권고 항목 | 판정 | 최종 의사결정 및 근거 |
| :--- | :---: | :--- |
| **"기존 provisioning 모듈이 있으니 새 아키텍처를 만들지 말고 기존 코드를 살려 땜질하라"** | ❌ **기각 (REJECT)** | 기존 `executor.py`(35KB)와 `verdict.py`는 10여 차례의 ADR 패치가 뒤엉킨 기술 부채의 산실임. 이를 그대로 둔 채 if문 몇 개를 덧대는 것은 '땜질식 구현'의 반복임. 옥상옥 래퍼가 아니라 **기존 비대 레거시를 슬림한 단일 책임 모듈로 '흡수 대체(Consolidate & Replace)'하는 Clean Redesign**을 관철함. |
| **"Orchestrator 도입을 취소하라"** | ❌ **기각 (REJECT)** | 상위 조율자가 없었기 때문에 4곳 파편화(`main_window`, `updater`, `pot_coordinator`, `youtube_vod`)가 발생함. 단일 오케스트레이터 진입점은 타협 불가. |
| **"dl_config.json에 deps 키를 그대로 둬라"** | ❌ **기각 (REJECT)** | 사용자가 UI 설정을 초기화할 때 의존성 장부가 함께 증발하는 SRP 위반을 영구 방치할 수 없음. 사용자 설정(`dl_config.json`)과 의존성 장부(`deps_state.json`)의 **물리적 분리는 필수**. |
| **B0 실패 원인 오진 교정 (Windows 경로/슬래시)** | ✅ **전면 수용 (ACCEPT)** | `test_save_preserves_user_settings`와 `TestBgutilHasOneLocation`을 아키텍처 붕괴로 과대 해석했던 오류를 인정하고, Phase 1에서 핀포인트 픽스로 분리 해결. |
| **기동 시 무거운 subprocess probe 금지** | ✅ **전면 수용 (ACCEPT)** | 기동 지연(400~800ms) 방지를 위해 subprocess를 전면 배제하고, `os.path.getsize > 0` 및 PE 헤더(`b'MZ'`) 검사로 **0.1ms 이내 초경량 실측** 가드레일 확립. |
| **오프라인 무한 재수급 루프 방어선 구축** | ✅ **전면 수용 (ACCEPT)** | 네트워크 단절 시 무한 루프를 방지하기 위해 상태 머신에 `FAILED_LOCK` 터미널 상태를 도입하고, 기동당 **최대 1회 복구 시도 상한** 강제. |

이상의 결정을 반영하여 [`tasks/active/[v4.0.0][10]dependency_self_healing_orchestration_plan.md`](../active/%5Bv4.0.0%5D%5B10%5Ddependency_self_healing_orchestration_plan.md) 개정을 완료하였다.
