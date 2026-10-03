"""partial 시나리오 탐지 실측 — 다운로드 경로까지 실행해 본다.

[왜 이 파일인가]
`youtube_dl_class()`는 `getattr(module, "YoutubeDL")`일 뿐이다. yt-dlp은
**지연 import**라 서브모듈 결손이 실행 전까지 드러나지 않는다(실측:
networking .py 10개만 남겨도 클래스 획득·인스턴스 생성 성공).
→ probe가 **다운로드 경로까지** 트리거해야 진짜 신호가 나온다.
"""
import os
import sys
from pathlib import Path

BASE = Path(os.path.expanduser("~/Library/Application Support/Minint"))
PKG = BASE / "yt-dlp"
# [주의] 아래에서 sys.path를 다시 쓰므로 **프로젝트 경로를 먼저** 넣는다.
# (안 넣으면 `from minint...` 가 ModuleNotFoundError가 된다 — 실측)
_REPO = str(Path(__file__).resolve().parents[1])
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)

NET_FILES = ["__init__.py", "common.py", "exceptions.py", "_helper.py",
             "_requests.py", "_urllib.py", "_websockets.py", "_curlcffi.py",
             "websocket.py", "impersonate.py"]


def count_py(d: Path) -> int:
    return len(list(d.rglob("*.py"))) if d.is_dir() else 0


def real_run():
    """앱과 같은 경로로 실제 분석을 시도한다."""
    sys.path.insert(0, str(PKG))
    for k in [k for k in sys.modules if k.startswith("yt_dlp")]:
        del sys.modules[k]
    from minint.infra.ytdlp import inprocess as ytdlp_inprocess
    ytdlp_inprocess.reset_cache()

    from typing import Any, cast

    from yt_dlp import YoutubeDL

    params: dict[str, Any] = {"quiet": True, "no_warnings": True, "skip_download": True}
    ydl = YoutubeDL(cast(Any, params))
    url = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
    return ydl.extract_info(url, download=False)


def probe():
    from minint.infra.dep_fault_signal import _exc_chain, analyze

    try:
        info = real_run()
        raw_title = (info or {}).get("title", "?")
        title_str = str(raw_title) if raw_title is not None else "?"
        print(f"  실행 성공 — 손상이 드러나지 않음 (title={title_str[:40]})")
        return None
    except BaseException as e:  # noqa: BLE001 — 임의 모듈 임포트 실패 체인 탐색
        print(f"  ★ {type(e).__name__}: {str(e)[:90]}")
        chain = list(_exc_chain(e))
        print(f"    사슬 길이 = {len(chain)}")
        for i, c in enumerate(chain):
            print(f"      [{i}] {type(c).__name__}: {str(c)[:60]}")
        sig = analyze(e)
        print(f"    analyze → is_dep_fault={sig.is_dep_fault} "
              f"comp={sig.component!r} ev={sig.evidence}")
        return sig


print("=" * 74)
print("① 정상 상태 — baseline")
print("=" * 74)
nd = PKG / "yt_dlp" / "networking"
print(f"  networking .py = {count_py(nd)}개")
probe()

print()
print("=" * 74)
print("② 핵심 심볼 파일만 남긴 상태 (networking 파손)")
print("=" * 74)
import shutil

tmp = Path("/tmp/ytdlp_partial_backup")
shutil.rmtree(tmp, ignore_errors=True)
shutil.copytree(PKG, tmp, ignore=shutil.ignore_patterns("__pycache__"))
# networking에서 __init__.py와 common.py만 남기고 나머지 삭제
for f in list(nd.glob("*.py")):
    if f.name not in ("__init__.py", "common.py"):
        f.unlink()
shutil.rmtree(nd / "__pycache__", ignore_errors=True)
print(f"  networking .py = {count_py(nd)}개 (core 2개만)")
r = probe()
if r and not r.is_dep_fault:
    print()
    print("  ★ 결론: 다운로드 경로로도 heal 신호가 안 난다")
    print("    → yt-dlp 지연 import로 부분 손상을 실행 전에 못 잡는다")

# 원복
shutil.rmtree(PKG, ignore_errors=True)
shutil.copytree(tmp, PKG)
shutil.rmtree(tmp, ignore_errors=True)
print()
print(f"  [원복] networking .py = {count_py(nd)}개")
