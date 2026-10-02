# Architecture Plan: 모듈 배치 · 계층 경계 · 패키지 작명 철학 재정렬

> 생성일: 2026-10-02
> 목적: 패키지 내부 모듈 밀집도(Flat 구조) · 계층 침범 · 패키지별 작명 철학 불일치에 대한 아키텍처 판단 기록
> 상태: **판정 완료 (Phase 4 설계 확정)** — Phase 3 착수 후 실행
> 버전: **v4.0.0** (major 버전업 완료 상태 — 버전 변경 없음)
> 관련 문서: [`rename_plan.md`](rename_plan.md) (Phase 3 네이밍) · [`audit_rename_plan.md`](audit_rename_plan.md) · [`audit2_rename_plan.md`](audit2_rename_plan.md)
> 코드 수정: **본 문서는 설계 문서다. Phase 3 착수 전에는 어떤 배치 변경도 수행하지 않는다.**

---

## 1. 요청

"패키지 내부의 모듈 밀집도(Flat 구조), 계층 침범, 패키지별 작명 철학의 불일치" 관점에서
실무적으로 개선해야 할 지점이 있다는 지적이 있었다. **폴더 배치와 모듈 배치 경로**에 대한
아키텍처 판단을 기록한다.

**핵심 원칙 유지**: 네이밍 정합성(`rename_plan.md` §3)을 배치 판단에도 동일하게 적용한다.
심지어 권고된 일부 서브패키지 이름은 **신규칙에 저촉되므로 채택하지 않았다**(§3.1).

---

## 2. 지적 사항 요약 및 내 판단

| # | 지적 | 내 판정 | 근거 요약 |
| --- | --- | --- | --- |
| ① | `core/` God Package — 로깅 5종이 루트에 노출, `core/logging/`·`core/models/` 제안 | ⚠️ **부분 수정** | `core/logging/` ❌ 거부(§3.1), `core/diagnostics/` ✅ 채택. `core/models/` ❌ 거부(§3.2) |
| ② | `infra/` 루트 비대 + yt_dlp 4종 분산, `infra/yt_dlp/` 제안 | ✅ **수용** (`ytdlp/` 로 확정) | 공통 접두 `yt_dlp` cohesion 명확 (§4) |
| ③ | 계층 침범 — `core/event_bus.py` (취소), `core/watchdog.py` (수용) | ⚠️ **부분 수용** | `event_bus`는 `core/` 잔류 확정(Stage I9 취소, 순환 참조 방지), `watchdog`만 infra 이관(I10) (§5) |
| ④ | 작명 철학 파편화 — `provisioning/`(순수 명사) vs `core/`·`infra/`(접미사), `workers/` Stuttering | ✅ **수용** | Stuttering은 Stage C로 확장 반영, 나머지는 Phase 3 완료 시 자연 해소 (§6) |

> **Preview Tree·전수 매핑 검증표는 §11~§13 참조.** Phase 3 최종 87 모듈, Phase 4 최종 90 모듈, 소멸 0건.

---

## 3. ① `core/` God Package — 두 제안 중 하나는 **거부**해야 한다

### 3.1 ❌ `core/logging/` — 거부 (신규 네이밍 규칙 저촉)

지적의 근거("로깅 모듈 5개가 루트에 노출되어 인지 부하가 크다")는 **타당**하다.
그러나 제안된 이름 `logging` 은 **내가 확정한 §2 금기 목록에 명시된 stdlib 모듈명**이다.

```text
§2 표준 라이브러리 섀도잉 방지
  ❌ test.py, string.py, random.py, math.py, json.py, time.py
  ❌ email.py, token.py, types.py, logging.py      ← 여기가 지점이다
```

패키지명이 `logging` 이면 `chzzktube/core/logging/` 이 되고, 내부 모듈이
`log_emitter_service` · `log_event` · `log_handler` · `log_history` · `raw_log_handler` 라면
`diagnostics.log_event` 류의 **이중 로깅 어휘**가 생긴다. 취지와 정반대다.

**대안 채택: `chzzktube/core/diagnostics/`**

| 현재 (Phase 3 완료 후) | Phase 4 배치 후 |
| --- | --- |
| `core/log_emitter_service.py` | `core/diagnostics/log_emitter_service.py` |
| `core/log_event.py` | `core/diagnostics/log_event.py` |
| `core/log_handler.py` | `core/diagnostics/error_log_handler.py` ← 2026-10-02 리드 확정 (원안 `log_handler` 에서 변경) |
| `core/log_history.py` | `core/diagnostics/log_history.py` |
| `core/raw_log_handler.py` | `core/diagnostics/raw_log_handler.py` |

> **모듈명은 유지한다.** 폴더 cohesive 화가 목적이고, 5개 모듈을 한꺼번에 평탄화하면
> `diagnostics.event` / `diagnostics.error` 처럼 기존 `core/event_bus.py` 의 `Event` 개념과
> **어휘 충돌**이 새로 생긴다. `log_` 접두는 이 코드베이스의 확립된 도메인 어휘이므로 유지한다.
> `diagnostics` 와 `log_history` 는 폴더 단어 중복이 아니므로 Stuttering 위반도 아니다.

### 3.2 ❌ `core/models/` — 거부 (Stuttering 유발)

지적의 근거("엔티티를 그룹화하여 core/ 루트 인지 부하를 줄여야 한다")는 이해한다.
그러나 §4(Stuttering 제거)와 정면으로 충돌한다.

```text
현재 (Phase 3 원복 후)   제안        판정
core/media.py        →  core/models/media.py         ❌ models.media — 폴더명 중복
core/playlist.py     →  core/models/playlist.py      ❌ 동일
core/client_opts.py  →  core/models/client_opts.py   ❌ 동일
```

또한 **원본 엔티티 명명(`media`·`playlist`·`client_opts`)은 이미 §1·§3 을 모두 만족**한다.
폴더를 추가해도 이름이 더 명확해지지 않고, 중첩 깊이만 1단계 늘어 import 경로가 길어진다.

> **추가 원칙**: 순수 엔티티는 `core/` 루트에 두는 것이 이 코드베이스의 정합적 선택이다.
> `core/` 은 현재 17개 모듈이며, Phase 3 완료 후 19개(`utils_util`→2, `dl_platform`→2 분리)이다.
> 19개는 IDE 파일 탐색(`Ctrl+P`)으로 충분히 관리 가능한 규모로,
> "모듈 밀집도"를 문제로 보는 것은 `core/` 가 아니라 **`infra/` 루트(16개)** 에서 더 유효하다(§4).
>
> 실제 밀집도가 문제인 지점은 **`core/log_*` 5종(1,317줄)** 이 한곳에 몰린 구조이며, 이는 §3.1 `diagnostics/` 로 해소한다.

---

## 4. ② `infra/` 루트 비대 + yt_dlp 4종 분산 — **수용**

### 4.1 실측

`chzzktube/infra/` 루트(16개 모듈, `provisioning/` 제외) 가운데 yt-dlp 관련 4개가 흩어져 있다.

| 현재 모듈 | LOC | 책임 |
| --- | --- | --- |
| `infra/yt_dlp_runner_service.py` | 482 | yt-dlp 실행 엔진 |
| `infra/yt_dlp_binary.py` | 254 | 바이너리/패키지 수급 |
| `infra/yt_dlp_logger_bridge.py` | 175 | 로그 브릿지 |
| `infra/ytdlp_inprocess.py` | 335 | in-process yt_dlp 로더 |

### 4.2 판정: `chzzktube/infra/ytdlp/` 서브패키지 신설 — ✅ 수용

| 근거 | 내용 |
| --- | --- |
| **공통 접두어 cohesion** | 4개 모두 `yt_dlp` / `ytdlp` 접두를 공유한다. `infra/` 에서는 유일한 4중 군집이다 |
| **이름 정규화 부수 효과** | `ytdlp_inprocess.py` 만 `ytdlp` 표기로 어긋난다 → 패키지명 `ytdlp` 로 통일하여 해소 |
| **Stuttering 아님** | 폴더 `infra` 와 파일명 단어가 겹치지 않는다 |
| **기존 선례** | 이미 `infra/provisioning/` 이 동일 패턴(11개 모듈)으로 성숙해 있다 |

> **패키지명을 `ytdlp`(언더스코스 없음)로 확정** — 2026-10-02 리드 결정.
> `yt_dlp/` 는 서드파티 패키지명 `yt_dlp` 와 표기가 완전히 동일해 어휘 혼동이 남는다.
> `ytdlp/` 로 분리하면 **앱 내부 패키지임이 표기상 즉시 구분**된다.

```text
chzzktube/infra/
├── provisioning/          (11) — 외부 바이너리 수급·검증
├── ytdlp/                 ( 4) — yt-dlp 실행·수급·로그     ← 신설
│   ├── runner_service.py
│   ├── binary.py
│   ├── logger_bridge.py
│   └── inprocess.py
├── os_platform.py             ← Stage E 결과
├── components_registry.py
├── pot_server_service.py
└── …                          (기타 infra 모듈)
```

> ⚠️ **서드파티 `yt_dlp` 와의 관계 (혼동 방지)**
>
> - `chzzktube/` 안에서 `import yt_dlp` / `from yt_dlp` **직접 참조는 0건**이며(실측),
>   서드파티 로드는 `ytdlp/inprocess.py` 가 `importlib` 로 **동적 수행**한다.
> - Python 3 절대 import 규칙상 `chzzktube.infra.ytdlp` 가 서드파티 `yt_dlp` 를 가리지 않는다.
> - 그러나 **`ytdlp/inprocess.py` 파일 상단에 "서드파티 `yt_dlp` 패키지 로더"임을 명시**해 오독을 방지한다.
>
> ⚠️ **충돌 정리**: `rename_plan.md` Stage I11/I12 는 `yt_dlp_binary` · `ytdlp_inprocess` 를
> `infra/provisioning/` 로 이관하는 안을 보류 상태로 두고 있으나, **본 결정이 이를 대체한다.**
> `provisioning/` 은 "무엇을 어디에 설치하는가", `ytdlp/` 은 "yt-dlp 를 어떻게 실행하는가" 를
> 나누며 실행 파이프라인은 수급 파이프라인이 아니므로 `provisioning/` 이 부적합하다.

### 4.3 비수용: `infra/` 잔여 모듈의 추가 그룹핑

추가 그룹핑은 **Phase 5로 보류**한다.
근거: 16개 중 10개는 이미 역할 표식(`*_service`·`*_registry`·`*_provider`)이 명시되어
자명하게 분류되며, 성급한 폴더화는 `infra/os_platform.py` 같은 단일 모듈을 과포장할 위험이 있다.

---

## 5. ③ 계층 침범 — **부분 수용 (watchdog만 이관, event_bus core 잔류 확정)**

| 모듈 | 현재 | 문제 | 확정 |
| --- | --- | --- | --- |
| `core/event_bus.py` | L1 core | 제어 신호 Pub/Sub 버스는 시스템 메커니즘 | ❌ **취소 (Stage I9 취소 — `core/event_bus.py` 유지)** |
| `core/watchdog.py` | L1 core | 생존성 감지기는 실행 제어로 시스템 메커니즘 | ✅ → `infra/watchdog.py` (Stage I10) |

> **`core/event_bus.py` 잔류 확정 사유 (A안 확정)**:
> - core 내부 모듈이 이벤트를 발행할 때 infra를 import하면 `core -> infra` 계층 역류 및 순환 참조가 발생한다.
> - 전역 이벤트 브로커의 성격을 감안하여 최하위 기반 계층인 `core/`에 잔류시킨다.
> - Qt 결합 부채 해소는 Phase 5 T4로 이관한다.
>
> 반면 `core/watchdog.py`는 생존성 감시 및 실행 제어 메커니즘이므로 `infra/` 계층 이동(Stage I10)을 수용한다.

### 5.1 계층 의존 규칙 (배치 결정의 강제 기준)

| 계층 | 허용 의존 | 금지 의존 |
| --- | --- | --- |
| `core/` | `core/` 내부만 · stdlib | ❌ `infra/` `control/` `pipeline/` `ui/` `workers/` |
| `infra/` | `core/` `infra/` · stdlib · 외부 패키지 | ❌ `ui/` `workers/` |
| `control/` | `core/` `infra/` `control/` · PySide6 | ❌ `ui/` |
| `pipeline/` | `core/` `infra/` `pipeline/` | ❌ `ui/` `workers/` |
| `workers/` | `core/` `infra/` `pipeline/` · PySide6(Qt) | ❌ `ui/` 위젯 직접 접근 |
| `ui/` | 전 계층 | — (최상위) |

> **Phase 3 완료 후 이 표를 grep 으로 검증 가능한 형태로 만든다**(§8).

## 6. ④ 작명 철학 파편화 — **수용**

### 6.1 `provisioning/` vs `core/`·`infra/` — **Phase 3 완료 시 자연 해소**

| 패키지 | 현행 스타일 | Phase 3 이후 |
| --- | --- | --- |
| `infra/provisioning/` | `bridge` · `planner` · `resolver` · `verifier` (순수 명사) | **변경 없음** |
| `core/` | `*_model` 7 · `*_util` 5 | `_model`·`_util` 전량 제거 → 순수 명사 + 역할 표식 |
| `infra/` | `*_service` 6 · `*_provider` 2 · `*_registry` 1 | `_service` 은 승인 유지, 나머지 순수 명사 |

> **별도 조치 불필요.** Phase 3의 Stage A(원복 11건)가 접미사를 제거하는 순간
> 두 철학은 §3의 3대 원칙 아래 자연히 수렴한다. 이미 계획에 포함되어 있다.

### 6.2 `workers/` Stuttering — **수용 (Stage C로 확장 반영)**

`workers/` 폴더명 + `_worker` 접미사 = 3중 중복. `rename_plan.md` Stage C를 **1건 → 3건**으로
확장하여 반영했다(기존 계획서는 `downloader_worker` 만 담아 `analyze_worker`·`update_worker` 누락).

| 현재 | 확정 | 클래스 |
| --- | --- | --- |
| `workers/downloader_worker.py` | `workers/downloader.py` | `DownloadWorker` 유지 |
| `workers/analyze_worker.py` | `workers/analyzer.py` | `AnalyzeWorker` 유지 |
| `workers/update_worker.py` | `workers/updater.py` | `UpdateWorker` 유지 |

> **클래스명은 변경하지 않는다.** 금지 대상은 모듈 파일명이며,
> `DownloadWorker` 는 `QThread` 계층을 명시하는 더 정확한 이름이다.

---

## 7. Phase 4 — `pipeline/target_downloader/_utils.py` 분할 (H3 이관)

`rename_plan.md` Stage H3에서 **Phase 4로 보류**한 건. 단순 리네임이 불가능한 이유를 실측한다.

### 7.1 실측 — 121 LOC 안에 **7개 책임**이 혼재

| # | 책임 | 실체 | LOC |
| --- | --- | --- | --- |
| 1 | 봇 차단/터미널 에러 마커 SSOT | `_RETRYABLE_BOT_MARKERS` · `_TERMINAL_FAIL_MARKERS` · `_is_retryable_bot_error()` | 42 |
| 2 | 내부 예외 클래스 | `_FormatQualityLoss` | 9 |
| 3 | 워치독 상수 | `_WATCHDOG_HEARTBEAT_INTERVAL = 5.0` | 3 |
| 4 | 쿠키 구성 확인 | `_has_configured_cookies(cfg)` | 4 |
| 5 | 치지직 파일명 생성 | `_chzzk_filename()` | 34 |
| 6 | YouTube ID 추출 | `_extract_yt_id()` | 13 |
| 7 | 에러 로그 누적 발행 | `_emit_error_log()` | ~5 |

> 단일 이름으로 환원 불가. `helper` 류 명칭은 `utils` 와 동일한 쓰레기통이므로 채택하지 않는다.

### 7.2 ❌ `signal.py` 안착 — **거부 (stdlib 명칭 저촉)**

초안에서 `_FormatQualityLoss` + `_WATCHDOG_HEARTBEAT_INTERVAL` 을 묶어 `signal.py` 로 두려 했으나,
**표준 라이브러리 `signal`(프로세스 인터럽트·비동기 시그널) 모듈명**과 충돌한다.
§2 금기 목록에 해당하며, 이 패키지는 yt-dlp **프로세스 제어**(SIGINT/SIGTERM)를 실제로 다루므로
오독 위험이 다른 패키지보다 크다.

> 게다가 **해당 2개 심볼은 둘 다 시그널이 아니다** — 하나는 내부 예외 클래스, 다른 하나는 시간 상수다.
> `cancel_signal` · `abort_signal` · `download_signal` 등 대안 명칭도 어느 것도 실제 책임을 서술하지 못한다.
>
> **결론**: `signal` 접미 어휘 자체를 폐기하고, 실제 결합 축으로 재분할한다.

### 7.3 확정 분할 설계

| # | 최종 경로 | 담는 책임 | 근거 |
| --- | --- | --- | --- |
| P-1 | `target_downloader/error.py` | ① 에러 마커 SSOT ② `_is_retryable_bot_error()` ③ `_FormatQualityLoss` ④ `_emit_error_log()` ⑤ `_WATCHDOG_HEARTBEAT_INTERVAL` | ①~⑤ 는 **모두 "다운로드 실패 판정·발행"** 이 하나의 축으로 강하게 결합. 분리하면 예외·상수 import 가 흩어진다 |
| P-2 | `target_downloader/naming.py` | `_chzzk_filename()` · `_extract_yt_id()` | 다운로드 대상의 **이름·식별자 도출**이라는 공통 축. stdlib 충돌 없음 |
| P-3 | `target_downloader/options.py` (기존) | `_has_configured_cookies()` 편입 | 이미 yt-dlp 옵션 빌딩을 담고 있어 쿠키 구성 확인이 그곳에 자연스럽게 속한다 |

> **`error.py` 명칭 근거**: 코드베이스 기존 어휘(`emit_error_standard` · `emit_error_warn` ·
> `error_occurred` Signal)와 일치시켜 새 어휘를 만들지 않는다.
> `infra/ytdlp/` 와 함께 §2 stdlib 금지 대상(`signal`·`logging`·`platform`)도 모두 회피한다.
>
> **결과**: `_utils.py` 1개 제거 → `error.py` · `naming.py` 2개 신설, `options.py` 1개 증설.
> `target_downloader/` 모듈 수는 **9 → 10**.

---

## 8. 배치 결정 검증 방법

배치는 **실행 기반 검증**으로 확인한다 (`Implementation Plan+.md` §테스트는 실행 기반 원칙).

```powershell
# V1 — 계층 역참조 (0건이어야 함)
git grep -n 'from chzzktube\.infra' -- chzzktube/core/
git grep -n 'from chzzktube\.ui'    -- chzzktube/infra/ chzzktube/pipeline/ chzzktube/workers/

# V2 — workers → ui 위젯 직접 접근 (0건이어야 함)
git grep -n 'from chzzktube\.ui' -- chzzktube/workers/

# V3 — stdlib 섀도잉 (0건이어야 함)
Get-ChildItem -Recurse -Filter *.py -Path chzzktube |
  Where-Object { $_.BaseName -in @('logging','platform','config','types','token','email','test') }

# V4 — 접미사 잔존 (0건이어야 함)
Get-ChildItem -Recurse -Filter *_model.py -Path chzzktube
Get-ChildItem -Recurse -Filter *_util.py  -Path chzzktube

# V5 — 서브패키지 일관성 (yt_dlp 4종이 같은 부모를 가져야 함)
Get-ChildItem chzzktube/infra/yt_dlp -Filter *.py
```

> V1~V5 는 `rename_plan.md` Step 7(CI 스텝)에 그대로 반영할 수 있는 형태다.
> Phase 3 완료 시점에 1회 실행해 기준선을 확보한다.

---

## 9. 실행 순서 및 Phase 경계

| Phase | 범위 | 선행 조건 |
| --- | --- | --- |
| Phase 3 | **네이밍만** (Stage A~F). 폴더 구조는 손대지 않는다 | P0 BLOCKER(`config.py`) 해소 + 리드 승인 ✅ |
| **Phase 4** | 배치: `infra/ytdlp/` 신설 · `core/diagnostics/` 신설 · `watchdog` 이관 (`event_bus` core 잔류 확정) · `target_downloader/` 분할 | Phase 3 완료 + pytest 기준선 재확인 |
| Phase 5 | `infra/` 잔여 그룹핑 · `ui/dialogs.py`(1,321줄) 분리 | Phase 4 완료 |

> **Phase 3에서 배치를 건드리지 않는 이유**
> ① 네이밍과 배치를 동시에 하면 **원인 추적이 불가능**해진다 (2변수 동시 변경)
> ② 배치 이동은 `git mv` 와 달리 **import 경로 3단(`a.b.c`) 전체**가 바뀌어 회귀 면적이 크다
> ③ Phase 3의 검증 루프(1건 1커밋 + 962 passed)가 먼저 안정화되어야 한다

---

## 10. 변경 로그

| 일자 | 내용 | 담당 |
| --- | --- | --- |
| 2026-10-02 | 배치·계층 지적에 대한 아키텍처 판단 문서 신설 | Cline |
| 2026-10-02 | `core/logging/` **거부** — §2 stdlib 금기 목록 저촉, `core/diagnostics/` 로 대체 | Cline |
| 2026-10-02 | `core/models/` **거부** — Stuttering 유발, 엔티티 명명은 이미 규칙 적합 | Cline |
| 2026-10-02 | `infra/yt_dlp/` **수용** — 4중 군집 cohesion. Stage I11/I12(`provisioning/` 이관) 대체 종결 | Cline |
| 2026-10-02 | `core/watchdog` infra 이관 **수용**(I10), `core/event_bus` 이동 **취소·core 잔류 확정**(I9 취소, 순환 참조 방지) | 리드 |
| 2026-10-02 | `workers/` Stuttering **수용** — Stage C를 1건 → 3건으로 확장 | Cline |
| 2026-10-02 | `_utils.py` 분할 설계(안) 작성 — Phase 4 이관 | Cline |
| 2026-10-02 | **`error_log_handler.py` 확정** (원안 `log_handler`/`log_error` → 리드 선택). 15자 모듈명은 PEP 8 위반 아님 | 리드 |
| 2026-10-02 | **`infra/yt_dlp/` → `infra/ytdlp/` 확정** — 서드파티 `yt_dlp` 와 표기 동일하여 혼동 잔존 | 리드 |
| 2026-10-02 | **`signal.py` 거부 확정** — stdlib `signal` 명칭 저촉. 대안 3종(`cancel_signal`·`abort_signal`·`download_signal`)도 실제 책임 미서술 → `error.py` + `naming.py` 로 재분할 | Cline |
| 2026-10-02 | `_utils.py` 책임 **5개 → 7개**로 정정 집계 (에러 로그 누적 발행·쿠키 확인 누락분이 있었음) | Cline |
| 2026-10-02 | **Preview Tree(§11·§12) + 전수 매핑 검증표(§13) 추가** — 85개 모듈 1:1 매핑, 유실 0건 확인 | Cline |
| 2026-10-02 | **`sync_mirrors.py` 치환 규칙 확장 명세** — `ytdlp_`·`workers_` 접두 규칙 추가 (§13.4) | 리드 |

---

> 본 문서는 배치 결정의 **판정 근거**를 보존하기 위한 기록이다.
> 결정이 뒤집히면 이 문서도 함께 갱신한다(역사 보존 아님 — 현행 판정의 SSOT).
>
## 11. Preview Tree — Phase 3 (네이밍만, 폴더 변경 없음)

```text
chzzktube/
├── __init__.py
│
├── control/                                    [7]
│   ├── __init__.py
│   ├── controller.py
│   ├── gate_state.py               ← gate_state_model.py      (A6)
│   ├── integrity_notice.py
│   ├── pot_manager.py
│   ├── startup_coordinator.py
│   └── startup_state.py
│
├── core/                                       [18]
│   ├── __init__.py
│   ├── chzzk_client.py
│   ├── client_opts.py              ← client_opts_model.py     (A3)
│   ├── config.py
│   ├── cookies.py                  ← cookies_util.py          (A11)
│   ├── dl_platform.py              → site_detector.py + content_type.py (D-2 분할)
│   ├── event_bus.py
│   ├── log_emitter_service.py
│   ├── log_event.py
│   ├── log_handler.py
│   ├── log_history.py              ← log_history_model.py     (A4)
│   ├── media.py                    ← media_model.py           (A1)
│   ├── playlist.py                 ← playlist_model.py        (A2)
│   ├── raw_log_handler.py
│   ├── speed_window.py             ← speed_window_util.py     (A8)
│   ├── text_parser.py              ← utils_util.py            (D-1 분할)
│   ├── time_helper.py              ← utils_util.py            (D-1 분할)
│   ├── tool_log.py                 ← tool_log_util.py         (A9)
│   └── watchdog.py
│
├── infra/                                       [17]
│   ├── __init__.py
│   ├── cleaner.py                  ← cleanup_util.py          (B1)
│   ├── components_registry.py
│   ├── dep_fault_signal.py
│   ├── node_provider_service.py
│   ├── os_platform.py              ← platform.py              (E1)
│   ├── paths.py                    ← paths_util.py            (A10)
│   ├── payload_manifest.py         ← payload_manifest_model.py (A7)
│   ├── po_client.py
│   ├── pot_provider_service.py
│   ├── pot_server_service.py
│   ├── archiver.py                 ← safe_archive_util.py     (B2)
│   ├── updater.py
│   ├── yt_dlp_binary.py
│   ├── yt_dlp_logger_bridge.py
│   ├── yt_dlp_runner_service.py
│   ├── ytdlp_inprocess.py
│   └── provisioning/                            [12]
│       ├── __init__.py
│       ├── bridge.py
│       ├── committer.py
│       ├── downloader.py
│       ├── executor.py
│       ├── installer.py            ← manager.py               (F1)
│       ├── lock.py
│       ├── manifest.py
│       ├── planner.py
│       ├── resolver.py
│       ├── verdict.py
│       └── verifier.py
│
├── pipeline/                                    [6]
│   ├── __init__.py
│   ├── classifier_service.py
│   ├── dl_context.py               ← dl_context_model.py      (A5)
│   ├── finalizer_handler.py
│   ├── live_recorder_handler.py
│   └── progress_emitter_service.py
│   └── target_downloader/                        [9] 변경 없음
│       ├── __init__.py
│       ├── _utils.py
│       ├── chzzk.py
│       ├── container.py
│       ├── dispatch.py
│       ├── flatten.py
│       ├── options.py
│       ├── youtube_live.py
│       └── youtube_vod.py
│
├── ui/                                          [8]  변경 없음
│   ├── __init__.py
│   ├── components/                             [3]
│   │   ├── __init__.py
│   │   ├── action_bar.py
│   │   └── header_bar.py
│   ├── dialogs.py
│   ├── log_console.py
│   ├── log_mirror.py
│   ├── main_window.py
│   ├── progress_bar.py
│   ├── theme.py
│   └── tui_grid.py
│
└── workers/                                     [4]
    ├── __init__.py
    ├── analyzer.py                 ← analyze_worker.py        (C2)
    ├── downloader.py               ← downloader_worker.py     (C1)
    └── updater.py                  ← update_worker.py         (C3)
```

**Phase 3 결과: 85 → 87 모듈** (분할 +2, 소멸 0)

---

## 12. Preview Tree — Phase 4 (폴더 배치)

Phase 3 상태에서 시작한다. `★` = 신규 파일.

```text
chzzktube/
├── core/                                       [14]  18 → 14 (6개 이관: watchdog 1 · diagnostics 5)
│   ├── __init__.py
│   ├── chzzk_client.py
│   ├── client_opts.py
│   ├── config.py
│   ├── content_type.py                            ★ D-2b
│   ├── cookies.py
│   ├── event_bus.py                               (A안 잔류 확정)
│   ├── media.py
│   ├── playlist.py
│   ├── site_detector.py                          ★ D-2a
│   ├── speed_window.py
│   ├── text_parser.py
│   ├── time_helper.py
│   ├── tool_log.py
│   └── diagnostics/                             [6] ★ 서브패키지 신설
│       ├── __init__.py                           ★
│       ├── log_emitter_service.py
│       ├── log_event.py
│       ├── error_log_handler.py                  ← log_handler.py (리드 확정)
│       ├── log_history.py
│       └── raw_log_handler.py
│
├── infra/                                       [14]  17 → 14 (4 이관 · 1 수용)
│   ├── __init__.py
│   ├── archiver.py
│   ├── cleaner.py
│   ├── components_registry.py
│   ├── dep_fault_signal.py
│   ├── node_provider_service.py
│   ├── os_platform.py
│   ├── paths.py
│   ├── payload_manifest.py
│   ├── po_client.py
│   ├── pot_provider_service.py
│   ├── pot_server_service.py
│   ├── updater.py
│   ├── watchdog.py                               ★ core/watchdog.py 이관
│   ├── ytdlp/                                    [5] ★ 서브패키지 신설
│   │   ├── __init__.py                           ★
│   │   ├── binary.py                             ← yt_dlp_binary.py
│   │   ├── inprocess.py                          ← ytdlp_inprocess.py
│   │   ├── logger_bridge.py                      ← yt_dlp_logger_bridge.py
│   │   └── runner_service.py                     ← yt_dlp_runner_service.py
│   └── provisioning/                            [12] 변경 없음
│
└── pipeline/target_downloader/                  [10]  9 → 10
    ├── __init__.py
    ├── error.py                                  ★ _utils.py 분할 (P-1)
    ├── naming.py                                 ★ _utils.py 분할 (P-2)
    ├── chzzk.py
    ├── container.py
    ├── dispatch.py
    ├── flatten.py
    ├── options.py                                ← _has_configured_cookies() 편입 (P-3)
    ├── youtube_live.py
    └── youtube_vod.py
```

**Phase 4 결과: 87 → 90 모듈** (신규 `__init__.py` 2 + 분할 산출 3)

> `_utils.py` 폐기 · `signal.py` 계획은 §7.2 에서 **거부**되었다.

---

## 13. 전수 매핑 검증표 (85개 현행 모듈 — 누락 없음)

### 13.1 계층별 카운트

| 계층 | 현행 | Phase 3 | Phase 4 | 소멸 |
| --- | --- | --- | --- | --- |
| `chzzktube/` (root) | 1 | 1 | 1 | 0 |
| `control/` | 7 | 7 | 7 | 0 |
| `core/` | 18 | 18 | 14 | 0 |
| `core/diagnostics/` | — | — | 6 | — |
| `infra/` (root) | 17 | 17 | 14 | 0 |
| `infra/ytdlp/` | — | — | 5 | — |
| `infra/provisioning/` | 12 | 12 | 12 | 0 |
| `pipeline/` | 6 | 6 | 6 | 0 |
| `pipeline/target_downloader/` | 9 | 9 | 10 | 0 |
| `ui/` | 8 | 8 | 8 | 0 |
| `ui/components/` | 3 | 3 | 3 | 0 |
| `workers/` | 4 | 4 | 4 | 0 |
| **합계** | **85** | **87** | **90** | **0** |

> **85 → 87**: Phase 3 분할 2건 (`utils_util`→2, `dl_platform`→2)
> **87 → 90**: Phase 4 분할 1건 (`_utils`→2) + 신규 `__init__.py` 2건

### 13.2 개별 모듈 매핑 (85개 전수) — 1/2

| # | 현행 경로 | Phase 3 | Phase 4 최종 | 판정 |
| --- | --- | --- | --- | --- |
| 1 | `__init__.py` | 그대로 | 그대로 | — |
| 2 | `control/__init__.py` | 그대로 | 그대로 | — |
| 3 | `control/controller.py` | 그대로 | 그대로 | — |
| 4 | `control/gate_state_model.py` | `control/gate_state.py` | 그대로 | A6 |
| 5 | `control/integrity_notice.py` | 그대로 | 그대로 | — |
| 6 | `control/pot_manager.py` | 그대로 | 그대로 | — |
| 7 | `control/startup_coordinator.py` | 그대로 | 그대로 | — |
| 8 | `control/startup_state.py` | 그대로 | 그대로 | — |
| 9 | `core/__init__.py` | 그대로 | 그대로 | — |
| 10 | `core/chzzk_client.py` | 그대로 | 그대로 | H2 유지 |
| 11 | `core/client_opts_model.py` | `core/client_opts.py` | 그대로 | A3 |
| 12 | `core/config.py` | 그대로 | 그대로 | — |
| 13 | `core/cookies_util.py` | `core/cookies.py` | 그대로 | A11 |
| 14 | `core/dl_platform.py` | `site_detector.py` + `content_type.py` | 그대로 | D-2 |
| 15 | `core/event_bus.py` | 그대로 | 그대로 | A안 잔류 확정 (I9 취소) |
| 16 | `core/log_emitter_service.py` | 그대로 | **`core/diagnostics/log_emitter_service.py`** | 배치 |
| 17 | `core/log_event.py` | 그대로 | **`core/diagnostics/log_event.py`** | 배치 |
| 18 | `core/log_handler.py` | 그대로 | **`core/diagnostics/error_log_handler.py`** | 배치 + 리드 확정 |
| 19 | `core/log_history_model.py` | `core/log_history.py` | **`core/diagnostics/log_history.py`** | A4 + 배치 |
| 20 | `core/media_model.py` | `core/media.py` | 그대로 | A1 |
| 21 | `core/playlist_model.py` | `core/playlist.py` | 그대로 | A2 |
| 22 | `core/raw_log_handler.py` | 그대로 | **`core/diagnostics/raw_log_handler.py`** | 배치 |
| 23 | `core/speed_window_util.py` | `core/speed_window.py` | 그대로 | A8 |
| 24 | `core/tool_log_util.py` | `core/tool_log.py` | 그대로 | A9 |
| 25 | `core/utils_util.py` | `text_parser.py` + `time_helper.py` | 그대로 | D-1 |
| 26 | `core/watchdog.py` | 그대로 | **`infra/watchdog.py`** | I10 |
| 27 | `infra/__init__.py` | 그대로 | 그대로 | — |
| 28 | `infra/cleanup_util.py` | `infra/cleaner.py` | 그대로 | B1 |
| 29 | `infra/components_registry.py` | 그대로 | 그대로 | H1 유지 |
| 30 | `infra/dep_fault_signal.py` | 그대로 | 그대로 | — |
| 31 | `infra/node_provider_service.py` | 그대로 | 그대로 | — |
| 32 | `infra/paths_util.py` | `infra/paths.py` | 그대로 | A10 |
| 33 | `infra/payload_manifest_model.py` | `infra/payload_manifest.py` | 그대로 | A7 |
| 34 | `infra/platform.py` | `infra/os_platform.py` | 그대로 | E1 |
| 35 | `infra/po_client.py` | 그대로 | 그대로 | — |
| 36 | `infra/pot_provider_service.py` | 그대로 | 그대로 | — |
| 37 | `infra/pot_server_service.py` | 그대로 | 그대로 | — |
| 38 | `infra/safe_archive_util.py` | `infra/archiver.py` | 그대로 | B2 |
| 39 | `infra/updater.py` | 그대로 | 그대로 | — |
| 40 | `infra/yt_dlp_binary.py` | 그대로 | **`infra/ytdlp/binary.py`** | 배치 |
| 41 | `infra/yt_dlp_logger_bridge.py` | 그대로 | **`infra/ytdlp/logger_bridge.py`** | 배치 |
| 42 | `infra/yt_dlp_runner_service.py` | 그대로 | **`infra/ytdlp/runner_service.py`** | 배치 |
| 43 | `infra/ytdlp_inprocess.py` | 그대로 | **`infra/ytdlp/inprocess.py`** | 배치 |

---

### 13.2 개별 모듈 매핑 — 2/2

| # | 현행 경로 | Phase 3 | Phase 4 최종 | 판정 |
| --- | --- | --- | --- | --- |
| 44 | `provisioning/__init__.py` | 그대로 | 그대로 | — |
| 45 | `provisioning/bridge.py` | 그대로 | 그대로 | — |
| 46 | `provisioning/committer.py` | 그대로 | 그대로 | — |
| 47 | `provisioning/downloader.py` | 그대로 | 그대로 | — |
| 48 | `provisioning/executor.py` | 그대로 | 그대로 | — |
| 49 | `provisioning/lock.py` | 그대로 | 그대로 | — |
| 50 | `provisioning/manager.py` | `provisioning/installer.py` | 그대로 | F1 |
| 51 | `provisioning/manifest.py` | 그대로 | 그대로 | — |
| 52 | `provisioning/planner.py` | 그대로 | 그대로 | — |
| 53 | `provisioning/resolver.py` | 그대로 | 그대로 | — |
| 54 | `provisioning/verdict.py` | 그대로 | 그대로 | — |
| 55 | `provisioning/verifier.py` | 그대로 | 그대로 | — |
| 56 | `pipeline/__init__.py` | 그대로 | 그대로 | — |
| 57 | `pipeline/classifier_service.py` | 그대로 | 그대로 | — |
| 58 | `pipeline/dl_context_model.py` | `pipeline/dl_context.py` | 그대로 | A5 |
| 59 | `pipeline/finalizer_handler.py` | 그대로 | 그대로 | — |
| 60 | `pipeline/live_recorder_handler.py` | 그대로 | 그대로 | — |
| 61 | `pipeline/progress_emitter_service.py` | 그대로 | 그대로 | — |
| 62 | `target_downloader/__init__.py` | 그대로 | 그대로 | — |
| 63 | `target_downloader/_utils.py` | 그대로 | **`error.py` + `naming.py`** | H3→P-1/P-2 |
| 64 | `target_downloader/chzzk.py` | 그대로 | 그대로 | — |
| 65 | `target_downloader/container.py` | 그대로 | 그대로 | — |
| 66 | `target_downloader/dispatch.py` | 그대로 | 그대로 | — |
| 67 | `target_downloader/flatten.py` | 그대로 | 그대로 | — |
| 68 | `target_downloader/options.py` | 그대로 | 그대로 (+함수 1 편입) | P-3 |
| 69 | `target_downloader/youtube_live.py` | 그대로 | 그대로 | — |
| 70 | `target_downloader/youtube_vod.py` | 그대로 | 그대로 | — |
| 71 | `ui/__init__.py` | 그대로 | 그대로 | — |
| 72 | `ui/components/__init__.py` | 그대로 | 그대로 | — |
| 73 | `ui/components/action_bar.py` | 그대로 | 그대로 | I14 취소 |
| 74 | `ui/components/header_bar.py` | 그대로 | 그대로 | I15 취소 |
| 75 | `ui/dialogs.py` | 그대로 | 그대로 | I13 별도 |
| 76 | `ui/log_console.py` | 그대로 | 그대로 | — |
| 77 | `ui/log_mirror.py` | 그대로 | 그대로 | — |
| 78 | `ui/main_window.py` | 그대로 | 그대로 | — |
| 79 | `ui/progress_bar.py` | 그대로 | 그대로 | — |
| 80 | `ui/theme.py` | 그대로 | 그대로 | — |
| 81 | `ui/tui_grid.py` | 그대로 | 그대로 | — |
| 82 | `workers/__init__.py` | 그대로 | 그대로 | — |
| 83 | `workers/analyze_worker.py` | `workers/analyzer.py` | 그대로 | C2 |
| 84 | `workers/downloader_worker.py` | `workers/downloader.py` | 그대로 | C1 |
| 85 | `workers/update_worker.py` | `workers/updater.py` | 그대로 | C3 |

***신규 파일 8건**

| # | 신규 경로 | Phase | 사유 |
| --- | --- | --- | --- |
| N1 | `core/site_detector.py` | 3 | D-2a `dl_platform` 분할 |
| N2 | `core/content_type.py` | 3 | D-2b `dl_platform` 분할 |
| N3 | `core/text_parser.py` | 3 | D-1 `utils_util` 분할 |
| N4 | `core/time_helper.py` | 3 | D-1 `utils_util` 분할 |
| N5 | `core/diagnostics/__init__.py` | 4 | 서브패키지 신설 |
| N6 | `infra/ytdlp/__init__.py` | 4 | 서브패키지 신설 |
| N7 | `target_downloader/error.py` | 4 | P-1 `_utils` 분할 |
| N8 | `target_downloader/naming.py` | 4 | P-2 `_utils` 분할 |

**소멸 파일 1건**: `target_downloader/_utils.py` (P-1 / P-2 로 대체)

> **검증 결론**: 85개 현행 모듈이 #1~#85 에 1:1 로 매핑된다. **유실 0건.**

### 13.3 변경 유형 집계

| 유형 | 건수 | 대상 |
| --- | --- | --- |
| 원복 (Rollback) | 11 | A1~A11 |
| 재명명 (Re-name) | 2 | B1 `cleaner` · B2 `archiver` |
| Stuttering 교정 | 3 | C1 `downloader` · C2 `analyzer` · C3 `updater` |
| 안티패턴 해소 | 1 | F1 `installer` |
| 섀도잉 해소 | 1 | E1 `os_platform` |
| 책임 분리 (분할) | 3 | D-1 `utils_util` · D-2 `dl_platform` · H3 `_utils` |
| 계층 이동 | 1 | I10 `watchdog` (I9 `event_bus` 취소) |
| 서브패키지 편입 | 9 | `diagnostics` 5 + `ytdlp` 4 |
| **Phase 3 파일 연산** | **20** | A11 + B2 + C3 + F1 + E1 + D2 |
| **Phase 4 파일 연산** | **10** | 이동 10 (watchdog 1 + diagnostics 5 + ytdlp 4) |

### 13.4 basename 충돌 (Step 6 처리)

| 충돌 쌍 | 처리 |
| --- | --- |
| `workers/downloader.py` ↔ `infra/provisioning/downloader.py` | 기존 규칙 `provisioning_<name>.md` 이 이미 처리 |
| `workers/updater.py` ↔ `infra/updater.py` | **신규 규칙 필요** (아래) |
| `infra/ytdlp/binary.py` | 충돌 없음 |

**`scripts/sync_mirrors.py` 치환 규칙 확장 명세 (2026-10-02 리드 결정)**

현재 규칙은 `chzzktube.infra.provisioning.*` 만 접두 처리한다. 아래로 확장한다.

```text
1) chzzktube.infra.provisioning.<leaf>  →  provisioning_<leaf>.md   (기존, 유지)
2) chzzktube.infra.ytdlp.<leaf>         →  ytdlp_<leaf>.md          (신규)
3) chzzktube.workers.<leaf>             →  workers_<leaf>.md        (신규 — infra 와 충돌 회피)
   예) workers/updater.py    → workers_updater.md     (infra_updater.md 와 구분)
       workers/downloader.py  → workers_downloader.md  (provisioning_downloader.md 와 구분)
       workers/analyzer.py    → workers_analyzer.md
```

---
