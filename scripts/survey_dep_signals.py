"""의존성 자체 시그널 전수조사 — 앱 로직 배제.

[조사 원칙]
판정은 **의존성이 직접 내보내는 것**만 쓴다:
  ① OSError.errno  (실행 불가)  ② returncode (정수)  ③ 예외 타입/속성
앱의 Result/문자열 반환은 조사 대상이 아니다. 그것은 소비 측이다.

[method]
각 의존성을 실제로 손상시킨 뒤 Python Popen으로 직접 호출해
그 자체가 내보내는 신호를 관찰한다. 앱을 거치지 않는다.
"""
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

BASE = Path(os.path.expanduser("~/Library/Application Support/Minint"))
NODE = BASE / "node" / "bin" / "node"
NPM_CLI = BASE / "node" / "lib" / "node_modules" / "npm" / "bin" / "npm-cli.js"
MAINJS = BASE / "bgutil-ytdlp-pot-provider" / "server" / "build" / "main.js"

rows = []


def make(kind, size=0, text=None):
    """손상된 실행 파일을 만든다. kind: zero/trunc/junk/perm/none"""
    d = Path(tempfile.mkdtemp(prefix="sig_"))
    p = d / "exe"
    if kind == "none":
        return p
    if kind == "perm":
        shutil.copy(NODE, p)
        os.chmod(p, 0o644)
        return p
    if kind == "junk":
        p.write_text(text or "not an executable at all")
    else:
        p.write_bytes(b"" if kind == "zero" else b"\x7fELF")
    os.chmod(p, 0o755)
    return p


def probe(dep, damage, argv, cwd=None):
    """의존성을 직접 실행해 자체 신호를 관찰한다."""
    exe = make(damage)
    cmd = [str(exe), *argv] if argv and argv[0] != "@NPM" else [str(exe)]
    if argv and argv[0] == "@NPM":
        cmd = [str(exe), str(NPM_CLI), *argv[1:]]
    try:
        r = subprocess.run(
            cmd, capture_output=True, text=True, timeout=25, cwd=cwd, check=False,
        )
        sig = f"returncode={r.returncode}"
        detail = (r.stderr or r.stdout or "").strip().splitlines()
        if detail:
            sig += f" | {detail[-1][:64]}"
        verdict = "heuristic" if r.returncode != 0 else "pass-through"
    except subprocess.TimeoutExpired:
        sig, verdict = "TimeoutExpired", "hang"
    except OSError as e:
        sig = f"OSError errno={e.errno} ({e.strerror})"
        verdict = "STRUCTURAL" if e.errno in (8, 2, 13, 20, 62) else "oserror"
    rows.append((dep, damage, sig, verdict))
    shutil.rmtree(exe.parent, ignore_errors=True)


print("=" * 96)
print("① node — 자체 신호")
print("=" * 96)
for d, label in (("ok", "정상"), ("zero", "0바이트"), ("trunc", "3바이트"),
                 ("junk", "텍스트"), ("perm", "실행권한없음"), ("none", "부재")):
    if d == "ok":
        r = subprocess.run([str(NODE), "--version"], capture_output=True,
                           text=True, timeout=25, check=False)
        rows.append(("node", label,
                     f"returncode={r.returncode} | {r.stdout.strip()}", "정상"))
        continue
    probe("node", d, ["--version"])

print("=" * 96)
print("② npm (node 위에서 실행)")
print("=" * 96)
for d, label in (("zero", "node 0바이트"), ("none", "node 부재")):
    probe("npm", d, ["@NPM", "--version"])

print("=" * 96)
print("③ bgutil 서버 산출물 (node로 스폰)")
print("=" * 96)
for d, label in (("zero", "node 0바이트"), ("ok", "정상 node")):
    if d == "ok":
        p = subprocess.Popen([str(NODE), str(MAINJS)],
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            _, err = p.communicate(timeout=6)
            rows.append(("bgutil", label,
                         (f"returncode={p.returncode} | "
                          f"{(err or b'').decode('utf-8','replace').strip()[:50]}"),
                         "기동됨" if p.returncode is None else "exit"))
        except subprocess.TimeoutExpired:
            p.kill()
            rows.append(("bgutil", label, "실행 중(무응답 아님)", "기동됨"))
        continue
    probe("bgutil", d, [str(MAINJS)], cwd=str(MAINJS.parent))

print()
print("=" * 96)
print(f"{'의존성':10s} {'손상':14s} {'자체 신호':52s} 판정")
print("=" * 96)
for dep, dmg, sig, verdict in rows:
    print(f"{dep:10s} {dmg:14s} {sig:52s} {verdict}")

print()
print("=" * 96)
print("구조 신호(STRUTURAL) — heal 대상 후보")
print("=" * 96)
for dep, dmg, sig, verdict in rows:
    if verdict == "STRUCTURAL":
        print(f"  ✅ {dep:8s} {dmg:14s} {sig}")

print()
print("구조 신호 없음 — heal 불가 (환경·콘텐츠 문제)")
print("=" * 96)
for dep, dmg, sig, verdict in rows:
    if verdict in ("heuristic", "hang"):
        print(f"  ❌ {dep:8s} {dmg:14s} {sig[:60]}")
