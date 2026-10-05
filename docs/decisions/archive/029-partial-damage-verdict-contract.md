# ADR-029: 부분 결손 판정 계약 (Partial Damage Contract)

- **상태**: 채택
- **일자**: 2026-10-05 (정식 문서화 2026-10-06, Task 12)
- **정본 코드**: `minint/infra/provisioning/verdict.py` `[ADR-029]` docstring

## 결정

`HealthReport`는 `MISSING`/`CORRUPTED`/`HEALTHY` 외에, 구성원 결손을
`CORRUPTED`의 `reason`으로 **동일 분류**한다(신규 enum 없음).
결손 표식은 `reason`에 `missing_members()` 결과를 실어 보존한다.

## 이유

새로운 enum 값(`INCOMPLETE`)을 늘리지 않고 기존 계약을 재사용한다.
`State.DAMAGE`와 `Gate.BLOCK`이 이미 결손을 표현하므로, 감사기 수준에서
같은 사실을 또 다른 enum으로 표현하면 세 번째 표현이 생긴다.

## 근거

- ADR-013(단일 표현)
- 결함 보고서 §4 결함 A
