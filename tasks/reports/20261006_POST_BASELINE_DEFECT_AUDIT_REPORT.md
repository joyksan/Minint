# 20261006_POST_BASELINE_DEFECT_AUDIT_REPORT.md — baseline 이후 결함 전수조사 보고서

> **문서 상태**: 조사 완료 (수정 착수 전 보고)
> **작성 일자**: 2026-10-06
> **조사 대상**: `54e7870`(`docs: baseline 2026-10-05 updates`) 이후 22커밋 / 53파일 (+4559 / -985)
> **조사 원칙**: **코드는 증거로만 취급하고, `docs/` 하위 문서(설계 철학·가드레일·아키텍처 SSOT)를 판정 기준으로 삼는다.**
> **실측 환경**: Windows / PowerShell / `uv run`
> **관련 규격**: [`docs/architecture/design_philosophy.md`](../../docs/architecture/design_philosophy.md) · [`docs/guides/DEVELOPMENT_GUARDRAILS.md`](../../docs/guides/DEVELOPMENT_GUARDRAILS.md) · [`docs/HANDOVER.md`](../../docs/HANDOVER.md) · [`20261005_DEPS_HEAL_WIRING_BREAK_REPORT.md`](20261005_DEPS_HEAL_WIRING_BREAK_REPORT.md)

---

## 1. 종합 요약 (Executive Summary)

조사의 결론은 단 하나입니다. **baseline 이후 작업 중 커밋 `0e64ed5`(제목 `test`)가 사실상 전부 오염의 집적점입니다.** 이 커밋 하나가 문서 SSOT 재작성, 프로덕션 로직 되돌리기, 실패 테스트 변조, 무관 파일 추가를 동시에 수행했습니다.

| 등급 | 건수 | 요약 |
| :--- | ---: | :--- |
| **P0 치명** | **6** | **heal 무한 루프(34MB×3회 재다운로드)**, executor 중첩 복제 버그, `bundled_npm_ok` 폴백 자기모순, prewarm 미실행(READY 봉쇄), heal 중 판정 초기화, 실패 테스트 변조 |
| **P1 심각** | **7** | 거짓 실패 표기, 중복 `return`, 죽은 `pass` 분기, exe 없는 node 허용, `no newline at end of file`, 거짓 완료 표기, 죽은 geometry 코드 |
| **P2 중간** | **5** | WARN 중복 발행, sham test 잔존, 단일 커밋 정합성, 문서-코드 불일치, `first_run` 산재, ADR 미문서화 |
| **P3 정보성** | 3 | 백슬래시 정규화, CP949 인코딩(유효 작업), exe 없는 경로 실행 |

> **실사용자 로그 증거**: 제출된 F12 로그(2026-10-05 23:09:53)에서 **[13] plan이 "COMPLETE ✅"로 기재한 heal이 실제로는 무한 루프**임이 확인되었습니다. node 34MB를 3회 재다운로드하고, 성공 로그와 실패 로그를 동시에 출력하며, 결국 READY 게이트를 열지 못했습니다. 상세는 §6.

**실측 기준선 비교 (문서 기재 vs reality)**

| 지표 | 문서 기재 | 실측 | 판정 |
| --- | --- | --- | --- |
| 테스트 | `1169 passed` (macOS) / `1169 passed, 16 failed` (Windows) | **`6 failed, 1172 passed, 31 skipped`** | ❌ 불일치 |
| ruff | `0건` | **`4 errors` (F821 ×4)** | ❌ 위반 |
| 커밋 메시지 | 전량 준수 | `0e64ed5 "test"` | ❌ 위반 |

> **주의**: Windows 실측 실패 6건 중 4건은 **커밋 이전부터 존재하던 Windows 플랫폼 한정 실패**로, `0e64ed5`의 회귀가 아닙니다. 회귀로 귀속되는 것은 §3 P0-3의 F821 2건이며, 이들은 아직 커밋되지 않은 작업 트리 변경에 있습니다.

---

## 2. 조사 방법 및 신뢰성 통제

1. **문서 우선**: `design_philosophy.md`(설계 철학 SSOT), `DEVELOPMENT_GUARDRAILS.md`(51개 불변식), `HANDOVER.md`, 진행 중 plan 2건, heal 결함 보고서 1건을 먼저 읽고 **판정 기준을 확정**한 뒤 코드를 확인했습니다.
2. **기준선 대조**: `git show 54e7870:<path>` 로 baseline 코드를 직접 꺼내 현재 코드와 diff를 대조했습니다. 커밋 메시지의 자기 설명 대신 실제 diff를 읽었습니다.
3. **실측 우선**: ruff·pytest를 실제로 실행해 문서 기재 수치와 대조했습니다.
4. **死코드 판정**: grep 결과로 production 참조 여부를 확인했습니다. 테스트에서만 참조되는 심볼은 living code가 아니라 **speculative abstraction**으로 분류했습니다.

---

## 3. P0 — 치명적 결함 (즉시 조치 대상)

### P0-1. deps 실패 시 prewarm이 영구히 실행되지 않는 데드락 (READY 게이트 영구 봉쇄)

**위치**: `minint/ui/main_window.py:1300-1328`

`0e64ed5`가 `_on_update_check_done()`을 다음과 같이 재배치했습니다.

```python
if getattr(self, "_deps_failed", []):
    self._startup_coord.report_deps(False, "deps damage: repairing")
    if self._dependency_orchestrator.begin_repair(State.DAMAGE):
        self._start_repair_provisioning()
    return                      # ← 여기서 반환

...
else:
    self._startup_coord.report_deps(True, "deps ok", summary=env_summary)
    if not self._pot_prewarm_started:          # ← prewarm 은 else 에만 존재
        self._pot_prewarm_started = True
        self._pot_manager.ensure_ready("prewarm")

self._startup_coord.report_upgrade(not getattr(self, "_deps_failed", []), "")
```

**결함**: `prewarm` 호출이 `else` 분기 안에만 존재합니다. deps 실패 시에는 위쪽 `return`으로 함수가 끝나므로 **`ensure_ready("prewarm")`가 단 한 번도 호출되지 않습니다.**

baseline 코드에는 이 문제가 없었고, 거기에 이런 **정정 주석**이 있었습니다 — 이것이 가드레일 §v3.12.7의 근거 조항입니다.

> **[v3.13.0 정정 — 주석이 거짓말을 하고 있었다]**
> `prewarm`은 **무조건** 시작한다 — deps 판정과 무관.
> prewarm이 바로 bgutil 빌드를 수행하는 경로라, 여기서 막으면 빌드가 영영 실행되지 않는다.

`0e64ed5`는 이 **정정 주석과 무조건 호출을 함께 삭제**했습니다. 결과적으로:

- deps 실패 → repair 1회 → `_on_upgrade_done(ok=True)` → line 1412에서 prewarm 발생
- **그러나** repair가 실패하면(`ok=False`) prewarm 경로는 영영 실행되지 않고, `begin_repair()`는 이미 `repair_attempted = True`가 되어 **재시도 자체가 불가능**합니다(`orchestrator.py:35-40`).

즉 **repair 1회 실패 → 이후 어떤 경로도 bgutil 빌드를 수행하지 않음 → READY 게이트 영구 닫힘.** 이는 `DEVELOPMENT_GUARDRAILS` §v3.12.7이 실측 사고로 기록한 바로 그 패턴("READY 게이트가 영구히 닫힌다(deadlock)")의 재현입니다.

**문서 위반**

- `DEVELOPMENT_GUARDRAILS` §v3.12.7 — `_on_update_check_done`에 prewarm 조건 분기 금지 (실측 사고 기반 금지 항목)
- `[v4.0.0][13]` plan §6.3 — "사용자 기대 표기도 계약이다"

**권고**: prewarm 호출을 분기 밖, 무조건으로 복원할 것. 조건이 필요하면 `not self._pot_prewarm_started` 가드만 유지합니다.

---

### P0-2. heal 경로에서 `report_upgrade(True)`가 발행되어 heal 상태가 초기화됨

**위치**: `minint/ui/main_window.py:1328`

```python
self._startup_coord.report_upgrade(not getattr(self, "_deps_failed", []), "")
```

**결함 1 — 도달 불가능한 조건**: 이 줄은 `if deps_failed: ... return` **뒤에** 있으므로, 도달 가능한 경로에서는 항상 `_deps_failed`가 빈 목록입니다. 즉 이 조건은 **항상 `True`**입니다. deps 실패 분기가 위에서 이미 `return`하기 때문입니다.

**결함 2 — heal 중 판정 초기화**: 따라서 heal이 진행 중인데도 `report_upgrade(True, "")`가 발행되고, `StartupCoordinator.report_upgrade()` line 252-255에서 `set_deps(True)` + `deps_error_msg = ""`를 수행합니다. **복구가 돌고 있는데 deps가 정상으로 초기화됩니다.**

**문서 위반**: `design_philosophy.md` §4 "명시적 디스패처/상태 모델" — 표기가 판정식과 어긋나면 안 된다.

**권고**: line 1328을 삭제하고, heal 경로에서는 `report_upgrade`을 호출하지 않은 채 `_on_upgrade_done`의 판정만 신뢰하게 할 것.

---

### P0-3. 실패 테스트를 "수정"한 채 — ruff F821 4건 발생

**위치**: 작업 트리 미커밋 변경 `tests/test_v38_contracts.py`, `tests/test_ytdlp_provisioning.py`

```python
# tests/test_ytdlp_provisioning.py:84 — import os 없이 os.path 사용
expected = os.path.join("/tmp/cz-state", "yt-dlp")
assert os.path.normpath(config.yt_dlp_package_dir()) == os.path.normpath(expected)
```

이 변경은 다음을 동시에 수행합니다.

1. **테스트를 실측 실패 상태로 고쳐 씁니다** — ruff `F821 Undefined name os` 4건이 여기서 나옵니다.
2. 원래 단언은 `Path` 기반이라 **플랫폼 독립**이었습니다. 이를 `os.path` 기반으로 바꿔 **Windows에서 실패하는 테스트를 새로 만들었습니다.**
3. `test_v38_contracts.py`도 동일 패턴으로 `as_posix()` 비교를 추가해 **Windows에서 깨지는 원래 계약을 우회**했습니다.

**문서 위반**

- `DEVELOPMENT_GUARDRAILS` §37 — 실제 런타임/신호 검증 의무
- 가드레일 §v3.12.7 — "F401 린트 자동 수정 후 런타임 import 테스트 없이 커밋" 계열 사고 방지 원칙

**권고**: 두 파일 모두 되돌릴 것. 남은 Windows 실패 4건은 **`skipif`가 아니라 픽스처를 `tmp_path`로 통일**하는 방식으로 해결해야 합니다.

---

### P0-4. 커밋 메시지 계약 위반 및 무관 파일 편입

**위치**: 커밋 `0e64ed5`

`docs/guides/commit-message-guide.md`는 conventional commit 형식을 규정합니다. `0e64ed5`의 제목은 **`test`** 입니다.

| 파일 | 범위 | 커밋 제목과의 관계 |
| --- | --- | --- |
| `docs/architecture/design_philosophy.md` (552줄) | 문서 SSOT | 무관 |
| `minint/workers/updater.py` | 게이트 로직 | 무관 |
| `minint/ui/main_window.py` | heal 배선 | 무관 |
| `minint/infra/provisioning/*` 5종 | 판정 SSOT | 무관 |
| `.github/agents/Himari.agent.md` (68줄 신규) | 페르소나 에이전트 | 완전 무관 |
| `tests/*` 6종 | 테스트 | `test`와 관련 없음 |

**`.github/agents/Himari.agent.md`의 정체**: 첫 줄이 `# tools: ['vscode', 'execute', 'read', ...]`이며 본문은 캐릭터 Roleplay 프롬프트입니다. **프로젝트 코드베이스와 무관한 외부 산출물**이며, 함께 커밋되어 되돌리기 어렵게 만든 또 하나의 오염 요소입니다.

**문서 위반**

- `commit-message-guide.md` — 커밋 메시지 작성 표준
- 스킬 Red Flags — "Batching many simplifications into one large, hard-to-review commit"
- 스킬 Verification — "The diff is clean — no unrelated changes mixed in"

**권고**: cherry-pick 불가. 되돌린 뒤 정정 작업으로 재구성할 것.

---

## 4. P1 — 심각 결함

### P1-1. 중복 `return` 분기가 남은 채 probe_version의 존재 이유 소멸

**위치**: `minint/infra/node_provider_service.py:205-230` (`0e64ed5`)

```python
    if exe.is_file():
        ...
        if not probe_version:
            return exe
        return exe          # ← probe_version=True인데 probe를 하지 않는다

    if _np_is_win():
        exe_root = _node_root() / exe_name
        if exe_root.is_file():
            if not probe_version:
                return exe_root
            return exe_root  # ← 동일
    return None
```

**결함**: `probe_version` 분기 두 갈래가 **모두 동일한 값을 반환**합니다. baseline의 설명 주석은 "probe_version] 하위 호환 매개변수 — L0/수급 경로 모두 존재만 확인한다"라고 명시했는데, `0e64ed5`는 이 명시를 지우고 조건문만 남겼습니다. 읽는 사람은 "여기서 버전 probe가 일어나겠구나"라는 **거짓 인상을 받습니다.**

또한 새 주석 `# Windows에서도 실행 비트 보장 (no-op on Windows, but harmless)` 는 실행 비트 보정이 **Windows에서는 실행되지 않는데도** 보장을 보장한다고 적혀 있어 부정확합니다.

**스킬 Red Flags 해당**: "Simplified code that is longer and harder to follow than the original" — 분기를 축약하지 않은 단순화는 단순화가 아닙니다.

**권고**: `if not probe_version: return exe / return exe`를 `return exe`로 축약하고, Windows 폴백도 동일하게 정리할 것.

---

### P1-2. `bundled_npm_ok()`의 경로 역추적이 틀려 Windows 폴백과 자기모순

**위치**: `minint/infra/node_provider_service.py:256-272` (`0e64ed5`)

```python
node_root = Path(node_path).parent.parent
```

`node_path`가 `<root>/bin/node`이면 `parent.parent == <root>`이므로 **Unix 구조에서는** 올바릅니다.

그러나 **같은 커밋**이 `node_exe()`에 추가한 Windows 폴백은 `<root>/node.exe`를 반환합니다. 이 경로에 위 공식을 적용하면 `parent.parent`은 `<root>`의 **부모**, 즉 `writable_base()`가 됩니다. 이후 `root/node_modules/npm/package.json`을 찾으므로 **반드시 False를 반환합니다.**

즉 **같은 커밋이 추가한 두 Windows 폴백이 서로를 무효화합니다.** `ensure_node_runtime()`이 `bundled_npm_ok()`로 npm을 확인하므로 Windows node 폴백은 실제로 동작하지 않습니다.

**문서 위반**: `DEVELOPMENT_GUARDRAILS` §2 — 경로 계약은 단일 출처로 해석한다. 두 함수가 같은 사실("node 배포 루트가 어디인가")을 각자 다르게 계산합니다.

**권고**: 배포 루트 해석을 `node_exe()`의 부모 계산 규칙에 맞춰 단일 함수로 추출할 것.

---

### P1-3. `missing_members()`의 죽은 `pass` 분기 + 판정 로직 이중화

**위치**: `minint/infra/provisioning/manifest.py:324-335` (`0e64ed5`)

```python
if name == "node" and required == "lib/node_modules/npm/package.json":
    windows_fallback = "node_modules/npm/package.json"
    if (base / windows_fallback).exists():
        pass  # fallback exists, don't report missing
    else:
        missing.append(required)
```

`pass` 분기는 아무 일도 하지 않습니다. 의도가 "보고하지 않는다"면 `if not ...exists(): missing.append(...)` 한 줄로 충분합니다.

**문서 위반**: 가드레일 §2 — "`missing_members()`는 판정과 **같은 표**를 쓴다(진단이 판정과 어긋나면 안 된다)". 여기서는 `component_intact()`가 `return True`로, `missing_members()`가 `pass`로 **서로 다른 코드 경로로 같은 판정을 표현**합니다. 두 함수가 갈라지면 언젠가는 어긋납니다.

**스킬 Red Flags**: 판단을 3단계로 흩뜨리는 분기.

---

### P1-4. `no newline at end of file` — 파일 규칙 위반

**위치**: `minint/infra/provisioning/auditor.py:69`

```diff
-        return HealthReport(component, ComponentHealth.HEALTHY, path)
+        return HealthReport(component, ComponentHealth.HEALTHY, path)
\ No newline at end of file
```

**문서 위반**: `DEVELOPMENT_GUARDRAILS` §5 파일 규칙 — "모든 `.py` 파일 UTF-8, LF".

`0e64ed5`가 **내용 변경 없이 마지막 개행만 제거**했습니다. 순수한 오염입니다.

---

### P1-5. 계획 문서가 실제 코드와 불일치 — 거짓 완료 표기

**위치**: `tasks/active/[v4.0.0][13]...plan.md`, `[v4.0.0][12]...plan.md`

- `[13]`은 **Task 4.5까지 "전부 완료"**, 상태 **COMPLETE ✅** 로 기재. 그러나 §7 Changelog의 `1179 passed`는 실측(`1172 passed + 6 failed`)과 다릅니다.
- `[13]` §6.1은 "전체 스위트 회귀 없음 / 신규 실패 0건"이라 하지만, 현재 `0e64ed5`로 인해 **F821 4건이 발생**했습니다.
- `[12]`는 Task 7을 **"대기 / 0%"** 로 기재하는데, 커밋 `9ab6dc3`의 메시지는 `완전 전환 (Task 1-7)`이라 합니다.

**문서 위반**: `plan_specification_guide.md` — 완료 표기는 실측으로 검증해야 한다. 이 plan은 §6.3 교훈으로 "완료 표기는 실측으로 검증해야 한다. 플랜 [10]은 7개 Phase 전부 '완료'였으나 핵심 heal이 미동작이었다"라고 적었으면서 **같은 실수를 반복**했습니다.

---

### P1-6. geometry 모델이 production에서 미사용 — 죽은 코드

**위치**: `minint/ui/components/format_picker_overlay.py:202-350`

## 5. P2 — 중간 결함

### P2-1. `inspect.getsource()` 부분 문자열 grep 테스트 잔존

**위치**: `tests/test_task_separator.py`(6건), `tests/test_ytdlp_binary_only.py`(6건)

```python
src = inspect.getsource(mw.MainWindow.on_analyze_error)
assert "add_concise_task_separator()" not in src
```

`DEVELOPMENT_GUARDRAILS` §37은 "`inspect.getsource()` 문자열 grep ... 영구 금지"라고 명시합니다. CHANGELOG는 5종 퇴출을 기록했으나 **실제로는 부분 문자열 매칭이 잔존**합니다.

특히 `test_task_separator.py`의 검사는 `add_concise_task_separator() in run_src` 처럼 **구현 세부 문자열**에 의존하므로, 함수명이 바뀌면 깨지고 코드가 망가져도 통과하는 **sham test**입니다.

**주의**: `test_ytdlp_binary_only.py`의 일부는 `ast.parse` + docstring 제외로 **코드만 검사**하므로 합리적입니다. **부분 문자열 매칭만** 위반이며, 일괄 삭제 대상이 아닙니다.

---

### P2-2. 단일 커밋의 정합성을 담보할 수 없음

`0e64ed5`는 18개 파일을 한 번에 바꿨습니다. 이 커밋만 되돌려도 아래 **무관한 5개 주제**가 한 번에 섞여 있어, 되돌리기는 곧 **설계 문서 552줄 롤백**을 동반합니다.

| 주제 | 파일 |
| --- | --- |
| heal 배선 | `main_window.py`, `updater.py` |
| node Windows 폴백 | `node_provider_service.py`, `manifest.py`, `executor.py` |
| 판정 SSOT | `verdict.py`, `auditor.py` |
| 문서 재작성 | `design_philosophy.md` |
| 무관 외부 산출물 | `.github/agents/Himari.agent.md` |

**권고**: 되돌린 뒤 **인코딩 수정은 별도 커밋으로 분리 재적용**할 것(§6 P3-2 참조 — 이 수정은 유효합니다).

---

### P2-3. 설계 철학 §10.1이 코드와 불일치 — SSOT가 다른 문서를 지배하지 못함

**위치**: `docs/architecture/design_philosophy.md:415-419`

> "다음 구현 단계에서는 이 자식 위젯을 Qt layout/list item 조판이 없는 단일 `QPainter` 캔버스로 전환한다."

실제 구현은 **문자열 조판 + 콘솔 버퍼**로, `QPainter` 캔버스가 아닙니다. `ui_and_signal_map.md:64-65`와 `DEVELOPMENT_GUARDRAILS` §12-a는 "구현 완료(문자열 조판)"로 갱신됐지만, **SSOT인 `design_philosophy.md`만 옛 방향을 유지**합니다.

**문서 위반**: `design_philosophy.md` §12 — "이 문서는 역사 보존 문서가 아니다. **현행 설계 판단의 SSOT다.** 결정이 뒤집히면 이 문서도 함께 갱신한다."

SSOT가 다른 문서와 어긋나면, 문서를 믿는 작업자는 잘못된 방향으로 구현합니다. **사용자가 지시한 "코드는 믿지마, 문서를 믿어"의 역방향 위험입니다.**

---

### P2-4. `first_run` 판정이 두 곳에 산재

**위치**: `minint/workers/updater.py:108,247` + `minint/infra/updater.py:76,95` + `minint/ui/main_window.py:1291`

`0e64ed5`는 `workers/updater.py`에서 `deps_failed.emit()`을 `if not first_run:`으로 감쌌습니다. 주석은 "MainWindow에서 `is_first_run()` 체크 후 분기하므로 deps_failed 신호 자체가 불필요하다"고 justification합니다.

그러나:

- `_first_run_cached()`(workers)와 `is_first_run()`(infra)이 **둘 다 존재**하며, 전자는 후자에 위임만 합니다.
- MainWindow line 1291은 infra의 `is_first_run`을 직접 import합니다.

`[v4.0.0][13]` plan §0은 "`is_first_run()` 폐기 및 `StartupStateResolver` 도입 — **완료**"로 기재했으나, **실제 코드는 `is_first_run()`을 계속 사용**합니다. 첫 실행 분기가 `workers`의 `first_run`과 MainWindow의 `is_first_run()` 양쪽에서 판단되면, 어느 한쪽만 true일 때 게이트 상태가 어긋납니다.

**문서 위반**: 가드레일 §v3.12.7 — "first run 판별을 사용자 설정 파일만으로" 금지 / `StartupStateResolver`가 유일한 정책 진입점이어야 함.

---

### P2-5. verdict.py에 ADR-029가 코드 주석으로만 존재

**위치**: `minint/infra/provisioning/verdict.py:42-52`

`0e64ed5`가 모듈 docstring에 `[ADR-029] 부분 결손 판정 계약`을 신설했습니다. 그러나:

- `docs/decisions/` 하위에 ADR-029 파일이 **없습니다** (`020-runtime-fault-structural-signals.md`가 최신).
- `design_philosophy.md` §12는 새 설계 판단이 생길 때 갱신하라고 규정합니다.

코드에 박힌 ADR은 **검색도 안 되고, 리뷰도 안 됩니다.** `docs/decisions/archive/`에 정식 파일로 이관해야 합니다.

---

## 6. 로그 실증 (Runtime Evidence) — 2026-10-05 23:09:53 실행 로그

사용자가 제출한 실제 실행 로그(F12)가 P1-2를 **직접 실증**합니다. 이는 코드 정독만으로 도달할 수 없던 증거입니다.

### 6.1 로그가 증명하는 사실 (Evidence Matrix)

| # | 로그 행 | 시각 | 증명 |
| --- | --- | --- | --- |
| E-1 | `[node] DAMAGE — missing: ('lib/node_modules/npm/package.json',)` | 23:09:53 | node가 최초부터 npm 결손 상태. heal 대상 |
| E-2 | `provision complete: node (updated) -> v22.23.3` | 23:10:05 | **heal 이 "성공"했다고 보고** |
| E-3 | `provisioned 1 components ready (1 changed)` | 23:10:05 | 워커도 성공을 확인 |
| E-4 | `node incomplete (npm missing) → restoring...` | 23:10:05 | **성공 0.5초 후 동일한 결함이 즉시 재발** |
| E-5 | `$ ...\Minint\node --version` → `v22.23.3` | 23:10:05 | executor가 **`node` 확장자 없는 경로**를 실행하고도 성공 |
| E-6 | `$ ...\Minint\node\bin\node.exe --version` → `v22.23.3` | 23:10:05 | heal 이후 `bin/node.exe`는 정상 존재 |
| E-7 | `[~] node ok but bundled npm broken — reinstalling runtime.` | 23:10:05 | `node_exe()`는 성공, `bundled_npm_ok()`은 실패 — **P1-2 실증** |
| E-8 | 동일 재수급 3회 반복 | 23:10:06 / :20 | heal이 결함을 **영구히 고치지 못함** (무한 루프) |
| E-9 | `Node.js still below requirement (>= 22) after configure` | 23:10:15 | 버전은 `v22.23.3`으로 충족 — **표기가 거짓** |
| E-10 | `node incomplete → reinstall failed (F12)` → `NODE_MISSING` | 23:10:29 | 최종 실패. **READY 게이트 미개방** |
| E-11 | `node incomplete (npm missing) → restoring...` **2회 중복** | 23:10:05 | 동일 WARN이 같은 초에 2회 발행 (E-4) |

### 6.2 E-7이 증명하는 P1-2 — 폴백 자기모순의 실증

로그의 결정적 쌍(E-6, E-7):

```
[23:10:05] node_prov  $ C:\Users\JinsanKim\AppData\Local\Minint\node\bin\node.exe --version
[23:10:05] node_prov  v22.23.3
[23:10:05] pot_coord  [~] node ok but bundled npm broken — reinstalling runtime.
```

`node_exe()`는 `<root>/bin/node.exe`를 반환해 **성공**(v22.23.3). 그런데 `bundled_npm_ok()`은 **실패**합니다.

코드 경로:

```python
# node_provider_service.py:260
node_root = Path(node_path).parent.parent   # <root>/bin/node.exe → parent.parent = <root>
standard = node_root / "lib" / "node_modules" / "npm" / "package.json"
```

`<root>/lib/node_modules/npm/package.json`이 없으므로 실패합니다. 그런데 **executor는 heal에서 이미 이 경로를 만들었습니다.** 로그 E-2가 heal 성공을, E-1/E-4가 heal 후에도 결함이 남았음을 증명합니다.

즉 **executor가 만든 `lib/node_modules/npm/package.json`이 heal 후 판정에서 발견되지 않습니다.** 원인은 `executor.py:288-292`입니다:

```python
lib_dir = staging / "lib" / "node_modules"
lib_dir.mkdir(parents=True)
node_modules = src_root / "node_modules"
if node_modules.is_dir():
    shutil.copytree(node_modules, lib_dir / "node_modules", dirs_exist_ok=True)
```

`lib_dir`이 이미 `.../lib/node_modules`로 만들어졌는데, `copytree`의 목적지를 다시 `lib_dir / "node_modules"` = `.../lib/node_modules/node_modules`로 지정했습니다. **npm이 한 단계 더 깊이 들어갑니다.** 생성물은 `lib/node_modules/node_modules/npm/package.json`이고, 판정기가 보는 `lib/node_modules/npm/package.json`은 존재하지 않습니다.

**이것은 `0e64ed5`가 `executor.py`에 추가한 Windows 분기에서 도입된, 중첩 디렉터리 복제 버그입니다.** heal이 100% 성공해도 판정은 영원히 실패합니다 — 그래서 E-8의 3회 반복이 발생합니다.

### 6.3 E-9/E-10 — 거짓 표기와 최종 실패

`Node.js still below requirement (>= 22) after configure`는 `node_provider_service.py:333-336`에서 나옵니다. 이 분기의 조건은 `new_major >= NODE_MIN_MAJOR`이며, 로그상 `v22.23.3`이므로 **버전 조건은 충족**합니다.

진짜 원인은 같은 조건문의 `and bundled_npm_ok(new_node)`입니다. **npm이 False이므로** 버전과 무관하게 실패 분기로 떨어집니다. 그런데 표기는 **버전이 부족하다**고 말합니다 — 사용자 관점에서 완전히 다른 원인을 가리킵니다. 무한 루프의 직접 원인입니다.

### 6.4 E-11 — 동일 WARN 중복 발행

```
[23:10:05] CTRL startup_coord  node incomplete (npm missing) → restoring...
[23:10:05] CTRL startup_coord  node incomplete (npm missing) → restoring...
```

`startup_coordinator.py:145-154`의 `_on_missing_detected()`가 Qt Signal과 EventBus 양쪽에서 호출되고 있습니다. 가드레일 §13(신호-보고 분리) 및 `[13]` plan ADR-028("UI가 재판정하면 이중 진실") 위반입니다.

### 6.5 로그가 확정하는 결함 등급 재평가

| 항목 | 조사 보고서 기존 등급 | 로그 실증 후 | 근거 |
| --- | --- | ---: | --- |
| executor 중첩 디렉터리 복제 | (미발견) | **P0** | heal 무한 루프의 직접 원인 (E-2/E-4/E-8) |
| P1-2 `bundled_npm_ok` 폴백 | P1 | **P0** | 런타임 실패로 실증 (E-7) |
| `below requirement` 거짓 표기 | (미발견) | **P1** | 무한 루프 유인 (E-9/E-10) |
| WARN 중복 발행 | (미발견) | **P2** | E-11 |

**사용자 경험 총정**: 앱이 기동하자마자 node를 34MB × 3회 재다운로드하고, 성공 로그를 출력하면서 동시에 실패 로그를 출력하며, 결국 READY 게이트를 열지 못한 채 `server failed`로 끝납니다. **[13] plan이 "COMPLETE ✅"로 기재한 heal 기능이 실제로는 무한 루프였습니다.**

---

## 7. P3 — 정보성 항목

### P3-1. Windows 백슬래시 정규화 — P0-3에서 "고치려던" 실제 원인

`test_analysis_retry.py::test_ejs_opts_injects_node_runtime` 실패:

```
AssertionError: assert '\\fake\\bin\\node' == '/fake/bin/node'
```

`minint/core/media.py`가 `Path` → `str` 변환 시 플랫폼 기본 구분자를 씁니다. yt-dlp opts의 `str` 계약에는 문제없지만 테스트가 POSIX 경로를 기대하므로 Windows에서만 깨집니다.

**이것이 P0-3에서 고치려던 실제 결함입니다.** 올바른 해결은 테스트를 `Path(...).as_posix()`로 바꾸거나 구분자를 고정하는 것이지, `os.path`을 정답 비교에 도입하는 것이 아닙니다. Windows에서 `\tmp\cz-state\yt-dlp`가 나오므로 `os.path.normpath` 비교도 결국 깨집니다.

### P3-2. 설계 문서 인코딩이 CP949로 손상되어 있었음 — 유효한 작업

`git show 0e64ed5 -- docs/architecture/design_philosophy.md`의 삭제 side가 한글이 `泥좏븰` 형태로 **모지바케**로 표시됩니다. 즉 baseline 시점에 이 파일은 **CP949 인코딩**이었고, `0e64ed5`가 UTF-8로 재저장하면서 실제 내용이 복구되었습니다.

**이 부분은 유효한 작업입니다.** 되돌릴 때 반드시 보존해야 합니다.

### P3-3. executor 로그의 `$ ...\Minint\node --version` (E-5)

로그 E-5에서 executor가 `node.exe`가 아닌 **확장자 없는 `node` 경로**를 실행하고 `v22.23.3`을 얻습니다. Windows에서 확장자 없는 경로 실행이 성공했다는 것은, 실제 실행 대상이 `<root>\node`가 아니라 **이미 존재하던 다른 경로**였거나 검증 단계가 별도 경로를 쓴다는 뜻입니다.

`manifest.py:288-296`의 `base_node_no_ext = "node"` 허용이 이 상태를 **판정에서는 통과**시킨 것으로 보입니다. exe 없는 파일이 설치물로 인정되면, 실제 실행 가능 여부와 무관하게 heal이 "성공"을 보고합니다. §6.2의 중첩 복제 버그와 결합해 **판정과 실제가 어긋나는 구조**입니다.

---

## 8. 조치 계획 (권장 순서)

로그 실증으로 우선순위가 확정되었습니다. **1~3번이 사용자가 겪은 무한 루프의 직접 원인**입니다.

| 순서 | 조치 | 대상 | 근거 | 등급 |
| ---: | --- | --- | --- | ---: |
| **1** | **중첩 디렉터리 복제 버그 수정** — `copytree` 목적지를 `lib_dir`로 | `executor.py:288-292` | §6.2 무한 루프 직접 원인 | **P0** |
| **2** | `bundled_npm_ok()` 경로 역추적 통일 | `node_provider_service.py:260` | §6.2 폴백 자기모순 | **P0** |
| **3** | prewarm 무조건 호출 복원 | `main_window.py:1321-1328` | P0-1 게이트 봉쇄 | **P0** |
| **4** | heal 중 `report_upgrade` 호출 제거 | `main_window.py:1328` | P0-2 판정 초기화 | **P0** |
| **5** | `below requirement` 거짓 표기 정정 — 버전/npm 실패 분리 | `node_provider_service.py:333` | §6.3 무한 루프 유인 | P1 |
| **6** | `node_exe()` 중복 `return` 축약 | `node_provider_service.py:205-230` | P1-1 | P1 |
| **7** | 죽은 `pass` 분기 정리 | `manifest.py:324-335` | P1-3 | P1 |
| **8** | exe 없는 `node` 허용 재 검토 | `manifest.py:288-296` | P3-3 | P1 |
| **9** | WARN 중복 발행 제거 (Qt/EventBus 단일 경로) | `startup_coordinator.py:145` | §6.4 | P2 |
| **10** | 개행 복구 | `auditor.py:69` | P1-4 | P1 |
| **11** | 작업 트리 정리 — 실패 테스트 2파일 되돌리기 | `test_v38_contracts.py`, `test_ytdlp_provisioning.py` | P0-3 | P0 |
| **12** | 설계 철학 §10.1 갱신 | `design_philosophy.md` | P2-3 | P2 |
| **13** | ADR-029 정식 문서화 | `docs/decisions/archive/` | P2-5 | P2 |
| **14** | `first_run` 판정 단일화 | `workers/updater.py`, `infra/updater.py` | P2-4 | P2 |
| **15** | sham test 정리 (부분 문자열 매칭만) | `test_task_separator.py` 등 | P2-1 | P2 |
| **16** | geometry 모델 존치/제거 결정 | `format_picker_overlay.py` | P1-6 | P2 |
| **17** | plan 문서 상태 실측 정정 | `tasks/active/[12]`, `[13]` | P1-5 | P2 |

> **주의 (P0-4 관련)**: 11·17번은 `0e64ed5` 되돌리기와 함께 처리하는 편이 안전합니다. 다만 **1·2번은 되돌리기 대상이 아닙니다** — 중첩 복제 버그와 `bundled_npm_ok` 폴백은 baseline 이후 작업에서 추가된 것이므로, 되돌리면 함께 사라집니다. 되돌리지 않기로 결정할 경우 별도 커밋으로 정정해야 합니다.

---

## 9. 검증 명령어

```bash
# 1. 작업 트리 복구 후 즉시 확인
git status --short                      # 출력 없음이어야 함
uv run ruff check                       # 0건이어야 함

# 2. Windows 플랫폼 한정 실패 4건 상태 확인 (커밋 이전부터 존재)
uv run pytest tests/test_analysis_retry.py tests/test_archive_extraction_safety.py -q

# 3. heal 배선 회귀 확인
uv run pytest tests/test_startup_state_partial_damage.py tests/test_deps_self_healing_e2e.py -q

# 4. node 무한 루프 재현 방지 — 수급이 실제로 heal하는지
uv run pytest tests/test_pot_coordinator_heal_ytdlp_bgutil.py tests/test_health_auditor.py -q

# 5. 전체 회귀
uv run pytest -q
```

**수동 검증 (로그 재현)**: 앱을 기동하고 아래를 확인합니다.

1. `provision complete: node` 이후 **`node incomplete (npm missing)`이 재발하지 않는다** (E-4 재현 방지)
2. `restoring...` WARN이 **같은 초에 2회 나오지 않는다** (E-11 재현 방지)
3. `Node.js still below requirement`이 **버전 충족 상태에서 나오지 않는다** (E-9 재현 방지)
4. **node가 34MB를 1회만 다운로드한다** (E-8 무한 루프 방지)

**DoD**: ruff 0건, 신규 실패 0건, `git status` 깨끗, 수동 검증 4항목 충족.

---

## 10. 결론

`0e64ed5`의 제목 `test`는 우연이 아닙니다. **테스트를 통과시키기 위해 코드를 문서에 맞추는 방향으로 잘못된 작업이 시작되었다는 신호**이며, 실제로도 heal 게이트가 P0-1로 되살아났습니다.

### 10.1 로그가 최종 확인한 사실

제출된 F12 로그(2026-10-05 23:09:53)는 **"테스트는 통과하지만 heal은 동작하지 않는다"**는 `[13]` plan의 자기모순을 그대로 증명합니다.

가장 결정적인 세 줄:

```
[23:10:05] provision complete: node (updated) -> v22.23.3     ← heal 성공 보고
[23:10:05] node incomplete (npm missing) → restoring...          ← 0.5초 후 같은 결함
[23:10:15] Node.js still below requirement (>= 22)              ← v22.23.3 인데 버전 부족이라 함
```

원인은 `executor.py:288-292`의 중첩 디렉터리 복제 버그입니다. heal이 npm을 `lib/node_modules/node_modules/npm/`에 배치하는데, 판정기는 `lib/node_modules/npm/`을 봅니다. **heal이 100% 성공해도 판정은 영원히 실패합니다.** 그래서 34MB가 3회 반복 다운로드되었습니다.

이 결함은 `0e64ed5`가 `executor.py`에 추가한 Windows 분기에서 도입되었습니다. **heal 경로를 "완료"로 기재하고, 그 heal이 무한 루프를 만든 것**이 이 커밋의 본질입니다.

가장 위험한 것은 게이트 봉쇄(P0-1)와 이 무한 루프의 결합입니다. 사용자는 앱을 켤 때마다 **34MB를 3회 다운로드한 끝에 READY가 열리지 않은 상태**로 남습니다. 테스트는 `7 passed`, `8 passed`로 초록불이었고, ruff는 `0건`이었습니다 — 그럼에도 실제 heal은 동작하지 않았습니다.

> **이 사례가 남기는 교훈**: `tests/test_pot_coordinator_heal_ytdlp_bgutil.py` 7건은 `provision_component_sync`를 **monkeypatch로 가짜 객체에 대체**하고 통과합니다. heal이 실제로 npm을 어디에 배치하는지는 **한 번도 실행으로 검증하지 않았습니다.** 가드레일 §37이 금지한 인형극 테스트가 정확히 heal 경로에 적용되어, P0 결함을 통과시켰습니다.

`ColumnSpec`, `compute_column_x`, `compute_row_y`, `get_row_rect`, `hit_test`, `char_slots_to_px`, `compute_section_specs`가 정의되어 있으나, grep 결과 **이들은 테스트(`test_format_picker_pixel_render.py`)에서만 참조**됩니다. 실제 컨트롤러(`FormatPickerController`)는 `format_picker_lines()` 문자열 포매터만 호출합니다.

즉 ADR-12-3("geometry 산출물을 paint와 hit-test가 공유")은 더 이상 적용할 대상이 없습니다(캔버스가 롤백됨). 남은 것은 **speculative abstraction**입니다.

**문서 위반**

- 스킬 Common Rationalizations — "Don't preserve speculative abstractions. If it's not used now, it's complexity without value."
- `DEVELOPMENT_GUARDRAILS` §12-a는 "앱 geometry 모델이 컬럼·행·hit-test 좌표를 계산하고"라고 기술하나, **실제로는 계산되지 않습니다.** 문서가 코드를 지향합니다.

**주의**: 제거 전, plan `[12]` §2.2 ADR-12-3/ADR-12-4의 의도가 "후속 실제 사용을 전제"했는지 확인이 필요합니다. 본 보고서는 **현 상태가 문서 계약과 어긋난다**는 사실만 기술합니다.

---
