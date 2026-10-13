"""F2: yt-dlp PO 토큰 플러그인 수급 계약.

[왜 이 테스트가 있는가]
앱이 실패를 보고 PO 토큰 주입 시점을 판단하던 기존 방식 대신, yt-dlp의
POT 프레임워크가 필요 시점을 직접 판단해 플러그인에 토큰을 요청한다
(CLI 기동실험 실측). 그 위임이 성립하려면 플러그인이 **수급 파이프라인**으로
관리되어야 한다 — 임시 복사가 아니라 ComponentSpec + manifest + 검증이다.

[오프라인 원칙]
PyPI 조회는 네트워크이므로 여기서는 다루지 않는다. whl 제작 → 해제 →
검증 → 무결성 판정까지의 로컬 수급 경로를 실제 파일로 실증한다.
"""

import zipfile
from pathlib import Path

_FAKE_VERSION = "2.0.1"


def _make_plugin_whl(dest: Path) -> Path:
    """bgutil 플러그인 whl 목업 — `yt_dlp_plugins/` + dist-info 실물 구조."""
    whl = dest / f"bgutil_ytdlp_pot_provider-{_FAKE_VERSION}-py3-none-any.whl"
    with zipfile.ZipFile(whl, "w") as zf:
        zf.writestr(
            "yt_dlp_plugins/extractor/getpot_probe.py",
            "# F2 supply-path probe plugin\n",
        )
        zf.writestr(
            f"bgutil_ytdlp_pot_provider-{_FAKE_VERSION}.dist-info/METADATA",
            f"Metadata-Version: 2.1\nName: bgutil-ytdlp-pot-provider\n"
            f"Version: {_FAKE_VERSION}\n",
        )
    return whl


def _spec():
    from minint.infra.provisioning.resolver import MIRROR_REGISTRY

    return MIRROR_REGISTRY["ytdlp_plugins"]


class TestPluginSpecRegistered:
    """수급 등록 — 레지스트리 항목이 F2 계약을 만족한다."""

    def test_registry_entry(self):
        from minint.infra.provisioning.resolver import (
            MIRROR_REGISTRY,
            ComponentType,
        )

        spec = MIRROR_REGISTRY["ytdlp_plugins"]
        assert spec.type is ComponentType.PYTHON_PKG
        assert spec.install_rel_path == "yt-dlp/yt-dlp-plugins"
        assert spec.dist_name == "bgutil-ytdlp-pot-provider"
        assert spec.top_package == "yt_dlp_plugins"
        assert spec.verify_cmd, "verify 게이트가 꺼지면 수급 성공을 보장 못 한다"
        assert any("pypi" in m.name for m in spec.mirrors)

    def test_archive_type_is_whl_not_server(self):
        """상류명이 서버와 같아도 whl은 `server`로 오판하지 않는다."""
        from minint.infra.provisioning.planner import Planner

        assert (
            Planner._archive_type_from("bgutil_ytdlp_pot_provider-2.0.1-py3-none-any.whl", _spec())
            == "whl"
        )

    def test_entry_path_known(self, tmp_path):
        from minint.infra.provisioning.planner import Planner

        entry, known = Planner(tmp_path)._entry_path("ytdlp_plugins")
        assert known is True
        assert Path(entry).name == "yt-dlp-plugins"

    def test_scope_reuses_ytdl(self):
        """SCOPE 집합 변경 없음 — 플러그인은 yt-dlp 엔진으로 본다."""
        from minint.infra.provisioning.executor import _to_scope

        assert _to_scope("ytdlp_plugins") == "YTDL"


class TestPluginSupplyPath:
    """로컬 수급 경로 — 해제 → 검증 → 무결성 판정 실증."""

    def test_extract_verify_intact(self, tmp_path):
        from minint.infra.provisioning.manifest import (
            component_intact,
        )
        from minint.infra.provisioning.verifier import Verifier
        from minint.infra.updater import _extract_pylib_whl

        spec = _spec()
        dest = tmp_path / "yt-dlp-plugins"
        dest.mkdir()
        whl = _make_plugin_whl(tmp_path)

        assert _extract_pylib_whl(
            str(whl), str(dest), "bgutil_ytdlp_pot_provider-"
        ) is True

        v = Verifier.verify_python_pkg(spec, dest)
        assert v.success is True, v.error
        assert v.version == _FAKE_VERSION

        assert component_intact("ytdlp_plugins", dest) is True

    def test_damage_detected(self, tmp_path):
        """구성원 결손은 판정이 잡는다 — heal이 메울 근거."""
        import shutil

        from minint.infra.provisioning.manifest import (
            component_intact,
            missing_members,
        )
        from minint.infra.updater import _extract_pylib_whl

        dest = tmp_path / "yt-dlp-plugins"
        dest.mkdir()
        assert _extract_pylib_whl(
            str(_make_plugin_whl(tmp_path)), str(dest), "bgutil_ytdlp_pot_provider-"
        ) is True

        shutil.rmtree(dest / "yt_dlp_plugins")
        assert component_intact("ytdlp_plugins", dest) is False
        assert "yt_dlp_plugins" in missing_members("ytdlp_plugins", dest)


class TestBootstrapPutsPluginsOnPath:
    """부트스트랩이 플러그인 폴더를 sys.path에 올린다 (존재할 때만)."""

    def test_plugins_dir_on_syspath(self, tmp_path, monkeypatch):
        import sys

        from minint.foundation import config as config_mod
        from minint.infra.ytdlp import inprocess as inproc

        overlay = tmp_path / "yt-dlp"
        plugins = overlay / "yt-dlp-plugins"
        plugins.mkdir(parents=True)
        monkeypatch.setattr(
            config_mod, "yt_dlp_package_dir", lambda: str(overlay)
        )
        monkeypatch.setattr(
            config_mod, "ytdlp_plugins_dir", lambda: str(plugins)
        )
        try:
            got = inproc.bootstrap()
            assert got == str(overlay)
            assert sys.path[0] == str(overlay)
            assert str(plugins) in sys.path
        finally:
            for p in (str(overlay), str(plugins)):
                while p in sys.path:
                    sys.path.remove(p)
