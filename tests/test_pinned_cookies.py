"""핀고정 쿠키 스냅샷 — 데코이 DB 차단 + cookies.txt 보급."""
import os
import sqlite3

import pytest

yt_dlp = pytest.importorskip("yt_dlp")

from minint.infra.ytdlp import pinned_cookies as pinned


def _make_db(path, rows):
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE meta(key TEXT, value TEXT)")
    conn.execute("INSERT INTO meta VALUES ('version', '24')")
    conn.execute(
        "CREATE TABLE cookies(host_key, name, value, encrypted_value,"
        " path, expires_utc, is_secure)")
    for host, name, value in rows:
        conn.execute(
            "INSERT INTO cookies VALUES (?, ?, ?, ?, ?, ?, ?)",
            (host.encode(), name.encode(), value.encode(), b"",
             b"/", 1893456000000000, 0))
    conn.commit()
    conn.close()


@pytest.fixture
def chrome_root(tmp_path):
    root = tmp_path / "Chrome"
    default = root / "Default"
    default.mkdir(parents=True)
    decoy = default / "Storage" / "ext" / "x"
    decoy.mkdir(parents=True)
    _make_db(str(default / "Cookies"),
             [(".youtube.com", "LOGIN_INFO", "deadbeef"),
              (".youtube.com", "SAPISID", "s3cr3t"),
              (".google.com", "NID", "n0"),
              (".example.com", "a", "b")])
    _make_db(str(decoy / "Cookies"), [(".gemini.google.com", "g", "1")])
    # 데코이를 일부러 최신으로 — newest-pickup이면 여기가 걸린다.
    old, new = 1_700_000_000, 1_800_000_000
    os.utime(str(default / "Cookies"), (old, old))
    os.utime(str(decoy / "Cookies"), (new, new))
    return str(root)


def _fake_cookies_module(root):
    from yt_dlp import cookies as real

    return type("FakeCookies", (), {
        "_get_chromium_based_browser_settings":
            staticmethod(lambda b: {"browser_dir": root, "keyring_name": "Chrome"}),
        "get_cookie_decryptor": staticmethod(lambda *a, **k: None),
        "_process_chrome_cookie": staticmethod(real._process_chrome_cookie),
        "_get_column_names": staticmethod(real._get_column_names),
        "YoutubeDLCookieJar": real.YoutubeDLCookieJar,
    })


def test_find_pinned_db_ignores_newer_decoy(monkeypatch, chrome_root):
    monkeypatch.setattr(
        "minint.infra.ytdlp.inprocess.load",
        lambda: type("M", (), {"cookies": _fake_cookies_module(chrome_root)})(),
    )
    got = pinned.find_pinned_db("chrome")
    assert got == os.path.join(chrome_root, "Default", "Cookies")


def test_find_pinned_db_absent_returns_none(monkeypatch, tmp_path):
    monkeypatch.setattr(
        "minint.infra.ytdlp.inprocess.load",
        lambda: type("M", (), {"cookies": _fake_cookies_module(str(tmp_path))})(),
    )
    assert pinned.find_pinned_db("chrome") is None


def test_snapshot_writes_youtube_jar(monkeypatch, chrome_root, tmp_path):
    monkeypatch.setattr(
        "minint.infra.ytdlp.inprocess.load",
        lambda: type("M", (), {"cookies": _fake_cookies_module(chrome_root)})(),
    )
    dest = str(tmp_path / "c.txt")
    got = pinned.snapshot_pinned_cookies("chrome", dest)
    assert got is not None
    kept, db = got
    # [S-4] .example.com은 화이트리스트 밖이라 제외 — 4행 중 3행만.
    assert kept == 3
    assert db.endswith(os.path.join("Default", "Cookies"))
    from pathlib import Path

    text = Path(dest).read_text(encoding="utf-8")
    assert ".youtube.com" in text and "LOGIN_INFO" in text
    assert ".gemini.google.com" not in text
    assert ".example.com" not in text
    # [S-4] 스냅샷 0600 — 소유자만 읽기.
    assert (os.stat(dest).st_mode & 0o777) == 0o600


def test_snapshot_empty_or_broken_returns_none(monkeypatch, tmp_path):
    monkeypatch.setattr(
        "minint.infra.ytdlp.inprocess.load",
        lambda: None,
    )
    assert pinned.snapshot_pinned_cookies("chrome", str(tmp_path / "c.txt")) is None


def test_apply_cookie_opts_prefers_snapshot(monkeypatch):
    """[A-4] 스냅샷 정책은 pipeline 리졸버가 — client_opts는 주입만."""
    from minint.core.client_opts import _apply_cookie_opts
    from minint.pipeline.dl_context import resolve_cookiefile

    monkeypatch.setattr(
        "minint.infra.ytdlp.pinned_cookies.snapshot_pinned_cookies",
        lambda browser, domains=None: (4, "/db/Cookies"),
    )
    monkeypatch.setattr(
        "minint.infra.ytdlp.pinned_cookies.snapshot_path",
        lambda: "/tmp/snap.txt",
    )
    opts = _apply_cookie_opts(
        {}, {"browser_cookie": "chrome"},
        cookiefile=resolve_cookiefile({"browser_cookie": "chrome"}))
    assert opts.get("cookiefile") == "/tmp/snap.txt"
    assert "cookiesfrombrowser" not in opts


def test_apply_cookie_opts_falls_back_to_legacy(monkeypatch):
    from minint.core.client_opts import _apply_cookie_opts
    from minint.pipeline.dl_context import resolve_cookiefile

    monkeypatch.setattr(
        "minint.infra.ytdlp.pinned_cookies.snapshot_pinned_cookies",
        lambda browser: None,
    )
    opts = _apply_cookie_opts(
        {}, {"browser_cookie": "chrome"},
        cookiefile=resolve_cookiefile({"browser_cookie": "chrome"}))
    assert opts.get("cookiesfrombrowser") == ("chrome",)
    assert "cookiefile" not in opts


def test_host_allow_dot_boundary():
    """[S-4] 점 경계 — sub.youtube.com 통과, notyoutube.com 차단."""
    assert pinned._is_allowed_host(".youtube.com") is True
    assert pinned._is_allowed_host(".sub.youtube.com") is True
    assert pinned._is_allowed_host("youtube.com") is True
    assert pinned._is_allowed_host(".notyoutube.com") is False
    assert pinned._is_allowed_host(".bank.com") is False
    assert pinned._is_allowed_host("") is False


def test_snapshot_path_not_shared_tmp(monkeypatch, tmp_path):
    """[S-4] 전용 dir — 공유 /tmp 금지."""
    import tempfile

    monkeypatch.setattr("minint.foundation.config.writable_base",
                        lambda: str(tmp_path / "state"))
    _p = pinned.snapshot_path()
    assert _p.startswith(str(tmp_path / "state"))
    assert not _p.startswith(tempfile.gettempdir() + os.sep + "minint-cookies")


def test_cleanup_snapshot_removes(monkeypatch, tmp_path):
    """[S-4] 정리 — 종료·기동 시 스냅샷 삭제."""
    monkeypatch.setattr("minint.foundation.config.writable_base",
                        lambda: str(tmp_path / "state"))
    _p = pinned.snapshot_path()
    os.makedirs(os.path.dirname(_p), exist_ok=True)
    with open(_p, "w") as _f:
        _f.write("# Netscape\n")
    pinned.cleanup_snapshot()
    assert not os.path.exists(_p)
