"""F3: PO 토큰 직접 주입 폐지 — yt-dlp 판단 위임 계약 (ADR-008).

[왜 이 테스트가 있는가]
앱이 실패를 보고 `extractor_args`에 `po_token`을 직접 주입하던 시대에는
클라이언트 추측(`web` vs `web_embedded`)이 순정 폴백을 덮어썼다.
이제는 yt-dlp의 POT 프레임워크가 필요 시점을 직접 판단해 수급 플러그인에
요청하므로, 앱은 토큰을 만져서는 안 된다 — 이중 주입은 토큰 충돌이다.
"""

import ast
from pathlib import Path

_REPO = Path(__file__).resolve().parent.parent


def _defined_functions(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return {
        n.name
        for n in ast.walk(tree)
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
    }


def _imported_names(path: Path, module: str) -> set[str]:
    """`from <module> import (...)` 이름 집합 — 실행 코드가 아니라 정의 참조."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: set[str] = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.ImportFrom) and n.module == module:
            names.update(a.asname or a.name for a in n.names)
    return names


class TestDirectInjectionRemoved:
    """직접 주입 3함수 삭제 — 정의도 재수출도 남지 않는다.

    [방식] `test_no_dead_bundling_helpers_remain` 선례와 동일한 AST 정의
    검사다. 주석 속 언급(역사 서술)은 허용하고 실행 정의를 본다.
    """

    def test_apply_pot_opts_gone(self):
        assert "_apply_pot_opts" not in _defined_functions(
            _REPO / "minint/core/client_opts.py"
        )

    def test_fetch_po_token_gone(self):
        assert "fetch_po_token" not in _defined_functions(
            _REPO / "minint/infra/po_client.py"
        )

    def test_clean_stale_plugin_gone(self):
        assert "clean_stale_plugin" not in _defined_functions(
            _REPO / "minint/infra/pot_server_service.py"
        )

    def test_facade_reexports_gone(self):
        facade = _REPO / "minint/infra/pot_provider_service.py"
        tree = ast.parse(facade.read_text(encoding="utf-8"))
        exported: set[str] = set()
        for n in ast.walk(tree):
            if isinstance(n, ast.Assign):
                for t in n.targets:
                    if getattr(t, "id", "") == "__all__":
                        exported.update(
                            e.value for e in n.value.elts
                            if isinstance(e, ast.Constant)
                        )
        assert "fetch_po_token" not in exported
        assert "clean_stale_plugin" not in exported
        assert "fetch_po_token" not in _imported_names(
            facade, "minint.infra.po_client"
        )
        assert "clean_stale_plugin" not in _imported_names(
            facade, "minint.infra.pot_server_service"
        )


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
