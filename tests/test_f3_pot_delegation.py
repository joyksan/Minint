"""F3: PO 토큰 직접 주입 폐지 — yt-dlp 판단 위임 계약 (ADR-008).

[왜 이 테스트가 있는가]
앱이 실패를 보고 `extractor_args`에 `po_token`을 직접 주입하던 시대에는
클라이언트 추측(`web` vs `web_embedded`)이 순정 폴백을 덮어썼다.
이제는 yt-dlp의 POT 프레임워크가 필요 시점을 직접 판단해 수급 플러그인에
요청하므로, 앱은 토큰을 만져서는 안 된다 — 이중 주입은 토큰 충돌이다.
"""

class TestDirectInjectionRemoved:
    """직접 주입 3함수 삭제 — 정의도 재수출도 남지 않는다 (런타임 판정)."""

    def test_apply_pot_opts_gone(self):
        from minint.core import client_opts

        assert not hasattr(client_opts, "_apply_pot_opts")

    def test_fetch_po_token_gone(self):
        from minint.infra import po_client

        assert not hasattr(po_client, "fetch_po_token")

    def test_clean_stale_plugin_gone(self):
        from minint.infra import pot_server_service

        assert not hasattr(pot_server_service, "clean_stale_plugin")

    def test_facade_reexports_gone(self):
        import minint.infra.pot_provider_service as facade

        assert "fetch_po_token" not in facade.__all__
        assert "clean_stale_plugin" not in facade.__all__
        assert not hasattr(facade, "fetch_po_token")
        assert not hasattr(facade, "clean_stale_plugin")


class _FakeCtx:
    """`_make_ytdl_opts` 최소 계약 대역."""

    def __init__(self):
        self.state = {"canceled": False}
        self.current_url = "https://youtu.be/x"
        self.cfg = {"download_path": "/tmp", "container": "mkv"}
        self.logger = None
        self.v_sel = "auto"
        self.a_sel = "auto"


class TestAppNeverInjectsTokens:
    """앱은 `extractor_args`에 토큰을 싣지 않는다 — 행위 계약.

    [추측 코드 0건의 행위 판정] 옵션 산출물을 직접 보고 판정한다.
    서버가 살아 있어도 앱은 주입하지 않는다 — 주입 주체는 플러그인이다.
    """

    def test_make_ytdl_opts_has_no_po_token(self):
        from minint.pipeline.target_downloader.options import _make_ytdl_opts

        opts = _make_ytdl_opts(
            _FakeCtx(), "bv*+ba", "https://www.youtube.com/watch?v=imTeMjjlHUs"
        )
        yt_args = (opts.get("extractor_args") or {}).get("youtube") or {}
        assert "po_token" not in yt_args
        assert "visitor_data" not in yt_args

    def test_no_client_guessing_keys(self):
        """클라이언트 강제 키 없음 — 순정 폴백 체인을 덮어쓰지 않는다."""
        from minint.pipeline.target_downloader.options import _make_ytdl_opts

        opts = _make_ytdl_opts(
            _FakeCtx(), "bv*+ba", "https://www.youtube.com/watch?v=imTeMjjlHUs"
        )
        yt_args = (opts.get("extractor_args") or {}).get("youtube") or {}
        assert "player_client" not in yt_args
        assert "player_clients" not in yt_args
