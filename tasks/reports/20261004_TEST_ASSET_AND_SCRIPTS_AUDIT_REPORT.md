# 📘 [REPORT] 테스트 및 진단 스크립트 자산 전수 결함 조사 및 역사적 배경 분석 보고서

> **문서 번호**: `REPORT-20261004-TEST-ASSET-AUDIT-01`  
> **문서 상태**: 공식 감사 완료 (Official Audit Completed)  
> **생성 일자**: 2026-10-04  
> **조사 대상**: 전체 테스트 자산 (`tests/` 78개 테스트 모듈) 및 운영·진단 스크립트 자산 (`scripts/` 18개 스크립트)  
> **조사 목적**: v4.0.0 대규모 리팩토링 진입 전 회귀 방패(Safety Net) 자산의 무결성 전수 검증, 각 스크립트의 역사적 탄생 배경(커밋/CHANGELOG/ADR-020) 추적, `TESTING_GUIDE.md` 8대 원칙 및 6대 매트릭스 기준의 잠재 결함 색출  
> **기준선**: pytest `954 passed, 8 skipped, 19 failed` / `ruff check` 0건 (Zero Tolerance) / `compileall` exit 0 / `sync_mirrors --check` exit 0

---

## 1. 종합 요약 (Executive Summary)

v4.0.0 [1]~[5] 플랜을 통해 프로젝트 네임스페이스 단일화, 4계층 아키텍처 정립, Minint 패키지 리브랜딩, 문서 일치성 회복, 린터 부채 363건 박멸이 완수되었다. 본 조사는 본격적인 비즈니스 로직 리팩토링에 돌입하기 전, **코드베이스의 회귀를 물리적으로 방어하는 핵심 자산인 `tests/`와 `scripts/`의 실질적 신뢰성**을 전수 감사하기 위해 수행되었다.

특히 `scripts/` 디렉터리에 위치한 18개 스크립트는 **"애플리케이션 직접 기동 없이 프로브(Probe)·하네스(Harness)로 런타임 의존성 결함 및 자가치유(Self-Healing) 핵심 로직을 검증하는 자산"**이다. 본 감사에서 이들 스크립트를 실제 Windows 런타임(`uv run python scripts/<script>.py`)에서 전수 기동·검증한 결과, **Windows 콘솔 CP949 인코딩 크래시 8건, POSIX 명령어(`lsof`) 의존 실패 1건, 가드레일 §3-37 위반 소스코드 텍스트 매칭 1건, 결함 탐지 시 무음 성공(`exit 0`) 2건, 사전조건 부재 시 `TypeError` 1건** 등 심각한 잠복 결함들이 확인되었다.

### 1.1 스크립트 자산 18종 결함 검출 요약

| 평가 축 (Axis) | 위반 건수 | 주요 증상 | 핵심 영향 |
| :--- | :---: | :--- | :--- |
| **[C1] 실행 및 인코딩 무결성** | **8건** | Windows 콘솔에서 `\u2014` (em-dash), 유니코드 출력 시 `UnicodeEncodeError` | Windows 환경에서 프로브가 즉시 크래시되어 실행 불가 |
| **[C2] 크로스 플랫폼 이식성** | **2건** | `lsof -ti`, `os.kill(SIGKILL)`, `os.chmod(0o755)` 등 POSIX 전용 호출 | Windows 환경에서 `WinError 2` 프로세스 종료 실패 |
| **[C3] 단언 순수성 (Anti-Sham)** | **1건** | `read_text()`로 프로덕션 파일 소스코드 문자열 검색 검사 | 가드레일 §3-37 위반, 실제 런타임 동작 미검증 |
| **[C4] 종료 코드 정합성** | **2건** | 결함 탐지(`fails` 누적, 불일치 발생)에도 `sys.exit(1)` 없이 `exit 0` 반환 | 결함이 발생해도 CI/러너가 통과로 오인 (Silent False-Green) |
| **[C5] 샌드박스 및 비파괴성** | **3건** | 실제 의존성 0바이트 방치, 기존 로그 덮어쓰기, 로컬 자산 직접 변조 | 검증 실패 시 로컬 개발 머신의 실제 바이너리/로그 영구 손상 |
| **[C6] 방어적 사전조건 가드** | **1건** | `built_server_js()`가 `None`일 때 `Path(None)` 호출 | 빌드 전 상태에서 `TypeError` 크래시 |

---

## 2. 평가 프레임워크 (Evaluation Framework)

### 2.1 `TESTING_GUIDE.md` 개정 8대 원칙
본 감사에 앞서 사용자의 승인을 받아 [`TESTING_GUIDE.md`](../../docs/guides/TESTING_GUIDE.md) 제3장을 기존 5대 원칙에서 **8대 원칙**으로 전면 확장·반영하였다:

1. **100% Green 및 프로세스 종료 코드(Exit Code) 정합성 원칙**: 결함 발생 시 반드시 `sys.exit(1)` 반환 (무음 성공 영구 금지).
2. **런타임 및 시그널 직접 검증 원칙 (눈속임 테스트 영구 금지)**: `inspect.getsource()` 또는 `read_text()` 소스코드 검색 금지 (가드레일 §3-37).
3. **크로스 플랫폼 실행 및 인코딩 무결성 원칙**: `@pytest.mark.skipif`, 타 OS CLI 호출 금지, **Windows 콘솔(CP949) `sys.stdout.reconfigure(encoding="utf-8")` 강제**.
4. **스모크 하네스 비동기 생존 및 논블로킹 회수 원칙**: 모달 블로킹 방어, 1초 내 안전 회수 (가드레일 §3-38).
5. **하드 슬립 지양 및 결정론적 동기화 원칙**: 임의의 `time.sleep()` 배제, 이벤트 루프 펌핑/조건 폴링.
6. **비파괴적 프로빙 및 샌드박스 원복(Idempotent Sandboxing) 원칙**: 로컬 프로덕션 자산 영구 훼손 금지, `TemporaryDirectory` 및 `try...finally` 100% 원복 보장.
7. **방어적 사전조건 및 실행 가능성 가드(Precondition Guard) 원칙**: 산출물 부재 시 우아한 SKIP/안내 처리 (`NoneType` 크래시 방지).
8. **구조화된 결과 직접 단언 원칙 (Anti-Log-Parsing Assertion)**: 가드레일 §3-48 준수, 로그 문자열 파싱 단언 금지 및 구조화된 결과 객체/코드 단언.

### 2.2 스크립트 전용 6대 결함 평가 매트릭스 ([C1] ~ [C6])
- **[C1] 실행 및 인코딩 무결성**: 단독 실행 시 크래시 없는가?
- **[C2] 크로스 플랫폼 이식성**: Windows/macOS 양쪽에서 동작하는가?
- **[C3] 단언 순수성 (Anti-Sham)**: 실객체 동작을 검증하는가?
- **[C4] 종료 코드 정합성**: 실패 시 명확히 `exit 1`인가?
- **[C5] 샌드박스 및 비파괴성**: 환경 오염 없이 원복되는가?
- **[C6] 방어적 사전조건 가드**: 산출물 미존재 시 크래시 없는가?

---

## 3. 스크립트 자산 18종 전수 조사 및 역사적 배경 추적

Git 히스토리(`git log`)와 `CHANGELOG.md`, 그리고 `docs/decisions/ADR-020-runtime-fault-structural-signals.md`를 추적한 결과, `scripts/` 내 파일들은 **두 가지 상이한 역사적 계통**으로 나뉜다:
1. **계통 A: 프로젝트 수명주기 전반에 걸친 상시 운영·인프라 자산 (5종)**
2. **계통 B: ADR-020 런타임 의존성 결함 감지 및 자가치유 실증 자산군 (13종)**

---

### 3.1 계통 A: 상시 운영 및 인프라 자산군 (5종)

#### 1. `smoke_test.py` (GUI 및 핵심 컴포넌트 1초 무결점 하네스)
- **탄생 커밋 및 일자**: v3.12 레거시부터 존재 (`99f2614` 2026-10-01 scripts/로 이동).
- **역사적 배경**:
  - `CHANGELOG.md` (v3.13.0): 오프스크린 환경에서 `MainWindow` 인스턴스화, 다이얼로그 4종, 워커 수명주기 생존을 1초 내에 검증하는 대표 스모크 하네스.
  - `CHANGELOG.md` 1604행: 과거 Windows 리다이렉트 시 CP949 `UnicodeEncodeError` 문제가 이미 발생하여, 상단 34~40행에 `sys.stdout/stderr.reconfigure(encoding="utf-8")` 방어 코드가 구축된 유일한 모범 스크립트.
- **실측 평가**: **6대 축 100% 통과 (PASS)**.
- **판정 및 권고**: **영구 핵심 자산 (유지)**. CI 외 로컬 필수 검증 하네스로 지속 유지.

#### 2. `sync_mirrors.py` (문서 미러 단방향 자동 동기화 도구)
- **탄생 커밋 및 일자**: v3.5부터 존재 (`99f2614` 2026-10-01 이동, `896bec2` 2026-10-03 고아 탐지 추가).
- **역사적 배경**:
  - `.py` 소스코드를 `mirrors/*.md` 마크다운으로 동기화하는 SSOT 유지 관리 스크립트.
  - CI `.github/workflows/test.yml`의 `Mirrors` job에서 `--check` 플래그로 0건 래칫 검증 중.
- **실측 평가**: **6대 축 100% 통과 (PASS)**.
- **판정 및 권고**: **영구 핵심 자산 (유지)**. 신규 추가/승격되는 모듈은 `MIRROR_MODULES`에 지속 등록 필요.

#### 3. `bump_version.py` (버전 일괄 동기화 도구)
- **탄생 커밋 및 일자**: v3.5부터 존재 (`99f2614` 2026-10-01 이동).
- **역사적 배경**: `pyproject.toml`, `config.py`, `__init__.py`, `README.md`, `HANDOVER.md` 5개 파일의 버전을 원자적으로 갱신하는 릴리스 도구.
- **실측 평가**: **6대 축 100% 통과 (PASS)**.
- **판정 및 권고**: **영구 핵심 자산 (유지)**.

#### 4. `app_pilot_hook.py` & 5. `qt_pilot_server.py` (GUI 자동화 테스트 인프라)
- **탄생 커밋 및 일자**: `99f2614` (2026-10-01) 및 `5b10d33` (2026-10-02).
- **역사적 배경**: qt-pilot MCP 서버 및 GUI 조작 자동화를 위한 IPC 훅.
- **실측 평가**: 실행 및 인코딩 이상 없음. 단, MCP 연동 시에만 기동되는 성격.
- **판정 및 권고**: **도구 인프라 자산 (유지)**.

---

### 3.2 계통 B: ADR-020 자가치유(Self-Healing) 실증 자산군 (13종)

> **ADR-020 역사적 배경 (2026-09-30 ~ 2026-10-01)**:  
> 종전에는 바이너리 손상이나 실행 불가 시 `except Exception`에서 에러가 삼켜지거나 단순 문자열로만 남아 앱이 복구(heal)를 발동하지 못했다. 이를 해결하기 위해 `OSError(ENOEXEC)` 등 구조적 예외를 상위로 전파하고, `Result.code` 및 `DepSignal`로 감지하여 오케스트레이터가 재수급(heal)하도록 전면 개편했다. 이 과정에서 **손상 주입·신호 관측·가설 검증을 위해 13개의 프로브/검증 스크립트가 집중 생성**되었다.

#### 6. `heal_matrix.py` (29개 삭제/손상 시나리오 자가치유 종합 드라이버)
- **탄생 커밋 및 일자**: `55fda19` (2026-09-30), `bc103b2` (2026-10-03 복원).
- **역사적 배경**: 4대 의존성(ffmpeg, node, ytdlp, bgutil)에 대해 8개 손상 모드를 주입하고 복구되는지 검증하는 77KB 초대형 하네스.
- **실측 결함**:
  - **[C5 위반]**: 실제 로컬 설치 경로의 컴포넌트를 직접 삭제/0바이트화하고 복구함. 테스트 도중 강제 종료되거나 예외 발생 시 로컬 개발 자산이 파손될 위험 내포.
  - **[C1 잠재]**: 도움말/로그에 유니코드(`✅`, `❌`, `—`)가 다수 포함되어 Windows 터미널에서 글자 깨짐 발생.
- **판정 및 권고**: **핵심 드라이버 자산 (수리 및 유지)**. 격리 임시 디렉터리(`tempfile`) 기반 샌드박스 주입 구조로 리팩토링 및 CP949 UTF-8 인코딩 방어 필요.

#### 7. `verify_not_installed.py` (NOT_INSTALLED 코드 단독 heal 검증)
- **탄생 커밋 및 일자**: `41c57c6` (2026-09-30).
- **역사적 배경**: `YtdlpError` 6개 코드 중 오직 `NOT_INSTALLED`만 heal 대상임을 증명.
- **실측 결함**:
  - **[C1 위반]**: 34행 `print("6/6 통과 — NOT_INSTALLED만 heal 대상")`에서 em-dash `\u2014`로 인해 Windows 콘솔에서 `UnicodeEncodeError` 즉시 크래시.
- **판정 및 권고**: **단위 테스트 승격 대상 (`tests/test_dep_fault_signal.py`)**. 로직이 35줄로 매우 단순하므로 `pytest` 테스트 함수로 이전하고 스크립트는 폐기 권장.

#### 8. `verify_log_append.py` (bgutil_server.log O_APPEND 보존 검증)
- **탄생 커밋 및 일자**: `7ae90b7` (2026-09-30).
- **역사적 배경**: 스폰 시 `open(..., "w")`로 인해 로그가 잘려나가는 문제를 `O_APPEND` 모드로 해결했음을 검증.
- **실측 결함**:
  - **[C2 위반]**: 50행 `subprocess.run(["lsof", "-ti", f":{DEFAULT_PORT}"])` 호출로 Windows에서 `WinError 2` 크래시 발생 및 실패 (`exit 1`).
  - **[C3 위반]**: 21~25행 `src = Path(ps.__file__).read_text(); ok = '"a", encoding="utf-8"' in src` — **가드레일 §3-37 정면 위반 (소스코드 문자열 검색 검사)**.
  - **[C5 위반]**: 실제 `bgutil_server.log`를 임의 텍스트로 덮어씀.
- **판정 및 권고**: **즉각 수리 후 `tests/` 단위 테스트 승격 대상**. 소스코드 검색을 제거하고 `tmp_path` 기반 파일 모드/추가 기록 검증으로 전환.

#### 9. `verify_mainjs_zero.py` (main.js 0바이트 스폰 전 stat 조기 차단 검증)
- **탄생 커밋 및 일자**: `c6f1d52` (2026-09-30, ADR-020 결정 7).
- **역사적 배경**: node 실행 결과로는 main.js 0바이트와 정상 종료(`exit 0`)를 구분할 수 없어, 스폰 전 `build_artifact_intact()`로 0.03ms 만에 조기 차단함을 검증.
- **실측 결함**:
  - **[C6 위반]**: 20행 `JS = ps.built_server_js()`가 로컬 빌드물 부재 시 `None`을 반환하는데, 25행에서 `Path(JS)`를 호출하여 `TypeError: argument should be a str..., not 'NoneType'` 런타임 크래시 발생.
- **판정 및 권고**: **사전조건 가드 보강 후 `tests/test_pot_server_timeout.py`로 승격 권장**.

#### 10. `verify_result_codes.py` (heal 6단계 문자열 대신 code 구조화 검증)
- **탄생 커밋 및 일자**: `6def61d` (2026-09-30, ADR-020 결정 6).
- **역사적 배경**: 에러 문자열 파싱 대신 `Result.code` 및 `healable` 불변식 검증 (가드레일 §3-48 준수 검증).
- **실측 결함**:
  - **[C1 위반]**: 11행 `print("=== 1. healable ... \u2014 ... ===")`에서 em-dash로 인한 `UnicodeEncodeError` 크래시.
- **판정 및 권고**: **단위 테스트 승격 대상 (`tests/test_provisioning_stdlib.py`)**.

#### 11. `verify_rethrow.py` (3곳 OSError 구조 신호 전파 검증)
- **탄생 커밋 및 일자**: `55fda19` (2026-09-30).
- **역사적 배경**: `OSError(ENOEXEC)`가 삼켜지지 않고 오케스트레이터까지 re-raise되는지 검증.
- **실측 결함**:
  - **[C1 위반]**: 27행 `print("!! node 없음 \u2014 수급 후 다시 실행")`에서 em-dash로 인한 `UnicodeEncodeError` 크래시.
  - **[C2 위반]**: 40행 `os.chmod(p, 0o755)` 등 POSIX 실행 권한 의존.
- **판정 및 권고**: **크로스 플랫폼 가드 보강 후 단위 테스트 승격 권장**.

#### 12. `probe_node_delete.py` (node 바이너리 삭제 L0 공백 검증)
- **탄생 커밋 및 일자**: `6b96bdf` (2026-09-30, ADR-020 결정 8).
- **역사적 배경**: node 바이너리만 삭제되었을 때 게이트가 놓치던 L0 공백을 실측한 프로브.
- **실측 결함**:
  - **[C1 위반]**: 36행 em-dash로 인한 `UnicodeEncodeError` 크래시.
  - **[C4 위반]**: 결함이 발생하여 59행 `if fails:`로 진입해도 **`sys.exit(1)`이 없어 `exit 0`으로 종료됨 (Silent False-Green)**.
- **판정 및 권고**: **`exit 1` 보강 및 단위 테스트 승격**.

#### 13. `probe_partial_damage.py` (손상 주입 시 L0/L1 신호 검증)
- **탄생 커밋 및 일자**: `55fda19` (2026-09-30).
- **역사적 배경**: node 및 bgutil 손상 모드별 신호 관측.
- **실측 결함**:
  - **[C4 위반]**: 실행 시 "탐지 결함: 2건 / 9건"이 발생했음에도 `exit 0`으로 종료됨.
- **판정 및 권고**: **정리 또는 정규 단위 테스트 편입**.

#### 14. `probe_partial_real.py` (실제 파일 손상 주입 프로브)
- **탄생 커밋 및 일자**: `41c57c6` (2026-09-30).
- **실측 결함**: **[C1 위반]** 70행 em-dash로 인한 `UnicodeEncodeError` 크래시.

#### 15. `survey_dep_signals.py` (의존성 신호 전수 서베이)
- **탄생 커밋 및 일자**: `55fda19` (2026-09-30).
- **실측 결함**: **[C1 위반]** 69행 em-dash로 인한 `UnicodeEncodeError` 크래시.

#### 16. `verify_case_contracts.py` (드라이버 CASES 15건 사전 계약 검증)
- **탄생 커밋 및 일자**: `e656a0f` (2026-10-01).
- **실측 결함**: **[C1 위반]** 31행 em-dash로 인한 `UnicodeEncodeError` 크래시.

#### 17. `verify_cases_live.py` (드라이버 CASES 15건 손상 후 실기동 검증)
- **탄생 커밋 및 일자**: `e656a0f` (2026-10-01).
- **실측 결함**:
  - **[C5 위반]**: 65~68행 "0바이트는 heal이 되돌려야 한다"며 일부 파일 복구를 생략하여 로컬 개발 환경 훼손 위험.

#### 18. `analyze_case_gaps.py` (드라이버 CASES 15건 갭 분석)
- **탄생 커밋 및 일자**: `e656a0f` (2026-10-01).
- **실측 결함**: **[C1 위반]** 26행 em-dash로 인한 `UnicodeEncodeError` 크래시.

---

## 4. 스크립트 전수 6대 결함 매트릭스 채점표

| 번호 | 스크립트 파일명 | 역사적 계통 | [C1] 인코딩 | [C2] 크로스OS | [C3] 순수단언 | [C4] Exit코드 | [C5] 샌드박스 | [C6] 사전조건 | 최종 종합 판정 |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| 1 | `smoke_test.py` | 계통 A (상시) | ✅ PASS | ✅ PASS | ✅ PASS | ✅ PASS | ✅ PASS | ✅ PASS | **완전 무결 (PASS)** |
| 2 | `sync_mirrors.py` | 계통 A (상시) | ✅ PASS | ✅ PASS | ✅ PASS | ✅ PASS | ✅ PASS | ✅ PASS | **완전 무결 (PASS)** |
| 3 | `bump_version.py` | 계통 A (상시) | ✅ PASS | ✅ PASS | ✅ PASS | ✅ PASS | ✅ PASS | ✅ PASS | **완전 무결 (PASS)** |
| 4 | `app_pilot_hook.py` | 계통 A (도구) | ✅ PASS | ✅ PASS | ✅ PASS | ✅ PASS | ✅ PASS | ✅ PASS | **완전 무결 (PASS)** |
| 5 | `qt_pilot_server.py` | 계통 A (도구) | ✅ PASS | ✅ PASS | ✅ PASS | ✅ PASS | ✅ PASS | ✅ PASS | **완전 무결 (PASS)** |
| 6 | `heal_matrix.py` | 계통 B (ADR-020) | ⚠️ 주의 | ✅ PASS | ✅ PASS | ✅ PASS | ❌ 결함 | ✅ PASS | **수리 필요 (FAIL)** |
| 7 | `verify_not_installed.py` | 계통 B (ADR-020) | ❌ 크래시 | ✅ PASS | ✅ PASS | ✅ PASS | ✅ PASS | ✅ PASS | **수리 필요 (FAIL)** |
| 8 | `verify_log_append.py` | 계통 B (ADR-020) | ✅ PASS | ❌ 크래시 | ❌ 눈속임 | ✅ PASS | ❌ 결함 | ✅ PASS | **치명적 결함 (FAIL)** |
| 9 | `verify_mainjs_zero.py` | 계통 B (ADR-020) | ✅ PASS | ✅ PASS | ✅ PASS | ✅ PASS | ✅ PASS | ❌ 크래시 | **수리 필요 (FAIL)** |
| 10 | `verify_result_codes.py` | 계통 B (ADR-020) | ❌ 크래시 | ✅ PASS | ✅ PASS | ✅ PASS | ✅ PASS | ✅ PASS | **수리 필요 (FAIL)** |
| 11 | `verify_rethrow.py` | 계통 B (ADR-020) | ❌ 크래시 | ⚠️ 주의 | ✅ PASS | ✅ PASS | ✅ PASS | ✅ PASS | **수리 필요 (FAIL)** |
| 12 | `probe_node_delete.py` | 계통 B (ADR-020) | ❌ 크래시 | ✅ PASS | ✅ PASS | ❌ 무음성공 | ✅ PASS | ✅ PASS | **수리 필요 (FAIL)** |
| 13 | `probe_partial_damage.py`| 계통 B (ADR-020) | ✅ PASS | ✅ PASS | ✅ PASS | ❌ 무음성공 | ✅ PASS | ✅ PASS | **수리 필요 (FAIL)** |
| 14 | `probe_partial_real.py` | 계통 B (ADR-020) | ❌ 크래시 | ✅ PASS | ✅ PASS | ✅ PASS | ⚠️ 주의 | ✅ PASS | **수리 필요 (FAIL)** |
| 15 | `survey_dep_signals.py` | 계통 B (ADR-020) | ❌ 크래시 | ✅ PASS | ✅ PASS | ✅ PASS | ✅ PASS | ✅ PASS | **수리 필요 (FAIL)** |
| 16 | `verify_case_contracts.py`| 계통 B (ADR-020) | ❌ 크래시 | ✅ PASS | ✅ PASS | ✅ PASS | ✅ PASS | ✅ PASS | **수리 필요 (FAIL)** |
| 17 | `verify_cases_live.py` | 계통 B (ADR-020) | ✅ PASS | ✅ PASS | ✅ PASS | ✅ PASS | ❌ 비복구 | ✅ PASS | **치명적 결함 (FAIL)** |
| 18 | `analyze_case_gaps.py` | 계통 B (ADR-020) | ❌ 크래시 | ✅ PASS | ✅ PASS | ✅ PASS | ✅ PASS | ✅ PASS | **수리 필요 (FAIL)** |

---

## 5. 테스트 스위트(`tests/` 78개) 무결성 상태 점검

린터 부채 복구 플랜(`[v4.0.0][5]`)을 통해 `tests/` 내부의 상시 참 단언(`test_coordinator.py`의 `PLW0129`) 및 Pyright 정적 오류는 전수 수리되었다. 그러나 대규모 리팩토링 대비 관점에서 다음 잠재 리스크를 확인하였다:

1. **테스트 내 고정 슬립(`time.sleep`) 잔재**:
   - `tests/test_live_recorder.py`, `tests/test_cleanup.py`, `tests/test_gate_watchdog.py` 등 일부 비동기 테스트에서 `time.sleep(0.1)`~`time.sleep(0.5)`가 사용되고 있음.
   - 원칙 5(결정론적 동기화)에 따라 이벤트 루프 펌핑 또는 조건 폴링으로 점진적 정돈 권장.
2. **플랫폼 격리 가드(`@pytest.mark.skipif`) 현황**:
   - Windows 전용 테스트(`test_deps_windows_loop.py`) 및 macOS 전용 테스트에 skipif 가드가 적절히 배선되어 있어 Windows 실행 기준선 `19 failed`(B0 기존 결함과 100% 일치)를 안정적으로 유지 중.
3. **가짜 뷰(Sham View) 및 `inspect.getsource` 완전 박멸 확인**:
   - 가드레일 §3-37 위반 코드가 `tests/` 내에는 전무함을 재확인함.

---

## 6. 결론 및 향후 조치 로드맵 권고 (Actionable Recommendations)

### 6.1 핵심 진단 결론
1. `scripts/`의 13개 프로브/검증 스크립트는 **ADR-020 설계 시점에 임시/실증 목적으로 작성된 일회성 성격**이 강하며, Windows 콘솔 UTF-8 처리 및 크로스 플랫폼 표준화가 누락되어 방치되었다.
2. 반면 이들이 검증하고 있는 로직(main.js 0바이트 차단, `NOT_INSTALLED` 단독 heal, `Result.code` 불변식, re-raise 구조 신호)은 **향후 대규모 리팩토링 시 반드시 보호받아야 할 핵심 비즈니스 계약**이다.
3. 따라서 이 검증 로직들이 스크립트에 파편화되어 있으면 CI에서 실행되지도 않고, Windows에서 크래시되므로 회귀 방패로서 기능할 수 없다.

### 6.2 권고 로드맵 (2단계 전환 전략)

```mermaid
flowchart TD
    A["scripts/ 18개 전수 감사 완료"] --> B["계통 A: 상시 인프라 (5종)"]
    A --> C["계통 B: ADR-020 실증 자산 (13종)"]
    
    B --> B1["영구 유지 및 CI 래칫 보존 (smoke_test, sync_mirrors 등)"]
    
    C --> C1["[전략 1] 핵심 계약 5종 → tests/ 정규 단위 테스트로 승격"]
    C --> C2["[전략 2] 대형 하네스 1종(heal_matrix.py) → 8대 원칙 규격으로 수리"]
    C --> C3["[전략 3] 중복·임시 프로브 7종 → 안전 폐기 및 scripts 정리"]
    
    C1 --> D["CI Pytest 게이트웨이에서 매 PR 자동 회귀 방어"]
    C2 --> E["필요 시 수동 기동 가능한 견고한 오프라인 하네스 완성"]
    C3 --> F["코드베이스 경량화 및 부채 원천 소멸"]
```

1. **[승격 (Promote)] 핵심 검증 스크립트 5종을 `tests/` 단위 테스트로 이전**:
   - `verify_not_installed.py` $\rightarrow$ `tests/test_dep_fault_signal.py` 편입
   - `verify_mainjs_zero.py` $\rightarrow$ `tests/test_pot_server_timeout.py` 편입
   - `verify_result_codes.py` $\rightarrow$ `tests/test_provisioning_stdlib.py` 편입
   - `verify_rethrow.py` $\rightarrow$ `tests/test_dep_fault_signal.py` 편입
   - `verify_log_append.py` $\rightarrow$ 소스코드 검색 제거 후 `tests/test_pot_server.py` 편입
   - *효과*: CI `Pytest` job에서 매 커밋마다 자동으로 100% 검증되어 영구 회귀 방패로 승격됨.
2. **[수리 (Heal)] 대형 하네스 `heal_matrix.py`의 8대 원칙 수리**:
   - UTF-8 stdout 강제(`sys.stdout.reconfigure`) 적용.
   - 실제 자산 훼손 대신 격리 디렉터리(`tempfile`) 기반 모의 손상 또는 안전 샌드박스 원복 보장.
3. **[정리 (Retire)] 중복/임시 프로브 7종 정리**:
   - 단위 테스트로 승격이 완료된 후, 파편화된 임시 프로브(`probe_*.py`, `verify_cases_live.py` 등)는 역할을 다했으므로 `scripts/`에서 안전하게 제거하여 유지보수 부채를 근원 소멸.

위 전략을 바탕으로 후속 작업 계획을 수립하고 대규모 리팩토링 전 테스트 자산의 정합성을 완벽하게 매듭지을 것을 제안합니다.
