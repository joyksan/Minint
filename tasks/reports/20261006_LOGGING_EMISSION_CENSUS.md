# 로그 발행 전수조사 — 단일 발행·이원 투영 SSOT 실측 (2026-10-06)

> **기준 문서**: [`docs/guides/LOGGING_POLICY.md`](../../docs/guides/LOGGING_POLICY.md) §1 단일 발행-이원 투영 · §5.2 9대 철칙
> **기준 코드**: `minint/core/diagnostics/raw_log_handler.py` (단일 버스 SSOT)
> **트리거**: 실사용 로그에서 `verification failed: integrity check failed (missing: …` 가 TUI에 잘못 표시됨 (사용자 실측, 00:37:20)
> **2026-10-07 개정**: §2.2 수치를 V2 전수표(`20261006_EMISSION_POINT_CENSUS_V2.md`, 호출부 리터럴 기준)로 정정, §2.7 신규 잣대(F12 자저 영문) 추가

---

## 0. 한 줄 결론

**Single Emit 파이프라인은 올바르게 만들어져 있고, 그것을 우회하는 발행자가 3개 피고 있다.**
`detail` 필드가 설계에 존재하고 F12 미러가 그것을 읽는데, **실제 발행자는 `detail`을 쓰지 않는다** (7건 중 6건은 지역변수).
결과: 같은 사실을 **2~3회, 서로 다른 문구로** 발행하고 그중 하나는 **틀린다**.

---

## 1. 정책이 요구하는 것 (SSOT 원문)

| 조항 | 원문 요구 |
| :-- | :-- |
| §1 | "모든 발행자는 오직 `raw_log.raw(LogEvent)` 1회만 호출한다" |
| §1 | "콘텐츠 정규식이나 문자열 판정 기반의 뷰 라우팅은 엄격히 금지한다" |
| §5.1 | `LogEvent.detail` — "F12/파일 전용 원문 트레이스/CLI출력/HTTP헤더 보관" |
| §5.2-3 | "`msg`는 TUI 4컬럼 폭 예산(55자 내외)… subprocess 전체 출력, stderr, traceback은 **반드시 `detail` 필드에 동봉**" |
| §5.2-7 | 에러 규격 `<간결 원인> → <진행/액션>`, "저수준 예외 원문은 TUI에서 배제하고 `detail` 필드로 격리" |
| §2.5 | "TUI에는 `msg` 요약만, F12/영구 로그에는 `detail` 원문을 보낸다" |

**핵심**: 이 정책은 "**한 사건을 두 채널로 투영**"하기 위해 설계됐다.
`msg` = TUI용 요약, `detail` = F12용 원문. **동일 사건의 두 표현**이지, 두 사건이 아니다.

---

## 2. 위반 유형 — 실측 계량

### 2.1 `detail` 필드가 사실상 미사용 (핵심 위반)

`detail=` 검색 결과 7건 중 **`LogEvent`에 실리는 건 1건뿐**:

| 파일:행 | 대상 | 판정 |
| :-- | :-- | :-- |
| `log_mirror.py:98` | `event.detail` 읽기 | ✅ 유일한 **소비자** (정상) |
| `fault_interceptor.py:40` | `detail=…` | ✅ LogEvent 발행 |
| `updater.py:344` | `detail = ", ".join(...)` | ❌ 지역변수 |
| `dep_fault_signal.py:351` | `detail = ffmpeg_probe()` | ❌ 지역변수 |
| `pot_server_service.py:252` | `detail = probe_server()` | ❌ 지역변수 |
| `pot_coordinator.py:405,426` | `_detail = probe_server()` | ❌ 지역변수 |

**`fault_interceptor.py` 하나만 정책대로 구현되어 있다.** 나머지는 `detail` 개념 없이 `log_f12_net()`에 원문을 문자열로 직접 흘린다.

### 2.2 발행자 수의 역전 — `to_tui=` 하드코딩 110건 vs `audit_only=True` 5건

| 메커니즘 | 건수 | 정책 방향 |
| :-- | :--: | :-- |
| `audit_only=True` (권장·자동 판정) | **5** | ✅ §1 |
| `to_tui=True/False` (수동 분기) | **110** | ❌ §1이 폐기한 방식 |

`log_f12_cli`/`log_f12_net` 내부도 `to_tui=False`를 **강제**한다.
→ 정책이 "발행자가 채널을 분기하지 않는다"고 금지한 행위가 **도구 내부에서 49건** 강제되고 있다.

> **[2026-10-07 정정 — V2 전수표 기준]** 호출부 리터럴 재집계: `True` 49 · `False` 41 · 동적식 11 ·
> 인자 없음(`None` 자동) 143 · 실제 발행 244행. 기존 "110건"은 구 grep 기준 과다 집계.
> `log_f12_*` 호출행은 인자가 없어 `None`에 집계되나 정의 내부 False 고정이므로 실질 F12 전용.
> 상세: `20261006_EMISSION_POINT_CENSUS_V2.md` (TUI/F12 출력 분리, 동일 출력 72행 상단).

### 2.3 실제 중복 발행 — 이번 로그가 증거

사용자 실측 1건의 사건이 **3회** 발행됨:

| # | 채널 | 문구 | 판정 |
| :--: | :-- | :-- | :-- |
| 1 | F12 | `executor  integrity check failed (missing: server/build/main.js)` | 원문 ✅ |
| 2 | F12 | `executor  verification failed for bgutil: integrity check failed (missing: …)` | **중복** ❌ |
| 3 | TUI | `executor  verification failed: integrity check failed (missing: …` | **중복 + 잘림 + 틀림** ❌ |

코드 근거:

- `executor.py:685` — `log_f12_net(f"verification failed for …: {v_res.error}")` ← 1번과 **같은 사실을 다시**
- `executor.py:668` — `log_f12_cli(...)` ← 실행 명령 + 결과
- `executor.py:676` — `self._emit("DEPS","FAIL", …)` ← TUI

### 2.4 원인이 조용히 바뀜 (원칙 4 위반 — 가장 심각)

TUI: `verification timeout`
F12: `integrity check failed (missing: server/build/main.js)`

**다른 원인을 말하고 있다.** 원인 추적의 마지막 hop이 끊긴다.

기전: `executor.py:678`이 `fallback=ErrorCode.VERIFICATION_TIMEOUT`을 강제.
`"integrity check failed (missing: …)"`에는 `_RULES` 키워드가 **하나도 없어** 전부 miss → fallback 반환.

→ `_RULES`에 `integrity` / `missing members` 규칙이 **없다**. 판정표가 현실을 모른다.

### 2.5 `_RULES` 표 자체의 결함

`error_log_handler.py` `_RULES` 배열:

| 결함 | 위치 | 내용 |
| :-- | :-- | :-- |
| **중복 항목** | 174줄, 204줄 | `VERIFICATION_TIMEOUT`이 **2번** 정의됨 |
| **주석-코드 불일치** | 169-173 / 199-203 | "NETWORK **뒤에** 둬야 한다"는 주석과 달리 실제로는 **앞에** 있음 |
| **자기모순 주석** | 169-176 | 같은 근거("테스트가 잡았다")로 두 규칙이 서로 반대 결론을 주장 |
| **판정 누락** | — | `integrity`, `missing members`, `corrupt`, `truncated` 없음 |

`_truncate_msg(55)`까지 겹치면 TUI에서 원문은 **절대 복원 불가**가 된다.

### 2.6 게이지가 `msg`에 문자열로 부착 (F12 오염)

```
[00:37:20] INFRA executor  0.1/0.1 MB · verification timeout → retry mirror (1/3)
```

`executor.py:467`:

```python
evt.msg = (f"{nm:>14} · {evt.msg}" …)
```

§3 원문: "**발행자는 수치를 `LogEvent` 필드로만 실어 보내고, 조립은 렌더러가 단일 지점에서 수행한다.**"
→ 발행자가 조립했다. 진행 하트비트인데 `is_progress`가 아니어서 F12에 남는다.

### 2.7 F12 자저 로그의 비영문 혼입 (2026-10-07 신규 잣대)

TUI 한글 금지는 §5.2-5에 있으나, **F12 전용 메시지에도 자저 한글이 있었다.**
F12는 엔지니어 감사 채널이라 원문(외부 CLI·예외·yt-dlp 메타)은 그대로 두되,
우리가 쓴 문구는 영문이어야 한다 — 한글 진단문은 `grep`·공유·추론을 깨뜨린다.

AST 전수(`minint/` 발행 호출 인자의 문자열 리터럴, f-string 포함) 결과 **2건** — 둘 다 F12 전용:

| 위치 | 호출 | 혼입 | 수정 |
| :--- | :--- | :--- | :--- |
| `infra/updater.py:640` | `log_f12_net` | `— 기준표 불일치` | `— spec mismatch` |
| `infra/ytdlp/binary.py:212` | `log_f12_cli` 출력 | `(판정 실패 — 미설치가 아님)` | `(verdict failed — not uninstalled)` |

회귀: `tests/test_log_english_only.py` — 발행 호출 리터럴의 한글을 AST로 전수 차단
(엠대시 등 구두점은 기존 문체라 제외, 외부 원문은 변수 경유라 스캔 대상 아님).

---

## 3. 판정 — 무엇이 단일 진실인가

| 사실 | SSOT | 현재 상태 |
| :-- | :-- | :-- |
| TUI 표시 여부 | `visibility_of()` (`log_emitter_service.py:428`) | ✅ 정상 |
| F12 저장 여부 | `not event.is_progress` (`raw_log_handler.py:361`) | ✅ 정상 |
| 원문 보관 | `LogEvent.detail` | ❌ **발행자가 안 씀** |
| TUI 요약 문구 | `summarize()` / `emit_error_standard()` | ❌ fallback 강제로 오분류 |
| 판정 분류 | `_RULES` | ❌ 중복·누락·주석 불일치 |

**파이프라인은 멀쩡하고, publishers가 SSOT를 우회하고 있다.** 버스를 고칠 게 아니라 발행자를 고쳐야 한다.

---

## 4. 치유 방향 (제안 — 미구현)

### 4.1 `detail`을 실제로 쓴다

`log_f12_net(msg, detail=원문)` 으로 확장하거나, 더 좋은 해는:
**`log_f12_net` 호출부를 없애고 `_emit` 1회로 통일** — `msg`는 요약, `detail`은 원문.

> 단발적 해법이 아니라 구조 해법. §1이 요구한 그 형태 그대로.

### 4.2 판정표를 사실 기준으로 고친다

- 중복 `VERIFICATION_TIMEOUT` 제거 (1곳만)
- 순서 역전 주석 정정 또는 코드 정정 — **둘 중 하나를 정확히 고른다**
- `integrity check failed` / `missing members` 규칙 추가
- fallback은 **"판정 불가"**로 남기고, 그 사실 자체를 TUI에 드러낸다

### 4.3 게이지는 필드로

`executor.py:467`의 `evt.msg` 문자열 부착 제거. `nm`을 필드로 실어 렌더러가 조립.

### 4.4 회귀 계약 (원칙 4)

- "한 사건은 `raw()` **1회**만 호출된다" — 발행자별 카운트 계약
- "TUI 문구는 `summarize()` 결과를 **변형하지 않고** 그대로 쓴다"
- "F12 원문에는 `detail`이 온전히 있다" — 55자 절단 없음

---

## 5. 이 조사가 답하는 질문

> "tui msg와 원문을 같이 보내야 하나?"

**예. 그리고 그게 이미 설계되어 있다.** `LogEvent.detail`이 그 필드이고, F12 미러가 이미 읽고 있다.
문제는 *보내는 방법*이 없어서 발행자가 `log_f12_net()`으로 우회했다는 것.
해결은 새 필드가 아니라 **기존 SSOT(`detail`)으로 발행자를 되돌리는 것**이다.

---

> **작성**: 2026-10-06 · 사용자 실측 로그(00:37:17~00:37:20) 기반
> **상태**: 조사 완료, 치유 미착수 — Task 18~21로 분할 제안
> **개정**: 2026-10-07 — §2.2 V2 수치 정정, §2.7 F12 영문 잣대 추가 (위반 2건 수정 + 회귀 테스트). Suite 1236 passed.
