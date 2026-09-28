"""배포판(ChzzkTube.spec) 계약 — 무엇을 동봉해야 하고 무엇을 동봉하지 말아야 하는가.

[왜 이 테스트가 필요한가 — 실측 2026-09-28]
`ChzzkTube.spec`는 node.exe와 bgutil 서버를 `_datas`에 동봉하고 있었다.
그런데 런타임 탐색 코드는 그 동봉물을 **읽지 않는다**:

  - `node_provider.node_exe()`  — "frozen 번들(_MEIPASS, _internal), bundle_root
                                  , 시스템 PATH 완전 제거" (v3.10.0 SSOT)
  - `pot_server.server_home()`  — "frozen 번들(bundle_root), _MEIPASS 경로
                                  탐색 완전 제거"

즉 아무도 읽지 않는 데이터를 패키지에 심고 있었다. 부풀림, 재현성 결함
(빌드 머신에 `~/bgutil-ytdlp-pot-provider`가 있어야 결과가 달라진다),
그리고 "교차 빌드 불가"라는 제약의 유일한 이유가 죽은 코드였다.

이 테스트는 spec을 **실제로 실행해** `_datas`에 무엇이 들어가는지 관찰한다.
텍스트 검색이 아니라 산출물을 봄으로써, 누군가 동봉을 되살려도 즉시 걸린다.
"""
from pathlib import Path
from unittest.mock import MagicMock

import ast
import importlib
import inspect

import pytest

_REPO = Path(__file__).resolve().parent.parent
_SPEC = _REPO / "ChzzkTube.spec"


def _code_only(func) -> str:
    """함수의 docstring을 제외한 실제 코드만 반환.

    [왜 이게 필요한가] docstring은 사람이 읽는 설명이다. `node_exe()`의
    docstring은 "bundle_root 완전 제거"라고 적고 있는데, 그 문자열을
    grep하면 "이 함수가 bundle_root를 쓴다"로 **오판**한다. 계약 테스트가
    봐야 하는 것은 실행되는 코드이지 사람이 읽는 주석이 아니다. ast로
    docstring 노드를 제거한 뒤 unparse하면 둘이 섞이지 않는다.

    [실측 이 반식이 필요했던 이유] 첫 시도에서 이 헬퍼 없이 문자열 검색으로
    검사했고, docstring에 적힌 "bundle_root" 때문에 node_exe/server_home가
    "번들을 쓴다"는 거짓 실패가 났다. 테스트가 틀린 채 넘어갔던 순간이다.
    """
    tree = ast.parse(inspect.getsource(func))
    fn = tree.body[0]
    if (
        fn.body
        and isinstance(fn.body[0], ast.Expr)
        and isinstance(fn.body[0].value, ast.Constant)
        and isinstance(fn.body[0].value.value, str)
    ):
        fn.body.pop(0)
    return ast.unparse(tree)


def _run_spec():
    """ChzzkTube.spec을 스텁과 함께 실행하고 모듈 네임스페이스를 반환.

    PyInstaller는 spec을 `exec`할 때 SPECPATH/Analysis/PYZ/EXE/COLLECT를
    전역으로 주입한다. 여기서도 동일하게 준비하면 spec의 최상위 로직
    (`_datas` 구성)이 그대로 실행된다.
    """
    assert _SPEC.exists(), f"spec 없음: {_SPEC}"
    src = _SPEC.read_text(encoding="utf-8")
    ns = {
        "SPECPATH": str(_REPO),
        "DISTPATH": "/tmp/cz_spec_dist",
        "workpath": "/tmp/cz_spec_work",
        "Analysis": MagicMock(),
        "PYZ": MagicMock(),
        "EXE": MagicMock(),
        "COLLECT": MagicMock(),
    }
    exec(compile(src, "ChzzkTube.spec", "exec"), ns)  # noqa: S102 — spec 자체가 스크립트
    return ns


class TestNoDeadBundling:
    """동봉하면 안 되는 것 — 런타임이 읽지 않는다."""

    def test_node_is_not_bundled(self):
        """node를 동봉하지 않는다 — node_exe()는 bundle_root를 탐색하지 않는다."""
        datas = _run_spec()["_datas"]
        node_sources = [
            src for src, _ in datas if Path(src).name.lower().startswith("node")
        ]
        assert node_sources == [], (
            f"node가 동봉돼 있다: {node_sources} — 읽는 코드가 없다"
            "(node_provider.node_exe는 번들 탐색을 제거했다)"
        )

    def test_bgutil_server_is_not_bundled(self):
        """bgutil 서버를 동봉하지 않는다 — server_home()는 _MEIPASS를 보지 않는다."""
        datas = _run_spec()["_datas"]
        targets = [str(dst) for _, dst in datas]
        assert "bgutil-ytdlp-pot-provider" not in targets, (
            "bgutil 서버가 동봉돼 있다 — 읽는 코드가 없다"
            "(pot_server.server_home는 번들 탐색을 제거했다)"
        )

    def test_no_dead_bundling_helpers_remain(self):
        """죽은 동봉 헬퍼의 **정의**가 남아 있지 않다.

        텍스트 전체가 아니라 **실행 가능한 정의**를 찾는다. 제거 이유를
        설명하는 주석에 함수명이 적혀 있는 것은 정상이지만, 그걸 보고
        "살아있다"고 판단하면 안 된다. ast로 실제 FunctionDef만 센다.
        """
        tree = ast.parse(_SPEC.read_text(encoding="utf-8"))
        defined = {
            n.name
            for n in ast.walk(tree)
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
        }
        for dead in ("_bundle_node_exe", "_stage_pruned_server"):
            assert dead not in defined, f"{dead} 정의가 spec에 남아 있다 (죽은 코드)"


class TestKeptBundling:
    """유지해야 하는 동봉 — 실제로 읽힌다."""

    def test_icons_and_fonts_are_bundled(self):
        """아이콘·폰트는 계속 동봉된다 (UI 자산)."""
        datas = _run_spec()["_datas"]
        sources = [Path(src).name for src, _ in datas]
        assert "icon.ico" in sources
        assert any(n.endswith(".ttf") for n in sources)

    def test_runtime_never_reads_bundle_for_deps(self):
        """런타임 탐색 코드에 번들 폴백이 없다 — 사양과 코드가 같은 방향인지 확인.

        spec을 아무리 고쳐도, 런타임이 bundle_root를 본다면 그건 spec 문제가
        아니라 코드 문제다. 이 테스트는 그 경계를 고정한다.
        """
        from chzzktube.infra import node_provider, pot_server

        assert "bundle_root" not in _code_only(node_provider.node_exe)
        assert "bundle_root" not in _code_only(pot_server.server_home)


class TestYtDlpNoBundlePriority:
    """yt-dlp은 동봉하지 않는다 — 따라서 번들 최우선 분기도 없다."""

    def test_yt_dlp_path_does_not_prefer_bundle(self):
        """yt_dlp_path()가 번들 경로를 최우선으로 넣지 않는다.

        yt-dlp 바이너리는 배포판에 동봉되지 않는다(spec에 없음). 그런데
        `yt_dlp_path()`는 `bundle_root()/yt-dlp`을 candidates 맨 앞에 넣는
        분기를 갖고 있었다 — 언제나 실패하는 죽은 코드였고, 동시에
        "앱 전용 경로가 SSOT"라는 원칙과 충돌했다.
        """
        from chzzktube.infra.yt_dlp_binary import yt_dlp_path

        src = _code_only(yt_dlp_path)
        assert "bundle_root" not in src, (
            "yt_dlp_path()가 번들을 탐색한다 — yt-dlp은 동봉되지 않으므로 "
            "이 분기는 언제나 실패하는 죽은 코드"
        )


@pytest.mark.parametrize(
    "module,func_name",
    [
        ("chzzktube.infra.node_provider", "node_exe"),
        ("chzzktube.infra.pot_server", "server_home"),
    ],
)
def test_no_bundle_fallback_in_runtime(module, func_name):
    """node_exe/server_home는 번들 경로를 탐색하지 않는다 (SSOT=v3.10.0)."""
    mod = importlib.import_module(module)
    src = _code_only(getattr(mod, func_name))
    assert "bundle_root" not in src and "_MEIPASS" not in src
