"""F8: npm 판정 위임 — 중복 판정 0건 계약.

[왜 이 테스트가 있는가]
npm 무결성 규칙이 manifest 표와 `bundled_npm_ok()` 함수 두 곳에 살았다.
한쪽만 고치면 판정이 조용히 어긋난다(P3-15a 실측). F8에서 함수를 삭제하고
표에 일원화했으므로, 부활과 우회를 모두 막는다.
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


class TestNoDuplicateNpmVerdict:
    """중복 판정 0건 — 정의도 재수출도 남지 않는다."""

    def test_definition_gone(self):
        assert "bundled_npm_ok" not in _defined_functions(
            _REPO / "minint/infra/node_provider_service.py"
        )

    def test_facade_reexport_gone(self):
        import minint.infra.pot_provider_service as facade

        assert "bundled_npm_ok" not in facade.__all__
        assert not hasattr(facade, "bundled_npm_ok")


def _node_tree(base: Path, *, with_npm: bool) -> Path:
    """정상 node 배치 — `bin/node` + `lib/node_modules/npm/package.json`."""
    exe = base / "node" / "bin" / "node"
    exe.parent.mkdir(parents=True, exist_ok=True)
    exe.write_text("x", encoding="utf-8")
    if with_npm:
        pkg = base / "node" / "lib" / "node_modules" / "npm" / "package.json"
        pkg.parent.mkdir(parents=True, exist_ok=True)
        pkg.write_text("{}", encoding="utf-8")
    return exe


class TestDelegationEndToEnd:
    """위임 종단 실증 — 같은 표가 heal 감지를 움직인다."""

    def _worker_missing(self, monkeypatch, node_exe):
        from minint.control.pot_coordinator import _POTWorker

        worker = _POTWorker(mode="prewarm")
        monkeypatch.setattr(
            "minint.infra.node_provider_service.node_exe",
            lambda probe_version=False: node_exe,
        )
        monkeypatch.setattr(
            "minint.infra.pot_server_service.built_server_js", lambda: True
        )
        monkeypatch.setattr(
            "minint.infra.components_registry.ffmpeg_exe", lambda: "fake_ffmpeg"
        )
        monkeypatch.setattr(
            "minint.infra.ytdlp.inprocess.package_entry", lambda: True
        )
        worker._detect_missing()
        return worker.missing

    def test_intact_tree_not_missing(self, monkeypatch, tmp_path):
        exe = _node_tree(tmp_path, with_npm=True)
        assert "node" not in self._worker_missing(monkeypatch, str(exe))

    def test_npm_damage_detected(self, monkeypatch, tmp_path):
        exe = _node_tree(tmp_path, with_npm=False)
        assert "node" in self._worker_missing(monkeypatch, str(exe))
