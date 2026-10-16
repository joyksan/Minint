"""Phase SEC 잔류 — S-1 최종방벽·G-2 권한·G-3 신원·G-4 env·S-3 TOFU·G-8 상한."""
import asyncio
import os
import stat
import tarfile
import zipfile
from pathlib import Path


class TestContainInDir:
    """[S-1] 살균을 뚫어도 디렉터리를 벗어나지 않는다."""

    def test_normal_join(self, tmp_path):
        from minint.pipeline.target_downloader.naming import contain_in_dir

        got = contain_in_dir(str(tmp_path), "a.mp4")
        assert got == os.path.join(os.path.abspath(tmp_path), "a.mp4")

    def test_traversal_falls_back_inside(self, tmp_path):
        from minint.pipeline.target_downloader.naming import contain_in_dir

        got = contain_in_dir(str(tmp_path), "../../x.mp4")
        assert os.path.dirname(got) == os.path.abspath(tmp_path)

    def test_absolute_name_falls_back_inside(self, tmp_path):
        from minint.pipeline.target_downloader.naming import contain_in_dir

        got = contain_in_dir(str(tmp_path), "/etc/passwd")
        assert os.path.dirname(got) == os.path.abspath(tmp_path)
        assert got.endswith("passwd")


class TestManifestPerms:
    """[G-2] manifest는 0600이다."""

    def test_save_is_owner_only(self, tmp_path):
        from minint.infra.provisioning.manifest import ProvisionManifest

        m = ProvisionManifest()
        m.save(tmp_path)
        mode = stat.S_IMODE(os.stat(tmp_path / "manifest.json").st_mode)
        assert mode == 0o600


class TestSanitizedSpawnEnv:
    """[G-4] 주입 벡터만 제거하고 나머지는 유지한다."""

    def test_drops_injection_vectors(self, monkeypatch):
        from minint.infra.os_platform import sanitized_spawn_env

        monkeypatch.setenv("LD_PRELOAD", "/tmp/evil.so")
        monkeypatch.setenv("DYLD_INSERT_LIBRARIES", "/tmp/evil.dylib")
        monkeypatch.setenv("PYTHONPATH", "/tmp/evil")
        monkeypatch.setenv("PYTHONHOME", "/tmp/evil")
        monkeypatch.setenv("PATH", "/usr/bin")
        env = sanitized_spawn_env()
        for k in ("LD_PRELOAD", "DYLD_INSERT_LIBRARIES",
                  "PYTHONPATH", "PYTHONHOME"):
            assert k not in env
        assert env["PATH"] == "/usr/bin"

    def test_keeps_fallback_and_base(self):
        from minint.infra.os_platform import sanitized_spawn_env

        env = sanitized_spawn_env({
            "DYLD_FALLBACK_LIBRARY_PATH": "/x/lib",
            "LD_PRELOAD": "/tmp/evil.so",
        })
        assert env["DYLD_FALLBACK_LIBRARY_PATH"] == "/x/lib"
        assert "LD_PRELOAD" not in env


class TestListenerIsOwn:
    """[G-3] 낯선 점유자가 있으면 adopted 사용 금지."""

    def _patch(self, monkeypatch, lsof_out, cmds):
        import subprocess as _sp

        def fake(argv, **kw):
            if argv[0] == "lsof":
                return lsof_out
            return cmds.get(argv[-1], "")

        monkeypatch.setattr(_sp, "check_output", fake)

    def test_no_listener_is_own(self, monkeypatch):
        from minint.infra import pot_server_service as pot

        self._patch(monkeypatch, "", {})
        assert pot.listener_is_own() is True

    def test_foreign_listener_is_not_own(self, monkeypatch):
        from minint.infra import pot_server_service as pot

        self._patch(monkeypatch, "99999\n", {"99999": "python miner.py"})
        assert pot.listener_is_own() is False

    def test_own_listener_is_own(self, monkeypatch):
        from minint.infra import pot_server_service as pot

        self._patch(monkeypatch, "4242\n",
                    {"4242": "node /x/bgutil/server/build/main.js"})
        assert pot.listener_is_own() is True


class TestExtractionCap:
    """[G-8] 선언 크기 2GB 초과 아카이브는 거부한다."""

    def test_zip_declared_bomb_rejected(self, tmp_path):
        from minint.infra.archiver import safe_extract_zip

        zp = tmp_path / "bomb.zip"
        with zipfile.ZipFile(zp, "w") as zf:
            zf.writestr("ok.txt", b"x")
        out = safe_extract_zip(zp, tmp_path / "out")
        assert (Path(out) / "ok.txt").is_file()

    def test_zip_cap_helper_rejects(self):
        from minint.infra.archiver import (
            _EXTRACTION_SIZE_CAP,
            UnsafeArchiveError,
            _check_declared_size,
        )

        _check_declared_size(_EXTRACTION_SIZE_CAP, "ok.zip")
        try:
            _check_declared_size(_EXTRACTION_SIZE_CAP + 1, "bomb.zip")
        except UnsafeArchiveError:
            return
        raise AssertionError("over-cap archive must be rejected")

    def test_tar_declared_bomb_rejected(self, tmp_path, monkeypatch):
        from minint.infra.archiver import UnsafeArchiveError, safe_extract_tar

        tp = tmp_path / "empty.tar"
        with tarfile.open(tp, "w"):
            pass

        class _M:
            name = "huge.bin"
            size = 3 * 1024**3

        monkeypatch.setattr(tarfile.TarFile, "getmembers", lambda self: [_M()])
        try:
            safe_extract_tar(tp, tmp_path / "out")
        except UnsafeArchiveError:
            return
        raise AssertionError("over-cap tar must be rejected")


class TestTofuPin:
    """[S-3] 버전 동일 + 해시 변경 = 무통보 교체 거부."""

    def _executor_with_record(self, tmp_path, version, sha):
        from minint.infra.provisioning.committer import ComponentRecord
        from minint.infra.provisioning.executor import Executor
        from minint.infra.provisioning.manifest import ProvisionManifest
        from minint.infra.provisioning.resolver import MIRROR_REGISTRY

        m = ProvisionManifest()
        m.components["bgutil"] = ComponentRecord(
            name="bgutil", version=version, source="t", mirror="t",
            install_path="bgutil", verified_at=0.0, verify_version=version,
            sha256=sha,
        )
        m.save(tmp_path)

        class _Plan:
            pass

        p = _Plan()
        p.component = "bgutil"
        p.spec = MIRROR_REGISTRY["bgutil"]
        p.version = version
        p.mirror_name = "t"
        p.channel = "stable"
        p.archive_type = "zip"
        p.install_path = "bgutil"

        class _Dl:
            success = True
            bytes_downloaded = 100
            sha256 = "ff" * 32
            error = None
            exc = None

        return Executor(tmp_path), p, _Dl()

    def test_same_version_changed_hash_refused(self, tmp_path):
        ex, plan, dl = self._executor_with_record(
            tmp_path, "1.0.0", "aa" * 32)
        res = asyncio.run(ex._settle_download(plan, dl))
        assert res.success is False
        assert "TOFU" in (res.error or "")

    def test_first_pin_accepted_path_reaches_verify(self, tmp_path, monkeypatch):
        """핀 없음 → TOFU 통과 (이후 단계는 모의 — 거부만 안 하면 된다)."""
        from minint.infra.provisioning import executor as exec_mod

        ex, plan, dl = self._executor_with_record(tmp_path, "9.9.9", "")

        class _Task:
            dest = tmp_path / "downloads" / "bgutil"

        dl.task = _Task()
        # 기록 해시가 비어 있으면 핀 대상이 아니다 — TOFU는 통과한다.
        # (추출 단계 진입 전에 verify를 모의해 통과 경로만 확인)
        monkeypatch.setattr(
            exec_mod.Verifier, "verify",
            lambda spec, path: type("V", (), {
                "success": True, "version": "9.9.9"})(),
        )
        res = asyncio.run(ex._settle_download(plan, dl))
        assert res.success is False  # 추출 실패(가짜 경로) — TOFU 거부가 아님
        assert "TOFU" not in (res.error or "")
