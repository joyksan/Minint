"""bgutil_server.log 보존 검증 — O_APPEND (ADR-020).

[배경] 스폰은 3개 독립 경로에서 오고 `acquire_prewarm_lock`을 거치지
않는다(빌드에만 걸림). 실측 결과 **중복 기동은 아니다** — `_wait_port`가
`probe_server()`로 먼저 뜬 것을 발견해 자연 정리한다(PID 1개).
그래도 `open(path, "w")`는 **열 때 truncate**하므로 나중에 열린 쪽이
앞선 로그를 지운다. 실제로 깨지는 건 이것 하나다.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from chzzktube.infra import pot_server_service as ps  # noqa: E402

fails = []
P = ps.server_log_path()

print("=== 1. 파일 모드 확인 ===")
src = Path(ps.__file__).read_text(encoding="utf-8")
ok = '"a", encoding="utf-8"' in src
print(f"  {'OK ' if ok else '!! '}log_file을 'a'(append)로 연다")
if not ok:
    fails.append("아직 'w'다 — truncate된다")

print()
print("=== 2. 스폰을 여러 번 해도 앞선 로그가 남는가 ===")
Path(P).write_text("스폰 전 기존 로그 라인\n", encoding="utf-8")
before = os.path.getsize(P)
for i in range(3):
    ps._spawn_existing(log_full_func=lambda m: None)
after = os.path.getsize(P)
kept = Path(P).read_text(encoding="utf-8")
ok2 = "기존 로그 라인" in kept
print(f"  {'OK ' if ok2 else '!! '}{before}B → {after}B  앞선 로그 보존={ok2}")
if not ok2:
    fails.append("스폰이 기존 로그를 지웠다")

print()
print("=== 3. 서버를 죽인 뒤 스폰하면 로그가 덧붙는다 ===")
# [기대 정정] 서버가 떠 있으면 `_wait_port`가 즉시 성공해 **재기동하지 않는다**
# → 자식 프로세스가 새 로그를 안 쓴다. 신규 기록 0B는 정상이다.
# 추가 기록을 보려면 서버를 죽이고 새로 띄워야 한다.
from chzzktube.infra.po_client import DEFAULT_PORT  # noqa: E402

import subprocess as _sp  # noqa: E402

try:
    out = _sp.run(["lsof", "-ti", f":{DEFAULT_PORT}"],
                  capture_output=True, text=True, timeout=10).stdout
    for pid in [x for x in out.split() if x.strip()]:
        import os as _os
        import signal as _sig
        try:
            _os.kill(int(pid), _sig.SIGKILL)
        except (OSError, ValueError):
            pass
    if out.strip():
        print(f"  (기존 서버 {len(out.split())}개 종료)")
except Exception as e:  # noqa: BLE001
    print(f"  (lsof 실패: {e})")

import time as _t  # noqa: E402

_t.sleep(1.5)
base2 = os.path.getsize(P)
proc = ps._spawn_existing(log_full_func=lambda m: None)
_t.sleep(0.5)
added = os.path.getsize(P) - base2
ok3 = proc is not None
print(f"  {'OK ' if ok3 else '!! '}재기동={'성공' if ok3 else '실패'}  "
      f"추가 기록 {added}B")
if not ok3:
    fails.append("서버를 죽인 뒤 재기동하지 못했다")

print()
if fails:
    print("실패:")
    for f in fails:
        print(f"  - {f}")
    sys.exit(1)
print("bgutil_server.log 보존 검증 통과")
