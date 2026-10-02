# Architecture Plan: 모듈 배치 · 계층 경계 · 패키지 작명 철학 재정렬

> 생성일: 2026-10-02
> 최종 갱신: 2026-10-02 (Phase 3 완료 확인 · Phase 4 원자화 슬라이스 추가)
> 목적: 패키지 내부 모듈 밀집도(Flat 구조) · 계층 침범 · 패키지별 작명 철학 불일치에 대한 아키텍처 판단 기록
> 상태: **Phase 3 완료 ✅ → Phase 4 착수 가능** — 서브패키지 배치 이관 단계
> 버전: **v4.1.0** (Phase 3 완료 반영 + Phase 4 원자화 슬라이스 추가)
> 관련 문서: [`rename_plan.md`](rename_plan.md) (Phase 3 완료 ✅) · [`audit_rename_plan.md`](audit_rename_plan.md) · [`audit2_rename_plan.md`](audit2_rename_plan.md)
> 코드 수정: **Phase 3 완료. Phase 4 배치 이관 착수 가능 — 원자화 슬라이스 Task 목록은 §14 참조.**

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
| 2026-10-02 | **Phase 3 완료 확인** — `rename_plan.md` Phase 2~7 전체 완료. 현재 파일 시스템 실측 87개 모듈 일치 확인 | Cline |
| 2026-10-02 | **v4.1.0**: Phase 4 원자화 슬라이스 Task 목록(§14) · 플랜 정합성 분석(§15) · 이점 분석(§16) · 추가 방법론 제안(§17) 추가 | Cline |

---

> 본 문서는 배치 결정의 **판정 근거**를 보존하기 위한 기록이다.
> 결정이 뒤집히면 이 문서도 함께 갱신한다(역사 보존 아님 — 현행 판정의 SSOT).
>
## 11. Preview Tree — Phase 3 (네이밍만, 폴더 변경 없음)

> **✅ Phase 3 완료 (2026-10-02)** — `rename_plan.md` Phase 2~7 전체 완료. 아래 트리가 현재 실측 상태와 일치함.
> 87개 모듈 전수 확인 완료. 신규 실패 0건 (`19 failed, 937 passed, 8 skipped` 기준선 유지).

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

## 14. Phase 4 — 원자화 슬라이스 Task 체크박스 목록

> **전제 조건**: Phase 3 완료 ✅ (`rename_plan.md` Phase 2~7 전체 완료 확인)
> **기준선**: `19 failed, 937 passed, 8 skipped` (신규 실패 0건 유지 필수)
> **원칙**: 1 Task = 1 코드 커밋 + 1 문서 커밋. `uv run python -m compileall chzzktube` exit 0 검증 필수.

### 14.1 Phase 4-A — `infra/ytdlp/` 서브패키지 신설 (yt-dlp 4종 이관)

> `sync_mirrors.py` 치환 규칙 3번(`ytdlp_<leaf>.md`)이 Task 4-A-4 이후 자동 적용됨.

- [ ] **Task 4-A-0** | 준비: 현재 기준선 재확인
  ```powershell
  uv run python -m compileall -q chzzktube main.py scripts/
  uv run pytest tests/ -q --tb=no -q 2>&1 | tail -3
  ```
  기준선: `19 failed, 937 passed, 8 skipped` 일치 확인 후 진행.

- [ ] **Task 4-A-1** | `infra/ytdlp/__init__.py` 생성 + `infra/ytdlp/runner_service.py` 이관
  - `mkdir chzzktube/infra/ytdlp/` + `__init__.py` 생성
  - `git mv chzzktube/infra/yt_dlp_runner_service.py chzzktube/infra/ytdlp/runner_service.py`
  - 참조 갱신: `from chzzktube.infra.yt_dlp_runner_service` → `from chzzktube.infra.ytdlp.runner_service`
  - `compileall` → pytest 기준선 검증
  - 코드 커밋: `refactor(infra): move yt_dlp_runner_service → infra/ytdlp/runner_service (Task 4-A-1)`
  - 문서 커밋: `docs(tasks): Task 4-A-1 완료 상태 반영`

- [ ] **Task 4-A-2** | `infra/ytdlp/binary.py` 이관
  - `git mv chzzktube/infra/yt_dlp_binary.py chzzktube/infra/ytdlp/binary.py`
  - 참조 갱신: `from chzzktube.infra.yt_dlp_binary` → `from chzzktube.infra.ytdlp.binary`
  - `compileall` → pytest 기준선 검증
  - 코드 커밋: `refactor(infra): move yt_dlp_binary → infra/ytdlp/binary (Task 4-A-2)`
  - 문서 커밋: `docs(tasks): Task 4-A-2 완료 상태 반영`

- [ ] **Task 4-A-3** | `infra/ytdlp/logger_bridge.py` 이관
  - `git mv chzzktube/infra/yt_dlp_logger_bridge.py chzzktube/infra/ytdlp/logger_bridge.py`
  - 참조 갱신: `from chzzktube.infra.yt_dlp_logger_bridge` → `from chzzktube.infra.ytdlp.logger_bridge`
  - `compileall` → pytest 기준선 검증
  - 코드 커밋: `refactor(infra): move yt_dlp_logger_bridge → infra/ytdlp/logger_bridge (Task 4-A-3)`
  - 문서 커밋: `docs(tasks): Task 4-A-3 완료 상태 반영`

- [ ] **Task 4-A-4** | `infra/ytdlp/inprocess.py` 이관 + `__init__.py` re-export 확정
  - `git mv chzzktube/infra/ytdlp_inprocess.py chzzktube/infra/ytdlp/inprocess.py`
  - `inprocess.py` 상단에 "서드파티 `yt_dlp` 패키지 로더" 주석 명시 (§4.2 설계 요구사항)
  - 참조 갱신: `from chzzktube.infra.ytdlp_inprocess` → `from chzzktube.infra.ytdlp.inprocess`
  - `infra/ytdlp/__init__.py` re-export 정책 결정:
    - 옵션 A (권고): 빈 `__init__.py` 유지 — 하위 모듈 직접 import 강제, 외부 API 변경 최소화
    - 옵션 B: 핵심 클래스/함수 re-export — 외부 호출 경로 단축
  - `scripts/sync_mirrors.py` `ytdlp_` prefix 규칙 검증 (`--check`)
  - `compileall` → pytest 기준선 검증
  - 코드 커밋: `refactor(infra): move ytdlp_inprocess → infra/ytdlp/inprocess (Task 4-A-4)`
  - 문서 커밋: `docs(tasks): Task 4-A-4 완료 및 infra/ytdlp/ 서브패키지 완성 상태 반영`

### 14.2 Phase 4-B — `core/watchdog.py` → `infra/watchdog.py` 이관 (I10)

> ⚠️ **위험도 높음**: `core/watchdog.py`를 import하는 상위 계층 파일 수 실측 후 진행.
> `git grep -rn "from chzzktube.core.watchdog\|from chzzktube.core import.*watchdog"` 먼저 실행.

- [ ] **Task 4-B-1** | `core/watchdog.py` → `infra/watchdog.py` 이관 + 참조 갱신
  - `git mv chzzktube/core/watchdog.py chzzktube/infra/watchdog.py`
  - 참조 갱신: `from chzzktube.core.watchdog` → `from chzzktube.infra.watchdog`
  - `core/__init__.py` 에서 watchdog 관련 노출 항목 제거
  - 계층 역참조 검증 (V1): `git grep -n 'from chzzktube\.infra' -- chzzktube/core/` → 0건
  - `compileall` → pytest 기준선 검증
  - 코드 커밋: `refactor(core→infra): move watchdog to infra layer (Task 4-B-1, I10)`
  - 문서 커밋: `docs(tasks): Task 4-B-1 완료 상태 반영`

### 14.3 Phase 4-C — `core/diagnostics/` 서브패키지 신설 (log 5종 이관)

> ⚠️ **가장 위험도 높음**: log 5종의 현재 import 경로를 사용하는 파일 전수 파악 필수.
> `git grep -rn "from chzzktube.core.log_" chzzktube/` 먼저 실행.
> `log_handler.py` → `error_log_handler.py` 리네임이 이 Phase에 포함됨 (§3.1).

- [ ] **Task 4-C-0** | import 참조 지도 작성 (사전 조사)
  ```powershell
  git grep -rn "from chzzktube.core import\|from chzzktube.core.log_\|from chzzktube.core.raw_log" chzzktube/ tests/
  ```
  변경 대상 파일 목록 확인 후 Task 4-C-1 진행.

- [ ] **Task 4-C-1** | `core/diagnostics/__init__.py` 생성 + `log_event.py` 이관
  - `mkdir chzzktube/core/diagnostics/` + `__init__.py` 생성
  - `git mv chzzktube/core/log_event.py chzzktube/core/diagnostics/log_event.py`
  - 참조 갱신: `from chzzktube.core.log_event` → `from chzzktube.core.diagnostics.log_event`
  - `compileall` → pytest 기준선 검증
  - 코드 커밋: `refactor(core): move log_event → core/diagnostics/log_event (Task 4-C-1)`
  - 문서 커밋: `docs(tasks): Task 4-C-1 완료 상태 반영`

- [ ] **Task 4-C-2** | `core/log_history.py` 이관
  - `git mv chzzktube/core/log_history.py chzzktube/core/diagnostics/log_history.py`
  - 참조 갱신: `from chzzktube.core.log_history` → `from chzzktube.core.diagnostics.log_history`
  - `compileall` → pytest 기준선 검증
  - 코드 커밋: `refactor(core): move log_history → core/diagnostics/log_history (Task 4-C-2)`
  - 문서 커밋: `docs(tasks): Task 4-C-2 완료 상태 반영`

- [ ] **Task 4-C-3** | `core/raw_log_handler.py` 이관
  - `git mv chzzktube/core/raw_log_handler.py chzzktube/core/diagnostics/raw_log_handler.py`
  - 참조 갱신: `from chzzktube.core.raw_log_handler` → `from chzzktube.core.diagnostics.raw_log_handler`
  - `compileall` → pytest 기준선 검증
  - 코드 커밋: `refactor(core): move raw_log_handler → core/diagnostics/raw_log_handler (Task 4-C-3)`
  - 문서 커밋: `docs(tasks): Task 4-C-3 완료 상태 반영`

- [ ] **Task 4-C-4** | `core/log_handler.py` → `core/diagnostics/error_log_handler.py` (이관 + 리네임 동시)
  - `git mv chzzktube/core/log_handler.py chzzktube/core/diagnostics/error_log_handler.py`
  - 참조 갱신: `from chzzktube.core.log_handler` → `from chzzktube.core.diagnostics.error_log_handler`
  - `compileall` → pytest 기준선 검증
  - 코드 커밋: `refactor(core): move log_handler → diagnostics/error_log_handler (Task 4-C-4)`
  - 문서 커밋: `docs(tasks): Task 4-C-4 완료 상태 반영`

- [ ] **Task 4-C-5** | `core/log_emitter_service.py` 이관 + `diagnostics/__init__.py` re-export 확정
  - `git mv chzzktube/core/log_emitter_service.py chzzktube/core/diagnostics/log_emitter_service.py`
  - 참조 갱신: `from chzzktube.core.log_emitter_service` → `from chzzktube.core.diagnostics.log_emitter_service`
  - `core/diagnostics/__init__.py` re-export 정책 적용 (리드 결정 대기)
  - `compileall` → pytest 기준선 검증
  - 코드 커밋: `refactor(core): move log_emitter_service → diagnostics (Task 4-C-5)`
  - 문서 커밋: `docs(tasks): Task 4-C-5 완료 및 core/diagnostics/ 서브패키지 완성 상태 반영`

### 14.4 Phase 4-D — `pipeline/target_downloader/_utils.py` 분할 (H3)

> **분할 설계**: `_utils.py` 7개 책임 → `error.py`(P-1) + `naming.py`(P-2) + `options.py` 편입(P-3). 상세는 §7 참조.

- [ ] **Task 4-D-1** | `target_downloader/error.py` 신설 + `_utils.py` 책임 ①~⑤ 이관
  - `error.py` 파일 신설 (에러 마커 SSOT + `_is_retryable_bot_error()` + `_FormatQualityLoss` + `_emit_error_log()` + `_WATCHDOG_HEARTBEAT_INTERVAL`)
  - `_utils.py` 에서 위 심볼 제거
  - `chzzk.py`, `youtube_live.py`, `youtube_vod.py`, `container.py` 등 내부 참조 갱신
  - `compileall` → pytest 기준선 검증
  - 코드 커밋: `refactor(pipeline): split _utils → error.py (Task 4-D-1, P-1)`
  - 문서 커밋: `docs(tasks): Task 4-D-1 완료 상태 반영`

- [ ] **Task 4-D-2** | `target_downloader/naming.py` 신설 + `_utils.py` 책임 ⑤⑥ 이관 → `_utils.py` 폐기
  - `naming.py` 파일 신설 (`_chzzk_filename()` + `_extract_yt_id()`)
  - `options.py` 에 `_has_configured_cookies()` 편입 (P-3)
  - `_utils.py` 삭제 (`git rm`)
  - 내부 참조 갱신
  - `compileall` → pytest 기준선 검증
  - 코드 커밋: `refactor(pipeline): split _utils → naming.py, expand options.py, remove _utils (Task 4-D-2, P-2/P-3)`
  - 문서 커밋: `docs(tasks): Task 4-D-2 완료 및 _utils.py 폐기 상태 반영`

### 14.5 Phase 4 완료 체크포인트

- [ ] **Task 4-FIN** | Phase 4 전체 완료 검증
  ```powershell
  # V1 — 계층 역참조 (0건이어야 함)
  git grep -n 'from chzzktube\.infra' -- chzzktube/core/
  git grep -n 'from chzzktube\.ui'    -- chzzktube/infra/ chzzktube/pipeline/ chzzktube/workers/

  # V3 — stdlib 섀도잉 (0건이어야 함)
  Get-ChildItem -Recurse -Filter *.py -Path chzzktube |
    Where-Object { $_.BaseName -in @('logging','platform','config','types','token','email','test','signal') }

  # V4 — 접미사 잔존 (0건이어야 함)
  Get-ChildItem -Recurse -Filter *_model.py -Path chzzktube
  Get-ChildItem -Recurse -Filter *_util.py  -Path chzzktube

  # V5 — ytdlp 서브패키지 일관성 (4종이 같은 부모)
  Get-ChildItem chzzktube/infra/ytdlp -Filter *.py

  # 최종 컴파일 + 테스트
  uv run python -m compileall -q chzzktube main.py scripts/
  uv run pytest tests/ -q --tb=no 2>&1 | tail -3
  uv run python scripts/sync_mirrors.py --check
  ```
  모든 검증 통과 후 문서 커밋: `docs(tasks): Phase 4 전체 완료 상태 반영`

---

## 15. 플랜 정합성 · 결함 분석

### 15.1 내부 모순 및 미반영 사항

| # | 항목 | 내용 | 위험도 |
| --- | --- | --- | --- |
| M1 | `log_handler.py` → `error_log_handler.py` 리네임 누락 | §3.1 표에서 리네임 결정이 있으나 §9 Phase 경계표·§13.3 변경 유형 집계에 **별도 Task로 미기재**. Task 4-C-4에서 이관과 동시에 수행하도록 통합함. | 중 |
| M2 | §8 V5 검증 명령이 구 경로 사용 | `Get-ChildItem chzzktube/infra/yt_dlp` — 실제 확정 경로는 `ytdlp` (언더스코어 없음). CI 스텝 추가 시 수정 필요. | 중 |
| M3 | `core/` → `infra/` 역참조 5건이 계층 위반이지만 CI V1 체크에서 의도적 제외 | `client_opts.py`, `config.py`, `cookies.py`, `raw_log_handler.py`, `tool_log.py`가 lazy import로 `infra` 사용. Phase 4 후 진단 시 혼동 가능. 문서화만 되고 해소 계획 없음. | 높음 |
| M4 | Phase 4 실행 순서 미정 | A~D 중 A(ytdlp) 먼저, B(watchdog) 단독, C(diagnostics) 세분화, D(분할) 마지막 순서가 암묵적이나 **문서에 명시 없음**. (§14에서 A→B→C→D 순으로 확정) | 낮음 |
| M5 | `sync_mirrors.py` — Phase 4 이관 후 `ytdlp_` prefix 규칙은 구현됐으나 `diagnostics_` prefix 규칙 없음 | `core/diagnostics/log_event.py` 는 `diagnostics_log_event.md` 가 돼야 하는데 기존 규칙에 명세 없음. Task 4-A-4 완료 후 추가 필요. | 중 |

### 15.2 전제 조건 누락 / Circular Import 위험

| 구간 | 위험 내용 | 권고 대응 |
| --- | --- | --- |
| `core/diagnostics/` 신설 시 | `raw_log_handler.py`가 현재 `from chzzktube.infra.*`를 lazy import함. 이동 후 `core/diagnostics/raw_log_handler.py`도 동일 패턴 유지해야 함. 실수 시 `core → infra` 역참조가 정적 import로 고착될 위험. | 이관 직후 V1 검증 필수 실행 |
| `infra/watchdog.py` 이관 시 | `watchdog.py`가 `core/` 모듈을 import한다면 이관 후 정상 방향. 반대로 `control/`·`workers/`가 이미 `core/watchdog` 경로를 하드코딩 중일 경우 누락 시 `ImportError`. | 사전 조사(Task 4-B-1) 필수 |
| `diagnostics/__init__.py` re-export 정책 | 빈 `__init__.py`는 외부 참조를 강제로 3단 경로(`core.diagnostics.log_event`)로 변경시킴. 단기 마찰 크지만 장기 유지보수 ↑. re-export 시 경로 안정화되지만 `__init__.py` 관리 부담. | **리드 결정 대기** — 착수 전 결정 필요 |

### 15.3 실행 위험 매트릭스

| Task | 변경 대상 수 | 예상 테스트 영향 | 롤백 난이도 |
| --- | --- | --- | --- |
| 4-A (ytdlp 4종) | ~10~15개 참조 파일 | 낮음 (infra 내부 cohesion) | 쉬움 (git revert) |
| 4-B (watchdog 이관) | ~5~10개 참조 파일 | 중간 | 보통 |
| 4-C (diagnostics 5종) | **50+ 참조 가능** (log 모듈 사용 범위 넓음) | **높음** | 어려움 — 단계별 실행 필수 |
| 4-D (_utils 분할) | ~5개 내부 파일 | 낮음 (내부 패키지) | 쉬움 |

---

## 16. 완료 시 달성 가능한 이점 분석

### 16.1 아키텍처적 우아함

| 항목 | 현재 상태 | Phase 4 완료 후 |
| --- | --- | --- |
| **계층 단순성** | `core/`에 진단 로직 5개가 혼재하여 "순수 도메인 + 로깅 인프라"가 뒤섞임 | `diagnostics/` 분리로 `core/` = 순수 도메인 데이터·클라이언트 13개로 응집 |
| **yt-dlp 경계** | `infra/` 루트에 4개 파일이 평면 배치 — yt-dlp와 무관한 `archiver.py`·`cleaner.py`와 동급으로 노출 | `ytdlp/` 서브패키지 경계로 "yt-dlp 관련 변경은 이 폴더에만" 로컬라이즈 |
| **계층 계약** | `core/watchdog.py`는 이름과 달리 실행 제어 메커니즘이라 계층 위반 표지 | `infra/watchdog.py`로 계층 계약 서술적으로 명확해짐 |
| **`_utils.py` 안티패턴 해소** | 7개 책임이 단일 파일 — 변경 시 diff 파악 어려움 | `error.py`·`naming.py`·`options.py` 3분할로 변경 이유가 파일명에서 명시됨 |

### 16.2 실무 가독성 · 유지보수성

| 항목 | 효과 |
| --- | --- |
| **onboarding 속도** | 신규 기여자가 `core/` 목록을 볼 때 "로그 관련은 `diagnostics/`에 있다"는 멘탈 맵이 즉시 형성됨 |
| **변경 충돌 감소** | 로깅 변경·yt-dlp 업그레이드·다운로드 오류 처리가 서로 다른 폴더에 격리되어 PR 충돌 면적 감소 |
| **테스트 파일 정렬** | Phase 4 완료 후 `tests/test_diagnostics_*.py` 등 테스트 파일명 컨벤션 정렬 가능 |
| **IDE 탐색** | PyCharm/VSCode에서 `core/`를 열 때 13개 파일이 보이며 "diagnostics" 토글로 5개 분리 — 인지 부하 감소 |

---

## 17. 추가 방법론 · Task 제안 (플랜 미포함)

> 아래 항목들은 현재 플랜에 포함되지 않았으나 아키텍처적 우아함·실무 품질 달성을 위해 권고하는 추가 작업이다.
> 리드 승인 후 Phase 5 또는 별도 플랜으로 편입을 고려한다.

### 17.1 `__init__.py` Re-export 정책 ADR (즉시 결정 필요)

**문제**: `core/diagnostics/`·`infra/ytdlp/` 신설 후 외부에서 어떤 경로로 import할지 정책이 없음.

**옵션 비교**:
| 정책 | 외부 import 경로 | 장단점 |
| --- | --- | --- |
| A. 빈 `__init__.py` | `from chzzktube.core.diagnostics.log_event import LogEvent` | 경로 명확, 변경 시 전파 범위 즉시 파악 가능. 단: 경로 길어짐 |
| B. 선택적 re-export | `from chzzktube.core.diagnostics import LogEvent` | 짧은 경로, 단: `__init__.py`가 진실의 단일 소스가 되어 관리 필요 |

> **권고**: **옵션 A** — 이 코드베이스에서 이미 `from chzzktube.infra.provisioning.installer import ...` 패턴이 사용되고 있어 선례가 있음. 일관성 유지.

### 17.2 `core/` ↔ `infra/` Lazy Import 구조화 (`TYPE_CHECKING` 가드)

**문제**: `client_opts.py`, `config.py`, `cookies.py`, `raw_log_handler.py`, `tool_log.py` 5개 파일이 `infra/`를 런타임에 import (계층 역참조). 현재 CI에서 의도적으로 제외 중.

**제안**:
```python
# 현재 (런타임 역참조)
from chzzktube.infra.paths import get_app_dir

# 개선안: TYPE_CHECKING 가드 + 런타임 lazy import 분리
from __future__ import annotations
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from chzzktube.infra.paths import AppDir
```

**효과**: CI V1 검증을 역참조 0건으로 달성 가능. 장기적으로 계층 계약이 타입 시스템에서 강제됨.

### 17.3 `tests/` 폴더 구조 정렬 (Phase 4 완료 후 실행)

**문제**: 테스트 파일명이 Phase 3 이전 구명칭을 참조하는 케이스 존재.

```
tests/test_dl_platform.py   ← 분할된 모듈(site_detector.py, content_type.py) 테스트가 여전히 구명칭 파일에 존재
```

**제안**:
- Phase 4 완료 후 `tests/` 파일명 컨벤션 감사 실행
- `test_dl_platform.py` → `test_site_detector.py` + `test_content_type.py` 분리 고려
- `test_diagnostics_*.py` 신설 (이관된 log 모듈 테스트 정렬)

### 17.4 모듈 크기 상한선 컨벤션 (ADR 문서화)

**현재 문제**:
| 모듈 | LOC | 상태 |
| --- | --- | --- |
| `ui/main_window.py` | ~2,100 | ⚠️ 분리 검토 필요 |
| `ui/dialogs.py` | ~1,321 | Phase 5 분리 예정 |
| `control/controller.py` | 대형 가능 | 실측 필요 |

**제안**: ADR로 "단일 모듈 LOC 상한선 = 600~800줄" 규칙을 문서화. CI에서 경고 스텝 추가:
```powershell
Get-ChildItem -Recurse -Filter *.py -Path chzzktube |
  ForEach-Object { @{ File=$_.Name; LOC=(Get-Content $_.FullName).Count } } |
  Where-Object { $_.LOC -gt 800 } |
  ForEach-Object { Write-Warning "LARGE FILE: $($_.File) ($($_.LOC) LOC)" }
```

### 17.5 `sync_mirrors.py` — `core/diagnostics/` prefix 규칙 추가 (Phase 4-C 완료 후 필수)

**문제**: §13.4에 `ytdlp_`·`workers_` prefix 규칙만 있고, `diagnostics_` prefix 규칙이 없음.

**추가 규칙** (Phase 4-C 완료 후 Task로 실행):
```text
4) chzzktube.core.diagnostics.<leaf>  →  diagnostics_<leaf>.md   (신규)
   예) core/diagnostics/log_event.py  → diagnostics_log_event.md
       core/diagnostics/log_history.py → diagnostics_log_history.md
```

### 17.6 `docs/architecture.md` 전면 갱신

현재 `docs/architecture.md`(또는 `HANDOVER.md`)의 패키지 계층도가 Phase 4 완료 후 구조를 반영하지 못하게 됨.

**제안**:
- Phase 4 완료 직후 `docs/HANDOVER.md` 계층도·Mermaid 다이어그램 갱신
- `docs/event_bus_map.md` 모듈 경로 갱신 (diagnostics 경로 반영)
- CI에서 `sync_mirrors.py --check` 외에 문서 staleness 검사 스텝 추가 고려

### 17.7 계층 의존 규칙 자동 검증 확장 (CI 강화)

**현재**: `.github/workflows/test.yml` Task 7-1에서 파일명 컨벤션만 검사.

**제안**: 계층 역참조도 CI에서 자동 검증:
```yaml
- name: 계층 역참조 검증 (V1/V2)
  shell: bash
  run: |
    # core → infra 역참조 (0건 필수)
    COUNT=$(git grep -n 'from chzzktube\.infra' -- chzzktube/core/ | wc -l)
    if [ "$COUNT" -ne 0 ]; then
      echo "ERROR: core/ → infra/ 역참조 $COUNT 건 발견"
      git grep -n 'from chzzktube\.infra' -- chzzktube/core/
      exit 1
    fi
```

> ⚠️ 현재 5건의 의도적 역참조가 CI를 통과하므로, 먼저 §17.2의 TYPE_CHECKING 가드 패턴으로 5건을 해소한 후 CI 체크를 추가해야 함.

---
