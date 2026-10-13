"""M2b-1 쿠키 도메인 격리 — 파티션·필터·배선 (오프라인)."""

from types import SimpleNamespace


def test_partition_union_is_global_allow():
    from minint.infra.ytdlp.pinned_cookies import _COOKIE_HOST_ALLOW
    from minint.sites.chzzk import ChzzkHandler
    from minint.sites.generic import GenericHandler
    from minint.sites.youtube import YoutubeHandler

    union = (set(YoutubeHandler().cookie_domains())
             | set(ChzzkHandler().cookie_domains()))
    assert union == set(_COOKIE_HOST_ALLOW)
    assert GenericHandler().cookie_domains() == ()


def test_allowed_host_custom_allow():
    from minint.infra.ytdlp.pinned_cookies import _is_allowed_host

    allow = ("naver.com",)
    assert _is_allowed_host("chzzk.naver.com", allow) is True
    assert _is_allowed_host("notnaver.com", allow) is False
    assert _is_allowed_host("youtube.com", allow) is False
    assert _is_allowed_host("youtube.com") is True  # 전역 폴백
    assert _is_allowed_host("youtube.com", ()) is True  # 빈값 폴백


def test_site_cookie_domains_wiring():
    from minint.pipeline.dl_context import _site_cookie_domains

    def _ctx(site):
        return SimpleNamespace(
            current_item=SimpleNamespace(url="u", site=site, metadata={}))

    assert _site_cookie_domains(_ctx("youtube")) == (
        "youtube.com", "youtu.be", "google.com")
    assert _site_cookie_domains(_ctx("chzzk")) == ("naver.com",)
    assert _site_cookie_domains(_ctx("generic")) is None
    assert _site_cookie_domains(_ctx("")) is None
    assert _site_cookie_domains(SimpleNamespace(current_item=None)) is None
    assert _site_cookie_domains(object()) is None


def test_resolve_cookiefile_forwards_domains(monkeypatch):
    import minint.pipeline.dl_context as dlc

    seen = {}

    def _fake(browser, dest=None, domains=None):
        seen["domains"] = domains
        return (3, "/db/Cookies")

    monkeypatch.setattr(
        "minint.infra.ytdlp.pinned_cookies.snapshot_pinned_cookies", _fake)
    monkeypatch.setattr(
        "minint.infra.ytdlp.pinned_cookies.snapshot_path",
        lambda: "/tmp/ck.txt")
    out = dlc.resolve_cookiefile({"browser_cookie": "chrome"},
                                  ("naver.com",))
    assert out == "/tmp/ck.txt"
    assert seen["domains"] == ("naver.com",)
    assert dlc.resolve_cookiefile({"browser_cookie": "none"}) is None
