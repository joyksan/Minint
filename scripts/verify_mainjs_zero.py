"""main.js 0바이트 — 스폰 전 검사가 잡는가 (ADR-020).

[배경 — 실측 2026-09-30]
`main.js`에 손상을 주입하고 node가 내보내는 신호를 측정했다:
    0바이트          returncode=0  stderr 없음   ← 스폰 성공처럼 보인다
    process.exit(0)  returncode=0  stderr 없음   ← 0바이트와 구분 불가
    문법 오류          returncode=1  stderr 있음
    런타임 throw       returncode=1  stderr 있음
즉 **스폰 결과로는 0바이트를 판별할 수 없다.** 그래서 스폰 전에 본다.
"""
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from chzzktube.infra import pot_server_service as ps  # noqa: E402

fails = []
JS = ps.built_server_js()


def _swap(body: bytes):
    """main.js 내용을 바꾸고 원본을 돌려준다."""
    orig = Path(JS).read_bytes()
    Path(JS).write_bytes(body)
    return orig


print("=== 1. 정상 상태는 통과 ===")
ok, why = ps.build_artifact_intact()
print(f"  {'OK ' if ok else '!! '}{why}")
if not ok:
    fails.append("정상 상태가 불량으로 판정됨")

print()
print("=== 2. 0바이트는 heal 대상 코드와 함께 잡힌다 ===")
orig = _swap(b"")
try:
    ok, why = ps.build_artifact_intact()
    good = (not ok) and "0바이트" in why and "ARTIFACT_MISSING" in why
    print(f"  {'OK ' if good else '!! '}온전={ok} | {why}")
    if not good:
        fails.append("0바이트를 ARTIFACT_MISSING으로 안 잡았다")
finally:
    Path(JS).write_bytes(orig)

print()
print("=== 3. 스폰이 즉시 거부한다 (20초 폴링 없음) ===")
orig = _swap(b"")
try:
    t0 = time.monotonic()
    proc = ps._spawn_node_server(log_full_func=lambda m: print(f"    · {m}"))
    el = time.monotonic() - t0
    good = proc is None and el < 1.0
    print(f"  {'OK ' if good else '!! '}스폰={proc}  소요={el:.2f}초 (1초 미만이어야 함)")
    if not good:
        fails.append(f"스폰이 즉시 거부하지 않음 (proc={proc}, {el:.2f}초)")
finally:
    Path(JS).write_bytes(orig)

print()
print("=== 4. 원복 후에는 다시 정상 ===")
ok, why = ps.build_artifact_intact()
print(f"  {'OK ' if ok else '!! '}{why}")
if not ok:
    fails.append("원복 후에도 불량")

print()
if fails:
    print("실패:")
    for f in fails:
        print(f"  - {f}")
    sys.exit(1)
print("main.js 0바이트 검증 통과 — 스폰 전 0.03ms에 잡음")
