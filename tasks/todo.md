# TODO — baseline 이후 오염 정화 및 node heal 근본 해결

> **근거 보고서**
>
> - [`reports/20261010_POST_BASELINE_DEFECT_AUDIT_REPORT.md`](reports/20261010_POST_BASELINE_DEFECT_AUDIT_REPORT.md) (P0 6 · P1 7 · P2 5 · P3 3)
> - [`reports/20261010_LOGGING_EMISSION_CENSUS.md`](reports/20261010_LOGGING_EMISSION_CENSUS.md) (로그 발행 전수조사 — 단일 발행 위반·원인 은폐 실측)
> **기준선 커밋**: `54e7870` · **오염 커밋**: `0e64ed5` (제목 `test`)
> **작성 일자**: 2026-10-10
> **규격**: `/plan` 스킬 todo 규격 (Task + 수용 조건 + 검증 + 의존성 + 스코프 + 체크포인트)
> **완료 판정자**: 사용자

---

## 진행 순서 (의존성·시급성)

의존성 그래프 (`→` = 선행 조건, ✅ = 코드 완료):

```text
T1✅ → T2✅ ─┬→ T3 → T9 ──────────┐
             ├→ T4 → T14           │ (T4 manual이 T14의 전제)
             ├→ T22 → T23 → T24    │ (T24는 manual 1건 잔류)
             └→ T25                │ (독립 수행 가능)
T1✅ → T8 → T10                    │
T19✅ → T18 → T20 / T21 / T26      │
T5 → T6 (같은 파일, 순차. T5는 T22 manual 검증의 전제)
T16(코드완료·manual 잔류) → T17 (macOS 환경 필요)
독립: T7(잔여 1건) · T11 · T12 · T13(T7 이후) · T15 · T27
미정: Q5 (ffmpeg 버전 핀 — Task 28 후보)
```

시급성 판단 (무결성 > 관측성 > 게이트 > 정리 > 성능):

```text
[P0 무결성] T25 (해시 검증 전체 우회 — 보안) → T3 → T9 → T4 (→ T14)
[P1 관측성] T18 (T19✅가 전제 조건 충족) → T26 → T20 → T21
[P2 게이트] T5 → T6
[P3 정리·문서·잔류 manual] T8 → T10 · T11 · T12 · T13 · T15 · T16/T22/T23/T24 manual · T17
[P4 성능·미정] T27 · Q5
```

즉시 착수 가능 (선행 없음): **T25 · T27 · T11 · T12 · T15**

---

## Overview

`0e64ed5` 커밋으로 유입된 오염을 정화하면서, 사용자 실측 로그(2026-10-05 23:09:53)가 드러낸 **node heal 무한 루프의 근본 원인**을 해결한다.

**핵심 원칙: 되돌리기는 진단을 지울 뿐 근본 버그를 고치지 못한다.** 그래서 Phase 1(근본 해결)을 먼저, Phase 2(오염 정화)를 그 위에 체리픽 방식으로 쌓는다.

### 근본 버그 — 검증·배치·판정이 서로 다른 트리를 본다

Windows node zip은 루트에 `node.exe`·`node_modules/`를 갖지만 Unix tarball은 `bin/`·`lib/` 구조다. 이 차이를 처리하려던 과정에서 네 지점이 서로 다른 경로를 보게 되었다.

| 지점 | 기대 경로 | 역할 | 상태 |
| :--- | :--- | :--- | :--- |
| `_COMPONENT_INTEGRITY["node"]` | `lib/node_modules/npm/package.json` | 판정 | 기준 |
| `_promote_extracted_binaries` | `lib/node_modules/node_modules/...` | 배치 | **중첩 버그** |
| `node_exe()` 폴백 | 루트 `node.exe` | 실행 탐색 | 자기모순 |
| `verify_cmd=("node","--version")` | `installed_path`(디렉터리) | 검증 | 통과 오판 |

따라서 **검증은 통과하고 배치는 틀리며 판정은 실패**한다. heal이 "성공"을 보고하지만 다음 판정에서 실패 → 34MB × 3회 무한 루프.

### 추가 실측 (2026-10-06 02:40) — bgutil 2단계와 Task 2 게이트의 충돌

`%LOCALAPPDATA%\Minint\bgutil-ytdlp-pot-provider\server` 제거 후 기동 실측:

```text
INFRA executor  extracting bgutil (server) → ...\bgutil-ytdlp-pot-provider   ← 1단계(소스 배치)
INFRA executor  verification failed: integrity check failed (missing: server/build/main.js)
INFRA orchestrator  dependency repair failed
CTRL  startup_coord  update failed → check logs (F12)                         ← POT 단계 미도달
```

**문서 대조 결과** (코드는 증거, 문서는 선언 — `docs/` 정독):

| # | 문서 선언 | 위치 |
| :--- | :--- | :--- |
| F1 | bgutil은 2단계다. 1단계=소스 전개, 2단계=`ensure_node_server` → `npm ci + tsc`. "1단계만 성공하면 `success=True`인데 `main.js`가 없다"가 전제 | `deps_architecture.md` §3.3 |
| F2 | 2단계 연결은 호출자가 명시적으로 잇는다(`heal_matrix`·`youtube_vod`). executor 내부 연결은 문서에 없음 | 같은 §3.3 |
| F3 | 빌드 미완의 의미는 `WARN: build needed` + 게이트 **통과** (prewarm이 나중에 수행). S3 게이트 통과 | `deps_integrity_flow.md` §1·§5·§11 |
| F4 | 빌드를 수행하는 것은 prewarm, **무조건 기동**. 빌드 필요를 이유로 보류는 논리 모순(deadlock) | 가드레일 §3-44 |
| F5 | 빌드 소유권 = `POTProvisioner`(소스·npm ci·tsc + freshness). lifecycle = POTCoordinator, budget = Orchestrator | `ui_and_signal_map.md` §4.1, `event_bus_map.md` §2, `design_philosophy.md` §5.1/§7.4 |
| F6 | 산출물 검사의 위치는 **스폰 전**(`build_artifact_intact()`, 0.03ms) | ADR-020 |

**결론**: Task 2 게이트(`verify()` 내 `component_intact` 요구)는 단일 단계 컴포넌트(node/ffmpeg/ytdlp)에는 문서와 합치하나, 2단계인 bgutil(SERVER 타입)에는 1단계 완료 신호에 2단계 산출물을 요구해 F1·F3·F4와 충돌한다. WARN이어야 할 상태가 FAIL로 닫히고, 그 FAIL이 prewarm 도달을 막는다. 기준(빌드 산출물)이 아니라 **게이트의 적용 범위**가 잘못됐다. → Task 22로 정정. executor에 빌드 편입(B안)은 F5 + 불변식 7(heal 경로 단일) 위반이므로 기각.

---

## Architecture Decisions

| # | 결정 | 채택 | 근거 |
| :-- | :--- | :--- | :--- |
| AD-1 | **배포 형태는 여러 개여도 설치 후 모양은 하나로 정규화** | 채택 | 가드레일 §2 경로 계약 SSOT. Windows zip을 배치 시점에 Unix 레이아웃으로 변환하면 `node_exe()` 폴백 분기가 삭제되어 자기모순이 구조적으로 제거된다 |
| AD-2 | **verify는 배치 후 `component_intact()` 통과를 요구 — 단일 단계 컴포넌트에 한정** | 채택(범위 정정 2026-10-06) | heal이 성공을 보고했는데 판정이 실패하는 상태를 구조적으로 불가능하게 만든다 (ADR-006 단일 판정). 단 bgutil(SERVER·2단계)은 제외 — 1단계 완료 신호에 2단계 산출물을 요구하면 문서와 충돌한다 (F1·F3·F4). → AD-8 |
| AD-3 | **무한 재수급을 카운트로 숨기지 않는다** | 채택 | 상한은 설계 결함을 시야에서 지운다. 원인은 드러나야 고쳐진다 (원칙 4) |
| AD-4 | **되돌리지 않고 체리픽으로 정적** | 채택 | 문서 작업(CP949 복구)이 섞여 있어 되돌리면 진단과 함께 유효 작업이 사라진다 |
| AD-5 | **회귀 테스트는 실제 파일 시스템에서 heal 실행** | 채택 | 인형극 monkeypatch 테스트가 P0 결함을 통과시킨 전례(가드레일 §37) |
| AD-6 | **homebrew 미러 유지 — `cellar == :any` 가드 없음** | 채택 | 실측(2026-10-05) bottle은 `/opt/homebrew/Cellar` 절대경로이며 `:any`는 나오지 않는다. `components_registry.py:613-621`이 이미 정답(`DYLD_FALLBACK_LIBRARY_PATH` 주입 + 실행 검증)을 구현하고 주석도 "cellar 메타데이터로 스킵하지 않고 실측으로 판정"이라고 명시한다. 메타데이터 예측이 아니라 실행이 판정한다 (원칙 2·4) |
| AD-7 | **OS 분기는 폴백이 아니라 파이썬 내장 모듈로** | 채택 | `os.path`·`pathlib`·`platform.machine()`이 이미 답을 가진다 (원칙 2) |
| AD-8 | **bgutil 2단계 선언 준수 — 게이트는 위치를, 기준은 유지** | 채택 (2026-10-06) | `deps_architecture.md` §3.3이 1단계 success=True를 전제로 2단계를 호출자 연결로 선언했다. 빌드 산출물 기준은 유지하되 판정 위치는 문서대로(L0 WARN+통과→prewarm, 스폰 전 검사). executor 빌드 편입은 소유권 분리 위반으로 기각 |
| AD-9 | **Qt 신호는 로그를 배선하지 않는다 — 로깅은 rawlogbus 단일 파이프라인** | 채택 (2026-10-06) | Qt=결과·상태 전이, EventBus=도메인 사실 라우팅, rawlogbus=유일 로그 방출. 한 사실의 로그 방출은 1회 (`ui_and_signal_map.md` §4, `deps_architecture.md` §5, `LOGGING_POLICY.md` §5.2-1). `missing_detected` 이중 수렴(Qt 84행 + Bus)이 위반 사례 — Task 9에서 단일화 |
| AD-10 | **빌드 %는 완료된 단계 비율이다 — 시간 비율 아님** | 폐기 → AD-11 (2026-10-06) | 마일스톤 고정값(0/50/100)은 값 변화가 희박해 바로 near-가짜가 된다. 디스크 실측 연동이 가능하므로 폐기 |
| AD-11 | **빌드 진행률은 디스크 실측에 실시간 연동한다** | 폐기 → 펄스 바 (2026-10-06) | census로 %를 만들 수 있으나 코드량 대비 거짓 정밀도 논란 끝에, % 원천 자체가 없다는 결론. 수치 날조 대신 바운스 글리프 + 토큰 + 경과초 (전부 실측). 게이지는 마감 1회에만 |

---

## 작업 원칙 (사용자 지시, 2026-10-06)

이 원칙은 모든 Task에 적용되며, 리뷰 체크리스트의 1순위다.

| # | 원칙 | 적용 예시 |
| :-- | :--- | :--- |
| **1** | **`/simplify` 스킬로 오버엔지니어링 방지** | 예측용 가드·예비 분기·speculative 추상화 금지. 규칙이 필요하면 그 규칙이 실제로 필요했는지 먼저 실측한다 |
| **2** | **OS 분기는 폴백이 아니라 파이썬 내장 모듈로 우아하게** | `sys.platform` 문자열 비교 연쇄 대신 `pathlib`·`os.path`·`platform.machine()`이 이미 답을 가진다. 같은 사실을 두 곳에서 계산하지 않는다 |
| **3** | **단일 진실로 못박은 것은 폴백 제거** | `no_darwin`·`cellar == :any` 같은 예외 목록은 규칙이 파편화된証拠다. 규칙을 한 곳에 모으면 분기가 사라진다 |
| **4** | **조용히 넘어가는 것은 금지** — 인형극·예외처리·명백한 버그 은폐 금지 | 루프 한도 제한으로 무한 재수급을 감추지 않는다. try/except로 실패를 삼키지 않는다. 실패는 원인과 함께 드러난다 |

**원칙 4의 직접 적용 사례**

- ❌ heal 무한 재수급을 카운트 상한으로 차단 (Task 3에서 폐기) — 진짜 버그를 숨긴다
- ❌ `except Exception: continue` 로 404 미러 실패를 무음 (현재 `_fetch_latest`가 그러함) — F12에 남기는 것은 허용
- ❌ 인형극 monkeypatch 테스트로 heal "성공" 증명 (Task 4가 금지) — 가드레일 §37

**원칙 2의 직접 적용 사례**

- ✅ Task 1 — Windows/Unix 분기 대신 `_has_bin_node()`로 구조 판별 (완료)
- ❌ `if sys.platform == "win32"` 연쇄로 경로 3중 분기 (현재 `verifier.verify()` BINARY 분기)

---

## Task List

### Phase 1: 근본 해결 — node heal 무한 루프

- [x] Task 1: Windows node 배치 정규화 및 중첩 버그 제거
- [x] Task 2: verify를 `component_intact()` 통과 조건으로 강화
- [x] Task 3: heal 무한 재수급 — 카운트 상한 금지, 원인 노출로 대체 (상한 폐기, 실행 경로 로그)
- [ ] Task 4: heal E2E 회귀 테스트 (실제 파일 시스템)
- [ ] Task 22: bgutil 2단계 정합 — SERVER 타입 게이트 제외 + 허위 주석 정정 (AD-8)
- [ ] Task 23: 중복 수급 제거 — 소스 있으면 bridge 스킵 + ID 통일 (바 진동 해소, AD-8 후속)
- [ ] Task 24: 서버 빌드 progress bar — 펄스 바 (사용자 최종 설계)
- [ ] Task 25: sha256 전달 누락 복구 — 전 컴포넌트 해시 검증 우회 (07:14 실측)

#### Checkpoint: 근본 해결

- [x] heal이 성공을 보고하면 판정도 통과한다 (verify = 실행 + 무결성) — 단일 단계 컴포넌트에 한정 (AD-8)
- [x] executor·verifier·manifest가 동일한 경로를 본다
- [ ] bgutil 1단계 성공 → WARN → prewarm 빌드 → READY (Task 22)
- [ ] 동일 소스 2회 다운로드 없음 + 바 단조 증가 (Task 23)
- [x] Task 4 E2E로 최종 검증 (darwin 크로스플랫폼 픽스처 수정 — manifest ④ + verifier 후보 확장자 불문. 전체 1221 passed)

### Phase 2: 오염 정화 — cherry-pick

- [ ] Task 5: prewarm 무조건 호출 복원
- [ ] Task 6: heal 중 `report_upgrade` 호출 제거
- [x] Task 7: 작업 트리 정리 — 실패 테스트 2파일 되돌리기
- [ ] Task 8: 죽은 코드·분기 정리
- [ ] Task 9: 표기 정정 (`below requirement` 거짓 메시지, WARN 중복 발행)
- [ ] Task 10: 설계 문서 정합성 복구 (`design_philosophy.md` §10.1)
- [ ] Task 11: 무관 파일 분리 (`.github/agents/Himari.agent.md`)

#### Checkpoint: 오염 정화

- [ ] `ruff check` 0건 (현재 ✅)
- [x] 신규 테스트 실패 0건 (baseline 5건은 변경 전 동일 실측)
- [ ] 커밋 메시지 규칙 준수

### Phase 3: 로그 증거 보전 — 단일 발행 회복

> 근거: [`reports/20261010_LOGGING_EMISSION_CENSUS.md`](reports/20261010_LOGGING_EMISSION_CENSUS.md)

- [ ] Task 18: verify 실패 3중 발행 해제 — `detail`로 단일화
- [x] Task 19: `_RULES` 판정표 교정 — 중복·순서·누락 (`integrity` 오분류)
- [ ] Task 20: 게이지 문자열 부착 제거 — 필드로 실어라
- [ ] Task 21: 모든 기동 기록 — F12 전수 기록
- [ ] Task 26: 자식 출력 이중 발행 제거 — `log_f12_cli` + `log_full_func` (07:14 실측)

#### Checkpoint: 로그 증거 보전

- [ ] 한 사건 = `raw()` 1회
- [ ] TUI 문구와 F12 원문이 같은 사실을 말한다
- [ ] 판정 불가 시 "판정 불가"로 보인다
- [ ] 모든 기동이 F12에 기록된다

### Phase 4: 문서·정합성

- [ ] Task 12: ADR-029 정식 문서화
- [ ] Task 13: `first_run` 판정 단일화
- [ ] Task 14: plan 문서 상태 실측 정정
- [ ] Task 15: sham test 정리
- [x] Task 16: 죽은 개인 계정 미러 제거 (homebrew 유지 — AD-6)
- [ ] Task 17: 신규 경로의 macOS DYLD 주입 확인

#### Checkpoint: Complete

- [ ] 전체 스위트 기준선 충족
- [ ] 문서–코드 정합성 확보

### Phase 5: 파이프라인 성능·핀

- [ ] Task 27: 다운로드–압축 배리어 병렬화 — 완료順 extract (07:14 실측, 12초 대기)
- [x] Task 28: ffmpeg 다이제스트 핀 — `checksums.sha256` 인식 + record 대조 (Q5 확정)

#### Checkpoint: 성능

- [x] 첫 실행 시간 단축 (darwin M0 실측 — 소형 파일 배리어 대기 소멸)
- [x] 정확성 계약 불변 (슬롯·마감·실패 격리 — overlap 테스트 고정)

---

## Task Details

### Phase 1: 근본 해결

#### Task 1: Windows node 배치 정규화 및 중첩 버그 제거

**Description:** `executor._promote_extracted_binaries()`의 Windows 분기가 `copytree` 목적지를 잘못 지정해 npm이 한 단계 깊게 배치된다. Unix 레이아웃으로 정규화하고, 헬퍼 2개(`_has_bin_node`·`_normalize_windows_node`)로 분리했다.

**Acceptance criteria:**

- [x] Windows zip 배치 후 `lib/node_modules/npm/package.json`이 정확한 깊이로 존재
- [x] 배치 결과가 `_COMPONENT_INTEGRITY["node"]` 요구 경로와 일치
- [ ] `node_exe()`의 Windows 루트 폴백 제거 — **Task 8로 이관** (테스트 픽스처 확인 필요, Q3)
- [x] Unix 경로 동작이 **변경되지 않음** (회귀 없음)
- [x] 배치 중계 코드 30줄 → 3줄로 축약 (Windows/Unix 분기 제거)

**Verification:**

- [x] Tests pass: `uv run pytest tests/test_health_auditor.py tests/test_dependency_verdict_ssot.py tests/test_pot_coordinator_heal_ytdlp_bgutil.py tests/test_deps_self_healing_e2e.py -q` → `31 passed` + `112 passed`
- [x] Build: `uv run ruff check` → `All checks passed!`
- [ ] Manual check: 실제 `%LOCALAPPDATA%\Minint\node\lib\node_modules\npm\package.json` 존재 확인 — **Task 4에서 E2E로 대체**

**Dependencies:** None
**Files likely touched:**

- `minint/infra/provisioning/executor.py` ✅
- `minint/infra/node_provider_service.py` (Task 8로 이관)
**Estimated scope:** Medium (2 files)

**완료 시 발견한 사실**: `test_ytdlp_binary_only.py` 2건(`test_node_and_npm_agree_on_directory`, `test_ffmpeg_exe_reads_the_same_root_as_provisioning`)은 **변경 전에도 실패하는 사전 존재 실패**다(`git stash`로 실측 확인). 픽스처가 Windows를 모방해 확장자 없는 `bin/node`를 만들기 때문이다. `0e64ed5`의 Windows 폴백이 이를 우발 통과시켰던 것으로 보인다 — 폴백 제거(Task 8) 시 이 테스트의 픽스처 정정도 함께 필요하다.

---

#### Task 2: verify를 `component_intact()` 통과 조건으로 강화

**Description:** 현재 검증은 `binary_path.is_file()`과 실행 성공만 본다. 배치 직후 `component_intact()`를 통과하지 않으면 heal 성공으로 보고하지 못하게 해, "검증 통과 / 배치 오류 / 판정 실패"의 삼중 어긋남을 제거한다.

**Acceptance criteria:**

- [x] 배치 후 `component_intact(name, root)`가 False면 verify 실패로 보고
- [x] 성공 로그(`provision complete`)는 판정 통과 시에만 출력
- [x] 실패 시 F12에 **판정 실패 근거**(`missing_members()` 결과)가 남음

**구현** (`minint/infra/provisioning/verifier.py`)

- `verify()`가 `_verify_by_type()` 결과를 받아 **무결성 게이트**를 통과시킨다. 실행 성공 + `component_intact()` 통과가 **둘 다** 있어야 성공.
- 판정에 넘기는 경로는 `result.installed_path` — **실제로 실행한 파일**. `installed_path`(디렉터리)를 그대로 넘기면 `_deploy_root`가 루트를 못 찾는다.
- 근거는 `missing_members()` — 판정과 같은 표를 쓴다(어긋나지 않게).
- 회귀 테스트: `tests/test_verify_integrity_contract.py` (3 passed)

**RED 실측**: 변경 전 `npm` 결손 상태에서 `verify()`가 **통과**했다(`error=None`). 이게 heal 루프의 직접 원인이다.

**문서 대조 정정 (2026-10-06)**: 위 게이트는 node(단일 단계)에는 문서와 합치하나, bgutil(SERVER·2단계)에는 과적용이다. `server/` 제거 실측(2026-10-06 02:40)에서 1단계(소스 배치) 성공 후 게이트가 `server/build/main.js` 부재로 FAIL → `repair failed` → `update failed` → POT(prewarm) 미도달. 문서 선언: 1단계 success=True가 전제(`deps_architecture.md` §3.3), 빌드 미완은 WARN+통과(`deps_integrity_flow.md` §11 S3), 빌드는 prewarm이 무조건 수행(가드레일 §3-44). 정정은 Task 22가 담당한다. 본 Task의 완료 기록(node 계약)은 유지한다.

**원칙 2 적용**: `spec.name + (".exe" if sys.platform == "win32")` → `os_platform.exe_suffix()`로 교체. 지역 `import os`와 raw `subprocess.run(["xattr", ...])`도 `strip_macos_quarantine()`로 통일 — 같은 사실(확장자·quarantine·창 억제)을 3곳이 각자 계산하고 있었다.

**Verification:**

- [x] Tests pass: `uv run pytest tests/test_verify_integrity_contract.py tests/test_deps_windows_loop.py tests/test_pot_coordinator_heal_ytdlp_bgutil.py tests/test_health_auditor.py -q` → 57 passed
- [x] `uv run ruff check minint tests` → All checks passed
- [ ] Manual check: npm 결손 상태에서 heal 시 `provision complete`가 나오지 않음

**전체 회귀**: 5 failed / 1175 passed — **전부 baseline 실패**(변경 전 동일 5건 실측 확인). `test_ytdlp_binary_only` 2건은 Windows를 모방하면서 확장자 없는 `bin/node`를 만든 픽스처 문제, `test_ytdlp_provisioning` 1건은 POSIX 경로를 Windows에서 비교, 나머지 2건은 기존 계약 불일치.

**Dependencies:** Task 1 ✅
**Files likely touched:**

- `minint/infra/provisioning/executor.py` ✅
- `minint/infra/provisioning/verifier.py` ✅
- `tests/test_verify_integrity_contract.py` ✅ (신규)
**Estimated scope:** Medium (2 files) → 실제 3 files

---

#### Task 3: 무한 재수급 — 카운트 상한 금지, 원인 노출로 대체

**Description:** heal 무한 루프를 인위적 카운트로 가리는 대신 **원인이 드러나도록** 고친다. 네트워크 오류는 기존 다운로드 재시도 로직이 이미 처리하므로 상한을 둘 이유가 없다. 그 외 무한 재수급은 설계 결함의 신호이므로 감추면 안 된다.

**Acceptance criteria:**

- [x] heal 시도 카운트 상한 **도입하지 않음** (진단 은폐 금지)
- [x] `executor.py:664`의 하드코딩 로그 문자열 제거 — 실제 실행한 경로 출력
- [x] node `sha256: UNVERIFIED` 원인 규명 (SHASUMS256.txt를 이미 받는데 쓰지 않음) — Task 25에서 규명·수정 (원인은 planner가 아니라 executor 누락)
- [x] heal 반복 시 F12에 시도 순서·근거가 남음 (다운로드 `attempt x/y` + 미러 예외 + 빈 결과 스킵 근거 — `test_planner_mirror_skip_log.py` 고정)

**구현 (부분)**: `executor.py:661-673` — `log_f12_cli`가 `v_res.installed_path`(**실제로 실행한 파일**)를 출력한다. 종전에는 `installed_path`(디렉터리)를 실행 경로처럼 적어 `$ ...\Minint\node --version`처럼 잘못 보였다(실측). Task 2의 무결성 게이트와 같은 값을 쓴다 — 경로가 2곳에서 갈리지 않는다(원칙 2·3).

**남은 것**: ~~`sha256: UNVERIFIED`는 `planner.py`가 `SHASUMS256.txt`를 받아도 `expected_sha256`에 연결하지 않아 발생한다~~ — 정정 (Task 25): planner는 해시를 반환했고(`planner.py:336,503`), **executor가 `DownloadTask` 생성 시 버렸다**(`executor.py:585-596`). 1줄 전달로 수정됨. 손상 캐시는 공식 URL에서 재획득·검증해야 하고, 원인을 가리는 상한은 넣지 않는다.

**Verification:**

- [x] Tests pass: `uv run pytest tests/test_verify_integrity_contract.py -q` → 3 passed
- [x] Manual check: 로그에 `provision complete`와 함께 실제 실행 경로가 출력됨 (07:14 로그: `$ …\yt-dlp --version` + `verified ytdlp binary` 줄 확인)

**Dependencies:** Task 2 ✅
**Files likely touched:**

- `minint/infra/provisioning/executor.py`
- `minint/infra/provisioning/planner.py`
**Estimated scope:** Medium (2 files)

**사용자 판단 반영**: "무한수급 버그를 인위적으로 카운트해서 막으면 안됨 — 그런 오류를 찾아내기 위해서라도". 카운트 상한은 설계를 시야에서 지우는 도구가 되므로 채택하지 않는다.

---

#### Task 4: heal E2E 회귀 테스트 (실제 파일 시스템)

**Description:** 현재 heal 테스트는 `provision_component_sync`를 monkeypatch로 대체해 **실제 배치 경로를 한 번도 검증하지 않았다**. 이 P0 결함을 통과시킨 원인이다. 임시 디렉터리에 가짜 Windows zip을 놓고 heal을 실제로 돌려 판정 통과를 확인한다.

**Acceptance criteria:**

- [x] 임시 디렉터리에 Windows 구조(단일 최상위 디렉터리 아래 `node.exe` + `node_modules/`) 픽스처 생성
- [x] heal을 **실제 실행**하여 정규화 배치가 이루어짐을 검증 (`Executor.provision` 실실행 — file:// URL이라 downloader도 무패치)
- [x] 배치 후 `component_intact("node", root)`가 True임을 단언 (P0 핵심)
- [x] `provision_component_sync`를 monkeypatch로 대체하지 않음 (가드레일 §37) — 패치 0건
- [x] 네트워크 의존 없음 — 로컬 픽스처만 사용 (file:// urllib 실제 경로)

**정직한 한계**: 픽스처 node.exe는 임의 바이트라 실행 검증은 실패한다 (OS 스폰 거부 근거까지 단언). 진짜 node.exe를 심지 않는 한 전체 성공 단언은 sham이므로, 단계별 실측(배치 산출물·판정 일치·실행 시도 근거)을 단언한다.

**Verification:**

- [x] Tests pass: `uv run pytest tests/test_node_provision_e2e.py -q` → 1 passed (신규)
- [x] Manual check: 테스트가 실제 배치 결과물에 단언함 (소스 문자열 grep 아님 — 파일 존재·판정·에러 근거 단언)
- [x] darwin 크로스플랫폼 회귀 수정 (Task 4 커밋 이후 darwin에서 실패 — Windows 픽스처 `node.exe`를 posix 검사가 못 찾음. manifest ④ + verifier 후보 확장자 불문으로 수정, 판정·진단 같은 표 유지)

**Dependencies:** Task 1, Task 2
**Files likely touched:**

- `tests/test_node_provision_e2e.py` (신규)
**Estimated scope:** Small (1 files)

---

#### Task 22: bgutil 2단계 정합 — SERVER 타입 게이트 제외 (AD-8)

**Description:** Task 2 게이트가 bgutil(SERVER 타입)의 1단계 완료 신호에 2단계 산출물(`server/build/main.js`)을 요구해 문서와 충돌한다. 실측(2026-10-06 02:40): 소스 배치 성공 → 게이트 FAIL → `repair failed` → `update failed` → prewarm 미도달. 문서 선언은 1단계 success=True 전제(`deps_architecture.md` §3.3), 빌드 미완 WARN+통과(`deps_integrity_flow.md` §11 S3), 빌드는 prewarm 무조건 수행(가드레일 §3-44), 빌드 소유권은 `POTProvisioner`(소유권 3문서). 게이트에서 SERVER 타입을 제외하고, 빌드 판정은 문서상 위치(L0 WARN, `needs_build`, 스폰 전 검사)에 남긴다. executor 빌드 편입은 기각(불변식 7 + 소유권 분리).

**Acceptance criteria:**

- [x] `Verifier.verify()`의 무결성 게이트가 SERVER 타입을 적용 제외 (단일 단계: PYTHON_PKG·BINARY만 게이트)
- [x] bgutil 소스 배치 성공 시 `provision complete` + 빌드 미완은 `WARN: build needed`로 보고 (FAIL 아님) — 앱 기동 실측으로 확인
- [x] `pot_coordinator.py:291` "bridge로 빌드" 허위 주석 정정 (소스만 수급, 빌드는 prewarm — 문서 §3.3·§7.4 인용)
- [x] `_COMPONENT_INTEGRITY["bgutil"]` 빌드 산출물 기준 **유지** (L0 판정·진단용 — P3-15a, ADR-020, 신규 테스트가 분리 고정)
- [x] executor에 `npm ci`/`tsc` 호출 **없음** (소유권 분리 — grep으로 확인, 호출 0건)

**Verification:**

- [x] Tests pass: 기존 계약 유지 — `uv run pytest tests/test_verify_integrity_contract.py tests/test_dependency_verdict_ssot.py tests/test_pot_coordinator_heal_ytdlp_bgutil.py tests/test_deps_missing_scenarios.py -q` → 54 passed (2026-10-06)
- [x] 신규 회귀: SERVER 타입 소스 배치 성공 상태에서 `verify()`가 성공함을 단언하는 테스트 1건 (`test_verify_server_type_passes_on_source_layout_without_build`, 실제 디렉터리 레이아웃)
- [x] Manual check: `server/` 제거 후 기동 → `WARN build needed` → POT prewarm 빌드 → READY (F12에 POT 단계 등장. darwin M1 11:24:19 기동 → `build needed` → 소스 1회 수급 → npm ci 2s + tsc → `build complete` → READY 재확인)
- [x] `uv run ruff check` → All checks passed

**Dependencies:** Task 2 ✅ (게이트 구현), Task 5 (prewarm 무조건 호출 — 빌드 수행 경로)
**Files likely touched:**

- `minint/infra/provisioning/verifier.py`
- `minint/control/pot_coordinator.py` (주석 1줄)
- `tests/test_verify_integrity_contract.py` (SERVER 케이스 1건 추가)
**Estimated scope:** Small (3 files)

---

#### Task 23: 중복 수급 제거 — 소스 있으면 bridge 스킵 + ID 통일 (AD-8 후속)

**Description:** updater가 소스를 커밋한 직후 heal이 같은 소스를 재다운로드한다 (실측 2026-10-06 03:44:47→48, 1초 간격 동일 bgutil 0.1MB 2회). 사슬: `planner._needs_provision`(363행) → `_is_intact` → `built_server_js()` 기준 → 빌드 없음 → 재수급 큐잉. 문서 긴장: 빌드 미완은 WARN + prewarm 위임(F3)인데 planner는 소스 재수급을 큐잉한다. 부수 증상 2건이 여기서 파생된다:

- 바 100→0 진동: 두 실행이 동일 `component_id`(`deps_bgutil`)를 순차 사용하고 2차 실행 선두 QUEUE 0%가 슬롯을 리셋 (`executor.provision` 선두 초기화 + `log_console._update_progress_line`). 사이클 1회화로 구조적 해소.
- `OK BGUT bgutil repaired` 별도 줄 (§2.5 n+2 위반): executor는 `deps_X`, coordinator는 bare 이름(`bgutil`)이라 finalize가 빗나가고 100% 슬롯이 고아로 남는다.

**Acceptance criteria:**

- [x] `_detect_missing`가 소스 결손/빌드-only 결손 구분 — `server/package.json` 있으면 `missing`에 bgutil 미포함 (빌드는 prewarm 위임, F3)
- [x] 소스 없을 때만 bridge 수급 (기존 동작 유지 — 기존 탐지 테스트 3건은 소스 부재 패치로 의도 보존)
- [x] executor ↔ coordinator `component_id` 통일 — bridge 경유 3종(node/ytdlp/bgutil)→`deps_X`. ffmpeg는 bare 유지 (구 ensure 경로 bare 슬롯 공유 — Task 17에서 정리, 코드에 예외 명시)
- [x] 동일 기동에서 동일 소스 2회 다운로드 없음 (F12 planner→executor bgutil 사이클 1회) — 04:11 실측 확인 (단일 사이클)
- [x] 바 100→0 리셋 없음 (단일 사이클, 단조 증가) — 04:11 실측 TUI 확인 (WARN 중복도 함께 해소)

**Verification:**

- [x] Tests pass: 기존 5파일 계약 — `uv run pytest tests/test_verify_integrity_contract.py tests/test_dependency_verdict_ssot.py tests/test_pot_coordinator_heal_ytdlp_bgutil.py tests/test_deps_missing_scenarios.py tests/test_coordinator.py -q` → 93 passed (2026-10-06)
- [x] 전체 스위트: 1191 passed + 5 failed — 5건 전부 베이스라인 사전 실패(Windows 경로 구분자, 스태시 상태 동일 재현 확인, Task 23 무관)
- [x] 신규 회귀: `test_detect_missing_skips_bridge_when_source_present_without_build` (실제 디렉터리 레이아웃 + bridge 미호출 단언)
- [x] Manual check: `server/` 제거 기동 → bgutil 다운로드 1회 → WARN 중복 없음 → prewarm 빌드 → READY, 바 단조 증가 (04:11 실측. darwin M1에서 `downloaded bgutil` 기동당 1회 재확인. TUI 바 육안은 offscreen 한계로 미확인 — 단일 사이클이 구조적 보장)
- [x] `uv run ruff check` → All checks passed (+ `git diff --check` clean)

**latest 정책 적용 (2026-10-06, 사용자 확정)**: `server staged — lazy standby`는 TUI에 내지 않고 F12/파일 전용으로 한다. "준비됐다"는 READY 한 줄이 말한다. `pot_coordinator.py` prewarm staged 방출의 `force_tui=True` 제거 (신호 자체는 유지 — 무음 실패 방지). 다음 기동 TUI에서 POT staged 줄 부재 확인 필요.

**Dependencies:** Task 22 ✅ (게이트 제외 — 1단계 성공 전제), Task 9 (WARN 단일화와 동시 확인)
**Files likely touched:**

- `minint/control/pot_coordinator.py` (`_detect_missing` 구분)
- `minint/infra/provisioning/executor.py` 또는 coordinator (ID 통일 — 구현 시 확정)
- `tests/test_pot_coordinator_heal_ytdlp_bgutil.py` (신규 케이스)
**Estimated scope:** Small (3 files)

**남기는 경미 사항** (정직하게 — 이번 범위 밖): zipball `Content-Length: 0` 구간의 `pct=0` 틱은 단일 사이클에서도 0% 정체로 보인다. 바 리셋(100→0)과는 다른 현상이며, `total=0` 표시 정책은 별도 과제.
**관찰 기록** (재발 방지): F12 창 1줄 표시는 `log_mirror.py:167-172` 스냅샷 치환 때문 — 중복 확인은 파일 로그(`logs/minint_*.log` 전량)로. F12 창 내용만으로 "발행 1회" 단정 금지.

---

#### Task 24: 서버 빌드 progress bar — 펄스 바 (사용자 최종 설계, d1c43fb)

**최종 설계**: `_PulseBarUpdater` 스레드 (0.1초, 단일 슬롯 `deps_bgutil_build`)가 바운스 글리프 + 페이즈 토큰 + 경과초를 갱신한다. `pct/bar_frac=None`이라 렌더러 자동 게이지가 붙지 않는다. `set_phase()`로 npm→tsc 전환 + 타이머 리셋. 마감 1회만 `build complete` 풀게이지 확정. census/스레드 기계·출력라인 배선안은 전부 폐기.

**판정 근거 (`event_bus_map.md` §7)**: msg는 상태 토큰만 ("수치를 msg에 박아넣으면 소비자가 표기로 추측" 금지). 날조 %보다 수치 없는 정직한 행 + 마감 게이지가 철학에 맞는다.

**Acceptance criteria:**

- [x] `_PulseBarUpdater` — 바운스 바 + 페이즈 토큰 + 경과초, 단일 슬롯, 0.1초, daemon, `stop()` join 회수
- [x] `set_phase()` 전환 시 토큰 교체 + 타이머 리셋 + 즉시 틱
- [x] 마감에 pct/bar 탑재 (`build complete` 100% 1회 확정 — D3)
- [x] `proc_registry` 전달 유지 (좀비 회귀 방지 — R3)
- [x] npm-cli.js 우선 해석 유지 (NPM_MISSING 회귀 방지 — R1)
- [x] ruff clean (I001/F401/SIM115)
- [x] Manual check: 실측에서 펄스 바 동작 + `build complete` 마감 확인 (darwin M1: npm→tsc 페이즈 전이 + `build complete` 마감 1회 확인. 바운스 글리프 TUI 육안은 offscreen 한계로 미확인)

**Verification:**

- [x] Tests pass: 펄스 계약 2건 (날조 수치 없음·페이즈 전환/타이머 리셋) + 스트리밍 격리 1건 + 소켓 락 마이그레이션 3건 (d49cd6d)
- [x] `uv run ruff check` clean
- [x] Manual check: 위 TUI 실측

**확인된 계약 (2026-10-06)**: `DEPS FETCH BGUT ... extracting...` = `deps_bgutil` 슬롯 (executor가 `deps_{component}` 발행). downloader에 캐시/스킵 분기 없음 — 슬롯이 뜨면 그 실행에서 HTTP GET 실사용 (F12 `downloaded (0.1 MB)`가 바이트 증명). 다운로드 바 4개(모듈별·수급 때마다) + 빌드 바 1개(로컬) = 첫 실행 5개 바가 정책.

**Dependencies:** Task 23 ✅ (슬롯 ID 통일 — 마감이 같은 슬롯에서 성립)
**Files likely touched:**

- `minint/infra/pot_server_service.py` (펄스 바 + npm 해석 + registry 전달)
- `tests/test_pot_server_timeout.py` (펄스 계약)
**Estimated scope:** Small (2 files)

**리팩토링 fallout 및 수정 (2026-10-06)**:

| # | 증상 | 근본원인 | 수정 |
| --- | --- | --- | --- |
| R1 | 첫 빌드 `NPM_MISSING`으로 prewarm 실패 | 구 `_resolve_npm_command`의 npm-cli.js 우선 탐색 삭제. `npm_exe()`가 찾는 `bin/npm.cmd`는 정규화 배치에 없음(bin/에 node.exe만) — 실기계 확인. `lib/.../npm-cli.js`는 존재 | `_npm_command()` 복원 (직접 경로 2곳 + `npm_exe` 폴백, walk 없음). node 부재는 `NODE_MISSING`으로 분리 (오분류 방지). 실기계 `[node.exe, npm-cli.js]` 해석 증명 |
| R2 | 테스트 무한행 (백그라운드 pytest CPU 547초) | `timeout=0`이 falsy → deadline None → readline 루프 무한. 구 코드는 0을 communicate에 그대로 넘겨 즉시 타임아웃 | `is not None` 판정으로 복원. 스피너 PID 특정 후 종료 |
| R3 | `proc_registry` 전달 끊김 | `ensure_node_server`의 `del` — `request_interruption`이 npm/tsc 자식을 못 죽임 (좀비 회귀, §7.3/Followup-2) | 전달 복원 (3곳). `_run_and_stream_log`의 append/remove는 유지돼 있었음 |

**실측 결함 및 설계 변천 (2026-10-06 로그)**:

| # | 증상 | 근본원인 | 귀결 |
| --- | --- | --- | --- |
| D1 | npm 중 bar 100% 정체 | 1차 의존성 분모 조기 포화 | lock 전체 수로 교체 시도 → 폐기 (아래 최종안으로) |
| D2 | tsc 시작 100%→0% 리셋 | phase별 분모가 달라 슬롯 공유 시 리셋 | 합집합 시도 → 폐기 (아래 최종안으로) |
| D3 | 마감줄 msg만 잔존 | OK 마감이 pct/bar 없이 발행 | 마감에 `pct=100`/`bar_frac=1.0` 탑재 — **유지** |
| D4 | 98% 시작 → 85% 하락 | stale 트리 presence 계상 | mtime 게이트 시도 → 폐기 (아래 최종안으로) |
| D5 | 한 bar가 두 phase 감시 | 슬롯·분모 공유 | phase 분리 시도 → 폐기 (아래 최종안으로) |
| 최종 | — | % 원천 자체가 없음 (npm/tsc 출력에 진행률 없음) | **펄스 바**: 수치 날조 대신 바운스 글리프 + 토큰 + 경과초 (전부 실측). 게이지는 마감 1회에만 |

---

#### Checkpoint: 근본 해결

- [x] heal 1회로 판정 통과 (34MB 1회만 다운로드) — verify = 실행 + 무결성
- [x] executor·verifier·manifest가 동일한 경로를 본다
- [x] Task 4 E2E로 최종 검증 (darwin 크로스플랫폼 픽스처 수정 — manifest ④ + verifier 후보 확장자 불문. 전체 1221 passed)

#### Task 25: sha256 전달 누락 복구 — 전 컴포넌트 해시 검증 우회

**Description:** 실측(2026-10-06 07:14): planner가 `SHASUMS256.txt`를 GET해 해시를 반환했으나 downloader는 `[node] UNVERIFIED`. 원인은 planner 정규식이 아니라 **executor가 `DownloadTask` 생성 시 `plan.expected_sha256`을 전달하지 않음** (`executor.py:585-596` vs `downloader.py:25,143`). `hasher=None` → 검증 전체 스킵. node뿐 아니라 ytdlp/ffmpeg 포함 **전 컴포넌트 해시 검증이 비활성화** 상태다.

**Acceptance criteria:**

- [x] `DownloadTask`에 `expected_sha256=plan.expected_sha256` 전달
- [x] 해시 보유 시 mismatch가 다운로드 실패로 닫힘 (단언 테스트)
- [x] 해시 부재(bgutil 등)는 UNVERIFIED 명시 유지 — 조용한 통과 금지 (현행 유지, 전달 테스트의 `None` 케이스로 고정)

**Verification:**

- [x] Tests pass: 전달 계약 1건 + mismatch 실패 1건 (`test_downloader_sha256_plumbing.py`, 2 passed)
- [x] `uv run ruff check` clean

**Dependencies:** Task 2 (verify 게이트)
**Files likely touched:**

- `minint/infra/provisioning/executor.py` (1줄)
- `tests/test_downloader_sha256_plumbing.py` (신규)
**Estimated scope:** Small (2 files)

---

### Phase 2: 오염 정화 (cherry-pick)

#### Task 5: prewarm 무조건 호출 복원

**Description:** `main_window._on_update_check_done()`의 `else` 분기 안에 갇힌 prewarm 호출을 분기 밖으로 복원한다. `0e64ed5`가 정정 주석과 함께 삭제한 것이 원인이었다.

**Acceptance criteria:**

- [x] `ensure_ready("prewarm")`가 deps 판정과 무관하게 호출됨 (성공 경로 전부: deps-ok 직접 + 수급/수리 완료 후 `upgrade_done` 경유. 수급·수리 실패 시 미호출은 정상 — 빌드할 런타임이 없음)
- [x] `not self._pot_prewarm_started` 가드는 유지 (중복 실행 방지 — `upgrade_done`에도 동일 가드 추가, flag 계약 통일)
- [x] deps 실패 경로에서도 repair 후 prewarm에 도달함 (repair 성공 시 `upgrade_done(ok)` → prewarm)

**Verification:**

- [x] Tests pass: `uv run pytest tests/test_mainwindow_prewarm_guard.py -q` → 3 passed (재호출 금지·1회 기동·heal 무보고)
- [x] Manual check: deps 손상 상태에서 repair 성공 → prewarm 실행 → READY 개방 (darwin M2 실측 11:25:52 `deps fail: node` → repair → prewarm staged → READY. 격리 HOME offscreen 기동)

**Dependencies:** Phase 1 완료
**Files likely touched:**

- `minint/ui/main_window.py`
**Estimated scope:** Small (1 files)

---

#### Task 6: heal 중 `report_upgrade` 호출 제거

**Description:** deps 실패 분기가 `return`한 뒤 도달하는 `report_upgrade(not _deps_failed, "")`는 항상 `True`가 되어 heal 중 `set_deps(True)` + `deps_error_msg=""`를 수행한다. heal 경로에서 이 호출을 제거해 판정 초기화를 막는다.

**Acceptance criteria:**

**감사 결과 (2026-10-06)**: 결함 서술은 구 코드 모양이다. 현 코드는 heal 분기(첫 실행·deps 실패)가 `return`으로 끝나 `report_upgrade`에 도달하지 않는다 — 결함 자체가 부재하므로 코드 수정 없이 회귀 테스트로 고정한다. 두 번째 deps 실패 분기(1313)는 첫 분기에서 이미 return되므로 도달 불가 dead code — Task 8로 이관.

- [x] heal 경로에서 `report_upgrade`이 호출되지 않음 (조기 return 구조 + 회귀 테스트 고정)
- [x] heal 중 `deps_error_msg`가 초기화되지 않음 (초기화 지점(`_on_upgrade_done`·`report_upgrade`)에 도달 불가)
- [x] `_on_upgrade_done`의 판정은 그대로 유지 (미변경)

**Verification:**

- [x] Tests pass: `uv run pytest tests/test_mainwindow_prewarm_guard.py::test_heal_path_does_not_report_upgrade -q`
- [x] Manual check: heal 진행 중 `deps_error_msg` 유지 확인 (M2 로그: `deps fail: node` 후 repair 완료까지 deps-ok 라인 없음 — 조기 return 구조 + 회귀 테스트로 고정됨을 실측으로 확인)

**Dependencies:** Task 5
**Files likely touched:**

- `minint/ui/main_window.py`
**Estimated scope:** Small (1 files)

---

#### Task 7: 작업 트리 정리 — 실패 테스트 되돌리기

**Description:** 미커밋 상태의 `test_v38_contracts.py`·`test_ytdlp_provisioning.py` 변경은 `import os` 누락으로 ruff F821을 발생시키고 Windows 실패를 새로 만든다. 원상 복구한다. 별도로 `0e64ed5`가 `test_archive_extraction_safety.py`에 추가한 `sys.platform` 분기도 `import sys` 누락 상태로 남아 있다.

**Acceptance criteria:**

- [x] `uv run ruff check` 0건
- [x] `test_v38_contracts.py`·`test_ytdlp_provisioning.py`이 `git diff`에 나타나지 않음
- [x] `import os` 누락이 제거됨
- [x] `test_archive_extraction_safety.py`의 `import sys` 누락이 보충됨
- [ ] **잔여**: Windows 한정 실패 2건은 사전 존재 문제로 별도 과제 분리 (P3-1)

**Verification:**

- [x] Tests pass: `uv run ruff check` → `All checks passed!`
- [x] Manual check: `git status --short`에 두 테스트 파일 미표시
- [ ] Tests pass: `uv run pytest tests/test_archive_extraction_safety.py -q` (skipif 추가로 tar.xz skip 정상)

**Dependencies:** None (독립)
**Files likely touched:**

- `tests/test_v38_contracts.py` (되돌림)
- `tests/test_ytdlp_provisioning.py` (되돌림)
- `tests/test_archive_extraction_safety.py` (`import sys` 보충)
**Estimated scope:** Small (3 files)

**잔여 이슈 (범위 외 — P3-1)**: 되돌린 원본 테스트 2건은 Windows에서 백슬래시(`\iso\ffmpeg`) 때문에 실패한다. 이는 `0e64ed5` 이전부터 존재한 **사전 존재 실패**이며, 이번 작업의 회귀가 아니다. 올바른 해결은 테스트 픽스처를 `tmp_path`로 통일하거나 `Path(...).as_posix()`로 비교하는 것이다. 별도 과제로 분리 권장 (Q4).

---

#### Task 8: 죽은 코드·분기 정리

**Description:** 중복 `return` 분기, 죽은 `pass` 분기, production 미사용 geometry 모델을 정리한다. geometry 모델은 존치 여부를 먼저 결정한다 (Q1).

**Acceptance criteria:**

- [x] `node_exe()`의 중복 `return`이 단일 `return`으로 축약 (동작 동일 — 분기별 동일 값 반환이었음)
- [x] `missing_members()`의 `pass` 분기 제거 (판정·진단 하나의 표 유지 — 긍정 조건 서술로 전환)
- [x] `auditor.py` 끝 개행 복구
- [x] geometry 모델 존치/제거 결정이 문서에 기록됨 → Q1 **유지** 판정 (가드레일 §12-a + §10.1 캔버스 자산)
- [x] 제거 대상은 테스트 참조까지 함께 정리 (Q1 유지 판정으로 **해당 없음** — 아래 T10 정정으로 대체)

**Q1 판정 반영 (2026-10-06)**: geometry 블록 삭제 안 함. 대신 T10에서 §10.1을 현재 구현(문자열 조판 + keyboard 컨트롤러, geometry는 좌표 계산 담당)에 맞게 정정한다.

**Verification:**

- [x] Tests pass: `uv run pytest tests/test_ytdlp_binary_only.py tests/test_format_picker_pixel_render.py -q` → 132 passed, 3 skipped
- [x] Manual check: `git diff --check` 통과

**Dependencies:** Task 1
**Files likely touched:**

- `minint/infra/node_provider_service.py`
- `minint/infra/provisioning/manifest.py`
- `minint/infra/provisioning/auditor.py`
- `minint/ui/components/format_picker_overlay.py`
**Estimated scope:** Medium (4 files)

---

#### Task 9: 표기 정정 (거짓 메시지, WARN 중복 발행)

**Description:** `Node.js still below requirement`은 버전이 충족된 상태에서도 npm 결손으로 실패할 때 출력된다. 조건 분기를 분리하고, `_on_missing_detected`의 Qt/EventBus 이중 경로를 단일화한다.

**Acceptance criteria:**

- [x] 버전 부족과 npm 결손이 **다른 문구**로 구분됨 (수급 후 재검증 분리 — 버전 OK + npm 결손은 "meets requirement but bundled npm is missing or broken")
- [x] `restoring...` WARN이 같은 초에 2회 발행되지 않음 (Qt 직결 제거 AD-9 + `_on_missing_detected` dedup 가드 — `report_upgrade` 선례)
- [x] 표기가 판정 조건과 일치

**Verification:**

- [x] Tests pass: `uv run pytest tests/test_task9_missing_warn_and_node_msg.py tests/test_coordinator.py tests/test_pot_coordinator_heal_ytdlp_bgutil.py tests/test_deps_missing_scenarios.py -q` → 75 passed (신규 3건 포함)
- [x] Manual check: 로그 재현 시 `restoring...` 1회만 출력 (darwin M0·M1·M2 3회 기동 통틀어 `restoring components — node` 1회. Qt/Bus 단일 경로 실측 확인)

**Dependencies:** Task 3
**Files likely touched:**

- `minint/infra/node_provider_service.py`
- `minint/control/startup_coordinator.py`
**Estimated scope:** Medium (2 files)

**방향 확정 (2026-10-06, AD-9)**: `restoring...` 중복 실측 — 워커 1회 발행이 Qt(`startup_coordinator.py:84`) + Bus(`pot_coordinator.py:637` → `on_bus_missing`) 이중 경로로 `_on_missing_detected`에 2회 수렴해 `raw()` 2회 발행. TUI 2줄, F12 창 1줄(스냅샷 치환 `log_mirror.py:167-172` — 파일 로그에는 2줄). 사용자 결정: Qt 신호는 로그 배선에서 제외, 로그 방출은 rawlogbus 1회. `report_upgrade` dedup 가드(`startup_coordinator.py:245-249`)가 동일 질병의 선례다. 구현 시 둘 중 하나: (a) Qt 연결 제거 후 Bus 단일 경로, (b) 방출점 dedup 가드.

---

#### Task 10: 설계 문서 정합성 복구

**Description:** `design_philosophy.md` §10.1이 구현 완료된 방향(문자열 조판)과 어긋난 채 옛 설명(단일 QPainter 캔버스)을 유지한다. SSOT 정의를 갱신한다.

**Acceptance criteria:**

- [x] §10.1이 실제 구현과 일치 (문자열 조판 + controller production 사용 + geometry 좌표 소유 — `GridTextEdit` 자식위젯 stale 서술 제거, 캔버스는 장래 방향으로)
- [x] `ui_and_signal_map.md`·`DEVELOPMENT_GUARDRAILS` §12-a와 모순되지 않음 (세 문서 모두 문자열 조판 + geometry 소유로 일치)
- [x] CP949 → UTF-8 복구 결과가 보존됨 (diff 12+/6- 로 §10.1에 한정, 인코딩 손상 없음)

**Verification:**

- [x] Manual check: 세 문서의 포맷 선택기 서술 일치 확인 (문자열 조판 + controller + geometry 소유 — 3문서 일치)

**Dependencies:** Task 8
**Files likely touched:**

- `docs/architecture/design_philosophy.md`
**Estimated scope:** Small (1 files)

---

#### Task 11: 무관 파일 분리

**Description:** `0e64ed5`에 함께 커밋된 `.github/agents/Himari.agent.md`는 프로젝트와 무관한 캐릭터 Roleplay 프롬프트다. 분리하거나 제거한다.

**Acceptance criteria:**

- [x] 해당 파일이 정정 커밋에 포함되지 않음 (별도 제거 커밋으로 분리 — `git log`에 제거 기록)
- [x] 제거 시 코드베이스 참조가 남아있지 않음 (`minint/`·`tests/`·`scripts/`·`docs/` grep 0건 실측)

**Verification:**

- [x] Manual check: `git log --oneline -- .github/agents/Himari.agent.md` 확인

**Dependencies:** None (독립)
**Files likely touched:**

- `.github/agents/Himari.agent.md`
**Estimated scope:** Small (1 files)

#### Checkpoint: 오염 정화

- [ ] `ruff check` 0건
- [ ] 신규 테스트 실패 0건
- [ ] 커밋 메시지 규칙 준수

---

### Phase 3: 로그 증거 보전 — 단일 발행 회복

> **근거**: [`reports/20261010_LOGGING_EMISSION_CENSUS.md`](reports/20261010_LOGGING_EMISSION_CENSUS.md)
> **동기**: 사용자 실측(00:37:20)에서 TUI가 `verification timeout`이라 했지만 F12엔 `integrity check failed (missing: server/build/main.js)`로 남았다. **같은 사건을 3회, 서로 다른 문구로, 하나는 틀리게** 발행했다. 로그는 증거다 — 틀린 원인을 남기면 진실이 훼손된다. 문구 교정은 Task 19, 게이트 적용 범위 오류(1단계 신호에 2단계 산출물 요구)는 Task 22가 담당한다.

#### Task 18: verify 실패의 3중 발행 해제 — `detail`로 단일화

**Description:** `executor.py`가 하나의 verify 실패를 세 번 발행한다. ① `log_f12_cli`(668행) ② `log_f12_net`(685행) ③ `self._emit`(676행). ①과 ②가 같은 사실을 반복하고, ③은 다른 문구다. 정책 §1(단일 진입점)·§5.2-3(`msg`/`detail` 분리)의 정면 위반이다.

**해법 (신규 필드가 아니라 기존 SSOT 복원)**: `LogEvent.detail`이 설계에 이미 존재하고 `log_mirror.py:98`이 이미 읽는다. 발행자가 이를 쓰지 않아 `log_f12_net`으로 우회했을 뿐이다.

- `_emit()`이 `detail` 파라미터를 받아 한 번만 발행
- `msg` = `summarize()` 결과(TUI 요약), `detail` = `v_res.error`(F12 원문)
- `log_f12_net`·`log_f12_cli` 호출부에서 **같은 사건을 다시 부르지 않는다**

**Acceptance criteria:**

- [x] verify 실패가 `raw_log.raw()` **1회**만 발행된다
- [x] TUI는 `msg`(요약), F12는 `detail`(원문)을 본다
- [x] `executor.py:685`의 중복 `log_f12_net` 제거
- [x] 실행 명령(`$ …`)과 결과는 **다른 사건**이므로 2회 발행 유지 (CLI는 별도 계약)
- [x] 회귀 계약: "한 `_emit` = `raw()` 1회" 단언 추가 (`test_verify_fail_single_emit.py`)

**Verification:**

- [x] Tests pass: `uv run pytest tests/test_verify_fail_single_emit.py tests/test_verify_integrity_contract.py -q`
- [x] Manual check: F12에 원문 1회, TUI에 요약 1회 — 중복 없음 (실파이프라인 E2E verify 실패: CLI `$`+`↳` 1쌍 + FAIL `setup failed → check logs (F12)`+`↳원문` 1건. 구 `verification failed for` 문구 현 코드 로그 0건)

**Dependencies:** Task 19 (문구가 먼저 교정돼야 단일화가 의미를 갖는다)
**Files likely touched:** `minint/infra/provisioning/executor.py`, `tests/test_verify_integrity_contract.py`
**Estimated scope:** Medium

---

#### Task 19: `_RULES` 판정표 교정 — 중복·순서·누락

**Description:** 사용자 실측에서 `integrity check failed (missing: …)`가 `VERIFICATION_TIMEOUT`으로 오분류됐다. 원인은 `_RULES`가 현실을 모른다.

| 결함 | 위치 | 실측 |
| :-- | :-- | :-- |
| `VERIFICATION_TIMEOUT` **중복 정의** | `error_log_handler.py` 174, 204 | 같은 코드가 2번 |
| **주석-코드 불일치** | 169-173 vs 199-203 | "NETWORK **뒤에** 둔다"는 주석, 코드는 **앞에** |
| 자기모순 주석 | 169-176 | 같은 근거로 반대 결론 2개 |
| 판정 누락 | — | `integrity`·`missing members` 규칙 없음 |

**Acceptance criteria:**

- [x] `VERIFICATION_TIMEOUT` 중복 정의 1곳 제거 (`647130a` — `_RULES`에 1건만 잔류, 중복 단언 테스트로 고정)
- [x] 순서 규칙 **하나**로 확정 — 주석과 코드가 일치 (TIMEOUT이 NETWORK 앞에 — 주석 근거 + 코드 순서 일치)
- [x] `integrity check failed` / `missing members` 규칙 추가 (MISSING 코드로 분류)
- [x] 규칙 표에 **단위 테스트** — "이 문자열은 이 코드" 를 명시 (`test_error_classification.py` 13건)
- [x] fallback은 "판정 불가"로 남기고 그 사실을 TUI에 드러냄 (규칙 우선·fallback 투과 단언 + `UNKNOWN → check logs (F12)`)

**Verification:**

- [x] Tests pass: `uv run pytest tests/test_error_classification.py -q` → 13 passed
- [x] Manual check: `summarize("integrity check failed (missing: server/build/main.js)")` → `missing → check logs (F12)` (timeout 아님)

**Dependencies:** None
**Files likely touched:** `minint/core/diagnostics/error_log_handler.py`, `tests/test_error_classification.py`
**Estimated scope:** Small

---

#### Task 20: 게이지 문자열 부착 제거 — 필드로 실어라

**Description:** `executor.py:467`이 진행 수치를 `evt.msg`에 문자열로 부착한다.

```
[00:37:20] INFRA executor  0.1/0.1 MB · verification timeout → retry mirror (1/3)
```

LOGGING_POLICY §3 원문: "**발행자는 수치를 `LogEvent` 필드(`pct`, `speed`, `bar_frac`)로만 실어 보내고, 조립은 렌더러가 단일 지점에서 수행한다.**" → 발행자가 조립했다. 게이지가 `msg`에 섞이면서 TUI 요약과 F12 원문이 뒤섞인다.

**Acceptance criteria:**

- [x] `evt.msg`에 `nm` 문자열 부착 제거 (`_emit`·`_on_progress` — 필드로 전환)
- [x] `nm`을 `LogEvent` 필드로 실어 렌더러가 조립 (`LogEvent.nm` + `format_log_line(nm=)` + `for_event` 전달 — 출력 바이트 동일)
- [x] 진행 하트비트는 `is_progress=True` → F12 제외 (정책 §1.1 — 기존 유지)
- [x] TUI 게이지 표시가 **불변**인지 확인 (레이아웃 회귀 금지 — 순서 단언 `GAUGE < PCT < SPD < NM < MSG` 그대로 통과)

**Verification:**

- [x] Tests pass: 56 passed (게이지 순서·NM 필드·렌더 동등 계약 포함)
- [x] Manual check: F12에 게이지 문자열이 남지 않음 (출력 조립 위치만 이동, 문자열 불변. darwin M0·M1·M2 파일로그에 게이지 글리프 0건 재확인)

**Dependencies:** Task 18
**Files likely touched:** `minint/infra/provisioning/executor.py`, `minint/core/diagnostics/log_event.py`
**Estimated scope:** Medium

---

#### Task 21: 기동 기록 전수 기록 — 모든 기동은 F12에 남는다

**Description:** 사용자 지시 — "**앱의 모든 기동은 기록되어야 한다.** (progress 제외.) 이는 디버깅을 용이하게 하기 위함이기도 함." 정책 §1.3(저장 전량성)의 강제이며, 현재 예외 경로들이 확인됐다.

**Acceptance criteria:**

- [x] 앱 기동 시작 마커가 F12에 남음 (`SYS │ … │ MAIN │ application start`)
- [x] 조기 종료·크래시 경로에서도 기동 기록이 남음 (dispatch 실패는 파일 직접 기록 — `raw_log_handler._log_dispatch_failure` 경로 확인)
- [x] `is_progress`만 F12에서 제외 — 나머지는 100% (정책 §1.1)
- [x] `audit_only=True`는 **TUI만** 배제, F12엔 남는다는 점이 코드 계약으로 검증됨

**감사 결과 (2026-10-06)**: 4항목 모두 기존 구현으로 충족 — 기동 마커는 `main_window.py:267-271` 기동 헤더(`Minint vX.Y.Z`, 단일 파이프라인이라 F12/파일에도 남음, 07:14 로그 1행으로 입증). 나머지 3건은 `test_raw_log_pipeline.py` 계약 테스트로 고정됨. 신규 코드 불필요.

**Verification:**

- [x] Tests pass: `uv run pytest tests/test_raw_log_pipeline.py -q` → 13 passed
- [x] Manual check: 기동 → 즉시 종료 → F12에 기동 기록 존재 (07:14 첫 실행 로그 1행 `Minint v4.0.0`)

**Dependencies:** Task 18
**Files likely touched:** `minint/ui/main_window.py`, `main.py`, `tests/test_raw_log_pipeline.py`
**Estimated scope:** Medium

#### Task 26: 자식 출력 이중 발행 제거 — `log_f12_cli` + `log_full_func`

**Description:** 실측(2026-10-06 07:14): npm 자식 1줄마다 `INFRA pot_server` + `CTRL pot_coord` 동일 타임스탬프 이중 발행. 원인: `_run_and_stream_log`가 줄마다 `log_f12_cli` **그리고** `log_full_func(stripped)`를 둘 다 부름 (`pot_server_service.py:421-423`). 실행 바이너리(펄스 이전)에선 두 번째 카피가 `_note` → TUI 유출. HEAD에선 `_dbg`라 파일 중복으로 축소됐으나 이중 발행 자체는 생존 — 정책 §1(단일 진입점) 위반.

**Acceptance criteria:**

- [x] per-line `log_full_func` 전달 삭제 (421-423)
- [x] `log_full`은 timeout/`Popen failed` 메타에만 사용 (timeout 테스트로 유지 확인)
- [x] 한 자식 줄 = F12 1회 단언 테스트 (이중 적재 회귀 계약 2건 — 구 에코 단언 2건도 신계약으로 교체)

**Verification:**

- [x] Tests pass: `uv run pytest tests/test_pot_server_timeout.py -q` → 13 passed
- [x] `uv run ruff check` clean

**Dependencies:** Task 18 (단일 발행)
**Files likely touched:**

- `minint/infra/pot_server_service.py` (2줄 삭제)
- `tests/test_pot_server_timeout.py` (계약 1건 추가)
**Estimated scope:** Small (2 files)

---

#### Checkpoint: 로그 증거 보전

- [ ] 한 사건 = `raw()` 1회 (발행자별 카운트 계약 통과)
- [ ] TUI 문구와 F12 원문이 **같은 사실**을 말한다
- [ ] 판정 불가 시 "판정 불가"로 보인다 (다른 말로 바꾸지 않음)
- [ ] 모든 기동이 F12에 기록된다

---

### Phase 4: 문서·정합성

#### Task 12: ADR-029 정식 문서화

**Description:** `verdict.py` docstring에만 존재하는 ADR-029를 `docs/decisions/archive/`에 정식 파일로 이관한다.

**Acceptance criteria:**

- [x] `docs/decisions/archive/029-*.md` 생성 (`029-partial-damage-verdict-contract.md`)
- [x] 기존 파일명 규칙(`[순번]-[행위]-[주제].md`) 준수
- [x] 코드 주석이 정식 문서를 참조 (`verdict.py` [ADR-029]에 문서 경로 병기)

**Verification:**

- [x] Manual check: `docs/decisions/archive/` 목록에서 발견됨

**Dependencies:** None (독립)
**Files likely touched:**

- `docs/decisions/archive/029-partial-damage-verdict-contract.md` (신규)
- `minint/infra/provisioning/verdict.py`
**Estimated scope:** Small (2 files)

---

#### Task 13: `first_run` 판정 단일화

**Description:** `_first_run_cached()`와 `is_first_run()`이 병존하고 `workers/updater.py`와 `main_window.py`에서 각각 호출된다. 단일 진입점으로 통합한다.

**Acceptance criteria:**

- [x] 첫 실행 판정 진입점이 하나 (`is_first_run()` — `_first_run_cached` 래퍼 삭제)
- [x] 호출부가 모두 그 진입점을 사용 (`workers/updater`·`main_window`·`_missing_status` + 테스트 패치 6건 전부 `is_first_run`)
- [x] 판정 기준이 문서와 일치 (§45 verdict 기준으로 docstring 정정 — todo의 "설정 파일 존재" 서술은 §45 이전 기준의 잔재. 코드는 이미 verdict였고 문서만 뒤처져 있었다)

**Verification:**

- [x] Tests pass: `uv run pytest tests/test_first_run_fetch_ux.py tests/test_config_state_paths.py tests/test_deps_self_healing_e2e.py tests/test_deps_missing_scenarios.py -q` → 60 passed, 14 skipped
- [x] Manual check: `git grep -n "is_first_run\|_first_run_cached" minint/` 결과가 단일 정의 + 다수 호출 (`_first_run_cached` 0건)

**Dependencies:** Task 7
**Files likely touched:**

- `minint/infra/updater.py`
- `minint/workers/updater.py`
- `minint/ui/main_window.py`
**Estimated scope:** Small (3 files)

---

#### Task 14: plan 문서 상태 실측 정정

**Description:** `[12]`·`[13]` plan의 완료 표기가 실측과 다르다. `1179 passed` 등 기재값을 실측값으로 정정하고, heal 무한 루프 사실을 기록한다.

**Acceptance criteria:**

- [x] 기재 테스트 수가 실측과 일치 ([13] §9·[12] §9에 시점 스냅샷 유지 + 2026-10-06 현재 기준선 `1199 passed, 5 failed(사전 존재), 30 skipped` 병기)
- [x] `[13]`의 heal 완료 표기에 무한 루프 사실이 반영됨 ([13] §9: 1회 상한은 기동당 단일-shot, 실측 무한 재수급은 배치≠판정 엇갈림 — Task 1·2·22·23·25에서 수정)
- [x] status 필드가 실제와 부합 (완료 상태 유지 — 당시 기준선 진실이었음)

**Verification:**

- [x] Manual check: `uv run pytest -q` 결과와 문서 수치 대조 (`5 failed, 1199 passed, 30 skipped` — 5건 전부 사전 존재 Windows 한정)

**Dependencies:** Task 4
**Files likely touched:**

- `tasks/active/[v4.0.0][12]pixel_rendered_format_picker_plan.md`
- `tasks/active/[v4.0.0][13]dependency_self_healing_wiring_repair_plan.md`
**Estimated scope:** Small (2 files)

---

#### Task 15: sham test 정리

**Description:** `inspect.getsource()` 부분 문자열 매칭 테스트를 실행 기반 검증으로 교체하거나 제거한다. `ast.parse` 기반 테스트는 유지한다.

**Acceptance criteria:**

- [x] 부분 문자열 매칭 테스트가 제거되거나 실행 검증으로 교체 (separator `not in` 2건 제거 — single_origin 핀 + 실행 테스트로 커버. version 2건 실행 검증 교체. loader·staged 4건 AST 정밀화)
- [x] 주석 문자열 변경에도 통과하는 가짜 테스트 잔존 0건 (docstring의 `"import yt_dlp"`로 통과하던 loader 가짜·`or "timeout"` 항등식 제거. 잔여 문자열 검사는 설정파일 계약·주석필터 구조핀 — 코드행위 sham 아님)
- [x] `ast.parse` 기반 테스트는 온전히 유지 (기존 AST 4건 무변경 + 신규 AST 4건)

**Verification:**

- [x] Tests pass: `uv run pytest tests/test_task_separator.py tests/test_ytdlp_binary_only.py -q` → 118 passed, 3 skipped
- [x] Manual check: `git grep -c "getsource" tests/` 결과 감소 (두 파일 14건 → 8건)

**Dependencies:** None (독립)
**Files likely touched:**

- `tests/test_task_separator.py`
- `tests/test_ytdlp_binary_only.py`
**Estimated scope:** Medium (2 files)

---

#### Task 16: 죽은 개인 계정 미러 제거 (ffmpeg priority=0)

**Description:** `MIRROR_REGISTRY["ffmpeg"]`의 1순위 미러가 개인 GitHub 계정을 가리킨다. 실측 로그에서 404로 죽어 있음.

```python
Mirror("github_minint_ffmpeg", "https://api.github.com/repos/joyksan/Minint/releases/latest", priority=0)
```

**결함**

- **개인 계정 하드코딩** — fork·협업자가 이 주소를 물려받는다. 다른 5개 미러는 전부 공식·상류 주소다.
- **공급 구조 모순** — Minint는 ffmpeg를 *소비*하는 앱이지 공급하는 앱이 아니다. 자기 릴리스에 ffmpeg 에셋을 실으려면 그것을 먼저 올려야 하므로 순환이다.
- **주석이 정반대** — "규칙 27 준수(공식 출처)"라고 cite하면서 개인 계정을 넣고, 실제로는 404 + 폴백 체인이라 규칙을 가장 많이 위반한다.
- **실질 dead code** — 아무도 쓰지 않는 죽은 주소. 매 기동마다 의미 없는 요청 1회.

**homebrew는 유지한다** (AD-6). `cellar == :any` 가드는 넣지 않는다 — 실측(2026-10-05) bottle은 `/opt/homebrew/Cellar` 절대경로이고 `:any`는 나오지 않는다. `components_registry.py:613-621`이 이미 `DYLD_FALLBACK_LIBRARY_PATH` 주입 + 실행 검증을 구현하고 있고, 그 주석도 "cellar 메타데이터로 스킵하지 않고 실측으로 판정"이라고 명시한다. 메타데이터 예측이 아니라 실행이 판정한다 (원칙 1·3·4).

**Acceptance criteria:**

- [x] `github_minint_ffmpeg` 미러 제거
- [x] 거짓 주석("단일 출처"·"폴백 체인이 아니다"·"규칙 27 준수"·"1순위") 삭제하고 정정 (Task 16 주석으로 교체)
- [x] `homebrew` 미러는 **유지** — `:any` 가드 추가 금지
- [x] Windows/Linux 동작 불변 (BtbN priority=1 그대로, renumber 없음)
- [x] macOS는 BtbN skip → homebrew 1순위 (`no_darwin` 속성 유지)

**추가 정정**: 전제가 뒤집힌 `tests/test_macos_static_ffmpeg_mirror.py` → `tests/test_ffmpeg_mirror_chain.py`로 개명. 사망 계약 2건(1순위 차지·darwin 애셋 해석)은 제거 고정 테스트로 교체, `no_darwin` 속성 테스트·BtbN 체인 테스트는 유지.

**Verification:**

- [x] Tests pass: `uv run pytest tests/test_ffmpeg_mirror_chain.py tests/test_dependency_verdict_ssot.py tests/test_health_auditor.py tests/test_ffmpeg_resolver_contract.py tests/test_pot_coordinator_heal_ytdlp_bgutil.py tests/test_deps_missing_scenarios.py tests/test_coordinator.py tests/test_verify_integrity_contract.py -q` → 107 passed (2026-10-06)
- [x] Manual check: 다음 기동 F12에서 `joyksan/Minint` 404 요청 부재 확인 — 07:14 첫 실행 로그로 충족 (요청 URL: pypi·BtbN·nodejs·Brainicismのみ, `joyksan` 0건)

**Dependencies:** None (독립)
**Files likely touched:**

- `minint/infra/provisioning/resolver.py`
- `mirrors/provisioning_resolver.md` (자동 생성 — `uv run python scripts/sync_mirrors.py`)
- `tests/test_ffmpeg_mirror_chain.py` (개명 + 사망 계약 교체)
**Estimated scope:** Small (1 files) → 실제 3 files

---

#### Task 17: 신규 provisioning 경로의 macOS DYLD 주입 확인

**Description:** 옛 경로(`components_registry`)는 Homebrew bottle을 `DYLD_FALLBACK_LIBRARY_PATH`로 풀어 실행 검증한다. 신규 `provisioning` 경로(`planner` → `executor` → `verifier`)에 같은 처리가 있는지 확인한다. 없다면 macOS에서 bottle이 dyld 실패하고, 그 사실이 "macOS 정적 자산 필요"라는 잘못된 결론으로 이어질 수 있다.

**Acceptance criteria:**

- [x] 신규 경로가 `DYLD_FALLBACK_LIBRARY_PATH`로 bottle 내 `lib/`를 주입하는지 실측 확인 — **부재 확인** (verifier는 PATH+cwd만, promote는 바이너리만 색출. darwin 실기계)
- [x] 부재 시 `verifier`에 주입 추가 — 규칙 32(가드레일 §32) 해법과 일치 (`os_platform.bundled_lib_dirs` 단일 계산 + `verify_binary` 주입. `lib/` 없으면 no-op)
- [x] 주입 후에도 실패하면 다음 미러로 넘어감 (조용히 삼키지 않음, F12에 사유 기록 — 기존 settle FAIL + `verified/failed` F12 계약 유지, 변경 없음)
- [x] 회귀 테스트가 **실제 Mach-O + 실 dyld** 로 실행 경로를 검증 (인형극 금지, 원칙 4 — clang 빌드 dylib/rpath fixture. bottle tar.gz 실물은 네트워크·용량상 fixture 불가라 동등 조건 합성. RED 대조: 주입 없이 실패 확인)
- [x] 추가 실측: promote가 `lib/`를 버리면 주입이 가리킬 곳이 없어 `_promote` ffmpeg 분기에 동봉 dylib 보존 추가 (darwin 한정, 호스트 승격 경로 제외)

**Verification:**

- [x] Tests pass: `uv run pytest tests/test_ffmpeg_dyld_fallback.py tests/test_ffmpeg_archive_contract.py -q` → 신규 3 passed + 기존 계약 유지
- [x] Manual check: darwin 실기계(clang 17 + brew ffmpeg 9.0.2)에서 주입 전 실패·후 성공 실측 (대조군 dyld 사망 확인)

**Dependencies:** Task 16
**Files likely touched:**

- `minint/infra/provisioning/verifier.py`
- `minint/infra/provisioning/executor.py`
- `tests/test_ffmpeg_archive_contract.py`
**Estimated scope:** Medium (3 files)

**배경**: `0e64ed5` 이전에 옛 `components_registry` 경로가 정답을 가지고 있었다. 신규 `provisioning` 계층이 갈라지면서 이 처리가 누락되었을 가능성이 높다 (원칙 2 — 같은 사실을 두 경로가 각자 계산).

---

#### Checkpoint: Complete

- [ ] 전체 스위트 기준선 충족
- [ ] 문서–코드 정합성 확보

### Phase 5: 파이프라인 성능

#### Task 27: 다운로드–압축 배리어 병렬화 — 완료順 extract

**Description:** 실측(2026-10-06 07:14): ytdlp/bgutil 07:14:09 완료 → ffmpeg(190MB) 대기 → 07:14:21 일괄 extract. 원인: `executor.py:596` 전체 gather 후 `:599` 순차 extract (`download_all` 자체는 병렬). 소형 파일 12초 대기. 네트워크+디스크 겹침이라 안전, 8~10초 절감 전망. 정확성 작업이 아니므로 Phase 분리.

**Acceptance criteria:**

- [x] 다운로드 완료 즉시 extract 개시 (컴포넌트별 체인 — `download_as_completed` 스트림 + `_settle_download`. `download_all` 요청순서 계약 유지)
- [x] 실패 격리: 한 컴포넌트 실패가他 extract를 막지 않음 (기대 실패 `return` + 예기외 예외 안전망 — FAIL 발행 + F12 traceback + 해당 컴포넌트만 fail. `CancelledError`는 재발생)
- [x] 진행 슬롯 계약 유지 (`deps_X` 슬롯, 마감 확정 pct=100, 실패 시 FAIL — overlap 테스트에서 단언)

**Verification:**

- [x] Tests pass: `uv run pytest tests/test_provision_pipeline_overlap.py` → 3 passed (완료순 추출·플랜순 반환·실패격리, 네트워크 mock) + seam fake 3건 교체 (`single_emit`·`sha256`·`bgutil_fixes`)
- [x] 전체 스위트: 1221 passed + 0 failed (darwin E2E 크로스플랫폼 수정 후 전체 그린. baseline 5건도 해소)
- [x] Manual check: 첫 실행 시간 단축 실측 대조 (darwin M0 격리기동: 11:23:16 기동 → :27 READY. ytdlp/bgutil :19 추출·마감 vs ffmpeg :22 — 구 배리어 12초 대기가 소멸. node :19→:23 추출이 ffmpeg 다운로드와 겹침)

**Dependencies:** 없음 (독립 — 정확성 작업 이후 수행 권장)
**Files likely touched:**

- `minint/infra/provisioning/executor.py`
- `tests/test_provision_pipeline_overlap.py` (신규)
**Estimated scope:** Medium (2 files)

---

#### Task 28: ffmpeg 다이제스트 핀 (Q5 확정)

**Description:** `latest` 리터럴은 상류 신규 빌드를 영원히 못 보고, 바이너리 문자열(`N-…`) 비교는 무한 재수급이다. BtbN `checksums.sha256` 자산 해시를 회수해 record에 저장하고, 버전 일치 시 다이제스트 대조로 갱신 여부를 판정한다. 원자적 커밋 2건 (28a 파일명 인식 → 28b record 대조).

**Acceptance criteria:**

- [x] planner가 `checksums.sha256` 파일명을 체크섬 소스로 인식 (형식은 기존 `hash filename` 파싱 재사용 — 구 경로와 동일 계약)
- [x] 버전 일치 + 다이제스트 불일치 → 수급 필요 (상류 리빌드 감지)
- [x] 다이제스트 일치 → 수급 불필요 (루프 없음)
- [x] 해시 일방 부재(bguit·구 record) → 버전 판정 그대로 (오탐 방지, is_stale 느슨함 불변)
- [x] 새 엔드포인트·실행 프로브 없음 (가드레일 27 신뢰 루트 재사용)

**Verification:**

- [x] Tests pass: `uv run pytest tests/test_ffmpeg_digest_pin.py -q` → 6 passed (파일명 인식 3 + 대조 3, 네트워크 stub)
- [ ] Manual check: BtbN 신규 빌드 게시 시 `digest changed — updating` 1줄 후 갱신 확인 (상류 게시 시점 의존)

**Dependencies:** Task 25 (해시 전달 배선)
**Files likely touched:**

- `minint/infra/provisioning/planner.py`
- `tests/test_ffmpeg_digest_pin.py` (신규)
**Estimated scope:** Small (2 files)

---

## Risks and Mitigations

| 위험 | 영향 | 완화 |
| :------ | -------- | ------------ |
| Task 1의 배치 변경이 Unix/macOS 경로를 깨뜨림 | 높음 | Unix 분기 미변경 원칙. Task 1 검증에 회귀 포함 |
| verify 강화로 기존 정상 수급이 실패로 판정됨 | 높음 | **현실화됨 (2026-10-06, bgutil)** — 57 passed에 2단계 케이스가 없어 미탐지. Task 2 범위를 단일 단계로 한정하고 Task 22에서 SERVER 타입 제외 |
| **로그 중복 발행 해소로 관측성 공백 발생** | 중간 | Task 18에서 F12 원문이 **삭제되지 않음**을 계약 테스트로 검증 (`detail` 필드 단언) |
| `_RULES` 교정으로 기존 분류가 뒤바뀜 | 중간 | Task 19에서 규칙별 단위 테스트 명시 — "이 문자열은 이 코드" |
| 체리픽 과정에서 문서 작업 유실 | 중간 | CP949 복구는 반드시 보존 (Task 10). 되돌리지 않고 선별 정정 |
| geometry 제거로 포맷 선택기 회귀 | 중간 | Task 8에서 존치/제거 결정 후 실행. 테스트 참조 사전 확인 |
| 네트워크 없이 heal E2E 재현 불가 | 중간 | Task 4는 로컬 픽스처 zip 사용. 외부 의존 없음 설계 |
| Windows 실패 5건이 계속 잔존 | 낮음 | 사전 존재(변경 전 동일 실측). 이번 작업 범위 밖으로 명시 |

---

## Parallelization Opportunities

| 구분 | 대상 |
| :--- | :--- |
| **안전 병렬** | Task 7(테스트 복구) · Task 11(파일 분리) · Task 12(ADR) · Task 15(sham test) — 상호 무관 |
| **순수 필수** | Task 1 → 2 → 22 → 23 → 3 → 4 (근본 해결 사슬) |
| **조정 필요** | Task 5·6이 같은 `main_window.py`를 만지므로 순차 실행 |
| **후속 의존** | Task 8→10, Task 3→9, Task 4→14 |

---

## Open Questions

| # | 질문 | 기본 가정 |
| --- | :--- | :--- |
| Q1 | geometry 모델(`hit_test`·`compute_*`)을 제거할가, 유지할가? | **유지 (2026-10-06 문서 대조 판정)** — 가드레일 §12-a[x]가 모델을 좌표 계산 소유자로 못박았고, `design_philosophy.md` §10.1이 캔버스 전환 자산으로 선언. T8의 "production 미사용" 전제는 오판 (`FormatPickerController`가 production 사용 중, `main_window.py:2086`). `hit_test` 무호출은 맞으나 테스트 20건이 모델을 고정. T10에서 §10.1 stale 서술("현재 자식 위젯")을 정정한다 |
| Q2 | heal 상한을 몇 회로 할가? | **취소** — 상한은 설계 결함을 시야에서 지운다. Task 3에서 원인 노출로 대체 |
| Q3 | Windows zip 정규화 후 `node_exe()` 폴백을 즉시 제거할가? | **제거** — 정규화가 정상 동작하면 불필요. Task 1 검증에서 확인 후 결정 |
| Q4 | 기존 Windows 한정 실패 4건을 이번에 함께 고칠가? | **범위 외** — 사전 존재. 별도 과제로 분리 권장 |
| Q5 | ffmpeg 버전을 무엇으로 핀할가? (`latest` 리터럴은 상류 신규 빌드 영원히 미감지, 바이너리 문자열(`N-…`) 비교는 무한 재수급) | **다이제스트 저장 (2026-10-06 문서 대조 판정)** — BtbN `checksums.sha256` 자산 해시를 record에 저장, stale 판정 시 대조 (v3.8.4 plan + 가드레일 27 신뢰 루트 재사용, 새 엔드포인트·실행 프로브 없음). 빌드ID 비교안은 기각 (상류 기준점 없음 — 에셋명·태그 고정). 선행 결함: 현 planner가 `checksums.sha256` 파일명을 인식 못해 ffmpeg은 T25 후에도 UNVERIFIED (Task 28 범위) |

---

## Execution Order (권장)

상세는 문서 앞쪽 `## 진행 순서`를 본다. 요약:

```
[P0 무결성] Task 25 · Task 3 → 9 · Task 4 → 14
[P1 관측성] Task 18 → Task 26 → Task 20 → Task 21   ← 19 ✅ 완료가 전제
[P2 게이트] Task 5 → 6                               ← 같은 파일, 순차
[P3 정리·문서] Task 8 → 10 · Task 11 · 12 · 13 · 15 · Task 16/22/23/24 manual · Task 17
[P4 성능] Task 27 (독립, 정확성 작업 이후)
```

**Phase 3 순서 근거**: Task 19(`_RULES` 교정)를 18(발행 단일화)보다 **먼저** 한다.
18이 TUI 문구를 `summarize()` 결과로 바꾸므로, 19 없이 18만 하면 **잘못된 분류를 단일 발행을 굳히 조직화**하는 셈이 된다.
원인이 먼저 고쳐지고 파이프라인이 그 위에 서야 한다.
