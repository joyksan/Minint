"""드라이버 CASES 15건 — 전제 계약의 **실기동 검증**.

[왜 하는가]
드라이버는 15개 케이스마다 "이 증거 경로가 있으면 해당 컴포넌트가
온전하다고 보는가"라는 **암묵적 계약**을 가정한다. 그 계약이 실제로
성립하는지 pytest가 아니라 **실기동**으로 확인한다.

[여기서 검증하는 것]
1. 증거 경로가 실재하고 비어 있지 않은가 (0바이트/빈 폴더 아님)
2. 게이트(`verify_deps_integrity`)가 정상 상태에서 True인가
3. `component_intact`가 각 컴포넌트에 대해 True인가

[왜 0바이트를 특히 보는가]
`is_file()`/`exists()`는 0바이트를 True로 본다(ADR-020). 0바이트인
증거 경로가 있으면 그 케이스는 **아무것도 검증하지 못한다.**
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from chzzktube.infra.provisioning.manifest import component_intact  # noqa: E402
from chzzktube.infra.updater import verify_deps_integrity  # noqa: E402

import heal_matrix as hm  # noqa: E402

fails = []
zero = []

print("=== 1. 증거 경로 전수 — 15건 ===")
print(f"  {'케이스':20s} {'증거':24s} {'상태':10s} {'크기':>10s}  판정")
for name, (rel, witness) in hm.CASES.items():
    p = witness()
    if not p.exists():
        state, size = "없음", 0
        ok = False
    elif p.is_file():
        size = p.stat().st_size
        state = "빈 파일" if size == 0 else "파일"
        ok = size > 0
        if size == 0:
            zero.append(name)
    else:
        n = sum(1 for f in p.rglob("*") if f.is_file())
        size = n
        state = "빈 폴더" if n == 0 else f"폴더({n})"
        ok = n > 0
        if n == 0:
            zero.append(name)
    print(f"  {name:20s} {p.name:24s} {state:10s} {size:>10}  "
          f"{'OK' if ok else '!! 검증 불가'}")
    if not ok:
        fails.append(f"{name}: 증거 경로가 비어 있어 검증 불가")

print()
print("=== 2. 게이트 정상 판정 ===")
ok, miss = verify_deps_integrity()
print(f"  {'OK ' if ok and not miss else '!! '}verify_deps_integrity={ok} missing={miss}")
if not ok:
    fails.append(f"정상 상태인데 게이트가 False: {miss}")

print()
print("=== 3. component_intact 전수 ===")
ROOTS = {
    "ffmpeg": hm.CASES["ffmpeg"][1](),
    "node": hm.CASES["node_bin"][1](),
    "ytdlp": hm.CASES["ytdlp_pkg"][1](),
    "bgutil": hm.CASES["bgutil"][1](),
}
for comp, root in ROOTS.items():
    r = component_intact(comp, root)
    print(f"  {'OK ' if r else '!! '}component_intact({comp})={r}")
    if not r:
        fails.append(f"component_intact({comp})=False")

print()
print("=== 4. 0바이트/빈 폴더 증거 ===")
if zero:
    print(f"  !! 검증 불가 {len(zero)}건: {zero}")
    print("     → 이 케이스는 삭제해도 신호가 안 난다(ADR-020 Known Gap)")
else:
    print("  OK 15건 모두 비어 있지 않음 — 전 케이스가 실제로 검증한다")

print()
if fails:
    print("실패:")
    for f in fails:
        print(f"  - {f}")
    sys.exit(1)
print("드라이버 전제 계약 검증 통과 — 15건 모두 실기동 가능")
