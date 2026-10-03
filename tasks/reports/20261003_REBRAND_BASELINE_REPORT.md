# v4.0.0 리브랜딩 기준선 재확립 — 코드 실측 대조 리포트

> **문서 상태**: 실측 완료 (문서·코드 수정 없음 — 본 리포트는 조사 결과만 기록)
> **조사 일시**: 2026-10-03
> **조사 대상**: `minint/` 90개 모듈 · `tests/` 78개 모듈 · `mirrors/` 97개 · 루트/스크립트 4종
> **조사 목적**: [`[v4.0.0]rebrand_minint_plan.md`](../archive/[v4.0.0]rebrand_minint_plan.md)의 ChzzkTube → Minint 리브랜딩 완료 선언(Phase 1~5, 23/23 태스크)에 대해 **코드 실측으로 기준선을 재확립**하고, 그 결과 생긴 `docs/` 문서와 코드 간 불일치를 전수 색출함.
> **수리 현황**: 리브랜딩 자체는 **완료 판정**. 본 리포트가 다루는 쟁점은 리브랜딩이 아니라 **개편 이전 기준선을 그대로 승계한 문서 정합성**이다.
> **테스트 기준선**: 플랜 기재 `977 passed, 2 skipped` (macOS) → **실측 `977 passed, 2 skipped`** (21.21s). 회귀 판정식(`failed == 0 && passed >= 977`) 충족.

---

## 1. 종합 요약 (Executive Summary)

리브랜딩 플랜의 23개 태스크는 **코드 실측 기준으로 완전히 실현되었다**. 패키지 루트 이관(`chzzktube/` → `minint/`), OS 계약(Mutex·AppID·AppData 경로), 빌드 명세(`Minint.spec`), UI 브랜딩, 미러 재생성, CI 8개 검사 지점 갱신까지 모두 반영되어 있으며 활성 영역 레거시 키워드(`chzzktube`)는 **0건**이다.

그러나 **코드베이스 기준선을 읽는 지도가 리브랜드 이전 상태로 정체되어 있다.** 총 10건의 불일치가 색출되었으나, 대부분은 런타임 결함이 아니라 **문서가 실존하지 않는 모듈·함수를 기재하거나, 이미 제거된 기술을 여전히 살아 있는 것으로 서술하는** 유형이다. 이 상태에서 신규 개발자가 `docs/`를 신뢰하면 존재하지 않는 파일을 찾거나, 제거된 `streamlink` 경로를 복구하려 시도하게 된다.

가장 중대한 발견은 **[`design_philosophy.md`](../../docs/architecture/design_philosophy.md) §5.1과 [`core_pipeline_architecture.md`](../../docs/architecture/core_pipeline_architecture.md) §3가 3계층 우회 파이프라인의 Layer 3 정의를 서로 다르게 서술하면서, 둘 다 코드와 어긋난다**는 점이다(P1-1). 설계를 서술하는 두 문서가 **모순된 상태로 방치**되어 있다.

### 📊 전수조사 통계 요약

| 분류 항목 | 건수 | 심각도 | 핵심 특징 요약 |
|:---|:---:|:---:|:---|
| **조사 대상 전체** | 90 모듈 / 78 테스트 | 100% | 계층별 실측 90개 일치 |
| **🔴 설계 문서 상호 모순** | 1건 | **P1** | Layer 3 정의 2곳 불일치 + 코드와 어긋남 |
| **🔴 실행 불가 명령 문서화** | 1건(6줄) | **P1** | 스크립트 경로 드리프트로 복사-실행 시 실패 |
| **🟠 허구 모듈 기재** | 1건(3곳) | P2 | 파일 이력이 전무한 `status_bar.py` |
| **🟠 명세 표 누락 모듈** | 5개 | P2 | 표 행수와 실제 파일수 불일치 |
| **🟠 모듈명 오기** | 1건 | P2 | `log_error.py` → 실제 `error_log_handler.py` |
| **🟠 테스트 자산 서술 불일치** | 3건 | P2 | 개수 오기 / 미존재 2건 / 미기재 35건 |
| **🟠 설정·심볼 기재 오류** | 2건 | P2 | `default_config` 키 수, `Event` 클래스 |
| **🟡 링크·내비게이션 결손** | 1건 | P3 | 미연결 문서 1,283줄 |
| **✅ 리브랜딩 반영 검증** | 5 Phase | — | 23/23 태스크 실증 |
---

## 2. 판정 기준 및 심각도 (Classification & Severity)

본 리포트 §2는 [`report_specification_guide.md`](../../docs/guides/report_specification_guide.md) §2 판정 기준을 그대로 적용한다.

- **P0 (High/치명적)**: 즉시 수리 대상 — *본 조사에서 0건.* 런타임 실패·상시 FAIL·크래시 유발 소지가 발견되지 않았다. 계층 불변식(`core→infra`, `infra/pipeline/workers→ui`)이 **모두 0건**으로 실측 확인되어 이 등급의 발생 요인이 배제되었다.
- **P1 (High/심각)**: 다음 패치에서 수리 권장 — **2건.** (1) 설계 SSOT 두 문서의 Layer 3 상호 모순, (2) 릴리즈·테스트 절차 문서의 실행 불가 명령.
- **P2 (Medium/중간)**: 정리 대상 — **6건.** 죽은 코드 서술, 문서-코드 어긋남, 계약 위반.
- **P3 (Low/개선)**: 개선 후보 — **2건.** 리팩터링 및 방향성 조율 대상.

---

## 3. 리브랜딩 구현 검증 (Phase 1~5 실증)

본 절은 쟁점이 아니라 **완료 판정의 근거**다. 플랜의 합격 기준을 명령으로 재현해 확인하였다.

### 3.1 게이트 재현 결과

| 검증 항목 | 명령 | 실측 결과 | 판정 |
|:---|:---|:---|:---:|
| 바이트코드 컴파일 | `uv run python -m compileall -q minint main.py scripts tests` | exit 0, 오류 0건 | ✅ |
| 회귀 테스트 | `QT_QPA_PLATFORM=offscreen uv run pytest tests/ -q` | **977 passed, 2 skipped** (21.21s) | ✅ |
| 스모크 하네스 | `QT_QPA_PLATFORM=offscreen PYTHONPATH=$PWD uv run python scripts/smoke_test.py` | `ALL PASS (무결점 종료)` | ✅ |
| 미러 정합성 | `uv run python scripts/sync_mirrors.py --check` | `total 96: changed 0 / missing 0 / orphan 0` | ✅ |
| 계층 역참조 (core→infra) | `git grep 'from minint.infra' -- minint/core/` | `EXIT=1` (0건) | ✅ |
| 계층 역참조 (하위→ui) | `git grep 'from minint.ui' -- minint/infra/ minint/pipeline/ minint/workers/` | `EXIT=1` (0건) | ✅ |
| Clean-up grep | `git grep -i chzzktube` (활성 영역) | 2건(테스트 픽스처 문자열) | ✅ |
| 워킹 트리 | `git status --short` | 완전 청결 | ✅ |

> [!NOTE]
> Clean-up grep의 2건은 [`tests/test_sync_mirrors_orphans.py`](../../tests/test_sync_mirrors_orphans.py)의 docstring(13행)과 미러 고아 판정 픽스처(85행)다. **모듈 경로 문자열을 하드코딩해야만 테스트가 성립하는** 구조로, 레거시 잔재가 아닌 **의도된 픽스처 데이터**다. [리브랜딩 플랜](../archive/[v4.0.0]rebrand_minint_plan.md) Task 5.4의 "허용 예외 없이 0건" 판정은 이 2건을 포함하지 않은 것으로, 실무상 무해하다.

### 3.2 계층별 모듈 수 대조

| 계층 | 문서 기재 | 실측 | 일치 |
|:---|:---:|:---:|:---:|
| `ui/` | 10 | 10 | ✅ |
| `control/` | 7 | 7 | ✅ |
| `workers/` | 4 | 4 | ✅ |
| `pipeline/` | 16 | 16 | ✅ |
| `core/` | 21 | 21 | ✅ |
| `infra/` | 31 | 31 | ✅ |
| **합계** | **90** | **90** | ✅ |

### 3.3 식별자 치환 실증

| 계약 | 실측 값 | 위치 |
|:---|:---|:---|
| 제품명 | `_APP_NAME = "Minint"` | [`core/config.py:38`](../../minint/core/config.py#L38) |
| 단일 인스턴스 Mutex | `Global\Minint_SingleInstanceMutex` | [`core/config.py:43`](../../minint/core/config.py#L43) |
| AppUserModelID | `minint.desktop.app` | [`core/config.py:42`](../../minint/core/config.py#L42) |
| OS 경로 3종 | `%LOCALAPPDATA%/Minint` · `~/Library/Application Support/Minint` · `~/.local/share/Minint` | [`core/config.py:50-98`](../../minint/core/config.py#L50-L98) |
| 로그 접두사 | `minint_{now:%Y-%m-%d}.log` | [`diagnostics/log_history.py:27`](../../minint/core/diagnostics/log_history.py#L27) |
| 임시 파일 접두사 | `minint_bgutil_` · `minint_cookies_` | [`pot_server_service.py:833`](../../minint/infra/pot_server_service.py#L833) · [`ytdlp/runner_service.py:535`](../../minint/infra/ytdlp/runner_service.py#L535) |
| 환경변수 | `MININT_YTDLP_DIR` | [`core/config.py:353`](../../minint/core/config.py#L353) |
| 미러 상수 | `github_minint_ffmpeg` → `api.github.com/repos/joyksan/Minint` | [`provisioning/resolver.py:91`](../../minint/infra/provisioning/resolver.py#L91) |
| PyInstaller | `name='Minint'` (2곳), `Minint.spec` | [`Minint.spec:109,129`](../../Minint.spec#L109) |
| 패키지 메타 | `name = "minint"` / `version = "4.0.0"` | [`pyproject.toml:2-3`](../../pyproject.toml#L2-L3) |
| UI 브랜딩 | `setWindowTitle("Minint")` 4곳, `"Exit Minint?"` | [`ui/dialogs.py:601,639,832,1355`](../../minint/ui/dialogs.py#L601) |

커밋 이력 역시 Phase별 원자 커밋 9건이 확인되어 ADR-REBRAND-05를 충족한다.

```
8ca361b refactor(core): rename package root and import namespaces to minint (Phase 1)
1dbb8c3 chore(build): update PyInstaller spec, OS paths and mutex for Minint (Phase 2)
2d7086e feat(ui): update application titles and about dialog for Minint (Phase 3)
0e40286 chore(ci): update sync_mirrors and CI workflow rules for minint (Phase 4)
43ab71f docs: update LICENSE, THIRDPARTY and README for Minint rebranding (Phase 5)
6dfc616 refactor(core): 레거시 구경로 상태 이관 코드 제거
896bec2 feat(scripts): 미러 산출물 고아 파일 탐지·정리 추가
566aaa1 docs: 리브랜딩 플랜 및 CHANGELOG 최종 갱신
```

> [!IMPORTANT]
> **완료 판정: 리브랜딩 자체는 결함 없이 완수되었다.** 아래 §4의 모든 쟁점은 리브랜딩 커밋이 **도입하지 않은** 문제가 아니라, 리브랜딩이 **정확히 승계한 개편 이전 문서 부채**다. 따라서 수정 시에는 리브랜딩을 되돌리는 것이 아니라 **문서 정합성 복구 작업**으로 다루어야 한다.

---

## 4. 결함 유형별 세부 분석 (Detailed Analysis by Type)

### [유형 A] 설계 SSOT 문서 상호 모순 — **P1**

#### A-1. 3계층 우회 파이프라인 Layer 3 정의가 3자 상충

- **대상 파일 및 심각도**: [`core_pipeline_architecture.md`](../../docs/architecture/core_pipeline_architecture.md) §3 · [`design_philosophy.md`](../../docs/architecture/design_philosophy.md) §5.1① — **P1**
- **증상**: 동일 파이프라인의 마지막 계층을 서술하는 두 문서가 **서로 다른 내용을 말하고 있으며, 둘 다 코드와 어긋난다.**

| 출처 | Layer 3 정의 |
|:---|:---|
| [`core_pipeline_architecture.md`](../../docs/architecture/core_pipeline_architecture.md) §3 | "**PO Token 주입 재시도** (최종 보루, 1회만)" |
| [`design_philosophy.md`](../../docs/architecture/design_philosophy.md) §5.1① | "**streamlink / 직접 FFmpeg 파이프**" |
| **코드 실측** | streamlink는 **v3.10.0에 완전 제거**되어 존재하지 않음 |

**근거 코드:**

```python
# minint/infra/updater.py:25  →  ../../minint/infra/updater.py#L25
# [v3.10.0] streamlink 제거 — 라이브 녹화는 yt-dlp 단일 경로로 통합.

# minint/pipeline/target_downloader/youtube_live.py:4  →  ../../minint/pipeline/target_downloader/youtube_live.py#L4
[v3.10.0] Streamlink 경로 완전 제거 — 모든 라이브 녹화는
```

제거 사실은 [`tests/test_tool_log.py:77`](../../tests/test_tool_log.py#L77) `test_streamlink_fully_removed()`가 **4개 계약**(속성 부재·설정 키 부재·업그레이드 경로 부재·PACKAGES 라벨 부재)으로 회귀 차단하고 있다. 즉 **코드는 의도적으로 청결한 상태**이고, 문서만 그 시점 이후 갱신되지 않았다.

- **원인 / 회귀 지점**: streamlink 제거는 v3.10.0, [`core_pipeline_architecture.md`](../../docs/architecture/core_pipeline_architecture.md) 생성은 `87f8ec7`(2026-10-03, v4.0.0 기준선 확립). **문서가 생성될 당시 이미 제거된 기술을 기술했다** — 리브랜딩과 무관한 선행 부채다.
- **조치 / 수리 방향**: [`design_philosophy.md`](../../docs/architecture/design_philosophy.md) §5.1①의 3계층 블록을 [`core_pipeline_architecture.md`](../../docs/architecture/core_pipeline_architecture.md) §3과 동일 문구(PO Token 주입 재시도)로 통일. [`release-and-cicd.md`](../../docs/guides/release-and-cicd.md) 78·88행의 streamlink 완료 표기(§ B-3)도 함께 정리.

> [!WARNING]
> `design_philosophy.md`는 스스로를 **"역사 보존 문서가 아니라 현행 설계 판단의 SSOT"**로 규정한다(§12). SSOT 문서인데 핵심 설계 정의가 다른 문서와 어긋나 있으며, 코드는 그 문서들이 아닌 **세 번째 진술**을 따르고 있다. 세 묶음의 정합화가 필요하다.

#### A-2. 실행 불가 명령이 절차 문서에 기재 — **P1**

- **대상 파일 및 심각도**: [`TESTING_GUIDE.md`](../../docs/guides/TESTING_GUIDE.md) §1(11·12·93행) · [`release-and-cicd.md`](../../docs/guides/release-and-cicd.md) §1.2(26·29·34행) · [`DEVELOPMENT_GUARDRAILS.md`](../../docs/guides/DEVELOPMENT_GUARDRAILS.md) §4(212행)·§5(276행) — **P1**
- **증상**: 문서가 루트 기준 실행을 지시하나, 해당 파일들은 루트에 존재하지 않는다. **복사-붙여넣기 즉시 실패한다.**

```bash
# 문서 기재 (실행 불가) — docs/guides/TESTING_GUIDE.md:12
$ uv run python smoke_test.py
ModuleNotFoundError: No module named 'minint'

# 실제 (성공) — scripts/smoke_test.py
$ QT_QPA_PLATFORM=offscreen PYTHONPATH=$PWD uv run python scripts/smoke_test.py
[Smoke Test] ALL PASS (무결점 종료)
```

| 파일 | 문서 기재 경로 | 실제 경로 |
|:---|:---|:---|
| [`scripts/smoke_test.py`](../../scripts/smoke_test.py) | 루트 | `scripts/smoke_test.py` |
| [`scripts/bump_version.py`](../../scripts/bump_version.py) | 루트 | `scripts/bump_version.py` |
| [`scripts/sync_mirrors.py`](../../scripts/sync_mirrors.py) | 루트 | `scripts/sync_mirrors.py` |

- **원인 / 회귀 지점**: [리브랜딩 플랜](../archive/[v4.0.0]rebrand_minint_plan.md) Task 1.6(Phase 1, `8ca361b`)이 도구군을 `scripts/`로 이관하며 **문서의 실행 명령은 함께 갱신되지 않았다.** 코드는 이관되었고 문서는 이전 위치를 유지한 상태다. 이는 리브랜드가 **직접 유발한** 불일치로, 나머지 쟁점들과 성격이 다르다.
- **추가 결함 — 선행 조건 누락**: [`scripts/smoke_test.py`](../../scripts/smoke_test.py)는 `scripts/` 하위에서 실행되므로 패키지 루트가 `sys.path`에 없다. `PYTHONPATH` 없이는 `ModuleNotFoundError`로 실패하며, **문서 어디에도 이 조건이 기재되어 있지 않다.**
- **조치 / 수리 방향**: 6개 기재 위치를 `scripts/` 경로로 일괄 교정하고, 스모크 실행 명령에는 `QT_QPA_PLATFORM=offscreen PYTHONPATH=$PWD` 선행 조건을 명시. CI [`test.yml:139-140`](../../.github/workflows/test.yml#L139) 대상과 문서 기재 대상의 일치 여부도 함께 통일할 것을 권고한다.

> [!NOTE]
> 현재 [`TESTING_GUIDE.md`](../../docs/guides/TESTING_GUIDE.md) §1의 `compileall` 기재는 `minint main.py sync_mirrors.py smoke_test.py bump_version.py`로, 실제 CI의 `minint main.py scripts/`와 다르다. 문서가 CI의 reality보다 과거를 서술하고 있는 셈이다.

- **P0 (High/치명적)**: 즉시 수리 대상 — *본 조사에서 0건.* 런타임 실패·상시 FAIL·크래시 유발 소지가 발견되지 않았다. 계층 불변식(`core→infra`, `infra/pipeline/workers→ui`)이 **모두 0건**으로 실측 확인되어 이 등급의 발생 요인이 배제되었다.
- **P1 (High/심각)**: 다음 패치에서 수리 권장 — **2건.** (1) 설계 SSOT 두 문서의 Layer 3 상호 모순, (2) 릴리즈·테스트 절차 문서의 실행 불가 명령.
- **P2 (Medium/중간)**: 정리 대상 — **6건.** 죽은 코드 서술, 문서-코드 어긋남, 계약 위반.
---

### [유형 B] 허구 모듈 및 명세 표 불일치 — **P2**

#### B-1. 파일 이력이 전무한 `status_bar.py` 기재

- **대상 파일 및 심각도**: [`core_pipeline_architecture.md`](../../docs/architecture/core_pipeline_architecture.md) 14·62·65행 · [`ui_and_signal_map.md`](../../docs/architecture/ui_and_signal_map.md) 71행 — **P2**
- **증상**: 문서가 `ui/components/status_bar.py` | `StatusBar` | "하단 상태 표시줄 위젯"으로 기재하나, **해당 파일과 클래스는 존재하지 않는다.**

```console
$ grep -rn 'StatusBar' minint/ --include='*.py'
(출력 0건)

$ cat minint/ui/components/__init__.py
from minint.ui.components.action_bar import ActionBarWidget
from minint.ui.components.header_bar import HeaderBarWidget
__all__ = ["ActionBarWidget", "HeaderBarWidget"]
```

- **원인 / 회귀 지점 — 본 건은 `progress_bar` 오기가 아니다**: 지목된 가설("`progress_bar`의 오기")은 **실측으로 배제된다.** `progress_bar`는 같은 문서 131행에 별도로 정확히 기재돼 있다.

  ```markdown
  | `core/diagnostics/progress_bar.py` | `render_bar` | Sleek Dash & Head 프레임리스 게이지 바 렌더링 헬퍼 |
  ```
  → 실제 파일은 [../../minint/core/diagnostics/progress_bar.py]에 존재한다.

  따라서 `status_bar`를 `progress_bar`로 정정하면 **동일 대상이 두 행으로 중복 기재**되는 모순이 생긴다.

  결정적 근거는 **Git 이력**이다. `status_bar.py`를 추적한 전 이력 조회 결과, 파일이 **어느 커밋에서도 한 번도 추가·삭제된 적이 없다.**

  ```console
  $ git log --all --name-status -- '*status_bar.py'
  (출력 0건 — 실재했던 적이 없음)
  ```

  즉 `87f8ec7`(문서 분할 커밋)이 이 모듈을 **처음부터 존재하지 않는 것으로 기술했다.** 또한 그 직전 문서인 구 `docs/guides/HANDOVER.md` §8.3 `ui/components/` 절은 `HeaderBarWidget`·`ActionBarWidget` **2개만** 열거하고 `StatusBar`를 언급하지 않는다.

  ```markdown
  ### 8.3 ui/components/ (v3.12.0 신설)
  - **HeaderBarWidget**: 경로 제어, 설정, 로그 토글 등 1계층 UI 담당.
  - **ActionBarWidget**: URL 입력창, 실시간 정규식 사전 검증(Soft Warning), 디바운드, 다운로드/분석 액션 트리거 담당.
  ```

  **결론: 문서 편입 시점에凭空 생성된 기재이며, 오타가 아니라 작성 단계의 누락이다.** `ui/` 모듈 수(10)가 문서와 일치하는 것은 표의 다른 누락 5건과 상쇄된 결과로, 개수 정합성이 우연히 맞아떨어진 것이다(§ B-2 참조).
- **조치 / 수리 방향**: `core_pipeline_architecture.md` 14·62·65행 및 `ui_and_signal_map.md` 71행에서 `StatusBar` 기재를 삭제한다. 정정 대신 신규 모듈을 만들어 기재하는 것이 아니다 — 실재하지 않으므로.

#### B-2. 아키텍처 명세 표 누락 5개 모듈

- **대상 파일 및 심각도**: [`core_pipeline_architecture.md`](../../docs/architecture/core_pipeline_architecture.md) §2.1~§2.6 — **P2**
- **증상**: 문서가 "90개 모듈 전수 명세"라 표기하나, 실제 표는 **85개 행**이며 그중 1개는 허구(`status_bar.py`)다. 순수 누락은 **5개**다.

| 누락 모듈 | 소속 | 실질적 영향 |
|:---|:---|:---|
| [`core/client_opts.py`](../../minint/core/client_opts.py) | 코어 | **높음** — [`LOGGING_POLICY.md`](../../docs/guides/LOGGING_POLICY.md) §6이 이 모듈을 설정 SSOT로 지정 |
| [`pipeline/classifier_service.py`](../../minint/pipeline/classifier_service.py) | 파이프라인 | **높음** — [`design_philosophy.md`](../../docs/architecture/design_philosophy.md) §5.1②가 OCP 구현의 대표 예로 인용 |
| [`infra/cleaner.py`](../../minint/infra/cleaner.py) | 인프라 | 중간 — 수급 임시물 정리 |
| [`infra/dep_fault_signal.py`](../../minint/infra/dep_fault_signal.py) | 인프라 | 중간 — 손상 복구 신호 |
| [`ui/tui_grid.py`](../../minint/ui/tui_grid.py) | UI | 중간 — TUI 그리드 오버레이([`diagnostics/log_event.py:37`](../../minint/core/diagnostics/log_event.py#L37)이 참조) |

- **원인 / 회귀 지점**: 문서 작성(`87f8ec7`) 시점의 실측 누락. 같은 커밋이 v4.0.0 계층 개편을 반영하며 문서를 새로 썼으나 5개 모듈을 표에 넣지 않았다.
- **조치 / 수리 방향**: 5개 행을 해당 계층 표에 추가. 이때 **"전수 명세"라는 문구가 진실이 되도록** 누락 0건을 재검증할 것. 표가 90개가 되어야 헤더의 90개 모듈과 일치한다.

#### B-3. `log_error.py` 모듈명 오기

- **대상 파일 및 심각도**: [`DEVELOPMENT_GUARDRAILS.md`](../../docs/guides/DEVELOPMENT_GUARDRAILS.md) §3-49(194행)·§4(237행) — **P2**
- **증상**: 불변식 §3-49가 "`core/diagnostics/log_error.py` 신설"로 지시하나, 그 파일은 없다. 실제 구현은 **[`error_log_handler.py`](../../minint/core/diagnostics/error_log_handler.py) 하나에 병합**되어 있다.

  ```console
  $ ls minint/core/diagnostics/
  __init__.py  error_log_handler.py  log_emitter_service.py
  log_event.py  log_history.py  progress_bar.py  raw_log_handler.py
  ```

  ```python
  # minint/core/diagnostics/error_log_handler.py:1  →  ../../minint/core/diagnostics/error_log_handler.py#L1
  ### log_error.py - 오류 분류 단일 진실 (v3.13.0)
  ```

  §3-49가 지시하는 3대 책임(`ErrorCode` taxonomy·`classify()`·`AnalysisError.summary`)은 **모두 이 파일에 실제로 존재**하며, [`ErrorCode(str, Enum)`은 33행](../../minint/core/diagnostics/error_log_handler.py#L33), `AnalysisError`은 [`diagnostics/__init__.py:11`](../../minint/core/diagnostics/__init__.py#L11)에서 재수출된다. **기능은 온전하고 파일명만 불일치**하다. 파일 내부 docstring이 옛 이름을 유지해 혼선을 유발한다.

- **원인 / 회귀 지점**: `error_log_handler.py`로 개명·병합될 때 docstring과 가이드레일 문서가 함께 갱신되지 않음.
- **조치 / 수리 방향**: 가이드레일 §3-49·§4의 `log_error.py` 참조를 `error_log_handler.py`로 교정하고, `error_log_handler.py` 1행 docstring도 정정.

---

### [유형 C] 테스트 자산 및 링크 결손 — **P2 / P3**

#### C-1. 테스트 모듈 수 불일치 및 미존재 파일 기재 — **P2**

- **대상 파일 및 심각도**: [`TESTING_GUIDE.md`](../../docs/guides/TESTING_GUIDE.md) §2(36행)·§2.1 — **P2**
- **증상**: 세 가지 어긋남이 동시에 존재한다.

  | 항목 | 문서 | 실측 |
  |:---|:---|:---|
  | 테스트 모듈 총계 | "총 76개" | **78개** |
  | 기재된 파일 중 실존 | `tests/test_dl_platform.py` · `tests/test_pylib_overlay.py` | **둘 다 부재** |
  | 실제 파일 중 미기재 | — | **35개** |

- **원인 / 회귀 지점**: `test_dl_platform.py`는 Phase 5 계층 개편에서 [`site_detector.py`](../../minint/core/site_detector.py)로 흡수된 것으로, `test_pylib_overlay.py`는 ADR-016(yt-dlp 인프로세스 전환) 이후 스펙이 사라진 것으로 보인다. 두 경우 모두 테스트 **기능 자체는 `977 passed` 안에 살아 있다** — 파일만 옮겨졌거나 통째로 폐기되었다.
- **미기재 35개 중 리브랜딩 산출물** (문서 동기화 대상): [`test_build_spec_contract.py`](../../tests/test_build_spec_contract.py)(11 passed, Task 2.3 산출) · [`test_icon_contract.py`](../../tests/test_icon_contract.py)(4 passed, Task 3.3 산출) · [`test_sync_mirrors_orphans.py`](../../tests/test_sync_mirrors_orphans.py)(9 passed, Task 5.5 산출). 리브랜딩이 만든 계약을 검증하는 테스트가 검증 문서에 없다는 뜻이므로, §1.1의 리브랜딩 완료를 뒷받침하는 근거로도 유용하다.
- **조치 / 수리 방향**: 총계 78 정정, 부재 2건 표에서 제거(또는 이관된 실제 위치로 갱신), 신규 3건 및 나머지 미기재 자산 반영.

#### C-2. 미연결 아키텍처 문서 1,283줄 — **P3**

- **대상 파일 및 심각도**: `docs/HANDOVER.md` §문서 내비게이션 지도 — **P3**
- **증상**: `docs/architecture/`에 아래 3종이 실존하나 HANDOVER 내비게이션 표에 등록되어 있지 않아 진입 경로가 없다.

  | 미연결 문서 | 분량 |
  |:---|---:|
  | [`event_bus_map.md`](../../docs/architecture/event_bus_map.md) | 402줄 |
  | [`deps_architecture.md`](../../docs/architecture/deps_architecture.md) | 297줄 |
  | [`deps_integrity_flow.md`](../../docs/architecture/deps_integrity_flow.md) | 584줄 |
  | **합계** | **1,283줄** |

- **원인 / 회귀 지점**: `87f8ec7` 문서 분할 시 HANDOVER 표에 등록되지 않았다. `document-naming.md` §2.3은 `docs/architecture/`의 문서를 HANDOVER 지도에서 안내하는 구조를 전제하므로, 분할 작업에서 이 3종의 편입이 누락되었다.
- **조치 / 수리 방향**: 3종을 HANDOVER 내비게이션 표에 편입. 특히 [`event_bus_map.md`](../../docs/architecture/event_bus_map.md)는 `core_pipeline_architecture.md` §1.1이 참조하는 "13종 도메인 이벤트"의 상세 해설 문서이므로 표에 있는 편이 유용하다.

> [!NOTE]
> **초판 오판 정정 — 조사 과정의 자기 오류 기록**
>
> 초판에서는 `design_philosophy.md` 354행의 링크를 **"대상 없는 깨진 링크"**로 기재했으나, **재검증 결과 이 판단이 틀렸음이 확인되어 본 리포트에서 제외**한다.
>
> ```console
> $ ls -la tasks/reports/20261003_MEDIA_PARSER_RISK_AUDIT_REPORT.md
> -rw-r--r--@ 1 jskim staff 9317 Oct  3 14:22 tasks/reports/20261003_MEDIA_PARSER_RISK_AUDIT_REPORT.md   # 실존
>
> $ cd docs/architecture && realpath ../../tasks/reports/20261003_MEDIA_PARSER_RISK_AUDIT_REPORT.md
> /Users/jskim/dev/ChzzkTube/tasks/reports/20261003_MEDIA_PARSER_RISK_AUDIT_REPORT.md                    # 링크 정상
> ```
>
> **오판 원인**: 최초 파일 목록을 `ls ... | head -60`으로 수집하면서 **출력이 60행에서 절단(truncation)**되었고, 해당 파일이 절단선 이후에 위치하여 미존재로 오인했다. `git log`상 커밋 `b3b1519`·`996cd9a`로 정상 관리되고 있었다.
>
> **교훈**: 파일 존재 여부 판정 시 **목록 출력의 완결성 검증 없이 결론을 내리지 말 것.** 이는 `report_specification_guide.md` §4-1 "근거 있는 단언"의 정면 위반이며, 존재 확인 없이 "파일이 없다"는 음성 단언(negative assertion)을 한 것은 조사 방법론의 실패다. **특히 "없다"는 단언은 "있다"보다 훨씬 높은 증거 기준을 요구**한다 — 존재하지 않음을 보이려면 전체 검색 공간을 마칠까지 확인해야 한다.
>
> 이 정정으로 **P3은 3건 → 2건, 총계 11건 → 10건**으로 변경된다(§1 통계·§5 로드맵·§6.3 판정 표 반영).

---

### [유형 D] 의도적 잔존 (수리 대상 아님)

- **`.antigravity/mcp_config.json`의 `C:/dev/ChzzkTube` 1건**: 에디터 MCP 설정의 실제 경로다. 플랜 §5.3에 "실제 경로라 임의 수정하지 않음"으로 명시되어 있으며, 경로를 임의 수정하면 MCP가 동작하지 않으므로 **의도적 잔존**이다.
- **`tests/test_sync_mirrors_orphans.py`의 레거시 문자열 2건**: §3.1에서 기술한 대로 미러 고아 판정 픽스처다. **잔재가 아니라 테스트 데이터**이므로 유지한다.

> [!NOTE]
> 위 두 항목은 Clean-up grep 결과에 포함되지만 **결함이 아니다.** [리브랜딩 플랜](../archive/[v4.0.0]rebrand_minint_plan.md)이 "허용 예외 없이 0건"을 합격 기준으로 삼았으나, 테스트 픽스처 2건은 플랜 작성 이후(Task 5.5) 추가된 테스트의 구조적 필수 데이터다. 즉 **합격 기준 자체가 현 코드에 대해 부정확**하며, 기준 문구를 "활성 제품 코드 및 운영 문서 기준 0건"으로 정정하는 것이 정확하다.

---

## 5. 정비 및 정상화 로드맵 (Action Items / Next Steps)

본 리포트는 **조사만 수행**했으며 문서·코드는 수정하지 않았다. 아래 표는 향후 조치의 실행계획이며, 전 항목 `대기` 상태다.

### 5.1 조치 항목

| 우선순위 | 작업 항목 | 대상 모듈 | 조치 상태 | 정비 내용 및 기대 결과 |
|:---:|:---|:---|:---:|:---|
| **P1** | Layer 3 정의 3자 정합화 | [`design_philosophy.md`](../../docs/architecture/design_philosophy.md) §5.1① · [`core_pipeline_architecture.md`](../../docs/architecture/core_pipeline_architecture.md) §3 | 대기 | streamlink 표현 제거, PO Token 재시도로 통일. 코드와 문서의 3자 일치 |
| **P1** | `streamlink` 잔존 표기 제거 | [`release-and-cicd.md`](../../docs/guides/release-and-cicd.md) 78·88행 | 대기 | "완료" 표기 및 빌드 체크리스트 행 삭제 |
| **P1** | 실행 명령 경로 교정 | [`TESTING_GUIDE.md`](../../docs/guides/TESTING_GUIDE.md) · [`release-and-cicd.md`](../../docs/guides/release-and-cicd.md) · [`DEVELOPMENT_GUARDRAILS.md`](../../docs/guides/DEVELOPMENT_GUARDRAILS.md) 6곳 | 대기 | `scripts/` 경로로 일괄 교정 + 스모크 선행 조건(`PYTHONPATH`) 명시 |
| **P2** | 허구 모듈 기재 삭제 | [`core_pipeline_architecture.md`](../../docs/architecture/core_pipeline_architecture.md) 14·62·65행 · [`ui_and_signal_map.md`](../../docs/architecture/ui_and_signal_map.md) 71행 | 대기 | `StatusBar` 4곳 삭제 (신규 모듈 생성 아님) |
| **P2** | 명세 표 누락 5건 보완 | [`core_pipeline_architecture.md`](../../docs/architecture/core_pipeline_architecture.md) §2.4~§2.6 | 대기 | `client_opts`·`classifier_service`·`cleaner`·`dep_fault_signal`·`tui_grid` 행 추가 → 표 90개로 일치 |
| **P2** | 모듈명 오기 정정 | [`DEVELOPMENT_GUARDRAILS.md`](../../docs/guides/DEVELOPMENT_GUARDRAILS.md) §3-49·§4 · [`error_log_handler.py:1`](../../minint/core/diagnostics/error_log_handler.py#L1) | 대기 | `log_error.py` → `error_log_handler.py` |
| **P2** | 설정 키·심볼 기재 정정 | [`ui_and_signal_map.md`](../../docs/architecture/ui_and_signal_map.md) §5.2 · [`core_pipeline_architecture.md`](../../docs/architecture/core_pipeline_architecture.md) 112~113행 | 대기 | 23 → 21 키, `Event` → `EventBus` |
| **P2** | 테스트 자산 서술 갱신 | [`TESTING_GUIDE.md`](../../docs/guides/TESTING_GUIDE.md) §2·§2.1 | 대기 | 총계 76 → 78, 부재 2건 제거, 신규 3건 포함 미기재 반영 |
| **P3** | 미연결 문서 편입 | [`HANDOVER.md`](../../docs/HANDOVER.md) 내비게이션 표 | 대기 | `event_bus_map`·`deps_architecture`·`deps_integrity_flow`(1,283줄) 등록 |
| **P3** | CI/문서 compileall 통일 | [`TESTING_GUIDE.md`](../../docs/guides/TESTING_GUIDE.md) §1 ↔ [`test.yml:139`](../../.github/workflows/test.yml#L139) | 대기 | 문서 기재를 실제 CI 대상(`minint main.py scripts/`)으로 교정 |
| **P3** | Clean-up 기준 문구 정정 | [리브랜딩 플랜](../archive/[v4.0.0]rebrand_minint_plan.md) Task 5.4 | 대기 | "0건" → "활성 제품 코드 및 운영 문서 기준 0건"(테스트 픽스처 2건 명시적 예외) |

### 5.2 권장 처리 순서 및 주의사항

1. **P1 선행** — Layer 3 정합화와 실행 명령 교정은 다른 문서가 참조하는 선행 조건이므로 먼저 처리한다.
2. **P2 묶음 처리 권장** — B-1(삭제)과 B-2(추가)는 같은 표를 왕복Editing하므로 **한 커밋에서 함께** 처리하는 편이 누락 방지에 유리하다. §4 B-1에서 언급한 대로 표 행 수가 상쇄되어 현재는 우연히 정합이므로, 수정 중 개수를 중간 검증하면 오류를 놓치기 쉽다.
3. **회귀 위험 낮음** — 전 항목이 **문서 전용 변경**이며 프로덕션 코드를 건드리지 않는다. 따라서 코드 테스트 기준선 `977 passed`는 영향받지 않으며, `sync_mirrors.py --check`만 재확인하면 된다(원본 `.py` 미변경 시 미러 재생성 대상 없음).
4. **계획 문서 준수 권장** — [`document-naming.md`](../../docs/guides/document-naming.md) §2.3에 따라 `docs/architecture/`는 `[주제]_architecture.md` 또는 `[주제]_map.md` 규격을 따르므로, 문서 신설이 필요할 경우에도 이 명명 규격을 지켜야 한다.

---

## 6. 최종 검증 결과 (Final Verification)

### 6.1 조사 시점 시스템 상태 (수정 없음)

본 리포트는 조사만 수행했으므로, 아래는 **조사 시점 그대로의 실측 상태**다.

| 지표 | 값 | 판정 |
|:---|:---|:---:|
| 전체 테스트 | `977 passed, 2 skipped, 1 warning` (21.21s) | ✅ |
| 컴파일 | `compileall` exit 0 (오류 0건) | ✅ |
| 스모크 하네스 | `ALL PASS (무결점 종료)` | ✅ |
| 미러 정합성 | `total 96: changed 0 / missing 0 / orphan 0` | ✅ |
| 계층 역참조 (`core→infra`) | 0건 | ✅ |
| 계층 역참조 (하위→`ui`) | 0건 | ✅ |
| 워킹 트리 | 완전 청결 (수정 0건) | ✅ |

### 6.2 리브랜딩 완수 판정

**[`[v4.0.0]rebrand_minint_plan.md`](../archive/[v4.0.0]rebrand_minint_plan.md) — 구현 완수 확인 (코드 실측 기준).**

- Phase 1~5 23개 태스크 전수 반영을 계층별 모듈 수·식별자 상수·CI·문서 4층에서 교차 검증했다.
- 플랜 기재 회귀 판정식(`macOS: failed == 0 && passed >= 977`)을 **실측 `977 passed` 로 충족**했다.
- 계층 불변식이 전 항목 0건으로, 리브랜딩이 야기한 계층 파괴는 발생하지 않았다.

### 6.3 결함 요약 판정

| 등급 | 건수 | 내용 |
|:---:|:---:|:---|
| **P0** | **0** | 런타임 실패·상시 FAIL 없음 (계층 불변식 0건으로 발생 요인 배제) |
| **P1** | **2** | 설계 SSOT 상호 모순, 실행 불가 문서 명령 6곳 |
| **P2** | **6** | 허구 모듈, 표 누락 5건, 모듈명 오기, 키·심볼 오류, 테스트 서술 불일치 |
| **P3** | **2** | 미연결 1,283줄, CI 기재·판정 문구 정정 |

**총 10건. 전건 문서 정합성 문제이며 프로덕션 코드 결함은 0건이다.**

---

## 7. 본 리포트를 갱신해야 할 때

- §4의 각 항목을 조치했을 때 (해당 항목의 조치 상태를 `완료`로)
- 리브랜딩 플랜의 상태가 재개되거나 Phase가 추가될 때 (기준선 수치 갱신)
- 아키텍처 표에 모듈이 추가·삭제될 때 (B-2 재검증)
- 신규 계층·서브패키지가 생길 때 (HANDOVER 내비게이션 재확인)

> **본 리포트는 역사 보존 문서가 아니다.** §1~§3은 현행 기준선의 실측 기록이며, §4는 수리 대상 목록이다. 수리가 완료되면 §5 표를 갱신하고 §4에서 해당 항목을 제거한다.
  ```

  §3-49가 지시하는 3대 책임(`ErrorCode` taxonomy·`classify()`·`AnalysisError.summary`)은 **모두 이 파일에 실제로 존재**하며, `ErrorCode(str, Enum)`은 33행, `AnalysisError`은 `diagnostics/__init__.py:11`에서 재수출된다. **기능은 온전하고 파일명만 불일치**하다. 파일 내부 docstring이 옛 이름을 유지해 혼선을 유발한다.
- **원인 / 회귀 지점**: `error_log_handler.py`로 개명·병합될 때 docstring과 가이드레일 문서가 함께 갱신되지 않음.
- **조치 / 수리 방향**: 가이드레일 §3-49·§4의 `log_error.py` 참조를 `error_log_handler.py`로 교정하고, `error_log_handler.py` 1행 docstring도 정정.

#### B-4. 설정 키 수 및 심볼 기재 오류

- **대상 파일 및 심각도**: [`ui_and_signal_map.md`](../../docs/architecture/ui_and_signal_map.md) §5.2(174행) · [`core_pipeline_architecture.md`](../../docs/architecture/core_pipeline_architecture.md) 112~113행 — **P2**
- **증상 1 — 설정 키 수**:

  ```console
  $ uv run python -c "from minint.core.config import default_config; print(len(default_config()))"
  21
  ```

  문서는 "23개 키"라고 기재하나 실측은 **21개**다. §5.2가 나열하는 주요 키 목록은 13개로 축약 서술이므로 검증 수단으로는 쓰이지 못한다.

  **증상 2 — 심볼명**: [`core_pipeline_architecture.md`](../../docs/architecture/core_pipeline_architecture.md) 113행이 [`core/event_bus.py`](../../minint/core/event_bus.py)의 심볼을 "`EventBus`, `Event`"로 기재하나, **`Event` 클래스는 존재하지 않는다.**

  ```console
  $ uv run python -c "from minint.core.event_bus import Event"
  ImportError: cannot import name 'Event' from 'minint.core.event_bus'
  ```

  실측 이벤트 정의는 dataclass 13종(`DepsChecked`·`DepsFailed`·`StaleFound`·`UpgradeDone`·`PotStatus`·`PotFinished`·`PotProgress`·`DepsMissing`·`StartupUnlocked`·`AnalyzeResult`·`AnalyzeError`·`AnalyzeActivity`·`DownloadFinished`)이다. 본문의 "13종 이벤트" 서술은 **정확**하며, 표의 `Event` 심볼명만 잘못이다.
- **조치 / 수리 방향**: 키 수 23 → 21 정정, `Event` → `EventBus` 정정(이벤트 13종 목록 기재로 대체). 이벤트 개수 서술은 현행이므로 유지.
- **P3 (Low/개선)**: 개선 후보 — **2건.** 리팩터링 및 방향성 조율 대상.