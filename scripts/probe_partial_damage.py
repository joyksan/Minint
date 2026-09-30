"""node·bgutil·빌드 산출물 — 부분 손상 탐지 전수조사.

[입력 계약이 핵심]
`component_intact(name, root)`의 `root`는 **resolver가 준 실행 파일 경로**다
(ADR-019). `_deploy_root()`는 그 조상을 훑어 대표 표식(`_ROOT_MARKER`)이
있는 첫 디렉터리를 찾는다. 그래서 합성 배치는 **실행 파일 경로**를 넘겨야
한다 — 컴포넌트 루트를 넘기면 판정이 거짓말한다.

[첫 시도에서 배운 것]
컴포넌트 루트를 root로 넘기면 정상 배치에서도 False가 나왔다. 배치가
탐지 실패가 아니라 **테스트가 잘못된 것**이었다. `main.js` 0바이트와
"정상"이 같은 값이라 탐지 실패처럼 보였는데, 둘 다 `_deploy_root`가
루트를 못 찾아 실패한 결과였다. 판정이 False를 내도 **왜**인지
반드시 따로 봐야 한다.
"""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from chzzktube.infra.provisioning.manifest import component_intact  # noqa: E402

ROWS = []


def build(tmp, *, node_bytes=100, npm=True, mainjs_bytes=500, src=True):
    """실물과 같은 배치. 실행 파일 경로를 돌려준다."""
    d = Path(tmp)
    node_exe = d / "node" / "bin" / "node"
    node_exe.parent.mkdir(parents=True, exist_ok=True)
    node_exe.write_bytes(b"\x7fELF" + b"\x00" * max(0, node_bytes - 4))
    if npm:
        p = d / "node" / "lib" / "node_modules" / "npm"
        p.mkdir(parents=True, exist_ok=True)
        (p / "package.json").write_text('{"name":"npm"}')
    bg_root = d / "bgutil-ytdlp-pot-provider"
    bg_root.mkdir(parents=True, exist_ok=True)
    mainjs = bg_root / "server" / "build" / "main.js"
    if src:
        (bg_root / "server" / "build").mkdir(parents=True, exist_ok=True)
        (bg_root / "server" / "package.json").write_text('{"name":"bgutil"}')
        mainjs.write_bytes(b"js" * max(1, mainjs_bytes))
    return node_exe, mainjs


def probe(label, comp, root, expect):
    got = component_intact(comp, root)
    ROWS.append((label, comp, got, expect))
    return got


print("=" * 78)
print("① node  (root = node/bin/node)")
print("=" * 78)
with tempfile.TemporaryDirectory() as t:
    node_exe, _ = build(t)
    probe("정상 node", "node", node_exe, True)

with tempfile.TemporaryDirectory() as t:
    node_exe, _ = build(t, node_bytes=0)
    probe("node 0바이트", "node", node_exe, True)

with tempfile.TemporaryDirectory() as t:
    node_exe, _ = build(t, npm=False)
    probe("npm 서브트리 삭제", "node", node_exe, False)

with tempfile.TemporaryDirectory() as t:
    node_exe, _ = build(t)
    node_exe.unlink()
    node_exe.parent.mkdir(parents=True, exist_ok=True)
    probe("node 바이너리 삭제", "node", node_exe, False)

print()
print("=" * 78)
print("② bgutil 빌드 산출물  (root = server/build/main.js)")
print("=" * 78)
with tempfile.TemporaryDirectory() as t:
    _, mainjs = build(t)
    probe("정상 main.js", "bgutil", mainjs, True)

with tempfile.TemporaryDirectory() as t:
    _, mainjs = build(t, mainjs_bytes=0)
    probe("main.js 0바이트", "bgutil", mainjs, True)

with tempfile.TemporaryDirectory() as t:
    _, mainjs = build(t, mainjs_bytes=3)
    probe("main.js 3바이트(잘림)", "bgutil", mainjs, True)

with tempfile.TemporaryDirectory() as t:
    _, mainjs = build(t)
    mainjs.unlink()
    probe("main.js 삭제", "bgutil", mainjs, False)

with tempfile.TemporaryDirectory() as t:
    _, mainjs = build(t, src=False)
    probe("bgutil 소스 없음", "bgutil", mainjs, False)

print()
print("=" * 78)
bad = [r for r in ROWS if r[2] != r[3]]
for label, comp, got, exp in ROWS:
    mark = "OK " if got == exp else f"!! 기대={exp}"
    print(f"  {mark:12s} {label:24s} component_intact={got}")
print()
print(f"탐지 실패(방치): {len(bad)}건 / {len(ROWS)}건")
for label, comp, got, exp in bad:
    print(f"  - {label}: 정상({exp})으로 통과 → heal 미발동")
