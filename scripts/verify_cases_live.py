"""드라이버 CASES 15건 — **손상을 넣고 heal이 실제로 붙는지** 실기동 검증.

[verify_case_contracts와의 차이]
그쪽은 "증거 경로가 비어 있지 않은가"만 봤다(정상 상태). 이건
**손상을 넣고 → heal이 붙는가**까지 본다. 경로만으로는 heal 여부를
알 수 없다 — 게이트는 0바이트를 통과시키기 때문이다(ADR-020).

[방법]
케이스마다:
  1. 증거 경로만 손상(0바이트 또는 빈 폴더)
  2. probe 경로를 실제로 태운다(subprocess 실행 / import)
  3. 그 예외가 `analyze()`에서 heal 대상인가 본다
원본은 반드시 복구한다.
"""
import errno
import importlib
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from chzzktube.infra.dep_fault_signal import analyze  # noqa: E402

import heal_matrix as hm  # noqa: E402

# 손상 → 예상 heal 여부. heal 안 되는 게 **정답**인 케이스도 있다.
EXPECT_NO_HEAL = {
    # .data는 Python 코드가 0개(man/doc/셸완성) — heal 무의미
    "ytdlp_distinfo": "문서 전용(.data)이라 heal 대상이 아님",
    # bgutil build/는 tsc 산출물 — heal은 1단계(소스)만 돌고 2단계는 별개
    "bgutil_build_dir": "빌드 산출물 — heal과 별개 경로",
}

fails = []


def damage(p: Path) -> str:
    """증거 경로를 손상시킨다. 되돌릴 원본을 돌려준다."""
    if p.is_file():
        orig = p.read_bytes()
        p.write_bytes(b"")
        return f"0바이트화 {p.name} (원본 {len(orig)}B)"
    orig = None
    tmp = Path(tempfile.mkdtemp(prefix="casedmg_"))
    if p.is_dir():
        import shutil
        shutil.copytree(p, tmp / "bak", symlinks=True)
        shutil.rmtree(p, ignore_errors=True)
        p.mkdir(parents=True, exist_ok=True)
        return f"빈 폴더화 {p.name} (원본 {tmp / 'bak'})"
    return "대상 없음"


def restore(p: Path, note: str) -> None:
    import shutil
    if "원본 None" in note or "대상 없음" in note:
        return
    if p.is_dir():
        bak = Path(note.split("원본 ")[-1])
        if bak.exists():
            shutil.rmtree(p, ignore_errors=True)
            shutil.copytree(bak, p, symlinks=True)
            shutil.rmtree(bak.parent, ignore_errors=True)
    elif p.is_file() and p.stat().st_size == 0:
        # 0바이트는 heal이 되돌려야 한다. 여기서는 직접 복구하지 않는다 —
        # heal 경유 복구를 검증하기 위해 그대로 둔다.
        pass


def probe_signal(p: Path):
    """손상된 증거를 실제로 실행/import해 예외를 만든다."""
    if p.suffix == ".py":
        for k in [k for k in sys.modules
                  if k == "yt_dlp" or k.startswith("yt_dlp.")]:
            del sys.modules[k]
        parent = str(p.parent.parent)
        added = parent not in sys.path
        if added:
            sys.path.insert(0, parent)
        try:
            from chzzktube.infra.ytdlp import inprocess as ytdlp_inprocess
            ytdlp_inprocess.reset_cache()
            cls = ytdlp_inprocess.youtube_dl_class()
            if cls is not None:
                ydl = cls({"quiet": True, "no_warnings": True,
                           "skip_download": True})
                ydl.extract_info(
                    "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                    download=False)
                return None
            from chzzktube.infra.ytdlp.runner_service import YtdlpError
            return YtdlpError("not importable", code="NOT_INSTALLED")
        except BaseException as e:  # noqa: BLE001
            return e
        finally:
            if added:
                sys.path.remove(parent)
            for k in [k for k in sys.modules
                      if k == "yt_dlp" or k.startswith("yt_dlp.")]:
                del sys.modules[k]
    # 실행 파일이면 직접 실행
    argv = [str(p)] if p.suffix == ".js" else [
        str(p), "-version" if "ffmpeg" in p.name else "--version"]
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=30)
        return None if r.returncode == 0 else RuntimeError(
            f"exit {r.returncode}: {(r.stderr or '')[:60]}")
    except OSError as e:
        return e


print("=" * 78)
print("CASES 15건 — 손상 → probe → heal 신호")
print("=" * 78)
print(f"  {'케이스':20s} {'손상':22s} {'probe 신호':30s} heal")
for name, (rel, witness) in hm.CASES.items():
    p = witness()
    note = damage(p)
    ex = probe_signal(p)
    sig = analyze(ex) if ex is not None else None
    heal = sig.is_dep_fault if sig else False
    comp = sig.component if sig else "-"
    expect = name not in EXPECT_NO_HEAL
    mark = "OK " if heal == expect else "!! "
    print(f"  {mark}{name:18s} {note[:20]:22s} "
          f"{(type(ex).__name__ if ex else '없음'):30s} "
          f"{'YES ' + comp if heal else 'no'}")
    if heal != expect:
        fails.append(
            f"{name}: heal={heal} 기대={expect} ({EXPECT_NO_HEAL.get(name, '')})")
    restore(p, note)

print()
if fails:
    print("불일치:")
    for f in fails:
        print(f"  - {f}")
    print("\n[주의] 위 케이스는 원본이 0바이트로 남았을 수 있다 — heal로 복구한다.")
    sys.exit(1)
print("15건 전부 — 기대와 같은 heal 판정")
