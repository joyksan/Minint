"""main.js에 주입했을 때 node가 내보내는 신호 — 손상 종류별 (실측)."""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

BASE = Path(os.path.expanduser("~/Library/Application Support/ChzzkTube"))
NODE = BASE / "node" / "bin" / "node"

CASES = {
    "정상": None,                      # 원본 그대로
    "0바이트": "",
    "문법 오류": "function broken( {\n",
    "런타임 throw": "throw new Error('boom');\n",
    "process.exit(0)": "process.exit(0);\n",
    "process.exit(1)": "process.exit(1);\n",
    "undefined 참조": "console.log(x);\n",
    "await 없이 top-level": "await fetch('http://x');\n",
}

orig = None
for label, body in CASES.items():
    d = Path(tempfile.mkdtemp(prefix="mjs_"))
    f = d / "main.js"
    if body is None:
        shutil.copy(BASE / "bgutil-ytdlp-pot-provider" / "server" / "build" / "main.js", f)
    else:
        f.write_text(body, encoding="utf-8")
    try:
        r = subprocess.run([str(NODE), str(f)], capture_output=True,
                           text=True, timeout=20)
        err = (r.stderr or "").strip().splitlines()
        first = err[0][:70] if err else ""
        print(f"  {label:22s} returncode={r.returncode:<5} stderr={first!r}")
    except subprocess.TimeoutExpired:
        print(f"  {label:22s} TIMEOUT (무응답)")
    finally:
        shutil.rmtree(d, ignore_errors=True)
