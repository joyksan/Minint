##### safe_archive.py — 아카이브 해제 단일 출처 (v3.13.0)
"""아카이브(zip·tar) 안전 해제 — 경로 탈출(Zip Slip / tar traversal) 차단.

[왜 단일 출처인가 — 실측 2026-09-28]
같은 "아카이브를 푼다"는 작업이 5곳에 흩어져 있었고, 그중 **방어선이
있는 곳과 없는 곳이 섞여 있었다.** 방어선 하나와 0개가 공존하는 상태가
방어선 0개보다 위험하다 — "이미 보호받고 있다"는 오해를 만든다.

  - `components._safe_extract`  — 방어선 있음 (ffmpeg 3개 호출부만 사용)
  - `executor._extract_and_install` — tar.xz만 있고 zip·tar.gz는 무방호
  - `updater._extract_from_whl`      — 무방호
  - `components._extract_zip`        — 무방호 + 호출자 0명(죽은 코드)
  - `pot_server` bgutil 소스 zip      — 무방호 **그리고 해시 검증도 없음**

이 모듈이 유일한 구현이다. 나머지는 전부 여기로 위임한다.

[방어선이 막는 것]
  - `../` 상대 탈출 (`../../.ssh/authorized_keys`)
  - 절대 경로 멤버 (`/etc/passwd`, `C:\\windows\\...`)
  - 심볼릭 링크를 통한 이탈
  - tar의 특수 파일(디바이스·FIFO) — 수급 대상은 바이너리·소스뿐이라
    정당한 경우가 없다

[왜 zip은 멤버 단위로 푸는가]
`zipfile.ZipFile.extractall`에는 `filter` 파라미터가 **없다**
(Python 3.12 기준). tarfile의 방어선을 그대로 쓸 수 없으므로 멤버를
하나씩 열어 목적지가 추출 루트 안에 머무는지 직접 확인한다.

[왜 tar는 "data" 필터인가]
`data`는 절대 경로·상위 디렉터리 참조·심볼릭 링크·특수 파일을 거부한다.
`fully_trusted`(기본값)는 아무것도 거부하지 않는다. 수급하는 아카이브는
출처를 신뢰할 수 없으므로(외부 다운로드) `data`가 맞다.

[예외 계약]
`UnsafeArchiveError`는 **OSError 하위 클래스**다. 호출부마다 잡는 예외가
다르지만(components는 ValueError, executor는 OSError, updater는 Exception)
기본 예외를 OSError로 두면 어느 쪽에도 자연히 걸린다.
"""
import shutil
import tarfile
import zipfile
from pathlib import Path

__all__ = [
    "UnsafeArchiveError",
    "safe_extract",
    "safe_extract_tar",
    "safe_extract_zip",
]


class UnsafeArchiveError(OSError):
    """아카이브가 안전하지 않다 — 탈출 시도·심볼릭 링크·특수 파일.

    OSError 하위인 이유: `executor._extract_and_install`는 `except OSError`
    로 실패 문자열을 만든다. 이 예외가 OSError가 아니면 프로비저닝
    워커 스레드로 예외가 새어나가 루프가 죽는다. (슬라이스 1에서 실측)
    """


# [G-8] 해제 상한 — 선언 크기 합이 2GB를 넘으면 폭탄으로 보고 거부한다.
# 수급물(ffmpeg 190MB·node 100MB대·bgutil 소스)은 한참 아래다.
_EXTRACTION_SIZE_CAP = 2 * 1024**3


def _check_declared_size(total: int, archive) -> None:
    """선언 크기 사전 검사 — 압축폭탄의 선언량은 정직하게 크다."""
    if total > _EXTRACTION_SIZE_CAP:
        _reject(
            f"archive declares {total} bytes "
            f"(cap {_EXTRACTION_SIZE_CAP}) — refusing: {archive}"
        )


def _reject(message: str) -> None:
    raise UnsafeArchiveError(message)


def _resolve_inside(root: Path, member_name: str) -> Path:
    """멤버 경로가 root 아래로 수렴하는지 확인하고 정규화된 경로를 반환.

    Raises:
        UnsafeArchiveError: 루트를 벗어날 때.
    """
    # Windows 드라이브 문자(C:)와 UNIX 절대경로를 먼저 배제한다
    if member_name.startswith(("/", "\\")) or (
        len(member_name) > 1 and member_name[1] == ":"
    ):
        _reject(f"archive member is absolute: {member_name}")
    target = (root / member_name).resolve()
    if target != root and root not in target.parents:
        _reject(f"archive member escapes destination: {member_name}")
    return target


def safe_extract_zip(archive, dest_dir) -> Path:
    """zip을 멤버 단위로 안전하게 풀어 dest_dir에 쓴다.

    Returns:
        Path: dest_dir (호출부에서 이어 쓰기 쉽도록 반환).

    Raises:
        UnsafeArchiveError: 멤버가 dest_dir를 벗어날 때.
    """
    dest = Path(dest_dir)
    dest.mkdir(parents=True, exist_ok=True)
    root = dest.resolve()

    with zipfile.ZipFile(archive) as zf:
        _check_declared_size(
            sum(m.file_size for m in zf.infolist()), archive)
        for member in zf.infolist():
            target = _resolve_inside(root, member.filename)
            if member.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(member) as src, open(target, "wb") as dst:
                shutil.copyfileobj(src, dst)
    return root


def safe_extract_tar(archive, dest_dir, mode: str = "r:*") -> Path:
    """tar를 `filter="data"`로 안전하게 풀어 dest_dir에 쓴다.

    Args:
        mode: tarfile 모드 ("r:gz", "r:xz", "r:*" 등).

    Returns:
        Path: dest_dir.

    Raises:
        UnsafeArchiveError: `data` 필터가 거부했거나 손상된 아카이브.
    """
    dest = Path(dest_dir)
    dest.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive, mode) as tf:
        _check_declared_size(
            sum(m.size for m in tf.getmembers()), archive)
        try:
            tf.extractall(dest, filter="data")
        except tarfile.FilterError as e:
            # FilterError/TarError는 OSError가 아니다 — 승격해야 호출부의
            # except OSError로 수렴한다.
            raise UnsafeArchiveError(f"archive rejected by data filter: {e}") from e
        except tarfile.TarError as e:
            raise UnsafeArchiveError(f"corrupt tar archive: {e}") from e
    return dest.resolve()


def safe_extract(archive, archive_type: str, dest_dir) -> Path:
    """타입에 맞는 안전한 해제 — `components._safe_extract`의 후속.

    Args:
        archive_type: "zip" | "tar" | "tar.gz" | "tar.xz"

    Raises:
        UnsafeArchiveError: 미지원 타입이거나 아카이브가 안전하지 않을 때.
    """
    if archive_type == "zip":
        return safe_extract_zip(archive, dest_dir)
    if archive_type in ("tar", "tar.gz", "tar.xz"):
        mode = {"tar.xz": "r:xz", "tar.gz": "r:gz", "tar": "r:"}[archive_type]
        return safe_extract_tar(archive, dest_dir, mode)
    _reject(f"unsupported archive type: {archive_type}")
    raise AssertionError("unreachable")  # pragma: no cover
