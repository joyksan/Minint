# ADR-018: 게이트 판정은 enum이다 (표기가 판정식이 되지 않게)

## Status
Accepted (✅ 구현 완료 — Gate enum + 회귀 테스트, 2026-09-30)

## Date
2026-09-30

## Context

사용자가 ADR-017 배선을 검토하며 물었다:

> 혹시 배선을 이벤트로 드리븐으로 안하고 문자열 판정으로 한건 아니지?

**맞았다.** 배선 자체는 이벤트로 드리븐이었다. `update_worker`가 status
문자열이 아니라 verdict 플래그로 분기하고, `emit_component(..., blocking=,
rebuild=)`로 이벤트를 발행하고, `log_mirror`가 verdict 딕셔너리로 버퍼까지
전달한다.

**문제는 내가 그 verdict를 enum이 아니라 문자열 리터럴로 만들었다는 점이다.**

```
verdict.py            State.UPDATE   (enum)
updater               "ok" / "block" (문자열)  ← ADR-017 배선이 만든 회귀
update_worker         v == "block"   (문자열 비교)
```

판정값이 세 곳에 흩어졌다. 이것은 [ADR-013](ADR-013-download-verdict-by-code-not-string.md)
§12-48("출력된 로그로 판정식 세우기 금지")의 위반 — **표기가 판정식이 되는 것**이다.
더 나쁜 건 `"update available"` 같은 **문자열에 상태를 인코딩**한 노트였다.
`if "update" in msg` 같은 판정이 생길 자리를 남겼다.

## Decision

1. **`Gate` enum을 판정 SSOT에 둔다** (`provisioning/verdict.py`).
2. **`gate`는 저장하지 않고 `state`에서 계산한다.** 둘을 따로 저장하면
   `READY인데 BLOCK` 같은 어긋난 상태가 만들어진다. 파생값이어야 단일 출처가
   유지된다.
3. **문자열 변환은 Qt 경계에서만** 한다. `LogEvent`가 Qt를 넘어야 하므로
   그곳은 직렬화가 불가피하다. 그 한 곳을 제외하고 문자열은 판정에 없다.

## 판정 매핑

| State | Gate | 이유 |
|---|---|---|
| READY | `Gate.OK` | 준비 완료 |
| UPDATE | `Gate.OK` | **구버전이어도 실행된다** |
| FIRST_RUN | `Gate.REBUILD` | "곧 수급한다"는 준비가 아니다 |
| DAMAGE | `Gate.BLOCK` | 결손 |

**FIRST_RUN이 REBUILD인 이유**: OK로 보내면 "빌드가 없는데 환경이 준비됐다"는
거짓말이 된다. ADR-013이 실제로 겪은 문제다.

**UPDATE가 OK인 이유**: 구버전이어도 **쓸 수 있다.** BLOCK로 내리면 사용자가
수백 MB의 불필요한 재수급을 겪는다. 그래서 `usable`과 `is_outdated`를
**별개 신호**로 분리했다 — 실행 가능성과 갱신 필요성은 다른 사실이다.

## 실측으로 잡은 사고 두 건

### ① pytest는 전부 통과했는데 앱이 죽었다

Gate enum을 도입하고 `update_worker`를 고쳤지만 **bgutil·pot 항목이 문자열
리터럴을 그대로 반환**하고 있었다. `uv run main.py`가 즉시 죽었다:

```
File "chzzktube/workers/update_worker.py", line 193
  "pot active" if gate is Gate.OK else f"pot {gate.value}"
AttributeError: 'str' object has no attribute 'value'
```

**테스트가 이 경로를 돌리지 않았다.** 그래서 테스트는 "모든 게이트가 enum"
이라는 불변식을 자체적으로 지킬 수 없다.

### ② 그래서 회귀 테스트로 불변식을 지킨다

`TestGateIsNeverAString`가 **타입**을 검증한다(반환값 계약이 아니라):

```python
offenders = [... if not isinstance(gate, Gate)]
```

추가된 항목이 문자열을 넣으면 즉시 걸린다. companion 테스트로
"pot·bgutil이 실제 판정에 포함되는지"도 지킨다 — 없으면 테스트가 빈 구멍이다.

## Alternatives Considered

### 대안 A: 문자열을 유지하되 상수로 모은다
- **거부**: 표기가 여전히 판정식이다. `gate == Gate.BLOCK` 대신
  `gate == GATE_BLOCK`이고, 오타가 런타임에야 드러난다. enum의 이점을 잃는다.

### 대안 B: `Gate`를 dataclass로 만든다
- **거부**: enum이 충분하다. 값이 3개로 고정이고 상태 combination이 없다.

### 대안 C: 이벤트 객체로 바꾼다 (Qt Signal에 Verdict 실기)
- **기각**: `LogEvent`는 이미 `blocking`/`rebuild`/`degraded` boolean 플래그를
  갖고 있다. Verdict를 통째로 싣는 것은 **같은 사실을 두 경로로** 흐르게
  한다. enum → boolean 변환이 경계의 유일한 책임이어야 한다.

## Consequences

**좋음**
- 판정값이 `verdict.py` 한 곳에 있다
- 표기가 판정식이 될 수 없다 (타입이 강제)
- UPDATE 정보가 경계에서 안 사라진다 (`is_outdated`)

**주의 — 아직 enum이 아닌 판정 (범위 밖)**
`pot_server.probe_server()`와 `pot_manager`의 `state == "ok"`는 **POT 서버
readiness** 판정으로 Gate와 다른 판정이다. 같은 프로젝트 안의 또 다른
문자열 판정이지만 이번 범위 밖이다. 별도 ADR 대상.

## Related
- ADR-017: 4상태 판정 SSOT (`Verdict`/`State` 정의)
- ADR-013: §12-48 판정식 금지 — 이번 ADR이 그것을 되돌리는 작업
- ADR-016: in-process 전환 (이 배선의 대상이 생긴 이유)