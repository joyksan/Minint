"""NOT_INSTALLED 판정 검증 — 4코드 전수 (ADR-020 실측 갭)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from chzzktube.infra.dep_fault_signal import analyze  # noqa: E402
from chzzktube.infra.yt_dlp_runner_service import YtdlpError  # noqa: E402

fails = []
print("=== code별 판정 (NOT_INSTALLED만 heal) ===")
for code, want in [
    ("NOT_INSTALLED", True),
    ("UNAVAILABLE", False),
    ("NETWORK", False),
    ("EXTRACTOR_FAIL", False),
    ("TIMEOUT", False),
    ("UNKNOWN", False),
]:
    e = YtdlpError(f"x {code}", code=code)
    r = analyze(e)
    prop = e.is_dep_fault
    ok = r.is_dep_fault == want and prop == want
    mark = "OK " if ok else "!! "
    print(f"  {mark} {code:15s} analyze={r.is_dep_fault!s:5s} "
          f"property={prop!s:5s} comp={r.component!r} (기대 {want})")
    if not ok:
        fails.append(code)

print()
if fails:
    print("실패:", ", ".join(fails))
    sys.exit(1)
print("6/6 통과 — NOT_INSTALLED만 heal 대상")
