# ChzzkTube 설계 철학 및 개발 방향성

> **기준선**: v4.0.0 (2026-10-03)  
> **참조 plan**: [`[v4.0.0]architecture_module_layout_plan.md`](../../tasks/archive/[v4.0.0]architecture_module_layout_plan.md) · [`[v4.0.0]rename_plan.md`](../../tasks/archive/[v4.0.0]rename_plan.md)  
> **관련 문서**: [`core_pipeline_architecture.md`](core_pipeline_architecture.md) · [`DEVELOPMENT_GUARDRAILS.md`](../guides/DEVELOPMENT_GUARDRAILS.md)

이 문서는 **v4.0.0 대규모 아키텍처 개편을 통해 확립된 설계 철학**을 명문화한다.ㅎ  
단순 규칙 목록이 아니라, 각 결정에 이른 **이유(WHY)**를 보존하여 미래의 결정이 같은 맥락 위에서 내려지도록 한다.

---

## 1. 계층 경계 및 의존성 격리

### 1.1 6대 계층 단방향 흐름

```
UI (ui/) → Control (control/) → Workers (workers/)
         → Pipeline (pipeline/) → Core (core/) → Infra (infra/)
```

이 흐름은 **데이터 흐름이 아니라 허용 의존성 방향**이다.  
하위 계층은 상위 계층을 절대 import하지 않는다.

| 계층 | 허용 의존 | 금지 의존 |
| :--- | :--- | :--- |
| `core/` | `core/` 내부 · stdlib | `infra/` `control/` `pipeline/` `ui/` `workers/` |
| `infra/` | `core/` `infra/` · stdlib · 외부 패키지 | `ui/` `workers/` |
| `control/` | `core/` `infra/` `control/` · PySide6 | `ui/` |
| `pipeline/` | `core/` `infra/` `pipeline/` | `ui/` `workers/` |
| `workers/` | `core/` `infra/` `pipeline/` · PySide6(Qt) | `ui/` 위젯 직접 접근 |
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

v4.0.0에서 두 개의 서브패키지가 신설되었다: `core/diagnostics/`와 `infra/ytdlp/`.  
두 경우 모두 **공통 접두어를 가진 모듈이 N개 군집을 이루었을 때** 서브패키지화가 결정되었다.

| 서브패키지 | 군집 기준 | 이전 상태 |
| :--- | :--- | :--- |
| `core/diagnostics/` | `log_*` 접두어 5종 (1,317 LOC) | `core/` 루트 노출 — 인지 부하 |
| `infra/ytdlp/` | `yt_dlp*`/`ytdlp*` 접두어 4종 | `infra/` 루트 분산 — cohesion 결여 |

**성급한 폴더화는 금지한다.** 단일 모듈을 과포장하는 1-모듈 서브패키지는 깊이만 추가하고 이득이 없다.  
`infra/os_platform.py` 같은 단일 모듈은 서브패키지 대상이 아니다.

### 2.2 `core/models/` 패턴은 이 코드베이스에서 금지한다

순수 엔티티(데이터 클래스·스키마)는 `core/` 루트에 두는 것이 이 코드베이스의 정합적 선택이다.  
`core/models/media.py`로 이동하면 `models.media` — **폴더명 단어 중복(Stuttering)**이 발생한다.  
엔티티 명명(`media`, `playlist`, `client_opts`)은 이미 SRP를 만족하며, 폴더 추가는 import 경로만 길어진다.

### 2.3 Facade 패턴으로 서브패키지 내부를 캡슐화한다

서브패키지 `__init__.py`는 **Facade re-export** 역할을 수행한다.  
외부 소비자는 `from chzzktube.infra.ytdlp import YtDlpRunnerService` 형태로 접근하며,  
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

`ui/dialogs.py`가 현재 1,321줄로 God Module 상태다. 이것은 해결되지 않은 부채이며 Phase 5 우선 과제다.

### 4.2 God Package는 선제적으로 해체한다

`core/`가 로깅 모듈 5종(1,317 LOC)을 루트에 노출하고 있었다.  
이것이 `core/diagnostics/` 서브패키지 신설의 직접적 동기였다.  
God Package는 IDE 탐색 효율을 떨어뜨리고, 도메인 경계를 흐린다.

**징후 감지 기준**: 공통 접두어를 가진 모듈이 같은 폴더에 3개 이상 군집할 때.

### 4.3 `infra/` 잔여 그룹핑 — 확인된 부채

`infra/` 루트에 현재 14개 모듈이 있다. 추가 그룹핑이 유효할 수 있으나,  
**단일 모듈의 과포장 위험** 때문에 Phase 5로 보류되었다.  
추가 서브패키지 신설 전에 cohesion 실증을 먼저 수행한다.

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
Layer 3: streamlink / 직접 FFmpeg 파이프
```

새 플랫폼이나 새 우회 전략이 추가될 때 기존 계층을 수정하지 않고 Layer를 추가하거나 교체한다.  
`pipeline/classifier_service.py`가 소비자를 모르는 채로 `dl_context`를 생성하는 구조가 이를 가능하게 한다.

#### ③ provisioning 계층 — Planner/Resolver/Verifier 분리

외부 바이너리(FFmpeg, yt-dlp, Node.js) 수급 파이프라인은  
`planner → resolver → verifier → committer` 단계가 독립적으로 확장된다.  
새 바이너리가 추가되어도 각 단계의 구현체만 추가하면 된다. 오케스트레이터(`installer.py`)는 수정 불필요.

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
| UI 패널 추가 | `ui/components/` 서브패키지 | 신규 컴포넌트 파일 추가, `main_window.py` 최소 수정 |
| 로깅 채널 추가 | `raw_log_handler.py` 단일 버스 | SCOPE 집합에 신규 등록 (LOGGING_POLICY.md §3 참조) |

---

## 6. 변경 원자성 — 개편의 방법론

v4.0.0 개편이 **969 passed, 2 skipped**(Windows 944 passed)로 완주한 방법:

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
git grep -rn 'from chzzktube.infra' -- chzzktube/core/   # 계층 역참조
Get-ChildItem -Recurse -Filter *_model.py -Path chzzktube  # 접미사 잔존
Get-ChildItem -Recurse -Filter *_util.py  -Path chzzktube
```

"아마 0건일 것이다"는 DoD가 아니다. grep이 0건을 출력해야 DoD다.

---

## 7. 궁극적 개발 방향성

### 7.1 현재 확인된 미해소 부채 (Phase 5 이후)

| 부채 항목 | 위치 | 규모 | 우선도 |
| :--- | :--- | :--- | :--- |
| `ui/dialogs.py` God Module 분리 | `ui/` | 1,321줄 | 🔴 높음 |
| `core/event_bus.py` Qt 결합 해소 | `core/` | Qt Signal 직접 의존 | 🟡 중간 |
| `control/pot_manager.py` → `pot_coordinator.py` | `control/` | `manager` 금지 명칭 잔존 | 🟡 중간 |
| `control/integrity_notice.py` → `integrity_handler.py` | `control/` | `_handler` 역할 표식 누락 | 🟢 낮음 |
| `ui/log_mirror.py` → `infra/log_bridge.py` | `ui/` | 계층 미분리 | 🟢 낮음 |
| `infra/` 잔여 그룹핑 | `infra/` | 14개 루트 모듈 | 🟢 낮음 |

### 7.2 다음 아키텍처 리팩토링의 전제조건

1. **현재 `943 passed, 8 skipped` 기준선 유지**: 새 리팩토링은 이 기준선 위에서만 착수
2. **CI 게이트 통과 필수**: 계층 역참조 0건 상태를 깨는 커밋은 병합 불가
3. **ADR-LOC 워닝 감소**: 현재 워닝 발생 모듈은 리팩토링 전 분리 완료

### 7.3 장기 방향성 — 이 코드베이스가 지향하는 것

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

## 8. 이 문서를 갱신해야 할 때

- 새 계층이 추가될 때
- 기존 허용 의존성 규칙이 변경될 때
- 새 서브패키지가 신설될 때 (§2.1에 추가)
- 확인된 부채가 해소될 때 (§7.1 표 업데이트)
- 새 OCP 확장 지점이 설계될 때 (§5.3 표 업데이트)

> **이 문서는 역사 보존 문서가 아니다.** 현행 설계 판단의 SSOT다.  
> 결정이 뒤집히면 이 문서도 함께 갱신한다.
