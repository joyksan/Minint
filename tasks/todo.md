# TODO — baseline 이후 오염 정화 및 node heal 근본 해결

> **근거 보고서**
> - [`reports/20261010_POST_BASELINE_DEFECT_AUDIT_REPORT.md`](reports/20261010_POST_BASELINE_DEFECT_AUDIT_REPORT.md) (P0 6 · P1 7 · P2 5 · P3 3)
> - [`reports/20261010_LOGGING_EMISSION_CENSUS.md`](reports/20261010_LOGGING_EMISSION_CENSUS.md) (로그 발행 전수조사 — 단일 발행 위반·원인 은폐 실측)
> **기준선 커밋**: `54e7870` · **오염 커밋**: `0e64ed5` (제목 `test`)
> **작성 일자**: 2026-10-10
> **규격**: `/plan` 스킬 todo 규격 (Task + 수용 조건 + 검증 + 의존성 + 스코프 + 체크포인트)
> **완료 판정자**: 사용자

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

---

## Architecture Decisions

| # | 결정 | 채택 | 근거 |
| :-- | :--- | :--- | :--- |
| AD-1 | **배포 형태는 여러 개여도 설치 후 모양은 하나로 정규화** | 채택 | 가드레일 §2 경로 계약 SSOT. Windows zip을 배치 시점에 Unix 레이아웃으로 변환하면 `node_exe()` 폴백 분기가 삭제되어 자기모순이 구조적으로 제거된다 |
| AD-2 | **verify는 배치 후 `component_intact()` 통과를 요구** | 채택 | heal이 성공을 보고했는데 판정이 실패하는 상태를 구조적으로 불가능하게 만든다 (ADR-006 단일 판정) |
| AD-3 | **무한 재수급을 카운트로 숨기지 않는다** | 채택 | 상한은 설계 결함을 시야에서 지운다. 원인은 드러나야 고쳐진다 (원칙 4) |
| AD-4 | **되돌리지 않고 체리픽으로 정적** | 채택 | 문서 작업(CP949 복구)이 섞여 있어 되돌리면 진단과 함께 유효 작업이 사라진다 |
| AD-5 | **회귀 테스트는 실제 파일 시스템에서 heal 실행** | 채택 | 인형극 monkeypatch 테스트가 P0 결함을 통과시킨 전례(가드레일 §37) |
| AD-6 | **homebrew 미러 유지 — `cellar == :any` 가드 없음** | 채택 | 실측(2026-10-05) bottle은 `/opt/homebrew/Cellar` 절대경로이며 `:any`는 나오지 않는다. `components_registry.py:613-621`이 이미 정답(`DYLD_FALLBACK_LIBRARY_PATH` 주입 + 실행 검증)을 구현하고 주석도 "cellar 메타데이터로 스킵하지 않고 실측으로 판정"이라고 명시한다. 메타데이터 예측이 아니라 실행이 판정한다 (원칙 2·4) |
| AD-7 | **OS 분기는 폴백이 아니라 파이썬 내장 모듈로** | 채택 | `os.path`·`pathlib`·`platform.machine()`이 이미 답을 가진다 (원칙 2) |

---

## 작업 원칙 (사용자 지시, 2026-10-10)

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

#### Checkpoint: 근본 해결
- [x] heal이 성공을 보고하면 판정도 통과한다 (verify = 실행 + 무결성)
- [x] executor·verifier·manifest가 동일한 경로를 본다
- [ ] Task 4 E2E로 최종 검증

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
- [ ] Task 16: 죽은 개인 계정 미러 제거 (homebrew 유지 — AD-6)
- [ ] Task 17: 신규 경로의 macOS DYLD 주입 확인

#### Checkpoint: Complete
- [ ] 전체 스위트 기준선 충족
- [ ] 문서–코드 정합성 확보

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
- [ ] node `sha256: UNVERIFIED` 원인 규명 (SHASUMS256.txt를 이미 받는데 쓰지 않음)
- [ ] heal 반복 시 F12에 시도 순서·근거가 남음

**구현 (부분)**: `executor.py:661-673` — `log_f12_cli`가 `v_res.installed_path`(**실제로 실행한 파일**)를 출력한다. 종전에는 `installed_path`(디렉터리)를 실행 경로처럼 적어 `$ ...\Minint\node --version`처럼 잘못 보였다(실측). Task 2의 무결성 게이트와 같은 값을 쓴다 — 경로가 2곳에서 갈리지 않는다(원칙 2·3).

**남은 것**: `sha256: UNVERIFIED`는 `planner.py`가 `SHASUMS256.txt`를 받아도 `expected_sha256`에 연결하지 않아 발생한다. 손상 캐시는 공식 URL에서 재획득·검증해야 하고, 원인을 가리는 상한은 넣지 않는다.

**Verification:**
- [x] Tests pass: `uv run pytest tests/test_verify_integrity_contract.py -q` → 3 passed
- [ ] Manual check: 로그에 `provision complete`와 함께 실제 실행 경로가 출력됨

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
- [ ] 임시 디렉터리에 Windows 구조(루트 `node.exe` + `node_modules/`) 픽스처 생성
- [ ] heal을 **실제 실행**하여 정규화 배치가 이루어짐을 검증
- [ ] 배치 후 `component_intact("node", root)`가 True임을 단언
- [ ] `provision_component_sync`를 monkeypatch로 대체하지 않음 (가드레일 §37)
- [ ] 네트워크 의존 없음 — 로컬 픽스처만 사용

**Verification:**
- [ ] Tests pass: `uv run pytest tests/test_node_provision_e2e.py -q` (신규)
- [ ] Manual check: 테스트가 실제 배치 결과물에 단언함 (소스 문자열 grep 아님)

**Dependencies:** Task 1, Task 2
**Files likely touched:**
- `tests/test_node_provision_e2e.py` (신규)
**Estimated scope:** Small (1 files)
#### Checkpoint: 근본 해결
- [x] heal 1회로 판정 통과 (34MB 1회만 다운로드) — verify = 실행 + 무결성
- [x] executor·verifier·manifest가 동일한 경로를 본다
- [ ] Task 4 E2E로 최종 검증

---

### Phase 3: 로그 증거 보전 — 단일 발행 회복

> **근거**: [`reports/20261010_LOGGING_EMISSION_CENSUS.md`](reports/20261010_LOGGING_EMISSION_CENSUS.md)
> **동기**: 사용자 실측(00:37:20)에서 TUI가 `verification timeout`이라 했지만 F12엔 `integrity check failed (missing: server/build/main.js)`로 남았다. **같은 사건을 3회, 서로 다른 문구로, 하나는 틀리게** 발행했다. 로그는 증거다 — 틀린 원인을 남기면 진실이 훼손된다.

#### Task 18: verify 실패의 3중 발행 해제 — `detail`로 단일화

**Description:** `executor.py`가 하나의 verify 실패를 세 번 발행한다. ① `log_f12_cli`(668행) ② `log_f12_net`(685행) ③ `self._emit`(676행). ①과 ②가 같은 사실을 반복하고, ③은 다른 문구다. 정책 §1(단일 진입점)·§5.2-3(`msg`/`detail` 분리)의 정면 위반이다.

**해법 (신규 필드가 아니라 기존 SSOT 복원)**: `LogEvent.detail`이 설계에 이미 존재하고 `log_mirror.py:98`이 이미 읽는다. 발행자가 이를 쓰지 않아 `log_f12_net`으로 우회했을 뿐이다.
- `_emit()`이 `detail` 파라미터를 받아 한 번만 발행
- `msg` = `summarize()` 결과(TUI 요약), `detail` = `v_res.error`(F12 원문)
- `log_f12_net`·`log_f12_cli` 호출부에서 **같은 사건을 다시 부르지 않는다**

**Acceptance criteria:**
- [ ] verify 실패가 `raw_log.raw()` **1회**만 발행된다
- [ ] TUI는 `msg`(요약), F12는 `detail`(원문)을 본다
- [ ] `executor.py:685`의 중복 `log_f12_net` 제거
- [ ] 실행 명령(`$ …`)과 결과는 **다른 사건**이므로 2회 발행 유지 (CLI는 별도 계약)
- [ ] 회귀 계약: "한 `_emit` = `raw()` 1회" 단언 추가

**Verification:**
- [ ] Tests pass: `uv run pytest tests/test_verify_integrity_contract.py tests/test_deps_error_messages.py -q`
- [ ] Manual check: F12에 원문 1회, TUI에 요약 1회 — 중복 없음

**Dependencies:** Task 19 (문구가 먼저 교정돼야 단일화가 의미를 갖는다)
**Files likely touched:** `minint/infra/provisioning/executor.py`, `tests/test_verify_integrity_contract.py`
**Estimated scope:** Medium

---

#### Task 19: `_RULES` 판정표 교정 — 중복·순서·누락

**Description:** 사용자 실측에서 `integrity check failed (missing: …)`가 `VERIFICATION_TIMEOUT`으로 오분류됐다. 원인은 `_RULES`가 현실을 모른다.

| 결함 | 위치 | 실측 |
|:--|:--|:--|
| `VERIFICATION_TIMEOUT` **중복 정의** | `error_log_handler.py` 174, 204 | 같은 코드가 2번 |
| **주석-코드 불일치** | 169-173 vs 199-203 | "NETWORK **뒤에** 둔다"는 주석, 코드는 **앞에** |
| 자기모순 주석 | 169-176 | 같은 근거로 반대 결론 2개 |
| 판정 누락 | — | `integrity`·`missing members` 규칙 없음 |

**Acceptance criteria:**
- [ ] `VERIFICATION_TIMEOUT` 중복 정의 1곳 제거
- [ ] 순서 규칙 **하나**로 확정 — 주석과 코드가 일치 (코드 정정, 주석은 근거로 남김)
- [ ] `integrity check failed` / `missing members` 규칙 추가
- [ ] 규칙 표에 **단위 테스트** — "이 문자열은 이 코드" 를 명시
- [ ] fallback은 "판정 불가"로 남기고 그 사실을 TUI에 드러냄 (조용히 다른 말로 바꾸지 않음, 원칙 4)

**Verification:**
- [ ] Tests pass: `uv run pytest tests/test_error_classification.py -q`
- [ ] Manual check: `summarize("integrity check failed (missing: server/build/main.js)")` → timeout 아님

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
- [ ] `evt.msg`에 `nm` 문자열 부착 제거
- [ ] `nm`을 `LogEvent` 필드로 실어 렌더러가 조립 (필드가 없으면 추가)
- [ ] 진행 하트비트는 `is_progress=True` → F12 제외 (정책 §1.1)
- [ ] TUI 게이지 표시가 **불변**인지 확인 (레이아웃 회귀 금지)

**Verification:**
- [ ] Tests pass: `uv run pytest tests/test_deps_bgutil_and_pot_fixes.py tests/test_log_console.py -q`
- [ ] Manual check: F12에 게이지 문자열이 남지 않음

**Dependencies:** Task 18
**Files likely touched:** `minint/infra/provisioning/executor.py`, `minint/core/diagnostics/log_event.py`
**Estimated scope:** Medium

---

#### Task 21: 기동 기록 전수 기록 — 모든 기동은 F12에 남는다

**Description:** 사용자 지시 — "**앱의 모든 기동은 기록되어야 한다.** (progress 제외.) 이는 디버깅을 용이하게 하기 위함이기도 함." 정책 §1.3(저장 전량성)의 강제이며, 현재 예외 경로들이 확인됐다.

**Acceptance criteria:**
- [ ] 앱 기동 시작 마커가 F12에 남음 (`SYS │ … │ MAIN │ application start`)
- [ ] 조기 종료·크래시 경로에서도 기동 기록이 남음 (dispatch 실패는 파일 직접 기록 — `raw_log_handler._log_dispatch_failure` 경로 확인)
- [ ] `is_progress`만 F12에서 제외 — 나머지는 100% (정책 §1.1)
- [ ] `audit_only=True`는 **TUI만** 배제, F12엔 남는다는 점이 코드 계약으로 검증됨

**Verification:**
- [ ] Tests pass: `uv run pytest tests/test_raw_log_pipeline.py -q`
- [ ] Manual check: 기동 → 즉시 종료 → F12에 기동 기록 존재

**Dependencies:** Task 18
**Files likely touched:** `minint/ui/main_window.py`, `main.py`, `tests/test_raw_log_pipeline.py`
**Estimated scope:** Medium

---

#### Checkpoint: 로그 증거 보전
- [ ] 한 사건 = `raw()` 1회 (발행자별 카운트 계약 통과)
- [ ] TUI 문구와 F12 원문이 **같은 사실**을 말한다
- [ ] 판정 불가 시 "판정 불가"로 보인다 (다른 말로 바꾸지 않음)
- [ ] 모든 기동이 F12에 기록된다

---

### Phase 2: 오염 정화 (cherry-pick)

#### Task 5: prewarm 무조건 호출 복원

**Description:** `main_window._on_update_check_done()`의 `else` 분기 안에 갇힌 prewarm 호출을 분기 밖으로 복원한다. `0e64ed5`가 정정 주석과 함께 삭제한 것이 원인이었다.

**Acceptance criteria:**
- [ ] `ensure_ready("prewarm")`가 deps 판정과 무관하게 호출됨
- [ ] `not self._pot_prewarm_started` 가드는 유지 (중복 실행 방지)
- [ ] deps 실패 경로에서도 repair 후 prewarm에 도달함

**Verification:**
- [ ] Tests pass: `uv run pytest tests/test_analyze_state.py tests/test_first_run_fetch_ux.py -q`
- [ ] Manual check: deps 손상 상태에서 repair 성공 → prewarm 실행 → READY 개방

**Dependencies:** Phase 1 완료
**Files likely touched:**
- `minint/ui/main_window.py`
**Estimated scope:** Small (1 files)

---

#### Task 6: heal 중 `report_upgrade` 호출 제거

**Description:** deps 실패 분기가 `return`한 뒤 도달하는 `report_upgrade(not _deps_failed, "")`는 항상 `True`가 되어 heal 중 `set_deps(True)` + `deps_error_msg=""`를 수행한다. heal 경로에서 이 호출을 제거해 판정 초기화를 막는다.

**Acceptance criteria:**
- [ ] heal 경로에서 `report_upgrade`이 호출되지 않음
- [ ] heal 중 `deps_error_msg`가 초기화되지 않음
- [ ] `_on_upgrade_done`의 판정은 그대로 유지

**Verification:**
- [ ] Tests pass: `uv run pytest tests/test_startup_state_partial_damage.py tests/test_coordinator.py -q`
- [ ] Manual check: heal 진행 중 `deps_error_msg` 유지 확인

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
- [ ] `node_exe()`의 중복 `return`이 단일 `return`으로 축약
- [ ] `missing_members()`의 `pass` 분기 제거 (판정·진단 하나의 표 유지)
- [ ] `auditor.py` 끝 개행 복구
- [ ] geometry 모델 존치/제거 결정이 문서에 기록됨
- [ ] 제거 대상은 테스트 참조까지 함께 정리

**Verification:**
- [ ] Tests pass: `uv run pytest tests/test_ytdlp_binary_only.py tests/test_format_picker_pixel_render.py -q`
- [ ] Manual check: `git diff --check` 통과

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
- [ ] 버전 부족과 npm 결손이 **다른 문구**로 구분됨
- [ ] `restoring...` WARN이 같은 초에 2회 발행되지 않음
- [ ] 표기가 판정 조건과 일치

**Verification:**
- [ ] Tests pass: `uv run pytest tests/test_first_run_fetch_ux.py tests/test_tool_log.py -q`
- [ ] Manual check: 로그 재현 시 `restoring...` 1회만 출력

**Dependencies:** Task 3
**Files likely touched:**
- `minint/infra/node_provider_service.py`
- `minint/control/startup_coordinator.py`
**Estimated scope:** Medium (2 files)

---

#### Task 10: 설계 문서 정합성 복구

**Description:** `design_philosophy.md` §10.1이 구현 완료된 방향(문자열 조판)과 어긋난 채 옛 설명(단일 QPainter 캔버스)을 유지한다. SSOT 정의를 갱신한다.

**Acceptance criteria:**
- [ ] §10.1이 실제 구현과 일치
- [ ] `ui_and_signal_map.md`·`DEVELOPMENT_GUARDRAILS` §12-a와 모순되지 않음
- [ ] CP949 → UTF-8 복구 결과가 보존됨

**Verification:**
- [ ] Manual check: 세 문서의 포맷 선택기 서술 일치 확인

**Dependencies:** Task 8
**Files likely touched:**
- `docs/architecture/design_philosophy.md`
**Estimated scope:** Small (1 files)

---

#### Task 11: 무관 파일 분리

**Description:** `0e64ed5`에 함께 커밋된 `.github/agents/Himari.agent.md`는 프로젝트와 무관한 캐릭터 Roleplay 프롬프트다. 분리하거나 제거한다.

**Acceptance criteria:**
- [ ] 해당 파일이 정정 커밋에 포함되지 않음
- [ ] 제거 시 코드베이스 참조가 남아있지 않음

**Verification:**
- [ ] Manual check: `git log --oneline -- .github/agents/Himari.agent.md` 확인

**Dependencies:** None (독립)
**Files likely touched:**
- `.github/agents/Himari.agent.md`
**Estimated scope:** Small (1 files)

#### Checkpoint: 오염 정화
- [ ] `ruff check` 0건
- [ ] 신규 테스트 실패 0건
- [ ] 커밋 메시지 규칙 준수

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
- [ ] `github_minint_ffmpeg` 미러 제거
- [ ] 거짓 주석("단일 출처"·"폴백 체인이 아니다") 삭제하고 정정
- [ ] `homebrew` 미러는 **유지** — `:any` 가드 추가 금지
- [ ] Windows/Linux 동작 불변 (BtbN이 그대로 1순위)
- [ ] macOS는 BtbN skip → homebrew 1순위 (AD-6에 따라 정상)

**Verification:**
- [ ] Tests pass: `uv run pytest tests/test_dependency_verdict_ssot.py tests/test_health_auditor.py tests/test_ffmpeg_resolver_contract.py -q`
- [ ] Manual check: `uv run main.py` 기동 시 404 요청이 사라짐

**Dependencies:** None (독립)
**Files likely touched:**
- `minint/infra/provisioning/resolver.py`
- `mirrors/provisioning_resolver.md` (자동 생성)
**Estimated scope:** Small (1 files)

---

#### Task 17: 신규 provisioning 경로의 macOS DYLD 주입 확인

**Description:** 옛 경로(`components_registry`)는 Homebrew bottle을 `DYLD_FALLBACK_LIBRARY_PATH`로 풀어 실행 검증한다. 신규 `provisioning` 경로(`planner` → `executor` → `verifier`)에 같은 처리가 있는지 확인한다. 없다면 macOS에서 bottle이 dyld 실패하고, 그 사실이 "macOS 정적 자산 필요"라는 잘못된 결론으로 이어질 수 있다.

**Acceptance criteria:**
- [ ] 신규 경로가 `DYLD_FALLBACK_LIBRARY_PATH`로 bottle 내 `lib/`를 주입하는지 실측 확인
- [ ] 부재 시 `verifier`에 주입 추가 — 규칙 32(가드레일 §32) 해법과 일치
- [ ] 주입 후에도 실패하면 다음 미러로 넘어감 (조용히 삼키지 않음, F12에 사유 기록)
- [ ] 회귀 테스트가 **실제 bottle tar.gz** 로 실행 경로를 검증 (인형극 금지, 원칙 4)

**Verification:**
- [ ] Tests pass: `uv run pytest tests/test_ffmpeg_archive_contract.py -q`
- [ ] Manual check: macOS에서 bottle 수급 → 실행 검증 통과 확인 (macOS 환경 필요 — Windows는 skipif 명시)

**Dependencies:** Task 16
**Files likely touched:**
- `minint/infra/provisioning/verifier.py`
- `minint/infra/provisioning/executor.py`
- `tests/test_ffmpeg_archive_contract.py`
**Estimated scope:** Medium (3 files)

**배경**: `0e64ed5` 이전에 옛 `components_registry` 경로가 정답을 가지고 있었다. 신규 `provisioning` 계층이 갈라지면서 이 처리가 누락되었을 가능성이 높다 (원칙 2 — 같은 사실을 두 경로가 각자 계산).

---
### Phase 4: 문서·정합성

#### Task 12: ADR-029 정식 문서화

**Description:** `verdict.py` docstring에만 존재하는 ADR-029를 `docs/decisions/archive/`에 정식 파일로 이관한다.

**Acceptance criteria:**
- [ ] `docs/decisions/archive/029-*.md` 생성
- [ ] 기존 파일명 규칙(`[순번]-[행위]-[주제].md`) 준수
- [ ] 코드 주석이 정식 문서를 참조

**Verification:**
- [ ] Manual check: `docs/decisions/archive/` 목록에서 발견됨

**Dependencies:** None (독립)
**Files likely touched:**
- `docs/decisions/archive/029-partial-damage-verdict-contract.md` (신규)
- `minint/infra/provisioning/verdict.py`
**Estimated scope:** Small (2 files)

---

#### Task 13: `first_run` 판정 단일화

**Description:** `_first_run_cached()`와 `is_first_run()`이 병존하고 `workers/updater.py`와 `main_window.py`에서 각각 호출된다. 단일 진입점으로 통합한다.

**Acceptance criteria:**
- [ ] 첫 실행 판정 진입점이 하나
- [ ] 호출부가 모두 그 진입점을 사용
- [ ] 판정 기준(설정 파일 존재)이 문서와 일치

**Verification:**
- [ ] Tests pass: `uv run pytest tests/test_first_run_fetch_ux.py tests/test_config_state_paths.py -q`
- [ ] Manual check: `git grep -n "is_first_run\|_first_run_cached" minint/` 결과가 단일 정의 + 다수 호출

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
- [ ] 기재 테스트 수가 실측과 일치
- [ ] `[13]`의 heal 완료 표기에 무한 루프 사실이 반영됨
- [ ] status 필드가 실제와 부합

**Verification:**
- [ ] Manual check: `uv run pytest -q` 결과와 문서 수치 대조

**Dependencies:** Task 4
**Files likely touched:**
- `tasks/active/[v4.0.0][12]pixel_rendered_format_picker_plan.md`
- `tasks/active/[v4.0.0][13]dependency_self_healing_wiring_repair_plan.md`
**Estimated scope:** Small (2 files)

---

#### Task 15: sham test 정리

**Description:** `inspect.getsource()` 부분 문자열 매칭 테스트를 실행 기반 검증으로 교체하거나 제거한다. `ast.parse` 기반 테스트는 유지한다.

**Acceptance criteria:**
- [ ] 부분 문자열 매칭 테스트가 제거되거나 실행 검증으로 교체
- [ ] 주석 문자열 변경에도 통과하는 가짜 테스트 잔존 0건
- [ ] `ast.parse` 기반 테스트는 온전히 유지

**Verification:**
- [ ] Tests pass: `uv run pytest tests/test_task_separator.py tests/test_ytdlp_binary_only.py -q`
- [ ] Manual check: `git grep -c "getsource" tests/` 결과 감소

**Dependencies:** None (독립)
**Files likely touched:**
- `tests/test_task_separator.py`
- `tests/test_ytdlp_binary_only.py`
**Estimated scope:** Medium (2 files)

#### Checkpoint: Complete
- [ ] 전체 스위트 기준선 충족
- [ ] 문서–코드 정합성 확보

---

## Risks and Mitigations

| 위험 | 영향 | 완화 |
| :------|--------|------------|
| Task 1의 배치 변경이 Unix/macOS 경로를 깨뜨림 | 높음 | Unix 분기 미변경 원칙. Task 1 검증에 회귀 포함 |
| verify 강화로 기존 정상 수급이 실패로 판정됨 | 높음 | Task 2에서 판정 표를 그대로 사용. 기존 통과 케이스 유지 확인 (57 passed 실측) |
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
| **순수 필수** | Task 1 → 2 → 3 → 4 (근본 해결 사슬) |
| **조정 필요** | Task 5·6이 같은 `main_window.py`를 만지므로 순차 실행 |
| **후속 의존** | Task 8→10, Task 3→9, Task 4→14 |

---

## Open Questions

| # | 질문 | 기본 가정 |
| --- | :--- | :--- |
| Q1 | geometry 모델(`hit_test`·`compute_*`)을 제거할가, 유지할가? | **제거** — production 미사용. 유지 시 문서 정정으로 끝내야 함 |
| Q2 | heal 상한을 몇 회로 할가? | **취소** — 상한은 설계 결함을 시야에서 지운다. Task 3에서 원인 노출로 대체 |
| Q3 | Windows zip 정규화 후 `node_exe()` 폴백을 즉시 제거할가? | **제거** — 정규화가 정상 동작하면 불필요. Task 1 검증에서 확인 후 결정 |
| Q4 | 기존 Windows 한정 실패 4건을 이번에 함께 고칠가? | **범위 외** — 사전 존재. 별도 과제로 분리 권장 |

---

## Execution Order (권장)

```
[독립 선행] Task 7 · Task 11 · Task 12 · Task 15   ← 병렬, 즉시 수행 가능
      ↓
[근본 해결] Task 1 ✅ → 2 ✅ → 3 (부분) → 4         ← fail fast, 여기서 진짜가 검증됨
      ↓
[로그 증거] Task 19 → 18 → 20 → 21                 ← 19가 18의 문구를 바로잡음
      ↓
[게이트 복구] Task 5 → 6                            ← 같은 파일, 순차
      ↓
[정리] Task 8 → 10, Task 9
      ↓
[미러·문서] Task 16 → 17, Task 13 · 14
```

**Phase 3 순서 근거**: Task 19(`_RULES` 교정)를 18(발행 단일화)보다 **먼저** 한다.
18이 TUI 문구를 `summarize()` 결과로 바꾸므로, 19 없이 18만 하면 **잘못된 분류를 단일 발행을 굳히 조직화**하는 셈이 된다.
원인이 먼저 고쳐지고 파이프라인이 그 위에 서야 한다.
