# Minint 설계 철학 및 개발 방향성

> **기준선**: v4.0.0 (2026-10-05)
> **참조 plan**: [`[v4.0.0]architecture_module_layout_plan.md`](../../tasks/archive/[v4.0.0][2]architecture_module_layout_plan.md) · [`[v4.0.0]rename_plan.md`](../../tasks/archive/[v4.0.0][1]rename_plan.md)  
> **관련 문서**: [`core_pipeline_architecture.md`](core_pipeline_architecture.md) · [`DEVELOPMENT_GUARDRAILS.md`](../guides/DEVELOPMENT_GUARDRAILS.md)

이 문서는 **v4.0.0 대규모 아키텍처 개편을 통해 확립된 설계 철학**을 명문화한다.ㅎ  
단순 규칙 목록이 아니라, 각 결정에 이른 **이유(WHY)**를 보존하여 미래의 결정이 같은 맥락 위에서 내려지도록 한다.

---

## 1. 계층 경계 및 의존성 격리

### 1.1 7대 계층 단방향 흐름 (W-16 foundation 승격)

```
UI (ui/) → Control (control/) → Workers (workers/)
         → Pipeline (pipeline/) → Core (core/) → Infra (infra/)
                                                        ↘ 모두 ↓
                                              Foundation (foundation/)
```

이 흐름은 **데이터 흐름이 아니라 허용 의존성 방향**이다.
하위 계층은 상위 계층을 절대 import하지 않는다.

[foundation] logging·설정·경로·플랫폼감별·문자열 소품은 어느 계층도
소유하지 않는 최하 기반이다. 전 계층이 하향 참조한다.
`diagnostics/`·`config`·`text_parser`·`speed_window`·`site_detector`·
`file_utils`가 `core/`에서 여기로 왔다 (W-16) — `core/` 순수성 회복 완료
(2026-10-17: `cookies.py` → `infra/ytdlp/cookies.py` 이관으로 lazy 역참조 소거,
`tests/test_layering.py::test_core_is_pure`가 정적+런타임 우회 0을 강제).

| 계층 | 허용 의존 | 금지 의존 |
| :--- | :--- | :--- |
| `core/` | `core/` 내부 · `foundation/` · stdlib | `infra/` `control/` `pipeline/` `ui/` `workers/` |
| `infra/` | `foundation/` `infra/` · stdlib · 외부 패키지 | `core/` `ui/` `workers/` |
| `control/` | `core/` `infra/` `foundation/` `control/` · PySide6 | `ui/` |
| `pipeline/` | `core/` `infra/` `foundation/` `pipeline/` | `ui/` `workers/` |
| `workers/` | `core/` `infra/` `foundation/` `pipeline/` · PySide6(Qt) | `ui/` 위젯 직접 접근 |
| `ui/` | 전 계층 | — (최상위) |

### 1.2 계층 위반은 CI가 종료코드 1로 차단한다

Phase 5에서 도입한 CI 게이트는 `core → infra` 역참조를 빌드 파이프라인에서 자동 차단한다.  
이 게이트는 타협 없이 유지된다. **계층 위반을 허용하는 예외 케이스는 존재하지 않는다.**

> **ADR**: `core/event_bus.py`의 `infra/` 이관 요청(Stage I9)이 있었으나, `core` 내부 모듈이 이벤트를 발행할 때 `infra`를 import하면 `core → infra` 계층 역류 및 순환 참조가 발생한다는 이유로 **취소**되었다. 전역 이벤트 브로커는 최하위 기반 계층(`core/`)에 잔류한다. 이 결정은 되돌리지 않는다.

### 1.3 단방향 흐름이 깨지는 순간의 비용

순환 참조는 테스트 격리를 불가능하게 만들고, Mock 대체 범위를 폭발적으로 확장시키며, CI에서 재현 불가능한 임포트 순서 의존성을 만든다. v4.0.0 이전 `core → infra` 역참조 5건이 이 비용을 실증했다.

---

## 2. 폴더 응집도 및 캡슐화

### 2.1 서브패키지는 cohesion이 증명된 후에 신설한다

v4.0.0에서 다음 서브패키지가 신설되었다.
각각 **공통 책임을 가진 모듈이 N개 군집을 이루었을 때** 서브패키지화가 결정되었다.

| 서브패키지 | 군집 기준 | 이전 상태 |
| :--- | :--- | :--- |
| `core/diagnostics/` | `log_*` 접두어 5종 (1,317 LOC) | `core/` 루트 노출 — 인지 부하 |
| `infra/ytdlp/` | `yt_dlp*`/`ytdlp*` 접두어 4종 | `infra/` 루트 분산 — cohesion 결여 |
| `infra/provisioning/` | manifest·audit·상태 해석·수급·검증·commit·orchestration | `infra/` 루트에 책임 혼재 |

**성급한 폴더화는 금지한다.** 단일 모듈을 과포장하는 1-모듈 서브패키지는 깊이만 추가하고 이득이 없다.  
`infra/os_platform.py` 같은 단일 모듈은 서브패키지 대상이 아니다.

### 2.2 `core/models/` 패턴은 이 코드베이스에서 금지한다

순수 엔티티(데이터 클래스·스키마)는 `core/` 루트에 두는 것이 이 코드베이스의 정합적 선택이다.  
`core/models/media.py`로 이동하면 `models.media` — **폴더명 단어 중복(Stuttering)**이 발생한다.  
엔티티 명명(`media`, `playlist`, `client_opts`)은 이미 SRP를 만족하며, 폴더 추가는 import 경로만 길어진다.

### 2.3 Facade 패턴으로 서브패키지 내부를 캡슐화한다

서브패키지 `__init__.py`는 **Facade re-export** 역할을 수행한다.  
외부 소비자는 `from minint.infra.ytdlp import YtDlpRunnerService` 형태로 접근하며,  
내부 모듈 간 참조는 `__init__.py` 경유 없이 **직접 상대 import**(`from .runner_service import ...`)를 사용한다.

> 이 원칙은 내부 순환을 방지하고, `__init__.py`를 단일 공개 API 계약으로 고정한다.

---

## 3. 네임스페이스 순도 — 명명 3대 원칙

### 원칙 1: 도메인 엔티티는 단수 순수 명사

데이터 클래스·스키마·모델에 기계적인 `_model` 접미사를 **금지**한다.

```
core/media_model.py  ❌  →  core/media.py  ✅
core/playlist_model.py  ❌  →  core/playlist.py  ✅
```

엔티티의 본질은 이름이 말해야 한다. `_model`은 이름이 아니라 불필요한 분류 표식이다.

### 원칙 2: Stuttering 철저 제거

상위 폴더가 역할을 설명하면 파일명에서 그 단어를 배제한다.

```
workers/downloader_worker.py  ❌  →  workers/downloader.py  ✅
workers/analyze_worker.py  ❌  →  workers/analyzer.py  ✅
```

클래스명(`DownloadWorker`)은 예외다. Qt `QThread` 계층을 명시하는 더 정확한 이름이기 때문이다.  
**금지 대상은 모듈 파일명이며, 클래스명이 아니다.**

### 원칙 3: 쓰레기통 명칭 엄단 및 유틸리티의 도메인화

`utils`, `common`, `manager`, `helper` 단독 파일 생성을 금지한다.  
유틸리티는 다루는 도메인을 명시해야 한다.

```
infra/cleanup_util.py  ❌  →  infra/cleaner.py  ✅  (행위 주체자 명사)
infra/safe_archive_util.py  ❌  →  infra/archiver.py  ✅
core/utils_util.py  ❌  →  core/text_parser.py + core/time_helper.py  ✅  (SRP 분리)
```

> **`_utils.py` 사례**: `pipeline/target_downloader/_utils.py` 121 LOC 내부에 7개 책임이 혼재했다.  
> 단순 리네임이 불가능하여 `error.py` + `naming.py` + `options.py`(증설)로 **책임 분리 후 제거**했다.  
> **`helper`는 `utils`와 동일한 쓰레기통이다.** 이름을 바꿔도 같은 문제다.

### 역할 표식(Role Marker)은 허용한다

폴더명과 겹치지 않으면서 행위를 구분하는 접미사는 허용된다.

| 허용 역할 표식 | 예시 |
| :--- | :--- |
| `_service` | `log_emitter_service.py`, `pot_server_service.py` |
| `_handler` | `finalizer_handler.py`, `raw_log_handler.py` |
| `_registry` | `components_registry.py` (ui/components/와 실재 충돌 방지) |
| `_bridge` | `yt_dlp_logger_bridge.py` |
| `_client` | `chzzk_client.py` (통신 주체 명시) |
| `_coordinator` | `startup_coordinator.py` |

### stdlib 섀도잉 절대 금지

```
❌ logging.py, platform.py, signal.py, token.py, types.py, email.py
```

> **`signal.py` 거부 사례**: `pipeline/target_downloader/` 내부에 `signal.py`를 두는 안이 제안되었으나,  
> stdlib `signal`(프로세스 인터럽트·SIGINT/SIGTERM)과 이름이 동일하고,  
> 이 패키지가 yt-dlp **프로세스 제어**를 실제로 다루므로 오독 위험이 다른 패키지보다 크다는 이유로 거부되었다.

---

## 4. 확장성 및 부채 관리

### 4.1 LOC 한도는 부채의 조기 경보다

| 한도 | 수준 | 대응 |
| :--- | :--- | :--- |
| 600 LOC | 권고 | 분리 검토 시작 |
| 800 LOC | ADR-LOC 소프트 워닝 | CI가 경고 출력 |
| 1,000 LOC | 강제 한도 | 책임 분리 없이 진행 불가 |

`ui/dialogs/`는 현재 여러 모듈로 분리되어 있으므로, 단일 `ui/dialogs.py`
God Module 부채로 기록하지 않는다. 이후 파일별 LOC와 책임이 다시 한도를
초과하면 해당 파일 단위로 분리 ADR을 작성한다.

### 4.2 God Package는 선제적으로 해체한다

`core/`가 로깅 모듈 5종(1,317 LOC)을 루트에 노출하고 있었다.  
이것이 `core/diagnostics/` 서브패키지 신설의 직접적 동기였다.  
God Package는 IDE 탐색 효율을 떨어뜨리고, 도메인 경계를 흐린다.

**징후 감지 기준**: 공통 접두어를 가진 모듈이 같은 폴더에 3개 이상 군집할 때.

### 4.3 `infra/` 잔여 그룹핑 — 확인된 부채

`infra/` 루트의 모듈 수를 줄이는 것 자체를 목표로 삼지 않는다.
dependency provisioning처럼 manifest, health audit, 상태 해석, 수급, 검증,
영속화가 하나의 변경 이유로 묶이는 경우에는 `infra/provisioning/`처럼
cohesion이 증명된 bounded context로 그룹핑한다. 반대로 단일 모듈을
과포장하는 서브패키지는 계속 금지한다.

---

## 5. 개방-폐쇄 원칙(OCP) 및 시스템 확장성

### 5.1 핵심 OCP 설계 패턴

이 코드베이스는 세 가지 방식으로 OCP를 구현한다.

#### ① Gate enum — 문자열 리터럴 반환 금지 (ADR-018)

게이트 판정은 `Gate` enum으로 반환한다.  
문자열 리터럴(`"ok"`, `"fail"`)을 반환하면 게이트 값 추가 시마다 소비자 코드를 수정해야 한다.  
`Gate` enum은 새 상태를 추가해도 소비자의 `isinstance` 분기는 닫혀 있다.

```python
# ❌ 수정 열림 — 새 상태 추가 시 소비자 전수 수정
def judge() -> str:
    return "ok"  # or "fail", "pending"...

# ✅ 확장 열림, 수정 닫힘
def judge() -> Gate:
    return Gate.OK
```

#### ② 3계층 우회 파이프라인 — 폴백 체인

```
Layer 1: yt-dlp 순정 네이티브
Layer 2: POT(PO Token) 서버 조건부 기동
Layer 3: PO Token 주입 재시도 (최종 보루, 1회만)
```

새 플랫폼이나 새 우회 전략이 추가될 때 기존 계층을 수정하지 않고 Layer를 추가하거나 교체한다.  
`pipeline/classifier_service.py`가 소비자를 모르는 채로 `dl_context`를 생성하는 구조가 이를 가능하게 한다.

#### ③ provisioning 계층 — Planner/Resolver/Verifier 분리

외부 바이너리(FFmpeg, yt-dlp, Node.js) 수급 파이프라인은  
`planner → resolver → verifier → committer` 단계가 독립적으로 확장된다.  
새 바이너리가 추가되어도 각 단계의 구현체만 추가하면 된다.
`installer.py`는 일반 provisioning facade를, `DependencyOrchestrator`는
startup/runtime self-healing lifecycle을, `POTProvisioner`는 POT source/build
freshness를 담당하므로 각 책임의 소비자는 서로 분리된다.

### 5.2 OCP를 위협하는 안티패턴

#### ① 조건 분기로 기능 추가

```python
# ❌ 새 플랫폼마다 if 블록 추가
if platform == "youtube":
    ...
elif platform == "chzzk":
    ...
elif platform == "twitch":  # 새 플랫폼
    ...
```

`site_detector.py`의 `_DOMAIN_EXTRACTORS` 딕셔너리는 이 패턴을 해소한다.  
새 플랫폼은 딕셔너리에 엔트리만 추가하면 된다. 판정 로직은 수정 불필요.

#### ② 상수를 하드코딩하지 않는다

에러 마커(`_RETRYABLE_BOT_MARKERS`, `_TERMINAL_FAIL_MARKERS`)는  
`pipeline/target_downloader/error.py`에 SSOT로 관리된다.  
봇 차단 패턴이 추가될 때 이 파일만 수정하면 판정 로직 전체에 자동 전파된다.

### 5.3 미래 확장 경계

| 확장 지점 | 현재 상태 | 확장 방향 |
| :--- | :--- | :--- |
| 새 미디어 플랫폼 추가 | `site_detector.py` 딕셔너리 엔트리 추가 | `pipeline/target_downloader/` 내 새 핸들러 모듈 추가 |
| 새 우회 전략 추가 | POT Layer가 조건부 기동 | Layer N+1을 파이프라인에 삽입 |
| 새 외부 바이너리 수급 | `infra/provisioning/` 플래너 확장 | `resolver.py`에 새 바이너리 규칙 추가 |
| 런타임 dependency fault | `pipeline/fault_interceptor.py` | 구조 신호를 공통 `RuntimeFault`로 변환하고 orchestrator로 전달 |
| 새 repair 전략 | `DependencyOrchestrator` | component별 repair handler 확장 |
| UI 패널 추가 | `ui/components/` 서브패키지 | 신규 컴포넌트 파일 추가, `main_window.py` 최소 수정 |
| 로깅 채널 추가 | `raw_log_handler.py` 단일 버스 | TAG 집합에 신규 등록 (`TAG_DISPLAY`, LOGGING_POLICY.md §2.4 참조) |

---

## 6. 변경 원자성 — 개편의 방법론

v4.0.0 개편이 검증된 방법 (v4.0.0 개편 기준선 `1595 passed, 21 skipped` — 현재 기준선은 [HANDOVER.md](../HANDOVER.md) §버전 참조):

### 6.1 1 Task = 1 커밋, 2변수 동시 변경 금지

```
네이밍 변경과 폴더 이동을 같은 커밋에 담지 않는다.
코드 편집과 파일 이동을 같은 커밋에 담지 않는다.
```

원인 추적이 불가능해지기 때문이다.  
Phase 3(네이밍)과 Phase 4(배치)를 분리한 것도 같은 이유다.

### 6.2 위험도 오름차순 순서

```
순수 파일 이동(코드 본문 무변경)
  → 코드 편집(SRP 분리)
    → stdlib 섀도잉 해소(최대 참조 규모)
      → 서브패키지 신설(import 경로 3단 변경)
```

각 단계에서 pytest 기준선이 유지되어야 다음 단계로 진입한다.

### 6.3 grep 검증을 작업 완료의 정의(DoD)로 삼는다

```powershell
# 잔여 위반 0건이 DoD
git grep -rn 'from minint.infra' -- minint/core/   # 계층 역참조
Get-ChildItem -Recurse -Filter *_model.py -Path minint  # 접미사 잔존
Get-ChildItem -Recurse -Filter *_util.py  -Path minint
```

"아마 0건일 것이다"는 DoD가 아니다. grep이 0건을 출력해야 DoD다.

---

## 7. 스레딩 및 비동기 동시성 모델 (Threading & Concurrency Isolation)

### 7.1 UI 메인 스레드 렌더링 블로킹 0건 원칙

데스크톱 애플리케이션(PySide6)의 GUI 이벤트 루프는 오직 **사용자 입력 응답과 화면 렌더링**에만 전념해야 한다.  
네트워크 통신, 서브프로세스 호출, 파일 I/O 등 시간이 소요되는 작업은 **단 1라인도 메인 스레드에서 직접 실행하지 않는다.**

- 모든 미디어 분석, 다운로드, 의존성 프로비저닝은 `workers/` 계층의 `QThread` 상에서 비동기 격리 실행된다.
- 메인 스레드가 차단(ANR / UI 프리징)되는 순간, 타임스탬프와 하트비트 감시가 중단되어 워치독 오작동 및 사용자 경험 붕괴로 직결된다.

### 7.2 단방향 시그널/슬롯 계약 (Direct Reference 금지)

`workers/` 계층은 `ui/` 계층의 위젯 인스턴스를 직접 참조하거나 메서드를 호출하지 않는다.  
계층 규칙(`workers/` ➔ ❌ `ui/`)에 따라 통신은 **오직 Qt Signal/Slot 메커니즘을 통한 이벤트 방출**로만 이루어진다.

```
Worker Thread (백그라운드)
  └─ Signal 방출 (progress_updated, log_emitted, finished)
        │ (Qt Thread-safe Queued Connection)
        ▼
MainWindow / UI Component (메인 스레드 Slot 수신 및 UI 갱신)
```

이 규칙은 멀티스레드 환경의 메모리 경합과 비정상 세그멘테이션 오류(Crash)를 원천 차단한다.

### 7.3 계단식 프로세스 종료 (Cascading Termination & Anti-Zombie)

앱 종료 시점이나 사용자 취소(`ESC`/`Abort`) 요청 시, 백그라운드에서 구동 중인 외부 서브프로세스(yt-dlp, FFmpeg, Node.js)가 고아(Zombie) 프로세스로 남지 않도록 엄격한 계단식 종료 절차를 준수한다.

1. **1단계 (Graceful)**: 대상 프로세스에 `SIGINT`(또는 Windows `CTRL_C_EVENT`)를 전송하여 정상 마무리 유도.
2. **2단계 (타임아웃 감시)**: 워치독 타임아웃(기본 3~5초) 동안 생존 여부를 모니터링.
3. **3단계 (Forced Kill)**: 미종료 시 `SIGTERM` / `taskkill /F /T`를 통해 자식 트리 전체를 원자적으로 강제 수거.

---

### 7.4 의존성 복구의 실행 경계

`RuntimeFaultInterceptor`는 예외를 구조적 dependency fault로 분류하고
`RuntimeFault`를 전달할 뿐, 다운로드·빌드·재시도를 직접 수행하지 않는다.
`DependencyOrchestrator`는 lifecycle과 repair attempt budget을 소유하고,
실제 provisioning은 worker/background 경로에서 실행한다. `POTCoordinator`는
프로세스 lifecycle을, `POTProvisioner`는 source/build freshness와 provisioning을
각각 담당한다. UI thread에서 이 경계를 우회해 provisioning을 실행하지 않는다.

---

## 8. 런타임 불변성 및 자가 치유(Self-Healing) 인프라 철학

### 8.1 단일 상태 루트(`writable_base()`)의 절대성

Minint는 실행 환경을 오염시키지 않는 **Zero-Setup 격리 런타임**을 지향한다.

- 모든 설정 파일(`dl_config.json`), dependency 상태 장부(`manifest.json`), 실행 로그(`logs/`), 프로비저닝된 바이너리(`ffmpeg/`, `node/`, `yt-dlp/`)는 `writable_base()` 단일 디렉터리 하위로 수렴한다.
  - Windows: `%LOCALAPPDATA%/Minint`
  - macOS: `~/Library/Application Support/Minint`
  - Linux: `~/.local/share/Minint`
- 시스템 글로벌 PATH나 운영체제 레지스트리를 변조하지 않으며, 이 디렉터리 외부로의 쓰기 동작은 엄격히 금지된다.

### 8.2 멱등성(Idempotency)과 무결성 자가 치유

외부 의존성 저장소는 사용자의 임의 조작이나 네트워크 오류로 언제든 손상될 수 있다.  
시스템은 다음 멱등성 불변식을 유지한다:

> **"언제든 `writable_base()` 내부의 특정 바이너리 폴더를 통째로 삭제하더라도, 다음 앱 기동 시 원상 복구되어 정상 동작해야 한다."**

- `manifest.json`은 dependency 설치 상태의 유일한 SSOT이며, `dl_config.json`은 사용자 설정만 보유한다. 구 dependency 파일로의 migration/fallback은 지원하지 않는다.
- `HealthAuditor`는 subprocess 없이 디스크 사실(결손·손상·0바이트·실행 파일 구조)을 수집하고, `StartupStateResolver`가 이를 `FIRST_RUN`·`READY`·`UPDATE`·`DAMAGE`로 해석한다.
- `Verifier`는 provisioning 결과를 검증하고, `DependencyOrchestrator`는 provisioning/repair lifecycle을 관리한다. POT은 별도의 source/build fingerprint로 freshness를 판정한다.
- 복구는 무제한 retry가 아니다. 기동 수리와 런타임 수리는 **각각** 1회로 상한되며, 실패하면 `FAILED_LOCK`으로 전이해 무한 재수급 루프를 차단한다. 두 예산은 분리되어 있어 기동 수리를 마친 인스턴스도 런타임 자가치유를 1회 수행할 수 있다.
- 불일치나 손상이 감지되면 조용히 패닉을 일으키지 않고, 해당 아티팩트를 재수급하여 정상 상태로 자가 복구한다.

### 8.3 원자적 파일 교체 (Atomic Write)

설정 파일(`dl_config.json`)과 dependency 장부(`manifest.json`)를 디스크에 기록할 때 중간 크래시나 전원 차단으로 파일이 0바이트로 깨지는(Corruption) 현상을 방지하기 위해 **flush + fsync 후 원자적 임시 파일 치환**을 강제한다.

```python
# 원자적 파일 쓰기 불변식
with tmp_file.open("w", encoding="utf-8") as stream:
    stream.write(json_data)
    stream.flush()
    os.fsync(stream.fileno())
os.replace(tmp_file, target_path)  # OS 레벨 원자적 교체
```

---

## 9. 법적 컴플라이언스 및 보안 방어선 (Compliance & Security Boundaries)

> 상세 분석: [`tasks/reports/20261003_MEDIA_PARSER_RISK_AUDIT_REPORT.md`](../../tasks/reports/20261003_MEDIA_PARSER_RISK_AUDIT_REPORT.md)

### 9.1 제1방어선: 기본 배포의 완전 중립성 (Default Clean)

- 저장소 및 배포 바이너리 본체에는 특정 플랫폼의 봇가드(Botguard)나 기술적 보호조치(TPM)를 우회하기 위한 스크립트/서버를 기본 번들링하지 않는다.
- 본 소프트웨어는 **순수한 미디어 백업 및 재생 지원 도구**로서의 법적 지위를 유지하며, DMCA Section 1201 및 국내 저작권법 제104조의2의 '우회 전용 기기·프로그램 유통' 혐의를 원천 차단한다.

### 9.2 제2방어선: 앱 관리형 로컬 의존성과 외부 프로세스 경계

- POT(Proof of Origin Token) 구성요소는 앱이 source, package-lock, build fingerprint,
  Node/npm 수급과 build freshness를 관리하는 **앱 관리형 로컬 의존성**이다.
- 실제 사용 시 bgutil 서버는 `127.0.0.1:PORT`에서 별도 프로세스로 실행되며,
  yt-dlp 플러그인은 해당 포트로 토큰을 요청한다. 따라서 실행 형태만 보면
  **로컬 외부 데몬**이지만, 수급·빌드·기동·수명주기는 앱이 소유한다.
- 앱은 외부 인터넷 데몬을 호스팅하지 않는다. 로컬 프로세스 경계를 통해
  토큰 획득 클라이언트(yt-dlp plugin)와 서버 lifecycle(POTCoordinator)을 분리한다.
- 완전한 BYO 외부 데몬은 현재 기본 경로가 아니며, 향후 별도 adapter로 추가할 수
  있는 확장 지점이다.

### 9.3 제3방어선: 로컬 공격 표면(Attack Surface) 최소화 및 명시적 동의

- 로컬 HTTP 통신 시 DNS Rebinding 및 브라우저 기반 CSRF 위협을 방어하기 위해 외부 도메인의 비인가 접근을 차단한다.
- 고급 우회 기능은 기본 설정에서 **OFF로 고정**되며, 활성화 시 플랫폼 이용약관(ToS) 관련 면책 고지에 대한 사용자의 명시적 동의(`Opt-in`)를 거쳐야 한다.

---

## 10. 듀얼 채널 관측성 철학 (Dual-Channel Observability)

### 10.1 포맷 선택은 콘솔 내부 상태다

수동 포맷 선택은 별도 모달 팝업으로 화면을 탈출하지 않는다. 현재 구현은
`FormatPickerController(QObject)`가 선택 상태(`video_index`, `audio_index`,
`focus_column`)를 쥐고, `minint.core.media.format_picker_lines()` 순수
문자열 포매터가 모노스페이스 고정폭 표를 만들며, `ConciseLogConsole`
버퍼에 `component_id="format-picker-table"`로 제자리 치환한다. 선택 결과는
분석 결과의 두 번째 스트림 명세 행만 교체한다. 취소·확정 같은 선택
라이프사이클 원문은 F12에만 보존하며, TUI에는 분석 두 줄과 실제 오류만 남긴다.
Qt 위젯(`QListWidget` 등)과 픽셀 렌더링(`paintEvent`·`setGeometry`)은 제거됐다.
앱 geometry 모델(`ColumnSpec`, `compute_*`, `hit_test`)이 컬럼·행·hit-test
좌표 계산을 소유하고, Qt는 입력 이벤트 전달만 담당한다.

이 전환은 기존 분석 카드의
`core.media.format_analysis_card()` 순수 문자열 4컬럼 조판을 대체하지 않는다.
장래에 문자열 조판이 아닌 단일 `QPainter` 캔버스가 필요해지면 같은 geometry
모델이 픽셀 출력을 계산하고 Qt는 출력·입력 전달만 맡는다 — 좌표 소유권은
이미 앱에 있으므로 렌더링 방식 교체가 판정·로그 계약을 바꾸지 않는다.

> 상세 정책: [`docs/guides/LOGGING_POLICY.md`](../guides/LOGGING_POLICY.md)

### 10.2 사용자 TUI vs 엔지니어링 감사 스트림 분리

로그는 단일 콘솔 화면에 무차별 출력되지 않으며, 독자의 성격에 따라 엄격하게 2개 채널로 격리 조판된다.

| 채널 | 대상 컴포넌트 | 조판 형식 | 성격 및 목적 |
| :--- | :--- | :--- | :--- |
| **일상용 TUI** | `ConsolePanel` (메인 창) | 단일 태그 2컬럼 (`TAG │ MSG`, TAG 8자 고정) + 16칸 프레임리스 게이지 | 인지 부하 없는 미니멀 사용자 경험 제공. TUI는 로그 뷰어가 아니라 **HUD**다 — 에러도 상태 한 줄만, 원인은 F12가 말한다 |
| **저수준 감사** | `VerboseLogWindow` (`F12` 창) | 타임스탬프 + 어휘 토큰(`STAGE STATUS SCOPE`) + 원문, 저수준 CLI 인자, HTTP 헤더, stderr 스트림 | 런타임 장애 원인 규명 및 네트워크 감사 |

### 10.3 `is_progress` 하트비트의 F12 배제 불변식

- 다운로드 중 초당 수십 회 발생하는 미디어 청크 진행률 이벤트(`is_progress == True`)는 메인 TUI의 인라인 프로그레스 게이지만 갱신한다.
- 이 하트비트 로그는 **F12 저수준 감사 창으로 전달되지 않는다.**
  - 대량의 이벤트가 GUI 텍스트 위젯에 누적될 경우 메모리 누수와 이벤트 루프 지연을 유발하기 때문이다.
- F12는 단계 진입(`INIT`), 상태 전이(`EXTRACT`, `DOWNLOAD`), 실패/완료(`DONE`, `ERROR`) 등 **상태 변화의 경계값**만을 영구 기록한다.

### 10.4 로그에 중복된 정보는 싣지 않는다

색과 문장이 이미 말하는 분류를 컬럼에 반복하지 않는다.
컬럼은 식별자만 싣는다.

### 10.5 상태는 문자열이 아니라 플래그가 결정한다

발행자는 상태 사실을 이벤트 플래그(`is_error`·`degraded`·`rebuild`·`blocking`)에 싣는다.
구독자(렌더러)는 완성된 문자열을 판독해 상태를 추론하지 않는다.
색과 동작의 판정 입력은 플래그뿐이다.

카드 상태는 태스크 상태다 — 단독 카드는 `DownloadTask.state`와 1:1,
배치 카드는 멤버 집계 파생(`batch_visual_state`) + 배치 부기.
앱은 TaskManager로 전부를 안다. 카드가 앱 모르게 상태를 갖지 않는다.

### 10.6 의도 추측 금지 — 입력대로 실행하고 진행을 보여준다

앱은 유저의 의도를 추측하지 않는다. TXT에 플리·개별 영상이 섞여 있어도
그대로 받아들이고, 파일이 크면 오래 걸리는 것도 사용자가 감수한다.
"받으면 안 돼"라는 잔소리·거부는 하지 않는다. 허용되는 조정은 성능뿐이다
(병렬 상한·항목별 격리·취소).

저수준 원문 노출 억제(§10.2)와는 결이 다르다: 원문은 F12가 맡되,
진행 상황(n/N)은 HUD에 보여야 한다. 느림이 선택이 되려면 기다림이 보여야 한다.

예외 — 종료 조건이 없는 항목(진행중 live)은 배치 실행에서 제외한다.
아카이브 배치(유한) 안에 무한 항목을 두면, 미루면 늦은 녹화(데이터 손실),
당기면 뒷행 차단이 된다. 제외는 실행에서만 하고 건수를 표시한다
(`· live N 제외` + F12). 단일 live 입력(단독 녹화)은 기존대로 받는다.
목록에는 남기고 고정-비활성으로 보여준다 (체크 불가·dim, 도달 불가도 동일).

### 10.7 색상 계약 — 종류별 전용색, 공유 금지

베이스는 fzf식 다크 터미널에 Tokyo Night·One Dark 차용
(파랑 `#7AA2F7`·옐로 `#e5c07b`·슬레이트 `#565F89`·레드 `#E06C75`) —
순수 Tokyo Night가 아니라 혼성이라 상수마다 출처를 적는다.

* 의미별 전용색 — 뜻이 다른 용도가 한 색을 공유하지 않는다
  (ID가 수집중 민트를 쓰다 식별 불능이 된 FETCH 별칭 사고).
* 새 색은 배경 대비 + 값색 변별로 정한다 (라벤더 ΔE 분석 선례).
* 종류 신색은 사용자가 지정한다 (핑크·틸). STREAMED 틸블루 `#2AA1C4`는
  VOD 파랑과 LIVE 민트 사이 (2026-10-11).

---

## 11. 궁극적 개발 방향성

### 11.1 현재 확인된 미해소 부채 (Phase 5 이후)

| 부채 항목 | 위치 | 규모 | 우선도 |
| :--- | :--- | :--- | :--- |
| `ui/dialogs/` 책임 규모 재측정 | `ui/dialogs/` | 실제 파일별 책임과 LOC 재검토 필요 | 🟡 중간 |
| `core/event_bus.py` Qt 결합 해소 | `core/` | Qt Signal 직접 의존 | 🟡 중간 |
| runtime fault repair 실행 완성 | `pipeline/`·`infra/provisioning/` | interceptor는 연결됐으나 component별 retry 실행은 후속 과제 | 🟡 중간 |
| POT lifecycle/provisioning 경계 테스트 보강 | `control/`·`infra/` | 앱 관리형 로컬 외부 프로세스 계약 고도화 | 🟢 낮음 |

### 11.2 다음 아키텍처 리팩토링의 전제조건

1. **현재 기준선 유지** (v4.0.0 개편 기준선 `1595 passed, 21 skipped` — 현재 기준선은 [HANDOVER.md](../HANDOVER.md) §버전 / [TESTING_GUIDE.md](../guides/TESTING_GUIDE.md) 참조): 새 리팩토링은 이 기준선 위에서만 착수
2. **CI 게이트 통과 필수**: 계층 역참조 0건 상태를 깨는 커밋은 병합 불가
3. **ADR-LOC 워닝 감소**: 현재 워닝 발생 모듈은 리팩토링 전 분리 완료

### 11.3 장기 방향성 — 이 코드베이스가 지향하는 것

#### 완전한 테스트 격리

각 계층은 Mock 없이 단위 테스트 가능해야 한다.  
현재 `core/` 5개 모듈이 `infra/` 경로를 직접 참조한다. 이것이 해소될 때 Mock 범위가 대폭 감소한다.

#### 이름만으로 책임을 읽을 수 있는 코드베이스

파일 이름, 폴더 이름, 클래스 이름의 3단 계층이 모두 일치하여,  
`core/diagnostics/log_emitter_service.py`를 보는 순간  
"핵심 계층의 진단 서브도메인에 속하는, 로그 발행을 담당하는 서비스 모듈"임을 즉시 알 수 있는 상태.

#### 모듈 추가 시 기존 코드를 수정하지 않는 구조

새 플랫폼, 새 우회 전략, 새 외부 바이너리가 추가될 때  
오케스트레이터와 판정 로직은 닫혀 있고, 구현 모듈만 열려 있는 상태.  
이것이 이 코드베이스의 OCP 완성 목표다.

#### 영속적인 네임스페이스 순도

CI가 `*_model.py`, `*_util.py`, `utils*`, `common.py`, `manager.py`, `_worker.py`(workers 폴더)를  
자동 차단하므로, 새 코드가 추가되어도 현재의 네임스페이스 순도가 **회귀하지 않는다**.

---

## 12. TUI 행 기하 소유권 — 앱이 좌표를 소유한다

### 12.1 원칙

Minint 콘솔은 일반 문서 편집기가 아니라 **텍스트 편집기가 들어간 TUI**다.
따라서 레이아웃의 기준은 `glyph metric → row geometry`가 아니라
`TUI row geometry → glyph placement`다. 행이 어디에 있는지는 앱 정책이 정하고, Qt는 글리프 shaping·렌더링과 편집/선택 semantics를 담당한다. 좌표가 필요한 입력·선택 동작은 앱 레이아웃의 geometry를 사용한다.

| 책임 | 소유자 | 비소유 |
| :--- | :--- | :--- |
| 글리프를 어떻게 그릴지 | Font (번들·시스템) | 행 높이 결정 금지 |
| shaping·폴백 | `QTextLayout` | 행 위치 결정 금지 |
| 행이 어디에 있을지 | `LogRowModel`/`RowDelegate` (`theme.TUI_ROW_H`) | — |
| 격자·마커·크롬 | QPainter overlay — 뷰모델 산출 geometry만 소비 (자체 계산 금지) | 독자 좌표계·직산식 금지 |
| 편집·선택·스크롤·클립보드 | `QListView` | geometry 결정 금지 |

### 12.2 왜 — 실측이 stock 레이아웃의 한계를 확정했다

이번 세션 네이티브 파일럿 실측 (실콘솔 폰트, 코퍼스 5종):
natural `[14.0, 20.0, 15.0, 20.0, 21.0]` →
FixedHeight 14.0·24.0·삽입순서 변형·사후 sweep **전부 동일** (저장은 되고 렌더 무시).
`QTextBlockFormat` 튜닝은 종료. 폴백 run의 ascent/descent가 행 높이를
결정하는 구조에서는 어떤 값을 붙여도 같은 엔진을 통과하므로 소용없다.

### 12.3 아웃 — 폰트 선정으로 행 균일을 맞추지 않는다

폰트로 균일을 맞추면 콘텐츠가 바뀔 때마다 재검증해야 한다
(combining mark·variation selector·CJK ext… 무한 예외). 폰트 자체는
여전히 필요하나 (글리프를 그릴 곳), **행 균일의 수단으로는 쓰지 않는다.**
가드레일 12-a (TUI 조판 소유권)의 행 방향 확장이다.

### 12.4 확장 — 화면 row와 텍스트 line의 분리

TUI의 시각적 단위는 텍스트 line이 아니라 visual row다.
문서의 QTextBlock·QTextLayout과 화면 row는 1:1 대응할 필요가 없으며, 그 매핑과 geometry는 `LogRowModel`/`RowDelegate`가 소유한다.
각 visual row는 고유한 y, height 및 수직 배치 정책을 가지며, rowHeight(block)와 같은 정책으로 헤더·항목 등 행별 geometry를 확장할 수 있다.
gutter·selection rect·hover rect·grid·마커 등 TUI 구성요소는 이 visual-row 좌표계를 공통으로 사용한다.
blockNumber()는 레이아웃 내부 구현에 활용할 수 있으나 화면 row 식별자의 아키텍처 계약으로 취급하지 않는다.
따라서 향후 한 문서 block이 여러 visual row를 생성하거나 문서 구조와 화면 구조가 달라져도 텍스트 편집 계층과 TUI 행 기하 계층을 독립적으로 확장할 수 있다.
거대 텍스트 엔진은 만들지 않으며, 필요한 visual-row 정책만 점진적으로 확장한다 (tasks/archive/[v4.0.0][15]tui_row_layout_plan.md LAY-1~4 — QTextDocument 경로는 Y-2c4 QListView 이관으로 은퇴).

### 12.5 허용 — 폴백 잉크 상한은 폰트 선정으로 둔다 (§12.3 개정)

§12.3의 거부는 **기하를 폰트에 맡기는 안**(CJK 통합 폰드로 레이아웃 대체)에
한한다. 2026-10-11 ENTRY 고밀도 컬러이모지 실측에서 고정박스만으로 안 되는
경우가 확정됐다: 블록 피치는 고정인데 폴백 줄 ascent 팽창이 ASCII 마커까지
끌어내려 동일 글리프 피치가 어긋나 보인다. 기하 소유권은 고정박스가 유지하고,
폴백 폰트는 **잉크 상한(H≤ROW_H) 용도로만** 선정한다. 선정 기준 3개:

1. 목표 문자 cmap 커버 (QRawFont 직접 확인 — `inFont`은 macOS에서 무용).
2. 12px 조판 실측 H≤18 (`lineAt(0).height()`).
3. cascade가 실제로 탐 — Core Text는 요청 family를 무시할 수 있다
   (Unifont Upper·OpenMoji Black/sbix 전부 Apple로 폴백 실측 탈락).

무한 재검증 반박: 새 문자가 상한을 깨도 기하는 안 깨진다 (밴드 고정) —
최악은 구 시각상태로의 graceful degradation이다. 회귀 테스트가 순서+상한을
잠근다 (`tests/test_noto_emoji_fallback.py`: families 말미·귀속·H≤18·컬러).
채택: `Noto Color Emoji` (OFL-1.1, 미수정 번들+고지. 컬러 CBDT·현행 커버리지).
탈락: Apple Color Emoji(H=20, 시스템)·Twemoji Mozilla(COLRv0 미렌더→blank)·
Unifont Upper(FE0E 콘텐츠 변이, B5 접촉)·OpenMoji(cascade 거부·`OpenMoji`
동명 충돌)·DejaVu Sans Mono(SMP 미커버)·Noto Sans Mono(SMP 미커버·H=17 역효과).

---

## 13. 이 문서를 갱신해야 할 때

- 새 계층이 추가될 때
- 기존 허용 의존성 규칙이 변경될 때
- 새 서브패키지가 신설될 때 (§2.1에 추가)
- 확인된 부채가 해소될 때 (§11.1 표 업데이트)
- 새 OCP 확장 지점이 설계될 때 (§5.3 표 업데이트)
- 법적 방어선 또는 보안 규격이 개정될 때 (§9 업데이트)
- TUI 기하 정책이 변경될 때 (§12 업데이트)
- TUI 어휘·색 계약이 변경될 때 (§10 업데이트)

> **이 문서는 역사 보존 문서가 아니다.** 현행 설계 판단의 SSOT다.  
> 결정이 뒤집히면 이 문서도 함께 갱신한다.
