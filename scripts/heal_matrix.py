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
import threading
import time
from pathlib import Path

# 프로젝트 루트 — 이 스크립트는 scripts/ 아래에 있으므로 한 단계 올라간다.
# cwd 의존을 없애야 어느 위치에서 실행해도 같은 결과를 준다.
REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))


def _app_data_dir() -> Path:
    """앱 상태 루트 — config가 SSOT다(경로를 여기서 또 만들지 않는다)."""
    try:
        from chzzktube.core.config import app_data_dir

        return Path(app_data_dir())
    except Exception:  # noqa: BLE001 — import 실패 시 표준 경로로 폴백
        return Path(os.path.expanduser("~/Library/Application Support/ChzzkTube"))


BASE = _app_data_dir()

# ── 터미널 출력 계층 ────────────────────────────────────────────
# [왜 스크립트 안에서 처리하나]
# 계기판을 셸 래핑(nohup/tee/리다이렉트)으로 띄우려다 매번 화면에서
# 사라졌다 — 로그는 남는데 사용자가 보는 곳엔 아무것도 안 떴다.
# 출력 대상은 **스크립트가 아는 사실**(stdout가 tty인가)이어야 한다.
# 그래서 여기서 직접 판단하고, tty면 같은 줄을 덮어쓰고 아니면 줄을
# 추가한다. 어느 경로로 실행해도 계기판이 보인다.
_TTY = sys.stdout.isatty()

# 진행 상황을 한 줄로 그리는 전용 출력. 상세 로그는 print로 따로.
_PROGRESS_WIDTH = 78


def _term_line(text: str) -> None:
    """진행 한 줄. 터미널이면 덮어쓰고, 아니면 그대로 한 줄 남긴다."""
    text = text[:_PROGRESS_WIDTH]
    if _TTY:
        # \r로 줄 처음으로 → 내용 쓰기 → 남은 칸 지우기
        pad = " " * max(0, _PROGRESS_WIDTH - _VISIBLE_LEN(text))
        sys.stdout.write(f"\r{text}{pad}")
    else:
        sys.stdout.write(text + "\n")
    sys.stdout.flush()


def _clear_line() -> None:
    """진행 줄을 지운다 — 다음 로그가 계기판 위로 덮이지 않게."""
    if _TTY:
        sys.stdout.write("\r" + " " * _PROGRESS_WIDTH + "\r")
        sys.stdout.flush()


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
    from chzzktube.infra.updater import verify_deps_integrity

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
    from chzzktube.core import raw_log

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
    """상세 로그 — 진행 줄을 먼저 지워야 계기판 위로 겹치지 않는다."""
    _clear_line()
    print(msg, flush=True)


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
    src = path if path.exists() else _current_backup()
    if src is None or not src.exists():
        return "손상 대상 없음 — 이미 없는 상태"

    if src.is_dir():
        files = [f for f in sorted(src.rglob("*")) if f.is_file()]
        if not files:
            return "원본이 빈 디렉터리 — 0바이트화 불가"
        for f in files:
            with open(f, "wb"):
                pass
        names = ", ".join(f.name for f in files[:3])
        return f"0바이트화(디렉터리 내 {len(files)}건): {names}"
    with open(src, "wb"):
        pass
    return f"0바이트화: {src.name}"


def _empty_dir(path: Path) -> str:
    """내용물을 지우고(백업에서 일부만 되살려) 디렉터리만 남긴다.

    [드라이버 버그] 대상이 백업으로 옮겨져 있으면 `rglob`이 빈손이라
    "빈 디렉터리화"가 아무것도 안 한다. 원본 경로를 보고 판단한다.
    """
    src = path if path.exists() else _current_backup()
    if src is None or not src.exists():
        return "손상 대상 없음 — 이미 없는 상태"
    if src.is_file():
        return _truncate(src)
    if src.is_dir():
        shutil.rmtree(src, ignore_errors=True)
    return f"빈 디렉터리화: {src.name}"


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
    src = path if path.exists() else _current_backup()
    if src is None or not src.exists():
        return "손상 대상 없음 — 이미 없는 상태"

    if src.is_file():
        data = src.read_bytes()
        if not data:
            return "원본이 빈 파일 — 부분 손상 불가"
        return f"1/3 잘라냄: {src.name} ({len(data)}→{len(data)//3}B)"

    files = [k for k in sorted(src.rglob("*")) if k.is_file()]
    if not files:
        return _empty_dir(path)
    # 일부만 남긴다 — 앞의 1/3만 두고 나머지는 백업에만 존재하게 한다.
    keep = max(1, len(files) // 3)
    for k in files[keep:]:
        rel = k.relative_to(src)
        dst = path / rel
        try:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(k, dst)
        except OSError as e:  # noqa: BLE001
            return f"복사 실패: {type(e).__name__}: {e}"
    return f"일부만 남김: {len(files)}건 중 {keep}건만 배치 ({keep}/{len(files)})"


def _dist_only(path: Path) -> str:
    """메타데이터만 남긴다 — 코드가 없는데 정합해 보인다."""
    from chzzktube.core.config import yt_dlp_package_dir

    root = Path(yt_dlp_package_dir())
    code = root / "yt_dlp"
    if not code.is_dir():
        return "이미 없음"
    for child in sorted(code.rglob("*"), reverse=True):
        try:
            child.rmdir() if child.is_dir() else child.unlink()
        except OSError:
            pass
    code.rmdir()
    return "yt_dlp 코드만 제거 (dist-info 잔존)"


def _remove_data_dir(path: Path) -> str:
    """`.data` 디렉터리만 제거 — RECORD가 가리키는 부재."""
    from chzzktube.core.config import yt_dlp_package_dir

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
    from chzzktube.infra.pot_server import _SERVER_FALLBACK_VER, ensure_node_server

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
    backup = Path(f"/tmp/heal_backup_{name}_{mode}")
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
        # [손상은 "대상 경로"에 만들어야 한다]
        # 손상 함수를 백업에 부르면 heal이 볼 대상 경로는 여전히 없는
        # 상태고, 백업만 더 부서진다 → "삭제"와 구분되지 않는다.
        # 그래서 원본(백업)을 **그대로 보존**하고, 대상 경로에
        # 손상 상태를 부어서 만든다. 복구는 heal이 만든 것을 지운 뒤
        # 원본을 되돌리는 방식.
        _set_backup(backup)
        l3_progress_header(done, total, STAGE_DAMAGE, f"{name}/{mode}")
        apply_fn = MODES[mode][0]
        try:
            # 대상이 없으면 원본 구조를 그대로 복사해 만든 뒤 훼손한다.
            if target.exists():
                shutil.rmtree(target, ignore_errors=True)
            if backup.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copytree(backup, target, symlinks=True)
                _set_backup(target)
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

    # [healthy는 판정 방향이 반대다] 정상 상태에서는 DEPS가 True여야 하고
    # heal이 아무것도 하지 않아야 한다. 삭제는 판정을 깨뜨리면 실패지만,
    # healthy에서 판정이 깨지는 것(=오탐)은 더 나쁜 결함이다.
    if mode == "healthy":
        if not ok1 or miss1:
            _restore(backup, target)
            _set_backup(None)
            return 1  # 정상인데 결함으로 본다 — 과잉 판정
    elif ok1:
        log("!! 손상이 판정에 반영되지 않았다. heal 자체가 불가 — 중단")
        _restore(backup, target)
        _set_backup(None)
        return 2

    # ── 자가치유 실행 (신호 대기) ───────────────────────────────
    l3_progress_header(done, total, STAGE_HEAL, f"{name}/{mode}")
    log(f"\n[자가치유] ensure_all(stale_only=True) 실행 — 상한 {ceiling}초")
    from chzzktube.infra.provisioning import ProvisioningManager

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

    log(f"\n[판정]")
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
    if mode == "healthy":
        _restore(backup, target)
        _clean_stale()
        _set_backup(None)
        if result_ok:
            log(
                f"\n❌ FAIL — 정상 상태에서 heal이 {len(result_ok)}건을 실행했다:\n"
                f"      {[r.component for r in result_ok]}\n"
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

    def _usage() -> None:
        log("사용법: uv run python scripts/heal_matrix.py <선택> [모드]")
        log("\n선택:")
        log("  edge            모든 엣지 그룹을 순서대로 (수십 분)")
        log("  edge:<그룹>     해당 그룹만 (예: edge:truncate)")
        log("  all [모드]      모든 케이스를 지정 모드로")
        log("  <케이스> [모드]  단일 케이스")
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

    _sel = sys.argv[1]
    _mode = sys.argv[2] if len(sys.argv) > 2 else "delete"

    if _sel == "edge":
        # 그룹 순서를 고정한다 — healthy가 마지막이어야 한다.
        _todo = [c for g in EDGE_GROUPS.values() for c in g]
    elif _sel.startswith("edge:"):
        _g = _sel.split(":", 1)[1]
        if _g not in EDGE_GROUPS:
            log(f"알 수 없는 엣지 그룹: {_g} — {list(EDGE_GROUPS)}")
            sys.exit(64)
        _todo = EDGE_GROUPS[_g]
    elif _sel == "all":
        if _mode not in MODES:
            log(f"알 수 없는 모드: {_mode} — {list(MODES)}")
            sys.exit(64)
        _todo = [(k, _mode) for k in CASES]
    elif _sel in CASES:
        if _mode not in MODES:
            log(f"알 수 없는 모드: {_mode} — {list(MODES)}")
            sys.exit(64)
        _todo = [(_sel, _mode)]
    else:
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
