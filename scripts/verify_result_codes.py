"""heal 6단계 문자열 구조화 검증 (ADR-020) — code/healable 계약."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from chzzktube.infra.pot_server_service import Result, _HEALABLE_CODES  # noqa: E402

fails = []

print("=== 1. healable 판정 — heal 해도 되는 코드만 ===")
CASES = [
    ("NODE_MISSING", True), ("NPM_MISSING", True), ("SOURCE_MISSING", True),
    ("ARTIFACT_MISSING", True), ("EXEC_BROKEN", True),
    # heal하면 안 되는 것
    ("TSC_FAILED", False),      # 소스 결함 — heal해도 동일 실패
    ("NPM_FAILED", False),      # 환경(네트워크/레지스트리)
    ("TIMEOUT", False),         # 무응답
    ("OK", False),
    ("UNKNOWN_CODE", False),    # 미등록 코드는 보수적으로 heal 안 함
]
for code, want in CASES:
    r = Result(success=False, code=code, error="x")
    ok = r.healable == want
    print(f"  {'OK ' if ok else '!! '}{code:18s} healable={r.healable!s:5s} (기대 {want})")
    if not ok:
        fails.append(f"healable 판정 오류: {code}")

print()
print("=== 2. healable은 error 문자열과 무관 (ADR-013 계약) ===")
# 같은 메시지에 다른 code → 다른 판정. 문자열이 판정에 영향 없음.
a = Result(success=False, code="NODE_MISSING", error="tsc failed (exit code 3)")
b = Result(success=False, code="TSC_FAILED", error="tsc failed (exit code 3)")
print(f"  code=NODE_MISSING → {a.healable}  (재수급 가능)")
print(f"  code=TSC_FAILED   → {b.healable}  (재수급 불가)")
if a.healable == b.healable:
    fails.append("동일 error 문자열에 code만 다른데 healable이 같다")

print()
print("=== 3. 후위 호환 — code 없이 만들어도 예외 안 남 ===")
old = Result(success=False, error="legacy 문자열")
print(f"  Result(success=False, error='…') → healable={old.healable}")
if old.healable is not False:
    fails.append("code 없는 구 호출이 heal을 유발했다")

print()
print("=== 4. cause 전파 보존 ===")
cause = OSError(8, "Exec format error")
r = Result(success=False, code="EXEC_BROKEN", error="x", cause=cause)
ok = r.cause is cause and r.healable
print(f"  cause 보존={r.cause is cause}  healable={r.healable}")
if not ok:
    fails.append("cause가 보존되지 않았거나 healable 아님")

print()
if fails:
    print("실패:")
    for f in fails:
        print(f"  - {f}")
    sys.exit(1)
print(f"healable 코드 {sorted(_HEALABLE_CODES)} — 검증 통과")
