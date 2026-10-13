"""F6: 폴더 구조 — 개명 + 표식 + trash 계약.

[왜 이 테스트가 있는가 — P8]
`bgutil` 설치 폴더가 상류 저장소명(`bgutil-ytdlp-pot-provider`)을 그대로
썼다. 폴더명은 컴포넌트 식별자여야지 상류명이 아니다 — F6에서 `bgutil/`로
개명하고(F7: 재수급 일원화), 고아가 된 구 폴더는 trash로 치운다.
"""

from pathlib import Path


def _registry():
    from minint.infra.provisioning.resolver import MIRROR_REGISTRY

    return MIRROR_REGISTRY


class TestComponentFolderMapping:
    """컴포넌트명 == 폴더명 — 개명은 registry 한 곳에서만 일어난다.

    [예외 명시] ytdlp(`yt-dlp`, 하이픈) · ytdlp_plugins(중첩 경로)는
    표에 직접 적는다. 예외를 코드 분기로 숨기면 다음 개명이 또 갈라진다.
    """

    def test_bgutil_installs_to_bgutil(self):
        assert _registry()["bgutil"].install_rel_path == "bgutil"

    def test_install_roots_are_unique(self):
        """설치 루트 충돌 없음 — 두 컴포넌트가 같은 폴더를 쓰지 않는다."""
        rels = [spec.install_rel_path for spec in _registry().values()]
        assert len(set(rels)) == len(rels), f"설치 경로 충돌: {rels}"

    def test_plugins_dir_matches_registry(self):
        """config 폴더 SSOT와 registry 경로가 같은 곳을 본다."""
        from minint.foundation import config as config_mod

        rel = _registry()["ytdlp_plugins"].install_rel_path
        assert Path(config_mod.ytdlp_plugins_dir()).name == Path(rel).name


class TestMarkersResolveUnderNewRoot:
    """표식은 상대 경로 — 루트가 바뀌어도 같은 트리를 본다."""

    def _server_tree(self, root: Path) -> Path:
        target = root / "server" / "build" / "main.js"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("x", encoding="utf-8")
        return target

    def test_intact_under_bgutil_root(self, tmp_path):
        from minint.infra.provisioning.manifest import (
            component_intact,
            missing_members,
        )

        new_root = tmp_path / "bgutil"
        new_root.mkdir()
        self._server_tree(new_root)
        assert component_intact("bgutil", new_root) is True
        assert missing_members("bgutil", new_root) == ()

    def test_missing_build_fails(self, tmp_path):
        from minint.infra.provisioning.manifest import (
            component_intact,
            missing_members,
        )

        new_root = tmp_path / "bgutil"
        (new_root / "server").mkdir(parents=True)
        assert component_intact("bgutil", new_root) is False
        assert "server/build/main.js" in missing_members("bgutil", new_root)


class TestLegacyTrashPurge:
    """trash 제거 — 아는 잎만, stranded 없이, 진행 중 파일 보호."""

    def _base(self, tmp_path: Path) -> Path:
        base = tmp_path / "appstate"
        for leaf in (
            "yt_dlp_plugins",
            "components/yt-dlp/yt_dlp_plugins",
            "bin/yt-dlp",
            "downloads/ffmpeg",
            "bgutil-ytdlp-pot-provider",
        ):
            (base / leaf).mkdir(parents=True, exist_ok=True)
        return base

    def test_static_leaves_purged_without_bgutil_success(self, tmp_path):
        from minint.infra.provisioning.committer import purge_legacy_trash

        base = self._base(tmp_path)
        removed = purge_legacy_trash(base, bgutil_reprovisioned=False)
        assert "bgutil-ytdlp-pot-provider" not in removed
        assert (base / "bgutil-ytdlp-pot-provider").is_dir()
        for leaf in (
            "yt_dlp_plugins",
            "components/yt-dlp/yt_dlp_plugins",
            "bin/yt-dlp",
            "downloads/ffmpeg",
        ):
            assert not (base / leaf).exists(), leaf

    def test_old_bgutil_dir_purged_on_fresh_provision(self, tmp_path):
        from minint.infra.provisioning.committer import purge_legacy_trash

        base = self._base(tmp_path)
        removed = purge_legacy_trash(base, bgutil_reprovisioned=True)
        assert "bgutil-ytdlp-pot-provider" in removed
        assert not (base / "bgutil-ytdlp-pot-provider").exists()

    def test_live_download_file_untouched(self, tmp_path):
        """`downloads/ffmpeg`가 파일이면 진행 중 산출물 — 손대지 않는다."""
        from minint.infra.provisioning.committer import purge_legacy_trash

        base = tmp_path / "appstate"
        (base / "downloads").mkdir(parents=True)
        live = base / "downloads" / "ffmpeg"
        live.write_bytes(b"in-flight")
        removed = purge_legacy_trash(base, bgutil_reprovisioned=True)
        assert live.is_file()
        assert "downloads/ffmpeg" not in removed
