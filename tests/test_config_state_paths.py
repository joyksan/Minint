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
