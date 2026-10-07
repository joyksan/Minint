"""배포판(Minint.spec) 계약 — 무엇을 동봉해야 하고 무엇을 동봉하지 말아야 하는가.

[왜 이 테스트가 필요한가 — 실측 2026-09-28]
`Minint.spec`는 node.exe와 bgutil 서버를 `_datas`에 동봉하고 있었다.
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
import ast
import importlib
import inspect
from pathlib import Path
from unittest.mock import MagicMock

import pytest

_REPO = Path(__file__).resolve().parent.parent
_SPEC = _REPO / "Minint.spec"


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
    """Minint.spec을 스텁과 함께 실행하고 모듈 네임스페이스를 반환.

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
    exec(compile(src, "Minint.spec", "exec"), ns)  # noqa: S102 — 배포 매니페스트 실행 검증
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

    def test_plugin_datas_still_declared(self):
        """플러그인·아이콘(Windows .ico / macOS .icns / 공용 .png)·폰트 동봉은 유지된다."""
        datas = _run_spec()["_datas"]
        sources = [Path(src).name for src, _ in datas]
        assert "icon.ico" in sources
        assert "icon.icns" in sources
        assert "icon.png" in sources
        assert any(n.endswith(".ttf") for n in sources)

    def test_exe_icon_cross_platform_contract(self, monkeypatch):
        """플랫폼에 따라 EXE 아이콘이 적절하게 선택된다 (Windows .ico vs macOS .icns)."""
        import sys

        # Windows 환경 시뮬레이션
        monkeypatch.setattr(sys, "platform", "win32")
        ns_win = _run_spec()
        exe_call = ns_win["EXE"].call_args
        assert exe_call is not None
        win_icons = exe_call.kwargs.get("icon", [])
        assert any(p.endswith(("win/icon.ico", "icon.ico")) for p in win_icons)

        # macOS 환경 시뮬레이션
        monkeypatch.setattr(sys, "platform", "darwin")
        ns_mac = _run_spec()
        mac_exe_call = ns_mac["EXE"].call_args
        assert mac_exe_call is not None
        mac_icons = mac_exe_call.kwargs.get("icon", [])
        assert any(p.endswith("mac/icon.icns") for p in mac_icons)


class TestPluginMissingWarns:
    """F1 — 플러그인 부재는 조용히 스킵하지 않고 빌드 로그에 경고한다.

    [왜 spec을 실제로 실행하는가] `_plugin_dir()` 분기는 빌드 머신 환경에
    종속된다. 텍스트 존재 검사는 "경고문이 있다"만 보고, 정작 None일 때
    찍히는지(else 분기 도달)는 보지 못한다. 탐색 2종을 막아 부재를 재현하고
    spec을 그대로 실행해 경고를 관찰한다 — 이 파일의 기존 철학과 동일.
    """

    def test_missing_plugin_emits_warning(self, monkeypatch, capsys):
        import importlib.metadata as im
        import importlib.util as iu

        def _no_plugin(*a, **k):
            raise ImportError("no plugin in this env")

        monkeypatch.setattr(iu, "find_spec", _no_plugin)
        monkeypatch.setattr(im, "distribution", _no_plugin)
        datas = _run_spec()["_datas"]
        out = capsys.readouterr().out
        assert "WARNING" in out and "yt_dlp_plugins" in out, (
            f"플러그인 부재 경고 없음: {out!r}"
        )
        assert not any(dst == "yt_dlp_plugins" for _, dst in datas), (
            "플러그인이 없는데 동봉됐다 — 탐색 실패와 동봉이 어긋난다"
        )


class TestSpecEmitsManifest:
    """spec이 빌드 후 매니페스트를 발행한다 — 배포판이 자신을 증명한다.

    [왜 이걸 테스트하는가] `_stage_pruned_server`를 지운 것처럼,
    매니페스트 발행도 **실제로 spec이 호출해야** 의미가 있다. 호출부가
    사라지면 형식만 남아 아무도 안 쓰는 코드가 된다 — 그게 P1-1에서
    지운 바로 그 종류의 죽은 코드다.
    """

    def test_spec_references_manifest_builder(self):
        src = _SPEC.read_text(encoding="utf-8")
        assert "build_manifest" in src, (
            "spec이 매니페스트를 발행하지 않는다 — 형식만 있고 아무도 안 쓴다"
        )

    def test_spec_manifest_failure_does_not_fail_build(self):
        """매니페스트 발행부에 예외 가드가 있다 — 하나가 죽으면 빌드가 죽는다.

        [이유] 매니페스트는 **안전장치**이지 빌드 산출물이 아니다.
        이 단계에서 예외를 내면 배포판 자체가 안 나온다. 무결성 부재를
        "빌드 실패"로 승격시키는 것은 목적을 뒤집는 것이다.

        [실측으로 잡은 것] 첫 구현은 `except Exception`을 쓰고 이 테스트는
        **bare except(타입 없음)를 찾았다** — 둘 다 광범위하지만, 지금
        코드는 `except Exception`이라 이 단언은 거짓 실패한다. 광범위
        except의 존재를 확인하는 올바른 방법은 "매니페스트 블록이
        try로 감싸져 있고 그 안에 광범위 except가 있는가"를 보는 것이다.
        """
        tree = ast.parse(_SPEC.read_text(encoding="utf-8"))
        manifest_try = None
        for node in ast.walk(tree):
            if not isinstance(node, ast.Try):
                continue
            # 매니페스트 발행부 식별: build_manifest 호출이 들어있는 try
            body_text = ast.unparse(node)
            if "build_manifest" in body_text:
                manifest_try = node
                break

        assert manifest_try is not None, (
            "spec에 매니페스트 발행 try 블록이 없다 — 실패 시 빌드가 죽는다"
        )
        broad = [
            h
            for h in manifest_try.handlers
            if h.type is None
            or (isinstance(h.type, ast.Name) and h.type.id in ("Exception", "BaseException"))
        ]
        assert broad, "매니페스트 try 블록에 광범위 except가 없다"

    def test_runtime_never_reads_bundle_for_deps(self):
        """런타임 탐색 코드에 번들 폴백이 없다 — 사양과 코드가 같은 방향인지 확인.

        spec을 아무리 고쳐도, 런타임이 bundle_root를 본다면 그건 spec 문제가
        아니라 코드 문제다. 이 테스트는 그 경계를 고정한다.
        """
        from minint.infra import node_provider_service as node_provider
        from minint.infra import pot_server_service as pot_server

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
        from minint.infra.ytdlp.binary import yt_dlp_path

        src = _code_only(yt_dlp_path)
        assert "bundle_root" not in src, (
            "yt_dlp_path()가 번들을 탐색한다 — yt-dlp은 동봉되지 않으므로 "
            "이 분기는 언제나 실패하는 죽은 코드"
        )


@pytest.mark.parametrize(
    "module,func_name",
    [
        ("minint.infra.node_provider_service", "node_exe"),
        ("minint.infra.pot_server_service", "server_home"),
    ],
)
def test_no_bundle_fallback_in_runtime(module, func_name):
    """node_exe/server_home는 번들 경로를 탐색하지 않는다 (SSOT=v3.10.0)."""
    mod = importlib.import_module(module)
    src = _code_only(getattr(mod, func_name))
    assert "bundle_root" not in src and "_MEIPASS" not in src
