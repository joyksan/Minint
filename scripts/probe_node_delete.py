"""node 바이너리 삭제 — 게이트가 잡는가 (L0 공백 확인).

[배경] `probe_partial_damage`가 "node 바이너리 삭제 → 정상으로 통과"를
보였다. `_deploy_root`가 대표 표식(`bin`)을 못 찾으면 **가장 가까운 조상**을
루트로 돌려주고, 거기서 `lib/node_modules/npm/package.json`을 찾아
"온전"으로 판정한다.
"""
import os
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from chzzktube.infra.provisioning.manifest import (  # noqa: E402
    _deploy_root,
    component_intact,
    missing_members,
)

fails = []


def build(tmp, *, node=True, npm=True):
    """node 배치 하나를 만든다. node=False 면 bin/ 없이 npm만 둔다."""
    d = Path(tmp) / "node"
    if node:
        (d / "bin").mkdir(parents=True, exist_ok=True)
        (d / "bin" / "node").write_bytes(b"\x7fELF" + b"\x00" * 100)
    if npm:
        p = d / "lib" / "node_modules" / "npm"
        p.mkdir(parents=True, exist_ok=True)
        (p / "package.json").write_text('{"name":"npm"}')
    return d / "bin" / "node" if node else d / "lib"


print("=== 1. 정상 배치 — 게이트가 온전하다고 본다 ===")
with tempfile.TemporaryDirectory() as t:
    exe = build(t)
    ok = component_intact("node", exe)
    print(f"  {'OK ' if ok else '!! '}component_intact={ok}  (기대 True)")
    if not ok:
        fails.append("정상 배치를 온전하다고 안 본다")

print()
print("=== 2. node 바이너리만 삭제 — 잡아야 한다 ===")
with tempfile.TemporaryDirectory() as t:
    exe = build(t)
    (Path(exe)).unlink()          # node 실행 파일만 지운다
    root = _deploy_root("node", exe)
    ok = component_intact("node", exe)
    miss = missing_members("node", exe)
    print(f"  _deploy_root → {root}")
    print(f"  {'OK ' if not ok else '!! '}component_intact={ok}  missing={miss}")
    if ok:
        fails.append("node 바이너리 삭제를 정상으로 통과시켰다 (L0 공백)")

print()
print("=== 3. 결론 ===")
if fails:
    print("  공백 확인 — heal 대상인데 게이트가 놓친다:")
    for f in fails:
        print(f"    - {f}")
    print("  → `component_intact`가 **구성원 존재**를 함께 봐야 한다.")
else:
    print("  공백 없음")
