"""Pinned Chrome cookie snapshot — decoy-DB race fix.

yt-dlp의 `cookiesfrombrowser`는 브라우저 dir 하위 `Cookies` 파일을
전수 탐색해 mtime 최신 1개를 고른다. Chrome 컴포넌트·확장자 dir의
수십 개 데코이(`Storage/ext/.../Cookies` 등, 수십 행·YT 세션 없음)가
본 DB보다 최신일 때가 있어 엉뚱한 jar(실측 39행)가 추출되고
age 인증이 깨진다. 자가 치유되지만(다음엔 본 DB가 최신) 카드·다운을
낭비한다.

이 모듈은 `<browser_dir>/Default/Cookies` 최상위 1개만 핀고정하고
Netscape cookies.txt 스냅샷으로 떨군다. 분석·다운로드 호출마다
재생성하므로 세션 신선도는 유지된다. 실패하면 None — 호출부는
레거시 browser 모드로 폴백한다 (오늘보다 나빠지지 않는다).

[ADR-016] yt_dlp 직접 import 금지 — provisioned 모듈을 `load()`로
받아 getattr로만 쓴다. 시그니처가 바뀌면 기능 탐지 실패로
레거시 폴백한다.
"""

from __future__ import annotations

import os
import sqlite3
import tempfile


def _cookies_mod():
    """provisioned yt_dlp.cookies 모듈 — 없으면 None."""
    try:
        from minint.infra.ytdlp.inprocess import load

        module = load()
    except Exception:  # noqa: BLE001 — 미설치면 레거시
        return None
    if module is None:
        return None
    return getattr(module, "cookies", None)


def _browser_settings(cookies, browser: str) -> dict | None:
    fn = getattr(cookies, "_get_chromium_based_browser_settings", None)
    if fn is None:
        return None
    try:
        return dict(fn(browser))
    except Exception:  # noqa: BLE001 — 미지원 브라우저면 레거시
        return None


def _row_count(db_path: str) -> int:
    """Cookies 파일 행 수 — 락 회피용 tmp 복사 후 조회, 실패면 -1."""
    try:
        with tempfile.TemporaryDirectory(prefix="minint_ck_") as tmp:
            dst = os.path.join(tmp, "c.sqlite")
            with open(db_path, "rb") as fsrc, open(dst, "wb") as fdst:
                fdst.write(fsrc.read())
            conn = sqlite3.connect(dst)
            try:
                return int(conn.execute("SELECT COUNT(*) FROM cookies").fetchone()[0])
            finally:
                conn.close()
    except Exception:  # noqa: BLE001 — 깨진 파일은 후보 제외
        return -1


def find_pinned_db(browser: str) -> str | None:
    """핀고정 DB 경로 — `<browser_dir>/<프로필>/Cookies` 최상위만.

    `Default` 우선, 없으면 행수 최다. 중첩 데코이(`Storage/...`)는
    탐색 자체를 안 한다. 없으면 None (레거시 폴백).
    """
    from minint.infra.ytdlp.inprocess import load

    module = load()
    if module is None:
        return None
    cookies = getattr(module, "cookies", None)
    if cookies is None:
        return None
    settings = _browser_settings(cookies, browser)
    if not settings:
        return None
    root = settings.get("browser_dir") or ""
    if not root or not os.path.isdir(root):
        return None
    try:
        candidates: dict[str, int] = {}
        for entry in os.listdir(root):
            db = os.path.join(root, entry, "Cookies")
            if entry.startswith(".") or not os.path.isfile(db):
                continue
            # 최상위 프로필 dir 직하만 — 재귀 탐색 금지 (데코이 차단)
            candidates[entry] = _row_count(db)
        candidates = {k: v for k, v in candidates.items() if v > 0}
        if not candidates:
            return None
        if "Default" in candidates:
            return os.path.join(root, "Default", "Cookies")
        best = max(candidates, key=lambda k: candidates[k])
        return os.path.join(root, best, "Cookies")
    except Exception:  # noqa: BLE001 — 탐색 실패는 레거시
        return None


# 화이트리스트 — 필요한 4도메인만 디스크에 내린다. 금융·포털 세션은
# DB에 있어도 스냅샷에 싣지 않는다 (S-4). 서브도메인 포함, 접미사 오탐 방지
# (\"notyoutube.com\" ≠ youtube.com — 점 경계 매칭).
_COOKIE_HOST_ALLOW = (
    "youtube.com",
    "youtu.be",
    "google.com",
    "naver.com",
)


def _is_allowed_host(host: str, allow=None) -> bool:
    """화이트리스트 판정 — 점 경계 매칭 (S-4).

    allow가 비어 있으면 전역 4도메인 (M2b — 핸들러별 파티션, 합집합 동일).
    """
    _h = str(host or "").strip().lower().lstrip(".")
    _allow = allow if allow else _COOKIE_HOST_ALLOW
    return any(_h == _d or _h.endswith("." + _d)
               for _d in _allow)


def snapshot_path() -> str:
    """스냅샷 경로 — 앱 상태 전용 dir (공유 /tmp 금지, S-4).

    호출마다 덮어쓴다 (축적 없음). yt-dlp는 기동 시 1회 로드라
    동시 워커 덮어쓰기에 안전하다.
    """
    from minint.foundation import config

    return os.path.join(config.writable_base(), "cookies",
                        "minint-cookies-pinned.txt")


def _secure_destination(dest: str) -> str:
    """dir 0700 + 파일 0600 보장 — umask 무관 (S-4)."""
    _dir = os.path.dirname(dest) or "."
    os.makedirs(_dir, mode=0o700, exist_ok=True)
    try:
        os.chmod(_dir, 0o700)
    except OSError:
        logger.debug("디렉토리 권한 설정 실패(소유 dir)", exc_info=True)
        pass  # 권한 실패 시 진행(소유 dir)
    try:
        _fd = os.open(dest, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600)
        os.close(_fd)
        os.chmod(dest, 0o600)
    except OSError:
        logger.debug("파일 생성/권한 설정 실패, jar.save에 위임", exc_info=True)
        pass  # 생성 실패 시 jar.save에 위임
    return dest


def cleanup_snapshot() -> None:
    """스냅샷 삭제 — 종료 시 + 기동 시 잔재용 (S-4). 실패 무시."""
    try:
        _p = snapshot_path()
        if os.path.isfile(_p):
            os.remove(_p)
    except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
        logger.debug("noqa: BLE001, S110 — 정리 실패 무시", exc_info=True)
        pass


def snapshot_pinned_cookies(browser: str, dest: str | None = None,
                            domains=None) -> tuple[int, str] | None:
    """핀고정 추출 → Netscape 파일. 성공 시 (kept행수, db경로), 실패 None.

    domains가 비어 있으면 전역 allow (미확인 사이트·호환 경로).
    복호자·행 파서·jar는 provisioned yt-dlp 것을 빌린다.
    암호화 행 복호 실패는 스킵한다 (upstream과 동일).
    """
    from minint.infra.ytdlp.inprocess import load

    module = load()
    if module is None:
        return None
    cookies = getattr(module, "cookies", None)
    if cookies is None:
        return None
    get_settings = getattr(cookies, "_get_chromium_based_browser_settings", None)
    get_decryptor = getattr(cookies, "get_cookie_decryptor", None)
    process_row = getattr(cookies, "_process_chrome_cookie", None)
    column_names = getattr(cookies, "_get_column_names", None)
    jar_cls = getattr(cookies, "YoutubeDLCookieJar", None)
    if not all([get_settings, get_decryptor, process_row, column_names, jar_cls]):
        return None
    try:
        settings = dict(get_settings(browser))
    except Exception:  # noqa: BLE001 — 미지원이면 레거시
        return None
    db_path = find_pinned_db(browser)
    if not db_path:
        return None
    dest = dest or snapshot_path()
    try:
        with tempfile.TemporaryDirectory(prefix="minint_ck_") as tmp:
            dst = os.path.join(tmp, "c.sqlite")
            with open(db_path, "rb") as fsrc, open(dst, "wb") as fdst:
                fdst.write(fsrc.read())
            conn = sqlite3.connect(dst)
            try:
                cur = conn.cursor()
                meta_version = int(
                    cur.execute("SELECT value FROM meta WHERE key = 'version'"
                                ).fetchone()[0])
                decryptor = get_decryptor(
                    settings.get("browser_dir"), settings.get("keyring_name"),
                    _SilentLogger(), meta_version=meta_version)
                cur.connection.text_factory = bytes
                cols = column_names(cur, "cookies")
                secure_col = "is_secure" if "is_secure" in cols else "secure"
                cur.execute(
                    f"SELECT host_key, name, value, encrypted_value, path,"
                    f" expires_utc, {secure_col} FROM cookies")
                jar = jar_cls()
                kept = 0
                for line in cur.fetchall():
                    try:
                        _enc, cookie = process_row(decryptor, *line)
                    except Exception:  # noqa: BLE001 — 깨진 행 스킵
                        continue
                    if not cookie:
                        continue
                    # [S-4] 화이트리스트 밖 도메인은 디스크에 싣지 않는다.
                    try:
                        _dom = getattr(cookie, "domain", "") or ""
                    except Exception:  # noqa: BLE001 — 도메인 판정 실패 시 버림
                        continue
                    if not _is_allowed_host(_dom, domains):
                        continue
                    jar.set_cookie(cookie)
                    kept += 1
            finally:
                conn.close()
        if kept <= 0:
            return None
        _secure_destination(dest)
        jar.save(dest, ignore_discard=True, ignore_expires=True)
        return kept, db_path
    except Exception:  # noqa: BLE001 — 쿠키는 선택 사항, 레거시로
        return None


class _SilentLogger:
    """yt-dlp 로거 최소 구현 — print 금지 (호출부 로그가 유일)."""

    def debug(self, *a, **k):
        pass

    def info(self, *a, **k):
        pass

    def warning(self, *a, **k):
        pass

    def error(self, *a, **k):
        pass


__all__ = ["cleanup_snapshot", "find_pinned_db", "snapshot_path",
           "snapshot_pinned_cookies"]
