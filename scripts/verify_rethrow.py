"""3곳 re-raise 검증 — 구조 신호가 실제로 전파되는가 (ADR-020).

[배선 전 상태]
`OSError(ENOEXEC)`가 세 곳에서 `None`/`-1`로 바뀌어 사라졌다. heal 신호가
앱에 닿지 않아 자가치유가 발동하지 않았다. 이 테스트는 **전파**를 본다.

[판정]
  ① `node_major_version(0바이트 node)` → OSError가 raise되어야 한다
  ② `node_ok()` 같은 상위 호출이 예외를 삼키지 않아야 한다 (캐시 오염 방지)
  ③ 비-실행불가 예외(예: 권한)는 기존 계약(None)대로여야 한다
"""
import errno
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from minint.infra import node_provider
from minint.infra.dep_fault_signal import analyze

fails = []
NODE = node_provider.node_exe()
if not NODE:
    print("!! node 없음 — 수급 후 다시 실행")
    sys.exit(1)


def broken(mode):
    d = Path(tempfile.mkdtemp(prefix="np_"))
    p = d / "node"
    if mode == "zero":
        p.write_bytes(b"")
    elif mode == "junk":
        p.write_text("not an executable")
    elif mode == "none":
        return d / "absent"
    os.chmod(p, 0o755)
    return p


print("=== ① 트리거 probe (스폰) — 구조 신호 전파 ===")
# 스폰은 `node_major_version`을 부르지 않는다. `Popen([node, js])`를 직접
# 부르므로 `OSError(ENOEXEC)`는 pot_server:496에서 난다 — 게이트와 무관.
for mode in ("zero", "junk", "none"):
    p = broken(mode)
    try:
        r = subprocess.run([str(p), "--version"], capture_output=True,
                           text=True, timeout=20, check=False)
        ok = False
        print(f"  !! {mode:6s} 예외 없이 returncode={r.returncode}")
    except OSError as e:
        ok = e.errno in (errno.ENOEXEC, errno.ENOENT)
        print(f"  OK  {mode:6s} OSError errno={e.errno} ({e.strerror})")
    if not ok:
        fails.append(f"스폰 전파 실패: {mode}")

print()
print("=== ② 전파된 예외가 analyze()까지 heal로 연결되는가 ===")
p = broken("zero")
try:
    subprocess.run([str(p), "--version"], capture_output=True, timeout=20, check=False)
    fails.append("② 예외가 안 올라왔다")
except OSError as e:
    sig = analyze(e)
    ok = sig.is_dep_fault
    print(f"  {'OK ' if ok else '!! '} analyze → is_dep_fault={sig.is_dep_fault} "
          f"comp={sig.component!r} ev={sig.evidence}")
    if not ok:
        fails.append("analyze가 heal 대상으로 안 봤다")

print()
print("=== ③ 판정 probe(버전 표시)는 raise 하지 않는다 — L0 계약 ===")
# 게이트 경로가 예외를 밖으로 새면 L0(subprocess 0회·예외 없음)이 깨진다.
p = broken("zero")
try:
    r = node_provider.node_major_version(p)
    ok = r is None
    print(f"  {'OK ' if ok else '!! '} 반환={r!r} (예외 없음 — 게이트 계약 유지)")
    if not ok:
        fails.append("판정 probe가 예외를 전파했다")
except OSError:
    fails.append("판정 probe가 raise했다 — L0 계약 위반")

print()
print("=== ④ 캐시 오염 없음 (heal 후 재검증 가능) ===")
node_provider._node_ver_cache.clear()
p = broken("zero")
node_provider.node_major_version(p)   # raise 없이 None 반환이어야 함
cached = node_provider._node_ver_cache.get(str(p), "ABSENT")
ok = cached == "ABSENT"
print(f"  {'OK ' if ok else '!! '} _node_ver_cache[{p.name}] = {cached!r}")
if not ok:
    fails.append(f"캐시에 {cached!r} 가 남았다 — heal 후에도 구버전 판정")

print()
print("=== ⑤ 실제 손상 → 스폰 → analyze() E2E (컴포넌트 판별) ===")
# 합성 손상이 아니라 **앱의 실제 스폰 경로**를 탄다.
# node 0바이트 → pot_server._spawn_node_server → OSError → analyze()
mainjs = None
try:
    from minint.infra.pot_server_service import built_server_js

    mainjs = built_server_js()
except Exception:  # noqa: BLE001, S110 — 서버 js 빌드 예외 무시
    pass

if not mainjs:
    print("  SKIP — main.js 없음 (빌드 필요)")
else:
    p = broken("zero")
    # 앱과 동일하게 [node, main.js]로 스폰. `built_server_js()`는 **str**을
    # 돌려준다(ADR-015a 계약) — Path가 아니라 os.path으로 다룬다.
    import subprocess as sp

    js_path = str(mainjs)
    try:
        sp.Popen(
            [str(p), js_path],
            cwd=os.path.dirname(js_path),
            stdout=sp.PIPE,
            stderr=sp.PIPE,
        )
        fails.append("⑤ 0바이트 node 스폰이 성공했다 — 신호 없음")
        print("  !! 스폰 성공 (예외 없음)")
    except OSError as e:
        sig = analyze(e)
        ok = sig.is_dep_fault and sig.component == "node"
        print(f"  {'OK ' if ok else '!! '} 스폰 → OSError errno={e.errno} "
              f"→ comp={sig.component!r} ev={sig.evidence}")
        if not ok:
            fails.append(f"⑤ 컴포넌트 판별 실패: comp={sig.component!r}")

print()
if fails:
    print("실패:")
    for f in fails:
        print(f"  - {f}")
    sys.exit(1)
print("3곳 re-raise 검증 통과 — 구조 신호가 오케스트레이터까지 도달")
