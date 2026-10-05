# 20261005_DEPS_HEAL_WIRING_BREAK_REPORT.md — 의존성 자가치유 heal 배선 단절 실측 보고서

> **문서 상태**: 진단 완료 (수정 착수 전 보고)  
> **작성 일자**: 2026-10-05  
> **조사 대상**: `minint/infra/updater.py`, `minint/infra/provisioning/auditor.py`, `minint/infra/provisioning/state_resolver.py`, `minint/infra/provisioning/verdict.py`, `minint/ui/main_window.py`, `minint/workers/updater.py`  
> **조사 목적**: "상태 머신은 완성됐는데 자가수급이 이어지지 않는다"는 사용자 실측 보고(`yt_dlp/extractor` 모듈 삭제 → 재수급 미발동)의 근본 원인 규명  
> **선행 플랜**: [`tasks/archive/[v4.0.0][10]dependency_self_healing_orchestration_plan.md`](../archive/%5Bv4.0.0%5D%5B10%5Ddependency_self_healing_orchestration_plan.md) (Task 1.1~7.2 완료 판정)  
> **기준선**: `1169 passed, 19 skipped, 1 warning` / `ruff check` 0건  
> **최종 판정**: **P0 단일 근본 원인 확정 — 판정 SSOT 2계열 분기. heal 트리거 회로가 오판 정보다 약한 판정기에 물려 있다.**

---

## 1. 종합 요약 (Executive Summary)

사용자 실측(2026-10-05, `yt_dlp/extractor` 등 yt-dlp 패키지 모듈 일부 삭제) 결과 **"손상은 감지됐는데 재수급이 일어나지 않는다"**는 증상이 재현·확인되었습니다.

결함은 단절이 **3개 계층에 걸쳐 있으며, 하나의 근본 원인에서 파생**됩니다:

1. **[P0] heal 트리거가 약한 판정기에 연결** — `MainWindow`는 복구 배선을 `updater.startup_state()`에 물렸지만, 이 함수는 `HealthAuditor`(파일 1개만 실측)를 쓴다. yt-dlp는 패키지이므로 `install_path`("yt-dlp" 디렉터리)는 살아있고 → **READY를 반환** → DAMAGE 분기 미진입
2. **[P0] 판정 SSOT가 2계열로 분기** — 같은 "손상인가?" 질문에 `verdict.classify()`(구성원 검사, 정확)와 `StartupStateResolver`+`HealthAuditor`(경로 하나만, 부정확) 두 답이 존재. 플랜 [10] §1.3 원칙 2가 "상태 의미는 `StartupStateResolver`가 결정한다"고 계약했으나 **현실은 두 SSOT 공존**
3. **[P1] heal 경로가 컴포넌트별로 비대칭** — `POTCoordinator._heal_missing()`는 `node`/`ffmpeg`만 재수급한다. **`ytdlp`/`bgutil`은 heal 목록에 없다**

### 전수조사 통계 및 결함 요약표

| 영역 | 대상 모듈 | 심각도 | 결함 핵심 요약 |
| :--- | :--- | :---: | :--- |
| **heal 트리거 배선** | `ui/main_window.py` | **P0** | DAMAGE 분기가 `startup_state()`(약한 판정)에 의존 → 부분 손상 시 분기 미진입, `_start_repair_provisioning()` 미호출 |
| **판정 SSOT 분기** | `infra/provisioning/auditor.py` ↔ `verdict.py` | **P0** | `HealthAuditor`(단일 경로) vs `component_intact`(구성원 전체)가 병존. 동일 사실에 READY/DAMAGE 상반 답변 |
| **heal 대상 비대칭** | `control/pot_coordinator.py` | **P1** | `_heal_missing()`이 `node`/`ffmpeg`만 처리. yt-dlp 패키지 손상은 heal 대상 자체가 아님 |
| **경로-구성원 정보 유실** | `infra/updater.py` | **P1** | `startup_state()`가 `install_path`(디렉터리)만 감사. `component_intact`는 실행 파일 경로를 전제 |
| **에러 표기 위배** | `infra/updater.py:362` | **P2** | DAMAGE가 `_missing_status()` 대신 `"FAIL"` 하드코딩 → 주황 WARN 대신 적색 FAIL 출력 (사용자 기대 불일치) |
| **UI 3줄 계약 부재** | `ui/main_window.py` | **P2** | `n+2` 슬롯(warn → progress n줄 → ready) 계약을 코드가 강제하지 않음 |

---

## 2. 판정 기준 및 심각도 (Classification & Severity)

- **P0 (치명적):** 플랜이 "완료"로 기재했으나 **핵심 가치(자가수급)가 실제로 동작하지 않음**. 사용자가 지적한 직접 증상
- **P1 (심각):** 특정 컴포넌트에서 heal이 구조적으로 불가능하거나, 2계열 판정이 상충
- **P2 (중간):** 문서/사용 기대와 코드 표기의 불일치, 표기 색상·레이아웃 계약 미강제
- **P3 (개선):** 후속 정리 항목

---

## 3. 사용자 실측 로그 해석

사용자 제공 로그를 시간순으로 분해하면 **어디서부터가 단절인지**가 명확히 드러납니다.

```
TUI:  DEPS    FAIL    SETUP   components missing — ytdlp        ← ✅ 감지 성공

F12:  [09:08:26] INFRA   updater   [ytdlp] DAMAGE — missing: ('yt_dlp/extractor',)  ← ✅ 정밀 감지 성공
      [09:08:26] WORK    updater   incomplete install: yt_dlp/extractor             ← ✅ 정밀 판정
      [09:08:26] WORK    updater   9.0.2 at ffmpeg                                ← ffmpeg 정상
      [09:08:26] WORK    updater   v22.23.3 at node                                 ← node 정상
      [09:08:26] WORK    updater   built at .../server/build/main.js               ← POT 빌드 정상
      [09:08:26] WORK    updater   running
      [09:08:26] WORK    updater   components missing — ytdlp                      ← Gate.BLOCK 발행
      [09:08:26] UI      main_win deps fail: ytdlp                                ← ⚠️ 여기서 흐름 종료
      [09:08:26] CTRL    startup_coord server staging...
```

### 3.1 무슨 일이 정상적으로 일어났는가 (GOOD)

| 단계 | 모듈 | 동작 |
| :--- | :--- | :--- |
| ① 정밀 검사 | `workers/updater.py:_do_check` | `verdict.classify()` → `component_intact("ytdlp", ...)` → `_MULTI_MARKER_PACKAGE` 표식 검사 → **DAMAGE 정밀 감지** |
| ② 게이트 차단 | `workers/updater.py:143-153` | `Gate.BLOCK` → `blocking=["ytdlp"]` → TUI `DEPS FAIL SETUP components missing — ytdlp` |
| ③ 신호 전달 | `workers/updater.py:241` | `self.deps_failed.emit(["ytdlp"])` |

**"컴포넌트 missing" 경고와 게이트 차단은 정확히 동작했습니다.** 문제는 여기서 끝입니다.

### 3.2 무슨 일이 일어나지 않아야 했는가 (BROKEN)

`MainWindow`는 두 개의 수신 경로를 갖습니다:

```python
# minint/ui/main_window.py:1283-1302
def _on_update_check_done(self, _stale_placeholder=None):
    from minint.infra.updater import is_first_run, startup_state

    if is_first_run():                                    # ← READY라서 False
        self._start_first_run_provisioning()
        return

    if startup_state() is State.DAMAGE:                  # ← ★ 단절 지점: READY라서 False
        self._startup_coord.report_deps(False, "deps damage: repairing")
        if self._dependency_orchestrator.begin_repair(State.DAMAGE):
            self._start_repair_provisioning()            # ← ★ 실행되지 않음
        return

    # ↓↓↓ 여기로 빠짐: heal 배선 없이 정상 경로로 진행 ↓↓↓
    self._stale_updates = False
    self._retire_qthread(self.update_worker)
    if getattr(self, "_deps_failed", []):
        self._startup_coord.report_deps(
            False, "deps fail: " + ", ".join(self._deps_failed),   # ← 로그에 남은 이것뿐
        )
    ...
```

로그의 `UI main_win deps fail: ytdlp`는 위 코드의 마지막 `report_deps(False, "deps fail: ...")`에서 나옵니다. **`begin_repair`도 `trigger_repair`도 호출되지 않았고, progress bar와 ready 로그가 생성될 자리가 아예 없었습니다.** 이것이 사용자가 본 "에러 로그만 뜬다"의 정확한 메커니즘입니다.
---

## 4. 근본 원인 분석

### [P0] 결함 A: heal 트리거가 약한 판정기에 물려 있다

`main_window`는 복구 의사를 `startup_state()`에 맡깁니다. 그런데 두 판정기의 차원은 다릅니다.

| | `verdict.classify()` (작동 경로) | `StartupStateResolver` + `HealthAuditor` (heal 경로) |
| :--- | :--- | :--- |
| **검사 대상** | 패키지 **구성원 전체** | `install_path` **하나** |
| **yt-dlp 부분 손상** | `DAMAGE` (표식 7종 중 결손) | `HEALTHY` (디렉터리 존재 + 0바이트 아님) |
| **subprocess** | 0회 | 0회 |
| **사용 위치** | `UpdateWorker._do_check` (TUI 판정) | `is_first_run()`, heal 트리거 |

`HealthAuditor.audit()`의 실제 판정 코드:

```python
# minint/infra/provisioning/auditor.py:28-53
def audit(self, component: str, path: Path) -> HealthReport:
    path = Path(path)
    if not path.exists():
        return HealthReport(component, ComponentHealth.MISSING, path, "path missing")
    if path.is_file():
        size = path.stat().st_size
        if size == 0:
            return HealthReport(component, ComponentHealth.CORRUPTED, path, "zero-byte file")
        if sys.platform == "win32" and path.suffix.lower() == ".exe":
            ...  # PE 헤더 검사
    return HealthReport(component, ComponentHealth.HEALTHY, path)   # ← 디렉터리는 무조건 HEALTHY
```

yt-dlp의 `install_path`는 **디렉터리**이므로 `path.is_file()`이 False이고, 곧바로 `HEALTHY`가 반환됩니다. 디렉터리 **내부가 비었는지**는 아무도 보지 않습니다.

**결과**: 사용자가 지운 것은 패키지 내부 모듈이지만, 검사기는 패키지 **바깥 경로**만 봅니다.

### [P0] 결함 B: 플랜 계약과 현실의 불일치 (판정 SSOT 2계열)

플랜 [10] §1.3 원칙 2는 이렇게 계약합니다:

> `HealthAuditor`는 **디스크 사실만 수집**하며, `StartupStateResolver`가 FIRST_RUN/READY/UPDATE/DAMAGE를 의미론적으로 결정한다.
> — "Zero-Assumption & 0.1ms Disk Truth"

이 계약의 의도는 **책임 분리(사실 vs 의미)**이며 타당합니다. 그러나 문제는 **기존의 정확한 판정기(`verdict.classify`)를 대체하지 않고 병행 도입**했다는 점입니다. 플랜 §2.3은 `HealthAuditor`를 "0바이트 및 PE 헤더 초경량 실측"으로만 정의했고, **구성원 검사는 `verdict.classify`에 이미 존재한다는 사실을 반영하지 않았습니다.**
### [P1] 결함 C: heal 경로의 컴포넌트 비대칭

`POTCoordinator._heal_missing()`는 POT 서버 구동에 필요한 것만 heal합니다:

```python
# minint/control/pot_coordinator.py:249-289
def _heal_missing(self) -> None:
    if "node" in self.missing:      ...  # node heal
    if "ffmpeg" in self.missing:    ...  # ffmpeg heal
    # ytdlp / bgutil heal 없음
```

이 설계 자체는 합리적입니다(POT 워커가 POT 의존성을 책임지므로). **하지만 heal 트리거가 죽으면서 이 경로조차 호출되지 않으므로**, 실제 관측 결과는 "어떤 컴포넌트도 heal되지 않는다"입니다. 즉 결함 C는 **A·B로 인해 표면화된 증상**이며, 우선순위는 A·B가 높습니다.

### [P1] 결함 D: heal 경로가 못 쓰는 정보

`component_intact(name, root)`의 계약상 `root`는 **실행 파일 경로**입니다 (docstring: "`root`는 **실행 파일 경로**다(`ffmpeg_exe()`/`node_exe()` 결과)"). 반면 `startup_state()`가 넘기는 것은 **디렉터리**(`record.install_path`)입니다. 두 입력 계약이 다르므로 `StartupStateResolver`가 구성원 검사를 추가하려면 **resolver 경로 해석이 선행되어야** 합니다.

### [P2] 결함 E: 표기 계약 불일치 (사용 기대 vs 실측)

사용자 기대는 주황색 WARN(`component missing`), 실측은 적색 `FAIL`:

```python
# minint/infra/updater.py:342-362 (DAMAGE 분기)
if v.state is State.DAMAGE:
    ...
    return "FAIL", msg, v.gate        # ← _missing_status()를 쓰지 않고 하드코딩

# minint/infra/updater.py:368 (FIRST_RUN 분기)
return _missing_status(), "not installed", v.gate
```

`State.gate`의 docstring에 **"FIRST_RUN이 REBUILD인 이유 — '곧 수급한다'는 준비가 아니다. OK로 보내면 '빌드가 없는데 환경이 준비됐다'는 거짓말이 된다"** 라고 명시되어 있음에도, TUI 1줄 요약(`workers/updater.py:143-153`)은 `Gate.BLOCK`을 무조건 적색 `FAIL`로 렌더합니다. heal이 실제로 일어날 수 있는 상태이므로 "장애"가 아니라 "복구 진행 중"으로 읽히는 것이 사용자 기대와 맞습니다.

### [P2] 결함 F: `n+2` UI 계약이 코드에 없음

플랜 Task 4.3 AC는 다음을 요구합니다:

> 복구 대상 컴포넌트가 n개이면 aggregate 시작 1줄, 컴포넌트별 n줄, aggregate 완료 1줄의 **n+2 슬롯**이 표시됨

---

## 5. 재현 테스트 (실측 증명)

`tests/test_startup_state_partial_damage.py`를 신설해 **두 판정기의 상반된 답을 실행으로 고정**했습니다.

```python
def test_partial_ytdlp_damage_is_seen_by_both_judges(tmp_path, monkeypatch):
    """yt_dlp/extractor만 지우면 verdict는 DAMAGE, startup_state는 READY — 불일치."""
    pkg = tmp_path / "yt-dlp"
    _healthy_ytdlp_tree(pkg)                       # 7개 표식(_MULTI_MARKER_PACKAGE) 완비
    manifest = _ytdlp_manifest(tmp_path)
    monkeypatch.setattr(config, "writable_base", lambda: str(tmp_path))

    # 사전 조건: 정상 상태에서 두 판정 일치
    assert verdict_from_manifest(manifest, "ytdlp", tmp_path).state is State.READY
    assert updater.startup_state() is State.READY

    shutil.rmtree(pkg / "yt_dlp" / "extractor")    # ★ 사용자 실측과 동일한 파괴 주입

    # 정확 판정기는 결손을 본다
    assert verdict_from_manifest(manifest, "ytdlp", tmp_path).state is State.DAMAGE

    # ★ 단절 지점: heal 경로는 같은 사실을 놓친다
    assert updater.startup_state() is State.READY, (
        "startup_state가 READY를 돌려주면 MainWindow._on_update_check_done의 "
        "`if startup_state() is State.DAMAGE` 분기가 거짓이 되어 "
        "_start_repair_provisioning()이 불린다. heal이 죽는다."
    )
```

**실측 결과**: `2 passed in 0.04s`

이 테스트는 현재의 **결함 상태를 정확히 기술하는 characterization test**입니다. heal이 정상 동작하도록 수정되면 이 테스트는 **실패하도록** 설계되어 있어(READY를 돌려주는 것이 결함), 수정 시 함께 뒤집어야 합니다.

보조 테스트 `test_missing_whole_artifact_still_reaches_damage`는 대조군입니다 — **루트 자체를 지우면** HealthAuditor도 `MISSING`을 보므로 `DAMAGE`가 나옵니다. 즉 **단절은 "부분 결손"에서만 발생**하며, "전체 결손"은 heal이 도달 가능한 우회 상태입니다.

---

## 6. 정비 및 정상화 로드맵 (Action Items)

| 우선순위 | 작업 항목 | 대상 모듈 | 조치 상태 | 정비 내용 |
| :---: | :--- | :--- | :--- | :--- |
| **P0** | heal 트리거를 정확한 판정기에 연결 | `ui/main_window.py` | **대기** | DAMAGE 분기에서 `startup_state()` 재호출 대신, `UpdateWorker`가 이미 계산한 `Gate.BLOCK` 사실(`_deps_failed`)을 신뢰해 heal 진입 |
| **P0** | 판정 SSOT 1계열화 | `infra/provisioning/auditor.py`, `state_resolver.py` | **대기** | `HealthAuditor`가 `component_intact`/`missing_members`를 구성원 차원에서 호출하거나, `startup_state()`가 `verdict.classify()`를 위임 |
| **P1** | heal 대상 컴포넌트 확대 | `control/pot_coordinator.py` | **대기** | P0 해결 후 재평가. POT 워커 책임 경계를 유지할지, 중앙 `DependencyOrchestrator`로 올릴지 결정 |
| **P1** | resolver 경로 선행 해석 | `infra/updater.py` | **대기** | `component_intact`의 "실행 파일 경로" 계약에 맞춰 resolver 경로 전달 |
| **P2** | DAMAGE 표기 색상 정리 | `infra/updater.py:362`, `workers/updater.py:143` | **대기** | heal 진행 중이므로 WARN 표기. `_missing_status()` 계열로 통일 |
| **P2** | `n+2` 슬롯 계약 구현 및 검증 | `ui/main_window.py`, `infra/provisioning/orchestrator.py` | **대기** | heal 재개 후 실제 3줄 출력 회귀 테스트 추가 |
| **P3** | 플랜 문서 상태 정정 | `tasks/archive/[v4.0.0][10]...md` | **대기** | Phase 4(DAMAGE 복구 배선) "완료" 표기 → 실측 미동작 반영 |
| **P3** | §5.3 후속 문서 정합성 | `docs/HANDOVER.md` 등 | **대기** | 선행 감사에서 식별된 잔여 항목 (`manifest.json` "구현 예정" 등) |

---

## 7. 검증 명령어 세트

```bash
# 1. 단절 재현 (현재 결함 상태에서 통과 = 결함 존재 증명)
uv run pytest tests/test_startup_state_partial_damage.py -q

# 2. 판정 SSOT 양쪽 확인
uv run pytest tests/test_startup_state_resolver.py tests/test_health_auditor.py -q

# 3. 자가치유 회귀 전체
uv run pytest tests/test_deps_self_healing_e2e.py tests/test_dependency_orchestrator.py \
                tests/test_deps_missing_scenarios.py -q

# 4. 전체 회귀
uv run pytest tests/ -q

# 5. 린터
uv run ruff check
```

**현재 기준선**: `1169 passed, 19 skipped, 1 warning` / `ruff check` → `All checks passed!`

---

## 8. 결론

플랜 [10]은 **상태 머신(`DependencyOrchestrator`)과 복구 워커(`UpdateWorker`)를 완성했으나, 둘을 잇는 배선 단 하나가 약한 판정기에 물려 있었다.** 사용자가 관찰한 "상태 머신은 완성됐는데 자가수급이 안 이어진다"는 진단이 정확하며, 그 원인은 다음 한 문장으로 요약됩니다.

> **"손상인가?"를 묻는 판정기가 두 개이고, heal을 결정하는 쪽이 정확하지 않은 쪽이었다.**

이는 플랜 [10] §1.2에서 기각한 "기존 코드를 살려 땜질하라"는 권고가 **판정 계층에는 적용되지 않았다**는 뜻이기도 합니다. 레거시 `verdict.classify`의 구성원 검사(ADR-017에서 7개 표식으로 강화한)는 정확했으나, 신규 `HealthAuditor`가 이를 대체하지 않고 **병행**되면서 ADR-013 §12-48의 이중 판정이 완성되었습니다.

수정은 **판정 SSOT를 1계열로 합치고, heal 트리거가 정확한 판정 결과를 소비하도록** 배선을 잇는 작업입니다. 워커·오케스트레이터·UI 구조 자체는 그대로 유지되며, 판단 로직만 단일화됩니다.
그러나 현재 코드에는 이 계약을 강제하는 코드가 없습니다. `component_id` 기반 슬롯 갱신은 `log_mirror`에 위임되어 있고, heal 시작/완료 aggregate 행의 발행 책임자는 `orchestrator._transition()`의 `emit_component("DEPS", status, "HEAL", message)`입니다. heal이 실행되지 않는 현재 상황에서는 관측되지 않으므로, **A·B 수정 후 별도 검증이 필요한 항목**입니다.

결과적으로 ADR-013 §12-48("판정 권한이 두 곳에 있으면 어느 한쪽이 뒤처진 판정을 승자처럼 내보내게 된다")이 그대로 재현됩니다. 실제로 뒤처진 쪽이 heal을 결정했으므로 **heal이 죽었습니다.**

회귀 지점은 커밋 `06ecda6`(*feat(startup): resolve dependency state from manifest*)에서 `startup_state()`가 신설되고, 이어 `907e36b`(*fix(ui): wire one-attempt startup dependency repair*)에서 `main_window`가 이 새 함수를 heal 트리거로 배선한 지점입니다. **heal 배선 자체는 Task 4.3으로 정확히 구현되었으나, 그 입력이 되는 판정기가 약했습니다.**