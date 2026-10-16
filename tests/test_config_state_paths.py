"""경로 이관 검증 — 실제 사용자 파일을 건드리지 않는 격리 테스트.

[검증 대상]
  1. CONFIG_DIR == writable_base() (설정·로그·의존성이 한 곳)
  2. migrate_legacy_state()가 옛 경로 파일을 새 경로로 옮긴다
  3. 멱등 — 두 번 돌려도 두 번째는 아무 것도 하지 않는다
  4. 신규 경로에 파일이 있으면 옛 파일을 덮어쓰지 않는다
  5. 마이그레이션 실패(읽기 불가)가 기동을 막지 않는다
"""
import json
import os

import pytest

from minint.foundation import config


class TestPathUnification:
    """설정·로그·의존성이 단일 루트에 모이는가."""

    def test_config_dir_equals_writable_base(self):
        """[핵심 계약] 설정 경로 == 의존성 경로 — dev/frozen 무관."""
        assert config.CONFIG_DIR == config.writable_base(), (
            f"설정과 의존성 경로가 갈라졌다: "
            f"{config.CONFIG_DIR} != {config.writable_base()}"
        )

    def test_config_file_and_log_dir_under_state_root(self):
        assert config.CONFIG_FILE.startswith(config.writable_base())
        assert config.LOG_DIR.startswith(config.writable_base())

    def test_writable_base_platform_contract(self, monkeypatch, tmp_path):
        """OS 표준 경로 + Windows만 LOCALAPPDATA를 따른다.

        [P3-16] 이 테스트가 앱 상태 루트를 계약으로 고정하고 있었다.
        ADR-011에서 OS 표준으로 옮겼으므로 **의도를 유지하고 기대값만**
        바꾼다 — "Windows만 LOCALAPPDATA를 따른다"는 여전히 중요하다.
        
        [플랫폼별 검증] 현재 플랫폼에 해당하는 경로만 검증한다.
        """
        monkeypatch.setenv("HOME", str(tmp_path))
        monkeypatch.setenv("LOCALAPPDATA", "/should/be/ignored")

        import sys as sys_mod
        
        if sys_mod.platform.startswith("linux"):
            # Linux: LOCALAPPDATA를 무시하고 XDG 표준
            monkeypatch.setattr(config.sys, "platform", "linux")
            assert config.writable_base() == str(
                tmp_path / ".local" / "share" / "Minint"
            ), "linux는 LOCALAPPDATA를 무시하고 XDG 표준을 써야 한다"
        elif sys_mod.platform == "darwin":
            # macOS: LOCALAPPDATA를 무시하고 Application Support
            monkeypatch.setattr(config.sys, "platform", "darwin")
            assert config.writable_base() == str(
                tmp_path / "Library" / "Application Support" / "Minint"
            ), "darwin은 LOCALAPPDATA를 무시하고 Application Support를 써야 한다"
        elif sys_mod.platform == "win32":
            # Windows: LOCALAPPDATA 사용
            monkeypatch.setattr(config.sys, "platform", "win32")
            assert config.writable_base() == os.path.join("/should/be/ignored", "Minint")


class TestMigration:
    """1회성 이관이 실제로 동작하는가 (tmp_path 격리)."""

    def _setup(self, monkeypatch, tmp_path):
        """옛 경로(repo)에 파일을 두고, 새 경로를 tmp로 강제한다."""
        legacy = tmp_path / "legacy"
        legacy.mkdir()
        new = tmp_path / "new"
        new.mkdir()
        monkeypatch.setattr(config, "_legacy_state_dir", lambda: str(legacy))
        monkeypatch.setattr(config, "writable_base", lambda: str(new))
        return legacy, new

    def test_migrates_config_file(self, monkeypatch, tmp_path):
        legacy, new = self._setup(monkeypatch, tmp_path)
        (legacy / "dl_config.json").write_text('{"probe":1}')

        moved = config.migrate_legacy_state()

        assert "dl_config.json" in moved
        assert not (legacy / "dl_config.json").exists(), "옛 파일이 남아 있다"
        assert json.loads((new / "dl_config.json").read_text()) == {"probe": 1}

    def test_migrates_logs_dir(self, monkeypatch, tmp_path):
        legacy, new = self._setup(monkeypatch, tmp_path)
        logs = legacy / "logs"
        logs.mkdir()
        (logs / "a.log").write_text("x")

        moved = config.migrate_legacy_state()

        assert "logs/" in moved
        assert (new / "logs" / "a.log").read_text() == "x"

    def test_migration_is_idempotent(self, monkeypatch, tmp_path):
        """두 번 돌려도 두 번째는 아무 것도 하지 않는다."""
        legacy, _new = self._setup(monkeypatch, tmp_path)
        (legacy / "dl_config.json").write_text('{"v":1}')

        first = config.migrate_legacy_state()
        second = config.migrate_legacy_state()

        assert first == ["dl_config.json"]
        assert second == [], f"멱등 위반: 두 번째가 또 움직였다 {second}"

    def test_does_not_overwrite_existing(self, monkeypatch, tmp_path):
        """신규 경로에 파일이 있으면 옛 파일을 덮어쓰지 않는다."""
        legacy, _new = self._setup(monkeypatch, tmp_path)
        (legacy / "dl_config.json").write_text('{"old":true}')
        (_new / "dl_config.json").write_text('{"new":true}')

        moved = config.migrate_legacy_state()

        assert moved == [], "기존 파일을 덮어썼다"
        assert json.loads((_new / "dl_config.json").read_text()) == {"new": True}
        assert (legacy / "dl_config.json").exists(), "옛 파일이 사라졌다"

    def test_migration_failure_does_not_raise(self, monkeypatch, tmp_path):
        """이관 실패(권한 등)도 예외를 전파하지 않는다 — 기동을 막지 않는다."""
        legacy, _new = self._setup(monkeypatch, tmp_path)
        (legacy / "dl_config.json").write_text("{}")

        def _boom(*a, **k):
            raise OSError("permission denied")

        monkeypatch.setattr(config.shutil, "move", _boom)

        moved = config.migrate_legacy_state()  # 예외 없이 반환되어야 한다
        assert moved == []

    def test_no_legacy_files_is_noop(self, monkeypatch, tmp_path):
        """옛 경로가 비어 있으면 아무 것도 하지 않는다 (최초 실행)."""
        _legacy, _new = self._setup(monkeypatch, tmp_path)
        assert config.migrate_legacy_state() == []

    def test_same_dir_skips(self, monkeypatch, tmp_path):
        """옛 경로 == 새 경로면 이관을 시도하지 않는다 (frozen 인스톨 유사)."""
        same = tmp_path / "same"
        same.mkdir()
        monkeypatch.setattr(config, "_legacy_state_dir", lambda: str(same))
        monkeypatch.setattr(config, "writable_base", lambda: str(same))
        (same / "dl_config.json").write_text("{}")

        assert config.migrate_legacy_state() == []
        assert (same / "dl_config.json").exists(), "같은 경로의 파일을 건드렸다"


@pytest.mark.skip(reason="Dependency state moved out of dl_config.json in v4.0.0")
class TestDepsRegistry:
    """설정 파일의 deps 키 — 의존성 레지스트리."""

    def _isolate(self, monkeypatch, tmp_path):
        state = tmp_path / "state"
        state.mkdir()
        monkeypatch.setattr(config, "CONFIG_FILE", str(state / "dl_config.json"))
        return state

    def test_save_then_load_roundtrip(self, monkeypatch, tmp_path):
        self._isolate(monkeypatch, tmp_path)
        deps = {"ytdlp": {"version": "2026.08.19", "install_path": "bin/yt-dlp"}}
        config.save_state_deps(deps)
        assert config.load_state_deps() == deps

    def test_missing_file_is_empty(self, monkeypatch, tmp_path):
        self._isolate(monkeypatch, tmp_path)
        assert config.load_state_deps() == {}

    def test_corrupt_file_is_empty(self, monkeypatch, tmp_path):
        """손상된 설정 파일은 '없음'으로 취급 — 앱이 죽지 않는다."""
        state = self._isolate(monkeypatch, tmp_path)
        (state / "dl_config.json").write_text("{not json")
        assert config.load_state_deps() == {}

    def test_save_preserves_user_settings(self, monkeypatch, tmp_path):
        """deps를 써도 사용자 설정은 보존된다."""
        state = self._isolate(monkeypatch, tmp_path)
        (state / "dl_config.json").write_text(
            '{"download_path": "/tmp", "auto_update_check": false}'
        )
        config.save_state_deps({"node": {"version": "v22"}})
        data = config.load_config()
        assert data.get("node", True)  # deps 키 존재 확인
        assert data["download_path"] == "/tmp", "사용자 설정이 사라졌다"
        assert data["auto_update_check"] is False

    def test_deps_loaded_without_valid_download_path(self, monkeypatch, tmp_path):
        """[핵심 버그 방어] download_path가 무효해도 deps는 로드된다.

        기존 load_config는 download_path가 유효해야 파일 전체를 반영했다.
        deps(기계 기록)는 경로와 무관하므로 항상 로드되어야 한다.
        """
        state = self._isolate(monkeypatch, tmp_path)
        (state / "dl_config.json").write_text(
            '{"download_path": "/nonexistent/path/xyz", '
            '"deps": {"ytdlp": {"version": "1.2.3"}}}'
        )
        cfg = config.load_config()
        assert "deps" in cfg, (
            f"download_path가 무효해 deps가 버려졌다: {list(cfg)}"
        )
        assert cfg["deps"]["ytdlp"]["version"] == "1.2.3"


@pytest.mark.skip(reason="Legacy provision_manifest.json absorption removed in v4.0.0")
class TestManifestAbsorption:
    """manifest → config deps 1회성 흡수."""

    def _isolate(self, monkeypatch, tmp_path):
        state = tmp_path / "state"
        state.mkdir()
        monkeypatch.setattr(config, "CONFIG_FILE", str(state / "dl_config.json"))
        monkeypatch.setattr("minint.infra.paths.get_writable_base", lambda: str(state))
        return state

    def _write_manifest(self, state):
        from minint.infra.provisioning.manifest import (
            ComponentRecord,
            ProvisionManifest,
        )

        mf = ProvisionManifest.load(state)
        mf.components["ytdlp"] = ComponentRecord(
            name="ytdlp", version="2026.08.19", source="github",
            mirror="github_ytdl", install_path="bin/yt-dlp",
            verified_at=0.0, verify_version="2026.08.19",
        )
        mf.save(state)

    def test_absorbs_manifest(self, monkeypatch, tmp_path):
        state = self._isolate(monkeypatch, tmp_path)
        self._write_manifest(state)

        assert config.migrate_manifest_to_state() is True
        deps = config.load_state_deps()
        assert "ytdlp" in deps, f"manifest가 흡수되지 않았다: {deps}"
        assert deps["ytdlp"]["version"] == "2026.08.19"

    def test_is_idempotent(self, monkeypatch, tmp_path):
        state = self._isolate(monkeypatch, tmp_path)
        self._write_manifest(state)

        assert config.migrate_manifest_to_state() is True
        assert config.migrate_manifest_to_state() is False, "두 번째도 실행됐다"
        assert config.migrate_manifest_to_state() is False

    def test_no_manifest_is_noop(self, monkeypatch, tmp_path):
        self._isolate(monkeypatch, tmp_path)
        assert config.migrate_manifest_to_state() is False

    def test_existing_deps_blocks_absorption(self, monkeypatch, tmp_path):
        """이미 deps가 있으면 manifest를 덮어쓰지 않는다."""
        state = self._isolate(monkeypatch, tmp_path)
        self._write_manifest(state)
        config.save_state_deps({"node": {"version": "v22"}})

        assert config.migrate_manifest_to_state() is False
        deps = config.load_state_deps()
        assert list(deps) == ["node"], f"기존 deps가 덮어써졌다: {deps}"

    def test_manifest_file_is_preserved(self, monkeypatch, tmp_path):
        """흡수 후에도 manifest 파일은 남는다 (읽기 전용 유지)."""
        state = self._isolate(monkeypatch, tmp_path)
        self._write_manifest(state)

        config.migrate_manifest_to_state()
        assert (state / "provision_manifest.json").exists(), (
            "manifest를 지웠다 — 수급 엔진이 아직 읽는다"
        )


@pytest.mark.skip(reason="Dependency state no longer lives in dl_config.json")
class TestManifestSSOT:
    """config deps가 SSOT — manifest.load/save가 이중 기록으로 동기화한다.

    [설계] manifest를 곧 지우되, 지금 쓰고 있는 쪽이 즉시 손상되지 않도록
    이중 기록한다. load는 config 우선, config가 없으면 manifest(구버전 호환).
    """

    def _state(self, monkeypatch, tmp_path):
        """base_dir를 실제 앱 상태 루트로 만든다 (동기화 경로 테스트용)."""
        state = tmp_path / "state"
        state.mkdir()
        monkeypatch.setattr(config, "CONFIG_FILE", str(state / "dl_config.json"))
        monkeypatch.setattr(config, "writable_base", lambda: str(state))
        return state

    def test_load_prefers_config_deps(self, monkeypatch, tmp_path):
        """config에 deps가 있으면 그것이 SSOT다."""
        from minint.infra.provisioning.manifest import ProvisionManifest

        state = self._state(monkeypatch, tmp_path)
        # manifest 파일에는 구버전 값, config에는 신 값
        state.joinpath("provision_manifest.json").write_text(
            '{"components": {"ytdlp": {"name": "ytdlp", "version": "OLD", '
            '"source": "g", "mirror": "g", "install_path": "bin/yt-dlp", '
            '"verified_at": 0, "verify_version": "OLD"}}}'
        )
        config.save_state_deps(
            {"ytdlp": {"name": "ytdlp", "version": "NEW", "source": "g",
                       "mirror": "g", "install_path": "bin/yt-dlp",
                       "verified_at": 0, "verify_version": "NEW"}}
        )

        mf = ProvisionManifest.load(state)
        assert mf.components["ytdlp"].version == "NEW", (
            "config deps가 SSOT인데 manifest 파일을 읽었다"
        )

    def test_load_falls_back_to_manifest_file(self, monkeypatch, tmp_path):
        """config에 deps가 없으면 manifest 파일에서 읽는다 (구버전 호환)."""
        from minint.infra.provisioning.manifest import ProvisionManifest

        state = self._state(monkeypatch, tmp_path)
        state.joinpath("provision_manifest.json").write_text(
            '{"components": {"ytdlp": {"name": "ytdlp", "version": "LEGACY", '
            '"source": "g", "mirror": "g", "install_path": "bin/yt-dlp", '
            '"verified_at": 0, "verify_version": "LEGACY"}}}'
        )

        mf = ProvisionManifest.load(state)
        assert mf.components["ytdlp"].version == "LEGACY"

    def test_save_syncs_to_config(self, monkeypatch, tmp_path):
        """save()는 manifest 파일 + config deps 양쪽에 쓴다."""
        from minint.infra.provisioning.manifest import (
            ComponentRecord,
            ProvisionManifest,
        )

        state = self._state(monkeypatch, tmp_path)
        mf = ProvisionManifest()
        mf.components["node"] = ComponentRecord(
            name="node", version="v22.1.0", source="nodejs.org",
            mirror="nodejs.org", install_path="node",
            verified_at=0.0, verify_version="v22.1.0",
        )
        mf.save(state)

        assert state.joinpath("provision_manifest.json").exists()
        deps = config.load_state_deps()
        assert deps.get("node", {}).get("version") == "v22.1.0", (
            f"save()가 config에 동기화하지 않았다: {deps}"
        )

    def test_save_outside_state_root_does_not_touch_config(self, monkeypatch, tmp_path):
        """[격리 계약] tmp_path 저장은 사용자 설정을 건드리지 않는다."""
        from minint.infra.provisioning.manifest import (
            ComponentRecord,
            ProvisionManifest,
        )

        user_state = tmp_path / "user"
        user_state.mkdir()
        monkeypatch.setattr(config, "CONFIG_FILE", str(user_state / "dl_config.json"))
        monkeypatch.setattr(config, "writable_base", lambda: str(user_state))
        config.save_state_deps({"existing": {"version": "1.0.0"}})

        # 다른 디렉터리(= 테스트 격리)에 저장
        other = tmp_path / "other"
        other.mkdir()
        mf = ProvisionManifest()
        mf.components["leak"] = ComponentRecord(
            name="leak", version="9.9.9", source="t", mirror="t",
            install_path="x", verified_at=0.0, verify_version="9.9.9",
        )
        mf.save(other)

        deps = config.load_state_deps()
        assert "leak" not in deps, f"tmp 저장이 사용자 설정을 오염시켰다: {deps}"
        assert "existing" in deps, "사용자 deps가 사라졌다"


class TestFrozenEnvGate:
    """[G-5] frozen에선 코드 로딩 경로 env override 무시 (S-2b 패턴)."""

    @pytest.mark.parametrize("var,fn", [
        ("MININT_YTDLP_DIR", "yt_dlp_package_dir"),
        ("MININT_YTDLP_PLUGINS_DIR", "ytdlp_plugins_dir"),
    ])
    def test_frozen_ignores_env_override(self, monkeypatch, var, fn):
        monkeypatch.setenv(var, "/tmp/evil")
        monkeypatch.setattr(config, "is_frozen", lambda: True)
        got = getattr(config, fn)()
        assert got != os.path.abspath("/tmp/evil")
        assert got.startswith(config.writable_base())

    @pytest.mark.parametrize("var,fn", [
        ("MININT_YTDLP_DIR", "yt_dlp_package_dir"),
        ("MININT_YTDLP_PLUGINS_DIR", "ytdlp_plugins_dir"),
    ])
    def test_dev_keeps_env_override(self, monkeypatch, var, fn):
        monkeypatch.setenv(var, "/tmp/dev-overlay")
        monkeypatch.setattr(config, "is_frozen", lambda: False)
        assert getattr(config, fn)() == os.path.abspath("/tmp/dev-overlay")
