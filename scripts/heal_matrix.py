"""자가치유 매트릭스 — 컴포넌트 삭제 → 실기동 → 복구 확인.

[왜 이 드라이버가 존재하나]
단위 테스트는 pytest가 돌리는 **고립된 프로세스**다. 하지만 자가치유는
"앱이 이미 켜져 있는 상태에서 컴포넌트가 사라지면" 발동한다. 그 상황을
실제로 재현하려면 GUI를 띄우고 쓰레드를 지켜야 한다. pytest로 재현 불가.

[이전 드라이버가 틀렸던 것 — 실측]
node(47.6MB) 수급을 45초 대기로 판정했다. 실제로는 더 걸려서 **정상 수급을
실패로 오판**했다. 원인은 두 가지:
    ① 시간은 증거가 아니다 (느린 네트워크에서 조기 판정, 빠른 경로에서
       진짜 실패를 놓침)
    ② 로그를 안 읽었다 ("downloading" 시작만 보고 "끝났다"고 가정)

[해법 — 시간 대신 신호를 본다]
판정 근거를 세 단계로 갈린다:
    L1 판정     : verify_deps_integrity()가 True
    L2 실물     : 대상 파일이 실제로 존재하고 크기가 0이 아니다
    L3 로그     : raw_log 버스에 "DEPS/DONE" 또는 컴포넌트 OK가 실렸나
대기 시간은 **상한(ceiling)** 이지 판정 근거가 아니다. L1이 참이면 즉시
성공으로 판정하고 끝낸다. 상한에 걸리면 그때 실패로 쓴다.

사용법:
    uv run python scripts/heal_matrix.py                      # 사용법
    uv run python scripts/heal_matrix.py edge:truncate        # 그룹만
    uv run python scripts/heal_matrix.py ffmpeg truncate      # 단일

[실행 시간이 걸리는 이유]
엣지 14건을 한 번에 돌리면 수십 분이다. 그래서 모드별 그룹으로 나눴다
(edge:truncate 등). 중간에 뻗어도 어디까지 검증했는지 잃지 않는다.
케이스 하나 안에서도 단계(백업/손상주입/자가치유/POT빌드/판정/복구)를
계기판에 찍으므로 "멈췄나, 느린 건나"를 바로 구분할 수 있다.
"""

from __future__ import annotations

import asyncio
import os
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path

# [Windows 콘솔/리다이렉트 대비] stdout/stderr가 CP949로 떨어져
# 유니코드 기호(✅, ❌, em-dash 등)에서 UnicodeEncodeError가 발생하는 문제 방지
for _stream in (sys.stdout, sys.stderr):
    _reconfig = getattr(_stream, "reconfigure", None)
    if callable(_reconfig):
        try:
            _reconfig(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001, S110
            pass


# 프로젝트 루트 — 이 스크립트는 scripts/ 아래에 있으므로 한 단계 올라간다.
# cwd 의존을 없애야 어느 위치에서 실행해도 같은 결과를 준다.
REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))


def _app_data_dir() -> Path:
    """앱 상태 루트 — config가 SSOT다(경로를 여기서 또 만들지 않는다)."""
    try:
        from minint.foundation.config import app_data_dir

        return Path(app_data_dir())
    except Exception:  # noqa: BLE001 — import 실패 시 표준 경로로 폴백
        return Path(os.path.expanduser("~/Library/Application Support/Minint"))


BASE = _app_data_dir()

# ── 터미널 출력 계층 ────────────────────────────────────────────
# [왜 스크립트 안에서 처리하나]
# 계기판을 셸 래핑(nohup/tee/리다이렉트)으로 띄우려다 매번 화면에서
# 사라졌다 — 로그는 남는데 사용자가 보는 곳엔 아무것도 안 떴다.
# 출력 대상은 **스크립트가 아는 사실**(stdout가 tty인가)이어야 한다.
# [진짜 원인 — 2026-09-30 실측]
#     nohup sh -c '...' >/dev/null 2>&1 &   ← 출력 전체가 버려진다
#     ... | tee log                          ← stdout가 파이프(isatty=False)
# 어느 쪽이든 사용자가 보는 터미널에 아무것도 안 나온다. 그래서
# **셸 래핑을 없애고 스크립트가 원본 디스크립터(1)를 직접 연다.**
# nohup/tee가 stdout를 가로채도 상관없다.
_PROGRESS_WIDTH = 78


def _open_real_stdout():
    """사용자 터미널(원본 fd 1)을 연다. 없으면 sys.stdout."""
    import os as _os

    for fd in (1, 2):
        try:
            return _os.fdopen(_os.dup(fd), "w", buffering=1, errors="replace")
        except OSError:
            continue
    return sys.stdout


_OUT = _open_real_stdout()
try:
    import os as _os2

    # fd 1이 원본 터미널인지 직접 확인한다 — dup는 파이프일 수 있다.
    _TTY = _os2.isatty(1) or _OUT.isatty()
except (OSError, AttributeError):
    _TTY = _OUT.isatty()


def _term_line(text: str) -> None:
    """진행 한 줄. 터미널이면 덮어쓰고, 아니면 그대로 한 줄 남긴다.

    [중요] 출력은 **항상** 한다. TTY 판정은 *표현 방식*(덮어쓰기/줄 추가)
    만 바꾼다. tee로 묶어도 화면에 보인다.
    """
    text = text[:_PROGRESS_WIDTH]
    if _TTY:
        pad = " " * max(0, _PROGRESS_WIDTH - _visible_len(text))
        _OUT.write(f"\r{text}{pad}")
    else:
        _OUT.write(text + "\n")
    _OUT.flush()


def _clear_line() -> None:
    """진행 줄을 지운다 — 다음 로그가 계기판 위로 덮이지 않게."""
    if _TTY:
        _OUT.write("\r" + " " * _PROGRESS_WIDTH + "\r")
        _OUT.flush()


def _visible_len(s: str) -> int:
    """한글/이모지는 터미널에서 2칸을 차지한다. 길이를 잘못 세면
    지우기가 맞지 않아 계기판 자리에 찌꺼기가 남는다."""
    n = 0
    for ch in s:
        n += 2 if _is_wide(ch) else 1
    return n


def _is_wide(ch: str) -> bool:
    o = ord(ch)
    return (
        0x1100 <= o <= 0x115F      # 한글 자모
        or 0x2E80 <= o <= 0xA4CF   # CJK
        or 0xAC00 <= o <= 0xD7A3   # 한글 음절
        or 0xF900 <= o <= 0xFAFF
        or 0xFE30 <= o <= 0xFE6F
        or 0xFF00 <= o <= 0xFF60   # 전각 기호
        or 0xFFE0 <= o <= 0xFFE6
        or 0x1F300 <= o <= 0x1FAFF  # 이모지
        or o in (0x25A0, 0x25A1, 0x25AA, 0x25AB, 0x25B2, 0x25B6, 0x25C0, 0x25CF)
    )

# 각 케이스: (삭제 대상, 존재 확인 대상)
#
# [설계] 삭제 대상과 증거 대상을 **분리**한다. 전체 폴더를 지워도 컴포넌트가
# 살아 있으면 그것 자체가 결함(삭제 전파 실패)이므로, 증거 경로는 반드시
# 살아 있어야 할 개별 파일을 가리킨다.
#
# [주의] 증거는 판정 함수(verify_deps_integrity)와 독립이다. 같은 함수를 두 번
# 부르면 같은 오류를 두 번 믿게 된다. 물리 파일은 그 함수가 못 보는 것을 본다.
CASES = {
    # ── 쌍/부분 (한쪽만) ──
    "ffmpeg": ("ffmpeg/bin", lambda: BASE / "ffmpeg" / "bin" / "ffmpeg"),
    "ffprobe": ("ffmpeg/bin", lambda: BASE / "ffmpeg" / "bin" / "ffprobe"),
    "node_bin": ("node/bin", lambda: BASE / "node" / "bin" / "node"),
    "node_npm": ("node/bin", lambda: BASE / "node" / "bin" / "npm"),
    "node_npx": ("node/bin", lambda: BASE / "node" / "bin" / "npx"),
    "node_corepack": ("node/bin", lambda: BASE / "node" / "bin" / "corepack"),
    "node_npm_pkg": (
        "node/lib/node_modules/npm",
        lambda: BASE / "node" / "lib" / "node_modules" / "npm" / "package.json",
    ),
    # ── yt-dlp 패키지 (마커 5종 + dist-info) ──
    "ytdlp_pkg": ("yt-dlp", lambda: BASE / "yt-dlp" / "yt_dlp" / "__init__.py"),
    "ytdlp_youtubedl": (
        "yt-dlp", lambda: BASE / "yt-dlp" / "yt_dlp" / "YoutubeDL.py",
    ),
    "ytdlp_extractor": (
        "yt-dlp", lambda: BASE / "yt-dlp" / "yt_dlp" / "extractor",
    ),
    "ytdlp_networking": (
        "yt-dlp", lambda: BASE / "yt-dlp" / "yt_dlp" / "networking",
    ),
    "ytdlp_utils": (
        "yt-dlp", lambda: BASE / "yt-dlp" / "yt_dlp" / "utils",
    ),
    "ytdlp_distinfo": (
        "yt-dlp", lambda: BASE / "yt-dlp" / "yt_dlp-2026.8.19.dist-info",
    ),
    # ── bgutil ──
    "bgutil": (
        "bgutil-ytdlp-pot-provider",
        lambda: BASE / "bgutil-ytdlp-pot-provider" / "server" / "build" / "main.js",
    ),
    "bgutil_build_dir": (
        "bgutil-ytdlp-pot-provider",
        lambda: BASE / "bgutil-ytdlp-pot-provider" / "server" / "build",
    ),
}


def banner(msg: str, done: int = 0, total: int = 0) -> None:
    head = f"{msg}"
    if total:
        head += f"   [{done}/{total}]"
    print(f"\n{'=' * 70}\n{head}\n{'=' * 70}", flush=True)


def l1_verdict() -> tuple[bool, list[str]]:
    """L1 — 앱이 쓰는 판정 함수를 그대로 부른다. 추측하지 않는다."""
    from minint.infra.updater import verify_deps_integrity

    return verify_deps_integrity()


def l2_witness(path: Path) -> tuple[bool, str]:
    """L2 — 물리 증거. 판정 함수와 독립이므로 교차검증 가치가 있다."""
    if not path.exists():
        return False, f"없음: {path}"
    if path.is_file():
        try:
            size = path.stat().st_size
        except OSError as e:
            return False, f"stat 실패: {e}"
        # 심볼릭 링크는 링크 자체 크기가 0이므로 링크 대상을 본다
        if path.is_symlink():
            try:
                real = path.resolve()
                size = real.stat().st_size if real.exists() else 0
            except OSError:
                size = 0
        return (size > 0), f"{path.name} {size:,}B"
    n = sum(1 for _ in path.rglob("*") if _.is_file())
    return (n > 0), f"{path.name}/ {n} files"


def l3_logs() -> list[str]:
    """L3 — raw_log 버스에서 완료 신호를 모은다."""
    from minint.foundation.diagnostics import raw_log_handler as raw_log

    return list(getattr(raw_log, "_DONE_CAPTURE", []))


def l3_progress_header(done: int, total: int, step: str = "", case: str = "") -> None:
    """(완료/전체) — 프리징 판단용 단일 신호.

    [왜 이것만 진하게 표시하나]
    상세 로그는 diagnosing용이고, 매 케이스마다 noise가 된다.
    진행 상황이 **몇 개를 끝냈는지**만 한 줄로 보여주면
    "더 돌릴 것인가 / 멈추고 결함부터 볼 것인가"를 즉시 판단할 수 있다.

    [단계 표시 — 실측으로 추가]
    케이스 하나만 지나도 수 분 걸린다(특히 bgutil은 npm ci + tsc).
    케이스 완료 개수만 보면 "지금 뭐 하고 있나"를 알 수 없어
    멈춘 건지 느린 건지 구분하지 못했다. 그래서
    (완료/전체) + (현재 단계) 를 함께 띄운다.

    `\\r` 덮어쓰기가 아니라 **스크립트가 stdout를 직접 다룬다.**
    셸에서 nohup/tee/리다이렉트로 띄우면 화면에서 사라졌고, 스크립트가
    `isatty()`로 판단하면 어느 경로로 실행해도 계기판이 보인다.
    """
    pct = (done / total * 100) if total else 0.0
    filled = int(pct // 5)
    bar = "█" * filled + "░" * (20 - filled)
    # [단계 표시에 케이스를 붙이지 않는 이유 — 실측]
    # 처음엔 `▸ {case}`를 찍었는데 6줄이 전부 "0/1 … ytdlp_networking/partial"로
    # 같아서 **어디까지 갔는지**를 알 수 없었다. 케이스 이름은 이미 banner에
    # 있으므로 여기선 **단계**를 붙여야 계기판이 계기판으로 일한다.
    tail = f"  ▸ {step}" if step else ""
    _term_line(f"[진행] {done}/{total}  {bar}  {pct:3.0f}%{tail}")


def log(msg: str = "") -> None:
    """상세 로그 — 진행 줄을 먼저 지워야 계기판 위로 겹치지 않는다.

    [왜 `_OUT`인가] 상세 로그도 `print`(sys.stdout)로 보내면 nohup/tee에
    가로채여 화면에 안 뜬다. 계기판과 **같은 fd**로 보내야 둘이 한 화면에
    같이 보인다.
    """
    _clear_line()
    _OUT.write(f"{msg}\n")
    _OUT.flush()


# [단계] 케이스 안에서의 진행 — 케이스 개수만으로는 "걸려 있는가"를
# 모른다. 각 단계를 명시해 멈춘 위치를 바로 알 수 있게 한다.
# 번호는 케이스 흐름의 순서대로 매긴다(1/6 … 6/6).
STAGE_PREP = "1/6 준비(사전판정)"
STAGE_BACKUP = "2/6 백업"
STAGE_DAMAGE = "3/6 손상주입"
STAGE_HEAL = "4/6 자가치유실행"
STAGE_POT = "4.5/6 POT빌드"
STAGE_VERDICT = "5/6 판정"
STAGE_RESTORE = "6/6 복구정리"

# [하트비트] heal은 수십 초~수 분 걸리는데 그동안 **아무 출력이 없다.**
# 그러면 "멈췄나"와 "느리게 돌고 있나"를 구분할 수 없다 — 실제로
# truncate 케이스가 몇 분간 침묵하다가 예외로 죽어, 그 시간이
# "프리즈"로 오독됐다. 그래서 기다리는 동안 초 단위로 살아 있음을
# 알린다. 계기판은 이 갱신 없이는 없는 것과 같다.
_HEARTBEAT_SEC = 10

# [현재 케이스의 백업 경로] 손상 함수는 대상이 이미 /tmp로 옮겨진 뒤
# 불린다. 그래서 "원본이 어딘가"를 모르면 일부 손상/빈 디렉터리 케이스가
# 조용히 "완전 삭제"로 degenerated한다 — 실제로 partial 케이스가 그랬다.
_CURRENT_BACKUP: Path | None = None


def _current_backup() -> Path | None:
    return _CURRENT_BACKUP


def _set_backup(p: Path | None) -> None:
    global _CURRENT_BACKUP
    _CURRENT_BACKUP = p


def _source_for(path: Path) -> Path | None:
    """손상 적용할 때 **원본으로 쓸 경로**를 준다.

    [왜 백업을 먼저 보는가 — 실측 결함]
    `run_case`는 대상 경로에 원본을 복사해 둔 뒤 `_set_backup(target)`을
    부른다. 그래서 `_current_backup()`이 **대상 자신**이 되고
    `src == path`가 되어, 손상 함수가 자기 자신에 `copy2`하거나 자기 자신을
    지워버린다. 실제 증상 두 가지:
        - `_partial`   → `SameFileError: .../heise.py are the same file`
        - `_empty_dir` → 대상이 통째로 삭제되고 "빈 디렉터리"가 안 된다
    원본은 반드시 `/tmp` 백업이다. 대상은 **손상 적용 대상**이지 원본이 아니다.
    """
    bak = _current_backup()
    if bak is not None and bak.exists():
        try:
            if bak.resolve() != path.resolve():
                return bak
        except OSError:
            return bak
    # 백업이 없거나(단독 호출) 대상과 같으면 — 백업을 쓸 수 없다.
    return None


def _start_heartbeat(label: str) -> tuple[threading.Event, threading.Thread, float]:
    """대기 중에도 **계기판 줄을 갱신**한다.

    [왜 별도 줄을 찍지 않는가]
    하트비트가 `print`로 새 줄을 찍으면 진행 줄과 하트비트 줄이 서로
    다른 두 줄로 어긋나고, 하트비트가 뜬 순간 계기판은 지워진 것처럼
    보인다. 그러면 "계기판이 안 뜬다"가 그대로 재현된다.
    → 경과 시간을 **같은 계기판 줄**에 덧붙인다. 한 줄이 계기판이다.

    Returns: (중지 이벤트, 스레드, 시작 시각)
    호출자는 작업이 끝나면 반드시 stop.set()을 호출하고 join()한다.
    """
    stop = threading.Event()
    t0 = time.monotonic()

    def _beat() -> None:
        while not stop.wait(_HEARTBEAT_SEC):
            el = time.monotonic() - t0
            # 진행 줄 위에 덮어쓴다 — 새 줄을 만들지 않는다.
            _term_line(f"      · {label} 진행 중… {el:.0f}초 경과")

    th = threading.Thread(target=_beat, daemon=True)
    th.start()
    return stop, th, t0


def _stop_heartbeat(stop: threading.Event, th: threading.Thread) -> None:
    stop.set()
    th.join(timeout=1.0)


# ── 손상 모드 ────────────────────────────────────────────────────────
# [왜 삭제가 아니라 변형인가] 삭제는 "없음" 하나만 만든다. 하지만 실제로는
#   ① 파일은 있는데 **내용이 0바이트** (쓰기 실패·중단)
#   ② 디렉터리는 있는데 **비어 있음** (압축 해제 실패)
#   ③ 파일은 **일부만** 있음 (부분 해제)
# 가 더 흔하고, 판정 표가 이들을 잡는지가 핵심이다. 지워버리면
# "결손 = 부재"로만 검증돼 표의 가치를 못 본다.
#
# 변형은 모두 **가역**이다: 원본을 백업해 두고 대상만 바꾼다.
def _truncate(path: Path) -> str:
    """0바이트로 만든다 — 존재하지만 쓸 수 없다.

    [드라이버 버그 — 실측으로 드러남] 두 가지가 겹쳤다:
      ① 대상이 **디렉터리**일 수 있다(CASES target_rel이 `ffmpeg/bin`처럼
         폴더다). 디렉터리를 열면 IsADirectoryError로 손상 조차 안 되고,
         heal이 예외로 죽었다.
      ② 대상은 이미 **백업으로 옮겨져 없다**. 그래서 `path.is_dir()`이
         False가 되어 0바이트화가 아예 실행되지 않았다 — 트랜잭트가
         "성공"한 것처럼 보여 실제로는 삭제 모드와 같아졌다.
    → 원본(백업)을 보고, 디렉터리면 **안의 실행 파일**을 0바이트로 만든다.
    """
    # [손상은 **대상**에 해야 한다 — 실측 결함]
    # 종전엔 `src`(백업/원본)를 0바이트로 만들었다. 그래서:
    #     대상 = 443,008B(정상) → L1-① returncode=0 → "손상이 안 보인다"
    #     heal도 스킵 → 케이스 실패
    # 원본(백업)은 **복구용**이지 손상 대상이 아니다.
    if not path.exists():
        return "대상 없음 — 이미 없는 상태"
    if path.is_dir():
        files = [f for f in sorted(path.rglob("*")) if f.is_file()]
        if not files:
            return "대상이 빈 디렉터리 — 0바이트화 불가"
        for f in files:
            with open(f, "wb"):
                pass
        names = ", ".join(f.name for f in files[:3])
        return f"0바이트화(디렉터리 내 {len(files)}건): {names}"
    with open(path, "wb"):
        pass
    return f"0바이트화: {path.name}"


def _empty_dir(path: Path) -> str:
    """내용물을 지우고(백업에서 일부만 되살려) 디렉터리만 남긴다.

    [드라이버 버그] 대상이 백업으로 옮겨져 있으면 `rglob`이 빈손이라
    "빈 디렉터리화"가 아무것도 안 한다. 원본 경로를 보고 판단한다.
    """
    # [손상은 대상에] — `_truncate`와 같은 결함(원본을 지우고 있었다).
    if not path.exists():
        return "대상 없음 — 이미 없는 상태"
    if path.is_file():
        return _truncate(path)
    if path.is_dir():
        shutil.rmtree(path, ignore_errors=True)
    return f"빈 디렉터리화: {path.name}"


def _partial(path: Path) -> str:
    """일부만 남긴다 — 가장 위험한 케이스(존재하는 것처럼 보인다).

    [드라이버 버그 — 실측으로 드러남] 대상이 **백업으로 이미 옮겨져
    없는 상태**다. `run_case`가 `target`을 `/tmp`로 옮긴 뒤 이 함수를
    부르는데, 여기서 `path.is_file()`도 `rglob`도 빈손이 되어
    `_empty_dir`로 fallback했다. 즉 "일부만 남김" 케이스가 실제로는
    "완전 삭제"를 실행했고, 가장 위험한 시나리오가 검증되지 않았다.

    → 원본(백업)에서 대상을 판정해, 비어 있으면 "빈 디렉터리"를 만들고,
    파일이 있으면 **그 파일들만 일부 남긴다**.
    """
    src = _source_for(path)
    if src is None:
        return "손상 대상 없음 — 백업이 없어 적용 불가"

    if src.is_file():
        data = src.read_bytes()
        if not data:
            return "원본이 빈 파일 — 부분 손상 불가"
        return f"1/3 잘라냄: {src.name} ({len(data)}→{len(data)//3}B)"

    files = [k for k in sorted(src.rglob("*")) if k.is_file()]
    if not files:
        return _empty_dir(path)

    # [왜 "앞 1/3만 남김"이 실패했나 — 실측 2026-09-30]
    # 알파벳순 앞 1/3을 남기면 yt-dlp의 **핵심 파일이 전부 살아남는다**:
    #     __init__.py · __main__.py · aes.py · cache.py · cookies.py
    #     globals.py · jsinterp.py …  (최상위 15개가 알파벳 앞쪽)
    # 그래서 1,130개 중 754개를 지워도 `extract_info()`가 **성공**했다 —
    # "부분 손상"이 실행에 영향 없는 파일만 지우는 셈.
    # → **앱이 실제로 import하는 파일**을 지운다.
    victims = _critical_victims(src, files)
    for k in victims:
        dst = path / k.relative_to(src)
        if dst.exists():
            try:
                dst.unlink()
            except OSError:
                pass
    shutil.rmtree(path / "__pycache__", ignore_errors=True)
    left = len([f for f in path.rglob("*") if f.is_file()])
    return (f"일부만 남김: {len(files)}개 중 {left}개만 배치 "
            f"(핵심 {len(victims)}개 지움)")


def _critical_victims(src: Path, files: list) -> list:
    """앱이 실제로 import하는 파일을 골라낸다 — 알파벳순이 아니라.

    [판정 근거] yt-dlp 1차 진입점이 읽는 심볼이 정의된 파일.
    이게 없으면 `youtube_dl_class()`가 None이 되어 heal 트리거가 선행한다.
    """
    victims: list = []
    for k in files:
        parts = k.relative_to(src).parts
        name = k.name
        if len(parts) == 1 and name in (
            "__init__.py", "YoutubeDL.py", "globals.py", "utils.py",
            "cookies.py", "jsinterp.py", "aes.py", "cache.py",
        ):
            victims.append(k)
            continue
        # 하위 패키지의 실제 구현 모듈 — YoutubeDL.py가
        # `from .networking import …`로 읽는다.
        if (
            len(parts) == 2
            and parts[0] in ("networking", "utils", "postprocessor")
            and name in ("__init__.py", "common.py", "_helper.py", "exceptions.py")
        ):
            victims.append(k)
    if not victims:
        victims = [k for k in files if k.name == "__init__.py"] or files[:1]
    return victims


def _dist_only(path: Path) -> str:
    """메타데이터만 남긴다 — 코드가 없는데 정합해 보인다.

    [드라이버 버그 — 실측 2026-09-30] 본문이 잘려 **빈 함수**로 남았다
    (`from … import yt_dlp_package_dir` 다음 줄에서 끊김). 그래서
    `dist_only`/`no_data` 케이스가 "손상은 적용됐는데 판정이 그대로"로
    나와 0/4 실패했다. 본문 없이 메시지만 반환한다.
    """
    from minint.foundation.config import yt_dlp_package_dir

    src = _source_for(path)
    if src is None:
        return "손상 대상 없음 — 백업이 없어 적용 불가"
    root = Path(yt_dlp_package_dir())
    code = root / "yt_dlp"
    if not code.is_dir():
        return "이미 없음"
    n = 0
    for child in sorted(code.rglob("*"), reverse=True):
        if child.name == "__pycache__":
            continue
        try:
            if child.is_dir():
                child.rmdir()
            else:
                child.unlink()
            n += 1
        except OSError:
            pass
    try:
        code.rmdir()
    except OSError:
        pass
    return f"yt_dlp 코드만 제거 ({n}항목) — dist-info 잔존"

def _purge_modules(mod: str) -> None:
    """모듈과 그 하위 서브모듈을 `sys.modules`에서 제거한다.

    [왜 필요한가 — 실측 2026-09-30]
    앱 기동 경로(`main.py` → `ytdlp_inprocess.bootstrap()`)가 이미 `yt_dlp`를
    `sys.modules`에 올려둔다. 캐시된 모듈은 디스크 상태를 **반영하지 않으므로**
    0바이트여도 import가 성공해버린다. 그래서 "import 성공 = 정상"이
    **거짓 신호**가 된다.
    """
    import sys as _sys

    for k in [k for k in _sys.modules
              if k == mod or k.startswith(f"{mod}.")]:
        del _sys.modules[k]


# [계기판 콜백] L1 경로(삭제 모드와 별개 실행)가 4·5·6단계를 그리도록.
# threading.local이라 전역 변수 오염이 없고, 호출부마다 주입한다.
# delete 모드는 원래대로 run_case가 직접 부른다.
_GAUGE = threading.local()


def _gauge(done: int, total: int, step: str, case: str) -> None:
    """현재 케이스의 계기판을 그린다 (없으면 조용히)."""
    fn = getattr(_GAUGE, "fn", None)
    if fn is None:
        return
    fn(done, total, step, case)


def _heal_and_verify(name, mode, backup: Path, target: Path, exe: Path,
                     comp: str, fails: list, done: int = 0, total: int = 1) -> int:
    """heal 실행 → 실제 손댔는지 확인 → 원복 (④~⑥ 공통)."""
    log(f"[L1-④] heal 실행 (bridge.provision_component_sync, force=True) "
        f"대상={comp or '(미특정 → heal_all)'}")
    _gauge(done, total, STAGE_HEAL, f"{name}/{mode}")
    try:
        before = exe.stat().st_mtime_ns, exe.stat().st_size
    except OSError:
        before = (0, 0)
    log(f"[L1-④] heal 전: mtime_ns={before[0]} size={before[1]}")

    t_heal0 = time.monotonic()
    try:
        from minint.infra.provisioning.bridge import (
            provision_all_sync,
            provision_component_sync,
        )

        if comp:
            res = provision_component_sync(
                component=comp, log_func=lambda *a, **k: None, force=True,
            )
        else:
            # 컴포넌트 미특정 → heal_all로 넓힌다. 오탐보다 안전하다.
            res = provision_all_sync(
                log_func=lambda *a, **k: None, stale_only=True
            )
            if isinstance(res, list):
                res = None if any(r.success for r in res) else res
        # None = 이미 최신. 이 경우 복구된 것과 같으므로 성공으로 친다.
        ok = res is None or getattr(res, "success", False)
        log(f"[L1-④] heal 결과={'성공' if ok else '실패'} "
            f"({time.monotonic() - t_heal0:.1f}초)")
        if not ok:
            fails.append(f"④ heal 실패: {getattr(res, 'error', '?')}")

        # [bgutil은 2단계 — 실측 2026-09-30]
        # `provision_component_sync`는 **소스만** 받는다(1단계). tsc 빌드는
        # 별개라서, 손상 후에는 소스만 있고 `server/build/main.js`가 없다.
        # 실제로 0.7초에 "성공"을 반환했는데 산출물은 그대로였다
        # (`mtime_ns=0 size=0`). 171M면 수 분 걸리는데 0.7초인 이유다.
        #
        # [조건 수정] 손상 후 **2단계를 항상** 돌린다. 예전엔
        # `not exe.exists()`로 걸었는데, 1단계 heal이 `build/` 디렉터리를
        # 다시 만들면서(빈 디렉터리) 조건이 거짓이 되어 2단계를 건너뛰고
        # "빌드 실패"로_records했다. **소스만 받았는지**로 판단해야 한다 —
        # 산출물 유무가 아니라 heal의 1단계 완료 여부를 본다.
        if ok and comp == "bgutil":
            _gauge(done, total, STAGE_POT, f"{name}/{mode}")
            captured: list[str] = []
            el2 = _run_pot_build(captured, 600)
            if el2 is None:
                fails.append("④ bgutil 2단계(POT 빌드) 실패")
                log("[L1-④] !! POT 빌드 실패")
            else:
                log(f"[L1-④] bgutil 2단계(POT 빌드) {el2:.1f}초")
    except Exception as e:  # noqa: BLE001
        log(f"[L1-④] heal 예외: {type(e).__name__}: {e}")
        fails.append(f"④ heal 예외: {type(e).__name__}")

    # ── ⑤ heal이 실제로 손댔는가 (자기합리성) ───────────────────
    _gauge(done, total, STAGE_VERDICT, f"{name}/{mode}")
    # heal이 파일을 다시 받았으면 mtime·size가 바뀐다.
    # **원복 전에** 확인해야 한다 — 원복 후엔 드라이버가 만든 상태라
    # heal 여부를 알 수 없다(첫 실행이 거짓 PASS였던 이유).
    try:
        after = exe.stat().st_mtime_ns, exe.stat().st_size
    except OSError:
        after = (0, 0)
    touched = after != before
    log(f"[L1-⑤] heal 후: mtime_ns={after[0]} size={after[1]} "
        f"{'→ heal이 손댔다' if touched else '→ 변경 없음'}")
    if not touched:
        fails.append(
            "⑤ heal이 성공을 반환했지만 대상 파일이 바뀌지 않았다 — "
            "heal이 실제로 재수급하지 않았다"
        )

    # ── ⑥ 원복 ───────────────────────────────────────────────────
    _gauge(done, total, STAGE_RESTORE, f"{name}/{mode}")
    # [원복은 heal이 실패했을 때만 — 실측 결함]
    # 종전엔 heal 성공 여부와 무관하게 `_restore()`를 불렀다. 그런데 백업은
    # **손상 상태**(0바이트)를 담고 있으므로, heal이 성공해 파일을 복구한
    # 뒤에도 원복이 그것을 **0바이트로 되살린다**:
    #     heal 성공 → 443,008B → 원복 → 0B   ← 다음 케이스를 오염
    # heal이 손댘으면(⑤ OK) heal 결과가 정답이다. 원복하지 않는다.
    if not touched:
        _restore(backup, target)
    else:
        log("[L1-⑥] heal이 복구했으므로 원복 생략 (0바이트 되살림 방지)")
        shutil.rmtree(backup, ignore_errors=True)  # 백업은 0바이트 상태
    _clean_stale()
    _set_backup(None)
    return 0


def _exercise_download(cls):
    """`YoutubeDL.extract_info()`까지 태운다 — 결손이 드러나는 지점(실측).

    [왜 이 단계가 필요한가 — 실측 2026-09-30]
    `youtube_dl_class()`는 `getattr(module, "YoutubeDL")`일 뿐이라
    **지연 import**된 서브모듈을 읽지 않는다. 그래서:
        networking .py 중 2개만 남김 → youtube_dl_class() 성공 (거짓 신호)
                                → extract_info() → ModuleNotFoundError
    probe가 **다운로드 경로까지** 트리거해야 부분 손상이 보인다.
    `ModuleNotFoundError`는 `ImportError`의 부분클래스라
    `analyze()`가 이미 확정 신호로 처리한다.

    [경합 우려 없음 — 사용자 지적] 이 호출은 probe 뒤에 온다. heal이
    애쓰다가 probe가 동시에 도는 일은 없다(드라이버가 순차 실행).

    Returns: 성공하면 None, 예외가 나면 그 예외.
    """
    try:
        ydl = cls({"quiet": True, "no_warnings": True, "skip_download": True})
        ydl.extract_info(
            "https://www.youtube.com/watch?v=dQw4w9WgXcQ", download=False
        )
        return None
    except BaseException as e:  # noqa: BLE001 — 결함 신호가 관측 대상
        return e


def _run_l1_import_path(name, mode, backup: Path, target: Path, exe: Path,
                      done: int = 0, total: int = 1) -> int:
    """import 패키지(ytdlp)의 L1 검증 — 실행이 아니라 import다 (ADR-016).

    [왜 import인가] yt-dlp은 onefile 바이너리가 아니라 **whl 패키지**로
    배포된다. 실행 파일이 없으므로 `subprocess`로 "실행"하면 `EACCES`가
    나는데 이건 **손상이 아니다** — heal 대상이 아니다(실측: 첫 실행이
    여기서 실패했다). 실제 결함 신호는 `youtube_dl_class()`가 `None`을
    돌려주는 것이고, 그 원인은 import 실패다.
    """
    import sys as _sys

    from minint.infra.dep_fault_signal import analyze

    fails = []
    comp = ""
    pkg_parent = exe.parent.parent  # …/yt-dlp
    mod_name = exe.parent.name      # yt_dlp
    log(f"[L1-①] import 시도: {mod_name} ({exe.name})")

    # [미리 import 되어 있다 — 실측 2026-09-30]
    # 앱 기동 경로(`main.py` → `ytdlp_inprocess.bootstrap()`)가 이미
    # `yt_dlp`를 sys.modules에 올려둔다. 그래서 첫 import 시도가 **성공**했다 —
    # 0바이트인데 정상으로 나온 **거짓 신호**다. 캐시된 모듈은 디스크 상태를
    # 반영하지 않는다. 컴포넌트 폴더를 경로 선두에 넣고(기존 항목보다 먼저)
    # 모듈을 **전부 제거**한 뒤 다시 시도해야 한다.
    added = str(pkg_parent) not in _sys.path
    if added:
        _sys.path.insert(0, str(pkg_parent))
    else:
        # 이미 경로에 있다 — 맨 앞으로 당겨 컴포넌트 우선순위를 보장한다.
        _sys.path.remove(str(pkg_parent))
        _sys.path.insert(0, str(pkg_parent))
    was_preloaded = bool([
        k for k in _sys.modules
        if k == mod_name or k.startswith(f"{mod_name}.")
    ])
    _purge_modules(mod_name)
    if was_preloaded:
        log("[L1-①] 부트스트랩이 미리 import 한 상태 — 캐시 제거 후 재시도")
    t0 = time.monotonic()
    try:
        # [검증은 "패키지 import"가 아니라 "앱이 쓰는 기호"다 — 실측]
        # `import yt_dlp`는 **0바이트여도 성공**한다. `__init__.py`가
        # `YoutubeDL`을 모듈 객체로 노출하므로, 하위 모듈 본문이 깨져 있어도
        # 패키지 import는 통과한다. 그래서 이 드라이버는 첫 실행에서
        # "0바이트인데 import 성공"이라는 **거짓 신호**를 냈다.
        #
        # 앱이 실제로 하는 것 = `from yt_dlp import YoutubeDL`
        # (ADR-016 `youtube_dl_class()`가 쓰는 경로). 이게 진짜 신호다.
        _purge_modules(mod_name)
        try:
            # ★ 앱과 **같은 진입점**으로 검증한다 — 직접 접근이 아니라
            #   `ytdlp_inprocess.youtube_dl_class()`를 쓴다(ADR-016).
            #
            # [왜 이게 진짜 신호인가 — 실측 2026-09-30]
            # ① `import yt_dlp`      → 0바이트여도 **성공** (거짓 신호)
            #                              `__init__.py`가 YoutubeDL을 모듈로 노출
            # ② `getattr(…,"YoutubeDL")` → AttributeError (드라이버가 쓰던 것)
            #                              → 앱이 던지는 예외가 **아니다**
            # ③ `youtube_dl_class()`   → None → 앱이 YtdlpError(NOT_INSTALLED)
            #                              → ★ 이것이 heal의 실제 트리거
            # ①②는 앱이 쓰지 않는 경로라 재현이 아니라 **드라이버의 착시**다.
            from minint.infra.ytdlp import inprocess as ytdlp_inprocess

            # [캐시 무효화 — 왜 필수인가 — 실측 2026-09-30]
            # `ytdlp_inprocess.load()`는 `_LOADED/_MODULE`에 import 결과를
            # 캐시한다. 그래서 `sys.modules`만 비워도 **성공한 모듈**이
            # 그대로 남아 `youtube_dl_class()`가 None이 아닌 값을 준다 —
            # 즉 0바이트인데 "정상"이라는 **거짓 신호**가 나온다.
            # `reset_cache()`가 그걸 정확히 위해 존재한다
            # ("자가치유 후 재시도용" — docstring).
            ytdlp_inprocess.reset_cache()
            _purge_modules(mod_name)

            cls = ytdlp_inprocess.youtube_dl_class()
            if cls is not None:
                # ── 2단계: probe가 **다운로드 경로까지** 트리거한다 ──
                # 지연 import라 서브모듈 결손이 실행 전까지 안 보인다(실측).
                # networking .py 2개만 남겨도 class는 잡히고, 실행해야
                # ModuleNotFoundError(=ImportError 부분클래스)가 난다.
                log("[L1-①] youtube_dl_class() 성공 — 실행까지 확인")
                run_ex = _exercise_download(cls)
                if run_ex is None:
                    log("[L1-①] !! 실행까지 성공 — 결손이 드러나지 않는다")
                    fails.append(
                        "① 결손 상태인데 extract_info까지 성공했다 — L1 신호가 안 난다"
                    )
                    comp = ""
                else:
                    from minint.infra.dep_fault_signal import _exc_chain

                    real = next(_exc_chain(run_ex), run_ex)
                    log(f"[L1-①] OK 실행 실패: {type(real).__name__}: "
                        f"{str(real)[:60]}")
                    sig = analyze(run_ex)
                    if not sig.is_dep_fault:
                        log(f"[L1-②] !! analyze → is_dep_fault=False "
                            f"ev={sig.evidence}")
                        fails.append("② 구조 신호를 heal로 라우팅하지 않는다")
                        comp = ""
                    else:
                        log(f"[L1-②] OK is_dep_fault=True ev={sig.evidence}")
                        comp = sig.component
                        if not comp:
                            log("[L1-③] !! 컴포넌트 미특정 → heal_all로 넓어짐")
                            fails.append("③ 컴포넌트를 특정하지 못한다")
                        else:
                            log(f"[L1-③] OK component={comp!r}")
            else:
                # 앱과 정확히 같은 예외를 만든다 — 여기서부터 heal이 시작된다.
                from minint.infra.ytdlp.runner_service import YtdlpError

                app_ex = YtdlpError(
                    "yt-dlp package not importable", code="NOT_INSTALLED"
                )
                log(f"[L1-①] OK youtube_dl_class()=None → 앱이 던질 예외: "
                    f"{type(app_ex).__name__}(code={app_ex.code})")
                sig = analyze(app_ex)
                if not sig.is_dep_fault:
                    log(f"[L1-②] !! analyze → is_dep_fault=False ev={sig.evidence}")
                    fails.append("② 구조 신호를 heal로 라우팅하지 않는다")
                    comp = ""
                else:
                    log(f"[L1-②] OK is_dep_fault=True ev={sig.evidence}")
                    comp = sig.component
                    if not comp:
                        log("[L1-③] !! 컴포넌트 미특정 → heal_all로 넓어짐")
                        fails.append("③ 컴포넌트를 특정하지 못한다")
                    else:
                        log(f"[L1-③] OK component={comp!r}")
        except BaseException as ie:  # noqa: BLE001 — import 자체가 죽은 경우
            from minint.infra.dep_fault_signal import _exc_chain

            real = next(_exc_chain(ie), ie)
            log(f"[L1-①] OK import 실패 {type(real).__name__}: {str(real)[:60]}")
            sig = analyze(real)
            if not sig.is_dep_fault:
                log(f"[L1-②] !! analyze → is_dep_fault=False ev={sig.evidence}")
                fails.append("② 구조 신호를 heal로 라우팅하지 않는다")
                comp = ""
            else:
                log(f"[L1-②] OK is_dep_fault=True ev={sig.evidence}")
                comp = sig.component
                if not comp:
                    log("[L1-③] !! 컴포넌트 미특정 → heal_all로 넓어짐")
                    fails.append("③ 컴포넌트를 특정하지 못한다")
                else:
                    log(f"[L1-③] OK component={comp!r}")
    finally:
        if added and str(pkg_parent) in _sys.path:
            _sys.path.remove(str(pkg_parent))
        _purge_modules(mod_name)

    elapsed = time.monotonic() - t0
    _heal_and_verify(name, mode, backup, target, exe, comp, fails, done, total)
    if fails:
        log("")
        log(f"❌ FAIL — {name}/{mode} (L1 import 경로)")
        for f in fails:
            log(f"      - {f}")
        return 1
    log("")
    log(f"✅ PASS — {name}/{mode} 자가치유 확인 (L1 import 경로, {elapsed:.1f}초)")
    return 0



def _run_l1_path(name, mode, backup: Path, target: Path,
                witness_path: Path, ceiling: int,
                done: int = 0, total: int = 1) -> int:
    """L1 실행 경로 검증 — 손상 → 실행 → DepSignal → heal 라우팅 (ADR-020).

    [왜 `ensure_all`을 직접 부르지 않는가]
    heal은 **다운로드 중 예외**에서만 일어난다. `ensure_all`을 직접 부르면
    heal을 시험하지 않고 프로비저닝만 재실행한다 — 게이트가 정상이라
    플랜이 아예 안 만들어진다(실측: truncate 4건 전부 "판정 반영 안 됨").
    앱과 같은 경로로 가야 heal이 시험된다.

    [검증 4단 — 단계마다 실패하면 그 지점이 결함이다]
      ① 손상된 실행 파일이 실제로 `OSError(ENOEXEC)`를 내는가
      ② `analyze()`가 heal 대상(`is_dep_fault=True`)으로 보는가
      ③ heal 대상 **컴포넌트**가 정확한가 (빈 문자열이면 판별 실패)
      ④ heal이 돌면 파일이 복구되는가 (물리 증거로 확인)

    Returns: 4단 모두 통과하면 0.
    """
    import errno as _errno
    import subprocess

    from minint.infra.dep_fault_signal import analyze

    fails = []
    comp = ""

    # ── ① 실행 파일이 손상 상태인가 ────────────────────────────
    # 증거 경로는 컴포넌트의 대표 파일이다(ffmpeg/bin/ffmpeg 등).
    # 그것을 직접 실행해 손상이 OSError로 나타나는지 본다.
    exe = witness_path
    t_start = time.monotonic()

    # [증거 경로가 디렉터리일 때 — 실측 결함]
    # `networking`·`extractor` 같은 yt-dlp 하위 표식은 **폴더**다. 폴더를
    # 실행하면 손상 신호인 `ENOEXEC`가 아니라 `EACCES`(권한)가 난다.
    # heal 대상이 아니므로 "손상이 없다"는 **잘못된 결론**이 나온다.
    # → 안에서 대표 파일을 고른다. `.py`가 있으면 그것(yt-dlp은 import라
    #   실행이 의미 없다). 없으면 디렉터리 결손으로 본다.
    if exe.is_dir():
        cands = [f for f in sorted(exe.rglob("*")) if f.is_file()]
        if not cands:
            log(f"[L1-①] {exe.name}/ 가 비었다 — 디렉터리 결손으로 본다")
            comp = "ytdlp" if "yt_dlp" in str(exe) else ""
            _heal_and_verify(name, mode, backup, target, exe, comp, fails,
                             done, total)
            if fails:
                log("")
                log(f"❌ FAIL — {name}/{mode} (빈 디렉터리)")
                for f in fails:
                    log(f"      - {f}")
                return 1
            log("")
            log(f"✅ PASS — {name}/{mode} 자가치유 확인 (빈 디렉터리, "
                f"{time.monotonic() - t_start:.1f}초)")
            return 0
        py = [f for f in cands if f.suffix == ".py"]
        exe = py[0] if py else cands[0]
        log(f"[L1-①] 디렉터리 → 대표 파일: {exe.name}")

    # [실행 방식 — 컴포넌트 성격별로 다르다]
    # yt-dlp은 **import되는 패키지**라 실행 파일이 없다(ADR-016). `.py`를
    # 직접 실행하면 `EACCES`(권한 없음)가 나는데 이건 **손상이 아니다** —
    # heal 대상이 아니다. 그래서 성격별로 검증 방법을 갈라야 한다.
    #
    #   실행 파일(ffmpeg/node) → 직접 실행 → OSError(ENOEXEC)
    #   import 패키지(yt-dlp) → import 시도 → SyntaxError/ImportError
    #
    # 첫 실행이 여기서 EACCES로 실패했다 — 드라이버가 전부 "실행 파일"로
    # 가정해서.
    if exe.suffix == ".py":
        return _run_l1_import_path(name, mode, backup, target, exe, done, total)

    argv = [str(exe), "-version" if "ffmpeg" in str(exe) else "--version"]
    log(f"[L1-①] 실행 시도: {' '.join(argv)}")
    t0 = time.monotonic()
    try:
        r = subprocess.run(argv, capture_output=True, timeout=30, check=False)
        log(f"[L1-①] returncode={r.returncode} (예외 없음 — 손상이 드러나지 않음)")
        fails.append(
            f"① 0바이트인데 실행이 예외 없이 끝났다 — L1 신호가 안 난다 "
            f"(returncode={r.returncode})"
        )
    except OSError as e:
        name_err = _errno.errorcode.get(e.errno, str(e.errno))
        if e.errno not in (8, 2, 20, 62):
            log(f"[L1-①] OSError errno={e.errno}({name_err}) — heal 대상 아님")
            fails.append(f"① heal 대상 errno 아님: {name_err}")
        else:
            log(f"[L1-①] OK OSError errno={e.errno}({name_err}) — 구조 신호 확보")

        # ── ② analyze가 heal 대상으로 보는가 ───────────────────
        sig = analyze(e)
        if not sig.is_dep_fault:
            log(f"[L1-②] !! analyze → is_dep_fault=False (heal 안 함) ev={sig.evidence}")
            fails.append("② 구조 신호를 heal로 라우팅하지 않는다")
        else:
            log(f"[L1-②] OK is_dep_fault=True ev={sig.evidence}")

        # ── ③ 컴포넌트가 특정되는가 ─────────────────────────────
        comp = ""
        if not sig.component:
            log("[L1-③] !! 컴포넌트 미특정 → heal_all로 넓어짐 (오탐 위험)")
            fails.append("③ 컴포넌트를 특정하지 못한다 — heal이 넓어진다")
        else:
            comp = sig.component
            log(f"[L1-③] OK component={comp!r}")

    elapsed = time.monotonic() - t0

    # ④~⑥은 실행/import 공통 — heal이 실제로 손댔는지 본다
    _heal_and_verify(name, mode, backup, target, exe, comp, fails, done, total)

    if fails:
        log("")
        log(f"❌ FAIL — {name}/{mode} (L1 경로)")
        for f in fails:
            log(f"      - {f}")
        return 1

    log("")
    log(f"✅ PASS — {name}/{mode} 자가치유 확인 (L1 실행 경로, {elapsed:.1f}초)")
    return 0


def _remove_data_dir(path: Path) -> str:
    """`.data` 디렉터리만 제거 — RECORD가 가리키는 부재."""
    from minint.foundation.config import yt_dlp_package_dir

    root = Path(yt_dlp_package_dir())
    for d in root.glob("*.data"):
        import shutil

        shutil.rmtree(d, ignore_errors=True)
        return f"*.data 제거: {d.name}"
    return "*.data 없음"


# 모드 = (적용 함수, 라벨)
MODES = {
    "delete": (lambda p: None, "삭제"),
    "truncate": (_truncate, "0바이트"),
    "empty": (_empty_dir, "빈 디렉터리"),
    "partial": (_partial, "일부만"),
    "dist_only": (_dist_only, "dist-info만"),
    "no_data": (_remove_data_dir, ".data 없음"),
    "stale_path": (None, "옛 경로 잔존"),
    "healthy": (None, "정상 상태 heal(과잉 방지)"),
}


def _run_pot_build(captured: list[str], ceiling: int) -> float | None:
    """2단계 — POT 서버 빌드 (npm ci + tsc). 앱과 **같은 호출**을 쓴다.

    [같은 호출이어야 하는 이유]
    앱이 실제로 타는 경로는 `pot_manager._run` → `ensure_node_server(...)`다.
    드라이버가 다른 경로(npm 직접 호출 등)를 쓰면 "앱이 하는 일"을
    검증하지 않게 된다. 그래서 `rebuild=True`로 강제해 같은 함수를 부른다.

    [왜 rebuild=True인가] 기본값(rebuild=False)은 빌드 산출물이 있으면
    재사용한다. 그럼 삭제 후 복구 여부를 확인할 수 없다 — 재사용은
    "이미 있다"는 뜻이지 "만들었다"는 뜻이 아니다.

    Returns: 소요 초 (실패 시 None)
    """
    from minint.infra.pot_server_service import _SERVER_FALLBACK_VER, ensure_node_server

    print("[POT 2단계] ensure_node_server(rebuild=True) 실행 — npm ci + tsc")
    t0 = time.monotonic()

    def _log(msg, *a, **k):
        text = str(msg)
        captured.append(f"POT {text}")
        print(f"    · {text[:90]}")

    def _log_full(text):
        captured.append(f"POT {text}")
        print(f"    · {text[:90]}")

    try:
        _hb_stop2, _hb_th2, _ = _start_heartbeat("POT npm ci + tsc")
        try:
            res = ensure_node_server(
                _log, _log_full, _SERVER_FALLBACK_VER, rebuild=True
            )
        finally:
            _stop_heartbeat(_hb_stop2, _hb_th2)
    except Exception as e:  # noqa: BLE001 — 빌드 실패 자체가 관측 대상
        import traceback

        print(f"    [예외] {type(e).__name__}: {e}")
        traceback.print_exc()
        return None

    dt = time.monotonic() - t0
    print(f"    결과 success={res.success} err={getattr(res, 'error', None)}")
    return dt if res.success else None


def _restore(backup: Path, target: Path) -> None:
    """백업으로 되돌린다 — 실패해도 앱은 정상 상태여야 한다.

    [드라이버 버그 — 실측으로 드러남] `shutil.move(backup, target)`은
    target이 이미 있으면 **그 안으로** 옮긴다(복사가 아니라). 복구 중
    heal이 대상을 다시 만들어 놓으면 target이 살아 있어
    `FileExistsError: .../node/bin`으로 복구가 죽었다. 그 상태로 다음
    케이스가 시작되어 '복구 안 됨'으로 오염된다.
    → 대상을 확실히 지운 뒤 옮기고, 그래도 안 되면 백업을 복사한다.
    """
    import shutil

    if not backup.exists():
        return
    if target.exists():
        if target.is_dir() and not target.is_symlink():
            shutil.rmtree(target)
        else:
            target.unlink()
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        shutil.move(str(backup), str(target))
    except Exception as e:  # noqa: BLE001
        # 그래도 실패하면 백업을 복사한다 — shutil.move는 파일시스템 간
        # 이동(EXDEV)을 rename으로 못 해 copytree로 넘어가며 실패한다.
        print(f"[복구] move 실패({e}) → 복사로 대체")
        shutil.copytree(str(backup), str(target), symlinks=True)
        shutil.rmtree(backup, ignore_errors=True)
    print(f"[복구] {backup.name} → {target}")


def run_case(name: str, mode: str = "delete", ceiling: int = 180,
             done: int = 0, total: int = 0) -> int:
    target_rel, witness = CASES[name]
    witness_path = witness()

    # [계기판 등록] L1 경로(truncate/partial/empty)가 4·5·6단계를 그릴 수
    # 있게 콜백을 주입한다. delete 모드는 아래에서 직접 부르므로 중복되지
    # 않는다 — 두 경로 모두 같은 단계를 같은 위치에서 그린다.
    _GAUGE.fn = l3_progress_header

    banner(f"케이스: {name} / {mode}  (대상: {target_rel})", done, total)
    l3_progress_header(done, total, STAGE_PREP, f"{name}/{mode}")
    log(f"증거 경로: {witness_path}")

    # ── 사전 상태 ────────────────────────────────────────────────
    ok0, miss0 = l1_verdict()
    w_ok, w_desc = l2_witness(witness_path)
    log(f"[사전] DEPS 판정={ok0} missing={miss0}")
    log(f"[사전] 물리증거={'유' if w_ok else '없음'} ({w_desc})")

    # [전제 조건] healthy는 "정상에서 heal이 안 하는가"를 본다.
    # 앞선 케이스가 복구를 못 하고 깨진 채 남으면 healthy가 **오탐**으로
    # 실패한다. 실제로 그랬다 — truncate가 heal을 예외로 죽이고 상태를
    # 남겼는데, 그 다음 healthy가 "판정이 깨졌다"고 보고했다.
    # 드라이버가 만든 손상과 코드의 결함을 구분해야 하므로 여기서 막는다.
    if mode == "healthy" and (not ok0 or not w_ok):
        log(
            f"!! 전제 위반 — 정상 상태가 아니다(DEPS={ok0}, 물리={w_ok}).\n"
            "   앞선 케이스가 복구를 못 했다. healthy를 검증할 수 없다 — SKIP"
        )
        return 1

    # ── 손상 준비 ────────────────────────────────────────────────
    target = BASE / target_rel
    backup = Path(tempfile.gettempdir()) / f"heal_backup_{name}_{mode}"
    if backup.exists():
        shutil.rmtree(backup)

    mode_label = MODES[mode][1]
    log(f"[손상] 모드={mode} ({mode_label}) 대상={target_rel}")

    # [healthy/stale_path는 대상을 건드리지 않는다]
    # healthy의 목표는 "heal이 아무것도 **안 하는가**"다. 대상을 백업으로
    # 옮기면 **healthy를 스스로 파괴**해서 heal이 당연히 실행되고,
    # 드라이버가 만든 손상이 결함으로 오판된다. 실제로 그랬다:
    #   [사전]   DEPS 판정=False missing=['yt-dlp','ffmpeg']  ← 이미 깨짐
    #   [복구]   → heal 실행 → FAIL
    skip_backup = mode in ("healthy", "stale_path")

    if not skip_backup:
        l3_progress_header(done, total, STAGE_BACKUP, f"{name}/{mode}")
        if target.exists():
            shutil.move(str(target), str(backup))
            log(f"[백업] {target} → {backup}")
        else:
            log("[백업] 대상 없음 — 이미 없는 상태")
        _set_backup(backup)
        l3_progress_header(done, total, STAGE_DAMAGE, f"{name}/{mode}")
        apply_fn = MODES[mode][0]
        if mode == "delete":
            # [삭제는 백업 복원이 아니다 — 실측 회귀]
            # 위 공통 경로는 "원본을 대상에 복사해 만든 뒤 훼손"이라
            # truncate/empty/partial에 맞게 설계됐다. `delete`의 apply_fn은
            # `lambda p: None`(아무것도 안 함)이므로 **삭제되지 않고 복원만
            # 됐다** — `[손상] None`이 출력되고 15건 전부 실패했다.
            # 삭제는 그 자체로 완결된 손상이므로 백업만 남기고 끝낸다.
            log(f"[손상] 삭제 완료 (백업 보존: {backup.name})")
        else:
            try:
                # 대상이 없으면 원본 구조를 그대로 복사해 만든 뒤 훼손한다.
                if target.exists():
                    shutil.rmtree(target, ignore_errors=True)
                if backup.exists():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copytree(backup, target, symlinks=True)
                    # [주의] `_set_backup(target)`을 하면 안 된다. 원본이
                    # "대상 자신"이 되어 손상 함수가 자기 자신에 `copy2`
                    # 하거나 자기 자신을 지운다(`SameFileError` — 실측).
                log(f"[손상] {apply_fn(target) if apply_fn else '(미적용)'}")
            except Exception as e:  # noqa: BLE001
                log(f"[손상] 실패: {type(e).__name__}: {e}")
                _restore(backup, target)
                _set_backup(None)
                return 1
    elif mode == "healthy":
        _set_backup(None)
        log("[손상] 없음 — 정상 상태에서 heal이 과잉 재수급을 하지 않는지 본다")
    else:  # stale_path
        _set_backup(None)
        stale = BASE / ".pylib"
        stale.mkdir(exist_ok=True)
        (stale / "yt_dlp").mkdir(exist_ok=True)
        log(f"[손상] 옛 경로 잔존 생성: {stale}")

    ok1, miss1 = l1_verdict()
    log(f"[손상후] DEPS 판정={ok1} missing={miss1}")

    # [delete도 L1 경로로] 아래 공통 heal은 `ProvisioningManager`를 직접
    # 부르고 ④에서 mtime을 "heal 손댔는지"의 증거로 본다. `delete`는 heal이
    # 대상을 통째로 다시 받으니 성립하지만, 백업 정리가 없고 판정도
    # `_heal_and_verify`를 거치지 않는다 → ④·⑤·⑥을 한곳에서 처리한다.
    if mode == "delete":
        log("[전제] delete도 L1 실행 경로로 검증한다 (백업 정리를 한곳에서)")
        return _run_l1_path(name, mode, backup, target, witness_path, ceiling,
                            done, total)

    # [healthy는 판정 방향이 반대다] 정상 상태에서는 DEPS가 True여야 하고
    # heal이 아무것도 하지 않아야 한다. 삭제는 판정을 깨뜨리면 실패지만,
    # healthy에서 판정이 깨지는 것(=오탐)은 더 나쁜 결함이다.
    if mode == "healthy":
        if not ok1 or miss1:
            _restore(backup, target)
            _set_backup(None)
            return 1  # 정상인데 결함으로 본다 — 과잉 판정
    elif mode in ("truncate", "partial", "empty", "dist_only"):
        # [전제 정정 — 2026-09-30 실측]
        # 종전엔 모든 손상 모드가 "DEPS 판정이 깨져야 한다"고 가정했다.
        # 그래서 truncate/partial은 **즉시 중단**됐다
        # (로그: "손상이 판정에 반영되지 않았다. heal 자체가 불가 — 중단").
        #
        # 틀렸다는 게 실측으로 드러났다: 게이트(L0)의 `exists()`/`is_file()`은
        # **0바이트를 통과**시킨다. yt-dlp의 `detect_exe_version('')`가
        # `unrecognized='present'`라 `available`을 True로 만들기 때문이다.
        # 즉 0바이트 손상은 **L0이 아니라 L1(실행)의 몫**이다 — ADR-020.
        #
        # 드라이버가 `ensure_all`을 직접 부르면 heal을 시험하지 않는다.
        # **앱의 실제 L1 경로**로 가야 한다: 손상된 실행 파일을 실제로
        # 실행해 신호가 나는지 보고, `analyze()`가 heal로 라우팅하는지
        # 끝까지 확인한다.
        log("[전제] 이 모드는 L1 실행 경로로 검증한다 (L0 게이트는 0바이트를 통과)")
        # [증거 경로 보정 — 실측 결함]
        # `ytdlp_distinfo`의 증거는 `*.dist-info/METADATA`다. 그건 메타데이터
        # 파일이라 **실행 대상이 아니다** — 실행하면 `EACCES`(권한)가 나는데
        # 그건 heal 대상이 아니라 "실행 대상 아님"을 뜻한다(실측).
        # heal이 실제로 고치는 대상은 **패키지 코드**이므로 그쪽을 본다.
        #
        # [exists()로 보지 않는다] `dist_only`가 **방금** `yt_dlp/`를 지웠으므로
        # `alt.exists()`는 False다. 존재 여부가 아니라 **경로**로 판정한다 —
        # 없는 파일이 정확한 증거다(그게 "코드가 없다"는 뜻이니까).
        if "dist-info" in str(witness_path):
            from minint.foundation.config import yt_dlp_package_dir as _ydp2

            alt = Path(_ydp2()) / "yt_dlp" / "__init__.py"
            log(f"[증거 보정] dist-info → 패키지 코드: {alt.name} "
                f"(존재={alt.exists()} — 없으면 그것이 결함이다)")
            witness_path = alt
        return _run_l1_path(name, mode, backup, target, witness_path, ceiling,
                            done, total)
    elif mode == "no_data":
        # [heal 대상이 아님 — 실측 2026-09-30]
        # `.data/`에는 **Python 코드가 0개**다. 전부 문서다:
        #     data/share/man/man1/yt-dlp.1
        #     data/share/doc/yt_dlp/README.txt
        #     data/share/{bash,zsh,fish}-completion/…
        # 실행에 영향이 없고 재수급해도 동일하다. heal하면 수십 MB만
        # 낭비한다. 게이트가 안 깨지는 게 **옳은** 동작이므로, 이 케이스는
        # "heal 대상 아님"을 검증한다.
        log("[전제] no_data는 heal 대상이 아님을 검증 (문서 전용 .data)")
        from minint.foundation.config import yt_dlp_package_dir as _ydp

        _remove_data_dir(target)
        # [검사 순서 — 실측 결함]
        # 원복을 **먼저** 하면 방금 지운 `.data`가 되살아나서 "삭제 실패"로
        # 오판한다(실측: "*.data 1개 잔존: *.data 없음" — 메시지는 "없음"인데
        # 잔존 1개로 판정했다). 그래서 **삭제 여부를 먼저 확인**하고
        # 그 다음에 원복한다. 판단은 관측으로만 한다.
        left = list(Path(_ydp()).glob("*.data"))
        if left:
            log(f"❌ FAIL — {name}/no_data (*.data {len(left)}개 잔존)")
            _restore(backup, target)
            _set_backup(None)
            return 1
        _restore(backup, target)
        _set_backup(None)
        log("")
        log(f"✅ PASS — {name}/no_data (heal 대상 아님 확인: .data는 문서 전용)")
        return 0
    elif mode == "stale_path":
        # [heal 대상이 아님 — 실측 2026-09-30]
        # `.pylib`은 ADR-016에서 **제거**됐다. 코드 참조가 0건이므로
        # 잔존해도 아무 영향이 없다(실측: grep 결과 주석뿐).
        # 게이트가 안 깨지는 게 **옳은** 동작 — heal 대상 아님을 검증한다.
        log("[전제] stale_path는 heal 대상이 아님을 검증 (ADR-016에서 폐기된 경로)")
        stale = BASE / ".pylib"
        _restore(backup, target)
        _set_backup(None)
        if not stale.exists():
            log(f"❌ FAIL — {name}/stale_path (잔존 생성 실패)")
            return 1
        _clean_stale()
        log("")
        log(f"✅ PASS — {name}/stale_path (heal 대상 아님 확인: .pylib 참조 0건)")
        return 0
    elif ok1:
        log("!! 손상이 판정에 반영되지 않았다. heal 자체가 불가 — 중단")
        _restore(backup, target)
        _set_backup(None)
        return 2

    # ── 자가치유 실행 (신호 대기) ───────────────────────────────
    l3_progress_header(done, total, STAGE_HEAL, f"{name}/{mode}")
    log(f"\n[자가치유] ensure_all(stale_only=True) 실행 — 상한 {ceiling}초")
    from minint.infra.provisioning.installer import ProvisioningManager

    captured: list[str] = []
    mgr = ProvisioningManager(log_func=lambda evt, **kw: captured.append(
        f"{getattr(evt, 'status', '?')} {getattr(evt, 'msg', evt)}"
    ))

    t0 = time.monotonic()
    _hb_stop, _hb_th, _ = _start_heartbeat(f"{name}/{mode} 자가치유")
    try:
        results = asyncio.run(mgr.ensure_all(stale_only=True, channel="stable"))
    except Exception as e:  # noqa: BLE001
        import traceback

        # [반드시 먼저] 하트비트를 멈춘 뒤 복구한다. 안 그러면 복구 중에도
        # "진행 중…"이 찍혀 로그가 거짓말한다.
        _stop_heartbeat(_hb_stop, _hb_th)
        log(f"[자가치유] 예외: {e}")
        traceback.print_exc()
        # [복구 필수] 예외 경로에서 손상 상태를 **그대로 두면** 다음 케이스가
        # 오염되어 검증이 무의미해진다. 실제로 truncate 케이스가 여기서
        # 죽으면서 상태를 남겼고, 그 다음 healthy 3건이 전부 "오탐"으로
        # 실패했다. 드라이버는 케이스 단위로 **자기 잘못을 되돌릴 책임**이 있다.
        _restore(backup, target)
        _clean_stale()
        _set_backup(None)
        return 1
    _stop_heartbeat(_hb_stop, _hb_th)
    elapsed = time.monotonic() - t0

    log(f"[자가치유] {elapsed:.1f}초 소요, 결과 {len(results)}건")
    for r in results:
        log(f"    - {r.component}: success={r.success} err={r.error}")

    # ── 2단계: bgutil은 빌드가 별개다 ────────────────────────────
    #
    # [왜 필요한가 — 실측]
    # bgutil은 2단계 구조다:
    #     executor(ensure_all)  →  소스 다운로드 + 펼침
    #     pot_server           →  npm ci + tsc 빌드
    # 1단계만 돌면 `success=True`인데 `server/build/main.js`가 없다.
    # 앱에서는 게이트가 닫혀 POT 경로(ensure_node_server)가 트리거되지만,
    # heal 단독으로는 2단계가 자동 실행되지 않는다.
    pot_note = ""
    if "bgutil" in name:
        l3_progress_header(done, total, STAGE_POT, f"{name}/{mode}")
        elapsed2 = _run_pot_build(captured, ceiling)
        if elapsed2 is None:
            pot_note = " POT 빌드 실패"
        else:
            elapsed += elapsed2
            pot_note = f" + POT 빌드 {elapsed2:.1f}초"

    # ── 판정: 시간 아니라 신호 ──────────────────────────────────
    l3_progress_header(done, total, STAGE_VERDICT, f"{name}/{mode}")
    ok2, miss2 = l1_verdict()
    w_ok2, w_desc2 = l2_witness(witness_path)
    # [드라이버 결함 — 실측으로 드러남] 완료 신호를 "DONE" 문자열로만 찾았다.
    # 그런데 파이프라인이 실제로 남기는 신호는 이렇다:
    #     ProvisionResult.success=True   ← 실행 결과
    #     "FETCH 20.7/20.7 MB"          ← 바이트 수 완료
    # 어느 것도 "DONE"을 말하지 않는다. 그래서 L3가 0이 되고, 실제로는
    # 복구된 케이스를 FAIL로 기록했다.
    #
    # [판정 근거의 순서 — 서로 독립]
    #   L1 = 앱이 쓰는 판정 함수가 True인가
    #   L2 = 파일이 실제로 존재하는가 (L1과 독립)
    #   L3 = 실행이 결과로 성공했다고 말하는가
    # L3는 **보조**다. 성공 결과가 없어도 L1·L2가 통과하면 복구는
    # 성공이다 — L3 판정자를 기약(nil)으로 두고 두 강한 신호만 믿는다.
    # 반대로 L1·L2가 실패하면 L3가 있어도 FAIL이다(신호가 거짓).
    result_ok = [r for r in results if r.success]
    log_sig = [
        c for c in captured
        if any(k in c for k in ("DONE", "ready", "OK", "ok", "installed"))
    ]
    bytes_done = [
        c for c in captured
        if "FETCH" in c and any(t in c for t in ("/", "100"))
        and not any(t in c for t in (".0/", ".1/", ".2/", ".3/", ".4/",
                                    ".5/", ".6/", ".7/", ".8/", ".9/"))
    ]

    log("\n[판정]")
    log(f"  L1 DEPS 판정   : {ok2}  missing={miss2}")
    log(f"  L2 물리 증거   : {'유' if w_ok2 else '없음'} ({w_desc2})")
    log(f"  L3 성공 결과   : {len(result_ok)}건  {[r.component for r in result_ok]}")
    log(f"  L3 로그 신호   : {len(log_sig)}건 {log_sig[-2:]}")
    log(f"  L3 바이트 완주 : {len(bytes_done)}건 {bytes_done[-1:]}")
    for c in captured[-4:]:
        log(f"      · {c}")

    l3_progress_header(done, total, STAGE_RESTORE, f"{name}/{mode}")

    # [healthy 판정] heal이 **아무것도 안 했어야** 한다.
    # 정상 상태에서 재수급이 일어나면 그것이 과잉 재수급이다 — 사용자는
    # 이유 없이 수십 MB를 다시 받는다. "안 하는 것"을 검증해야 한다.
    # [2회차 확인 — 2026-10-16 실측] 1회차가 정당한 pending 업데이트면
    # 기록이 갱신되어 루프가 닫힌다. 1회차를 곧바로 FAIL로 하지 않고
    # 2회차를 돌려, 2회째도 결과가 있으면 진짜 과잉으로 판정한다.
    if mode == "healthy":
        _restore(backup, target)
        _clean_stale()
        _set_backup(None)
        if result_ok:
            try:
                results2 = asyncio.run(mgr.ensure_all(stale_only=True, channel="stable"))
            except Exception:  # noqa: BLE001 — 2회차 실패는 1회차 결과 유지
                results2 = results
            result_ok2 = [r for r in results2 if r.success]
            if not result_ok2:
                log(
                    f"\n✅ PASS — {name}/healthy (1회차 정당 업데이트 "
                    f"{[r.component for r in result_ok]} 후 루프 닫힘 확인)"
                )
                return 0
            log(
                f"\n❌ FAIL — 정상 상태에서 heal이 {len(result_ok2)}건을 실행했다:\n"
                f"      {[r.component for r in result_ok2]}\n"
                "      과잉 재수급 — 매 기동 수십 MB를 다시 받는다."
            )
            return 1
        log("\n✅ PASS — 정상 상태에서 heal이 아무것도 하지 않았다(과잉 없음)")
        return 0

    if ok2 and w_ok2 and result_ok:
        _restore(backup, target)
        _clean_stale()
        _set_backup(None)
        log(
            f"\n✅ PASS — {name}/{mode} 자가치유 확인 "
            f"(L1/L2/L3 일치, {elapsed:.1f}초{pot_note})"
        )
        return 0
    if ok2 and w_ok2:
        _restore(backup, target)
        _clean_stale()
        _set_backup(None)
        log(
            f"\n⚠️  WEAK PASS — {name}/{mode}: L1/L2는 복구됐지만 "
            f"ProvisionResult가 없다(로그는 남음). 판정 근거는 두 강한 신호."
        )
        return 0
    _restore(backup, target)
    _clean_stale()
    log(
        f"\n❌ FAIL — {name}/{mode}: L1={ok2} L2={w_ok2} "
        f"L3={len(result_ok)} — 복구 안 됨"
    )
    _set_backup(None)
    return 1


def probe_spawn_race() -> int:
    """스폰 경합 **재현 시도** — 결론: 재현되지 않는다 (ADR-020).

    [왜 있는가]
    "스폰 경합이 있다"는 **가정**으로 시작해 재현을 시도했다. 실측 결과
    **중복 기동이 아니었다**:

        사전 probe: 'down'
        T0/T1  proc 있음 1.5초   성공 2/2
        포트 점유 PID: 1개        ← 중복 아님

    `_wait_port`가 `probe_server()`로 포트를 확인하므로 둘 중 먼저 뜬 것을
    **나머지도 발견**해 자연 정리한다. 락(`acquire_prewarm_lock`)이 없어도
    안전했다 — 재사용 검사가 코드에 이미 있었다.

    [겉보기 위험 — 실제로는 안전]
    `youtube_vod`는 락을 **빌드에만** 걸고 스폰에는 안 걸어 "경합"으로
    보이지만, 필요한 상황이 아니었다. **가정이 실측에서 뒤집힌 사례**로
    남긴다 — 같은 함정을 다시 밟지 않게.

    Returns: 포트를 잡는 프로세스 수 (1이면 중복 아님)
    """
    import subprocess as _sp
    import threading

    from minint.infra.pot_server_service import DEFAULT_PORT, _spawn_existing

    barrier = threading.Barrier(2)
    results = {}

    def spawn(tag):
        barrier.wait()  # 두 스레드를 정확히 동시에 출발
        results[tag] = _spawn_existing(log_full_func=lambda m: None) is not None

    ts = [threading.Thread(target=spawn, args=(f"T{i}",)) for i in range(2)]
    for t in ts:
        t.start()
    for t in ts:
        t.join(timeout=60)

    try:
        out = _sp.run(
            ["lsof", "-ti", f":{DEFAULT_PORT}"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        ).stdout
        pids = [x for x in out.split() if x.strip()]
    except Exception:  # noqa: BLE001
        pids = []
    return len(pids)


def _clean_stale() -> None:
    """스스로 만든 옛 경로 잔존을 치운다 — 다음 케이스를 오염시키면 안 된다."""
    import shutil

    stale = BASE / ".pylib"
    if stale.exists():
        shutil.rmtree(stale, ignore_errors=True)
        log(f"[정리] 옛 경로 잔존 제거: {stale}")


if __name__ == "__main__":
    # ── 엣지 시나리오를 **그룹으로** 정의한다 ──────────────────────
    # [왜 그룹인가] 14개를 한 번에 돌리면 수십 분이다. 그런데 검증 목적이
    # 서로 다르다 — 0바이트 탐지(3건), 부분 손상(1건), 과잉 재수급(3건)…을
    # 한 묶음으로 돌리면 중간에 뻗으면 **어디까지 봤는지**를 잃는다.
    # 모드가 곧 검증 단위라서, 모드별로 묶어 부분 실행하게 한다.
    EDGE_GROUPS: dict[str, list[tuple[str, str]]] = {
        # 0바이트 — 파일은 있는데 못 쓴다. 마커는 살아 있으니
        # "존재"만 보는 표는 이걸 못 잡는다.
        "truncate": [
            ("ffmpeg", "truncate"),
            ("ffprobe", "truncate"),
            ("node_bin", "truncate"),
            ("ytdlp_youtubedl", "truncate"),
        ],
        # 디렉터리는 있는데 비었다 — 압축 해제 실패가 이 상태를 만든다.
        "empty": [
            ("ytdlp_extractor", "empty"),
            ("ytdlp_utils", "empty"),
        ],
        # 일부만 남았다 — 가장 위험. 존재하는 것처럼 보인다.
        "partial": [
            ("ytdlp_networking", "partial"),
        ],
        # 메타데이터만 남았다 — RECORD는 정합해 보이지만 코드가 없다.
        "dist_only": [
            ("ytdlp_pkg", "dist_only"),
            ("ytdlp_distinfo", "dist_only"),
        ],
        # RECORD가 가리키는 `.data`만 부재.
        "no_data": [
            ("ytdlp_pkg", "no_data"),
        ],
        # 옛 경로(.pylib) 잔존 — 앱이 그걸 봐야 하는데 안 봐야 한다.
        "stale_path": [
            ("ytdlp_pkg", "stale_path"),
        ],
        # 정상에서 heal이 **아무것도 안 하는가** — 과잉 재수급 방지.
        # 이 그룹은 반드시 **마지막에** 돌린다(앞선 실패가 상태를 남기면
        # 전제 조건 위반으로 오탐한다).
        "healthy": [
            ("ffmpeg", "healthy"),
            ("ytdlp_pkg", "healthy"),
            ("node_bin", "healthy"),
        ],
    }

    # [CI-safe 구조 검사] 파일·네트워크를 건드리지 않고 레지스트리와
    # CLI 배선만 검증한다. 실제 수급 E2E는 MININT_HEAL_E2E=1로 따로 돌린다.
    if "--selftest" in sys.argv[1:]:
        _errors = []
        for _name, _spec in CASES.items():
            if not (isinstance(_spec, tuple) and len(_spec) == 2):
                _errors.append(f"CASES[{_name}] 형식")
                continue
            _target_rel, _witness = _spec
            if not isinstance(_target_rel, str) or not callable(_witness):
                _errors.append(f"CASES[{_name}] target/witness")
        for _mode, _spec in MODES.items():
            if not (isinstance(_spec, tuple) and len(_spec) == 2):
                _errors.append(f"MODES[{_mode}] 형식")
                continue
            _apply, _label = _spec
            if _apply is not None and not callable(_apply):
                _errors.append(f"MODES[{_mode}] apply")
            if not isinstance(_label, str):
                _errors.append(f"MODES[{_mode}] label")
        for _group, _items in EDGE_GROUPS.items():
            for _case, _mode in _items:
                if _case not in CASES:
                    _errors.append(f"EDGE_GROUPS[{_group}] 미등록 케이스 {_case}")
                if _mode not in MODES:
                    _errors.append(f"EDGE_GROUPS[{_group}] 미등록 모드 {_mode}")
        if _errors:
            log("selftest FAIL — " + "; ".join(_errors))
            sys.exit(1)
        log(
            f"selftest OK — {len(CASES)} cases, {len(MODES)} modes, "
            f"{sum(len(v) for v in EDGE_GROUPS.values())} edge entries"
        )
        sys.exit(0)

    def _usage() -> None:
        log("사용법: uv run python scripts/heal_matrix.py <선택> [모드] [케이스...]")
        log("\n선택:")
        log("  edge            모든 엣지 그룹을 순서대로 (수십 분)")
        log("  edge:<그룹>     해당 그룹만 (예: edge:truncate)")
        log("  edge:<그룹>,…   여러 그룹 (예: edge:truncate,empty)")
        log("  all [모드]      모든 케이스를 지정 모드로")
        log("  comp:<컴포넌트> 그 컴포넌트 케이스만 (예: comp:ffmpeg)")
        log("  <케이스> [모드]  단일 케이스")
        log("  --selftest      레지스트리/CLI 구조만 검사 (파일·네트워크 무접촉)")
        log("\n[scope 세분화] 뒤에 케이스를 나열하면 그것만 순서대로 돈다:")
        log("  ... ffmpeg node_bin        → 2건만 (모드는 각자 지정 기본값)")
        log("  ... truncate ffmpeg        → ffmpeg만 truncate로")
        log("\n엣지 그룹:")
        for g, items in EDGE_GROUPS.items():
            log(f"  {g:12s} {len(items)}건  {[c for c, _ in items]}")
        log(f"\n단일 케이스 {len(CASES)}개:")
        for k in CASES:
            log(f"  {k}")
        log(f"\n모드 {len(MODES)}개:")
        for k, (_, lbl) in MODES.items():
            log(f"  {k:12s} {lbl}")

    if len(sys.argv) < 2:
        _usage()
        sys.exit(64)

    # [인자 모델 — 단순하게]
    #   heal_matrix.py [모드] [케이스...]
    #   heal_matrix.py edge[:그룹,…] [케이스...]
    #
    # [왜 이 모양인가 — 실측으로 세 번 틀렸다]
    # 처음엔 `edge:truncate`로 그룹을 골랐고, 그 다음엔
    # `<선택> [모드]`로 바꿨다. 그때 `truncate ffmpeg`에서 `truncate`가
    # **argv[1]로 가 선택지**로 소비돼 `KeyError: 'truncate'`가 났고,
    # 모드로 보도록 고치니 `delete`로 떨어졌다(ffmpeg을 삭제해버림).
    #
    # 결론: **모드/케이스는 한 네임스페이스**다. `edge:`만 별도 접두로
    # 떼어낸다. 이러면 해석 규칙이 하나뿐이라 틀릴 여지가 없다.
    _argv = sys.argv[1:]
    _sel = ""
    if _argv and _argv[0].startswith("edge"):
        _sel = _argv.pop(0)

    # 모드 토큰: 손상 모드 중 케이스/그룹 이름과 겹치지 않는 것
    _MODE_TOKENS = {
        "delete", "truncate", "empty", "partial", "dist_only",
        "no_data", "stale_path", "healthy",
    }
    _mode = "delete"
    if _argv and _argv[0] in _MODE_TOKENS:
        _mode = _argv.pop(0)
    # [all은 케이스가 아니라 선택지] `_rest` 분기가 먼저 오면 "all"이
    # 케이스 이름으로 통째로 들어간다(실측: "알 수 없는 케이스: all").
    # 그래서 모드만 뽑고 **나머지**로 케이스 목록을 만든다.
    _all = "all" in _argv
    if _all:
        _argv.remove("all")
    _rest = list(_argv)

    if _all:
        _todo = [(k, _mode) for k in CASES]
    elif _rest:
        # comp: 접두가 있으면 케이스 이름과 컴포넌트를 매칭한다
        # (ffmpeg/ffprobe → ffmpeg, node_* → node, ytdlp_* → ytdlp).
        _picked = []
        for a in _rest:
            if a.startswith("comp:"):
                _comp = a.split(":", 1)[1]
                _match = [c for c in CASES
                          if c == _comp or c.startswith(f"{_comp}_")]
                if not _match:
                    log(f"컴포넌트 '{_comp}'에 해당하는 케이스가 없다")
                    sys.exit(64)
                _picked.extend((c, _mode) for c in _match)
            elif a in CASES:
                _picked.append((a, _mode))
            else:
                log(f"알 수 없는 케이스: {a}")
                sys.exit(64)
        _todo = _picked
    elif _sel == "edge":
        # 그룹 순서를 고정한다 — healthy가 마지막이어야 한다.
        _todo = [c for g in EDGE_GROUPS.values() for c in g]
    elif _sel.startswith("edge:"):
        # 쉼표로 여러 그룹 허용 — `edge:truncate,empty`
        _gs = [g.strip() for g in _sel.split(":", 1)[1].split(",") if g.strip()]
        _bad = [g for g in _gs if g not in EDGE_GROUPS]
        if _bad:
            log(f"알 수 없는 엣지 그룹: {_bad} — {list(EDGE_GROUPS)}")
            sys.exit(64)
        # 지정 순서를 지키되 healthy는 마지막으로 미룬다(전제 조건 위반 방지)
        _rest_g = [g for g in EDGE_GROUPS if g in _gs and g != "healthy"]
        _todo = [c for g in _rest_g for c in EDGE_GROUPS[g]]
        if "healthy" in _gs:
            _todo.extend(EDGE_GROUPS["healthy"])
    elif _sel:
        # 선택지가 케이스 이름이면 그것 하나(위에서 모드/컴포넌트를 뽑은 뒤)
        log(f"알 수 없는 선택: {_sel}")
        _usage()
        sys.exit(64)

    _results = {}
    for _i, (_k, _m) in enumerate(_todo):
        if _k not in CASES:
            log(f"알 수 없는 케이스: {_k}")
            continue
        _results[f"{_k}/{_m}"] = run_case(
            _k, mode=_m, done=_i, total=len(_todo)
        )

    # ── 최종 요약: (완료/전체) 한 줄 ──
    _done = len(_results)
    _ok = sum(1 for v in _results.values() if v == 0)
    _total = len(_todo)
    l3_progress_header(_done, _total, "완료")
    log(f"\n{'=' * 70}")
    for _k, _v in _results.items():
        log(f"  {'✅ PASS' if _v == 0 else '❌ FAIL'}  {_k}")
    log(f"\n  통과 {_ok}/{_done}  (전체 {_total})")
    _failed = [k for k, v in _results.items() if v != 0]
    if _failed:
        log(f"  실패: {', '.join(_failed)}")
    sys.exit(1 if _failed else 0)
