"""F12: 설치 파일 해시 2층 계약 — 기록·대조·안내.

[2층 모델]
- 1층 (기동): 존재 + 0바이트 여부 (`stat` 1회, 0ms급) — `component_intact`.
- 2층 (수급 직후 1회 + 실행 실패 시): 마커 해시 대조 — `verify_content`.

[bgutil 범위] 빌드 산출물 포함 — 빌드 직후 기록, 재빌드 시 갱신.
"""

from pathlib import Path


def _manifest_with(base: Path, name: str, install: str, hashes: dict):
    from minint.infra.provisioning.manifest import (
        ComponentRecord,
        ProvisionManifest,
    )

    manifest = ProvisionManifest.load(base)
    manifest.update_component(ComponentRecord(
        name=name, version="9.9", source="test", mirror="test",
        install_path=install, verified_at=0.0, verify_version="9.9",
        file_sha256=dict(hashes),
    ))
    manifest.save(base)
    return ProvisionManifest.load(base)


class TestHashRecordRoundTrip:
    def test_file_sha256_survives_save_load(self, tmp_path):
        manifest = _manifest_with(
            tmp_path, "ffmpeg", "ffmpeg", {"bin/ffmpeg": "ab" * 32}
        )
        assert manifest.components["ffmpeg"].file_sha256 == {"bin/ffmpeg": "ab" * 32}

    def test_legacy_record_without_hashes(self, tmp_path):
        """구 장부(필드 없음)도 읽힌다 — 기본값 빈 dict."""
        import json

        (tmp_path / "manifest.json").write_text(json.dumps({
            "schema_version": 1,
            "components": {
                "ffmpeg": {
                    "name": "ffmpeg", "version": "9", "source": "t",
                    "mirror": "t", "install_path": "ffmpeg",
                    "verified_at": 0.0, "verify_version": "9",
                },
            },
        }), encoding="utf-8")
        from minint.infra.provisioning.manifest import ProvisionManifest

        manifest = ProvisionManifest.load(tmp_path)
        assert manifest.components["ffmpeg"].file_sha256 == {}


class TestMarkerHashing:
    def _tree(self, root: Path) -> Path:
        (root / "yt_dlp").mkdir(parents=True)
        (root / "yt_dlp" / "__init__.py").write_text("x")
        (root / "yt_dlp" / "YoutubeDL.py").write_text("yy")
        for sub in ("extractor", "networking", "utils"):
            (root / "yt_dlp" / sub).mkdir(parents=True, exist_ok=True)
        return root

    def test_hashes_only_files(self, tmp_path):
        from minint.infra.provisioning.manifest import hash_content_markers

        dest = self._tree(tmp_path / "plug")
        # 디렉터리 표식은 해시 대상이 아니다 — 파일만.
        assert hash_content_markers("ytdlp_plugins", dest) == {}
        hashes = hash_content_markers("ytdlp", dest)
        assert set(hashes) == {"yt_dlp/__init__.py", "yt_dlp/YoutubeDL.py"}
        assert all(len(v) == 64 for v in hashes.values())

    def test_empty_py_marker_still_passes(self, tmp_path):
        """빈 `__init__.py`는 합법 — 존재 판정이다 (ADR-017 ⑥)."""
        from minint.infra.provisioning.manifest import (
            component_intact,
            missing_members,
        )

        dest = self._tree(tmp_path / "plug")
        (dest / "yt_dlp" / "__init__.py").write_bytes(b"")
        assert component_intact("ytdlp", dest) is True
        assert missing_members("ytdlp", dest) == ()

    def test_zero_byte_binary_fails_intact(self, tmp_path):
        from minint.infra.provisioning.manifest import (
            component_intact,
            missing_members,
        )

        root = tmp_path / "ff"
        (root / "bin").mkdir(parents=True)
        (root / "bin" / "ffmpeg").write_bytes(b"")
        (root / "bin" / "ffprobe").write_bytes(b"x")
        assert component_intact("ffmpeg", root) is False
        assert "ffmpeg" in missing_members("ffmpeg", root)


class TestVerifyContent:
    def test_tamper_named(self, tmp_path):
        from minint.infra.provisioning.manifest import (
            hash_content_markers,
            verify_content,
        )

        dest = tmp_path / "plug"
        (dest / "yt_dlp").mkdir(parents=True)
        (dest / "yt_dlp" / "__init__.py").write_text("orig")
        (dest / "yt_dlp" / "YoutubeDL.py").write_text("orig")
        manifest = _manifest_with(
            tmp_path, "ytdlp", "plug", hash_content_markers("ytdlp", dest)
        )
        (dest / "yt_dlp" / "__init__.py").write_text("tampered")
        mismatched, missing = verify_content(manifest, "ytdlp", tmp_path)
        assert mismatched == ("yt_dlp/__init__.py",)
        assert missing == ()

    def test_delete_named(self, tmp_path):
        from minint.infra.provisioning.manifest import (
            hash_content_markers,
            verify_content,
        )

        dest = tmp_path / "plug"
        (dest / "yt_dlp").mkdir(parents=True)
        (dest / "yt_dlp" / "__init__.py").write_text("orig")
        manifest = _manifest_with(
            tmp_path, "ytdlp", "plug", hash_content_markers("ytdlp", dest)
        )
        (dest / "yt_dlp" / "__init__.py").unlink()
        mismatched, missing = verify_content(manifest, "ytdlp", tmp_path)
        assert mismatched == ()
        assert missing == ("yt_dlp/__init__.py",)

    def test_unrecorded_is_silent(self, tmp_path):
        from minint.infra.provisioning.manifest import verify_content

        manifest = _manifest_with(tmp_path, "ytdlp", "plug", {})
        assert verify_content(manifest, "ytdlp", tmp_path) == ((), ())
        from minint.infra.provisioning.manifest import ProvisionManifest

        assert verify_content(ProvisionManifest.load(tmp_path), "nope", tmp_path) == ((), ())


class TestOrchestratorHook:
    def _setup(self, monkeypatch, tmp_path, tree_files):
        from minint.foundation import config as config_mod
        from minint.infra.provisioning import orchestrator as orch_mod
        from minint.infra.provisioning.manifest import hash_content_markers

        dest = tmp_path / "plug"
        for rel, body in tree_files.items():
            target = dest / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(body)
        _manifest_with(
            tmp_path, "ytdlp", "plug", hash_content_markers("ytdlp", dest)
        )
        monkeypatch.setattr(config_mod, "writable_base", lambda: str(tmp_path))
        sent = []
        monkeypatch.setattr(
            orch_mod.raw_log, "raw", lambda *a, **k: sent.append((a, k))
        )
        return orch_mod, sent

    def _run_fault(self, orch_mod):
        from types import SimpleNamespace

        orch = orch_mod.DependencyOrchestrator()
        orch.handle_runtime_fault(SimpleNamespace(component="ytdlp"), repair=None)

    def test_mismatch_logged_to_f12(self, monkeypatch, tmp_path):
        orch_mod, sent = self._setup(
            monkeypatch, tmp_path,
            {"yt_dlp/__init__.py": "orig", "yt_dlp/YoutubeDL.py": "orig"},
        )
        (tmp_path / "plug" / "yt_dlp" / "__init__.py").write_text("tampered")
        self._run_fault(orch_mod)
        assert any("mismatch" in str(a) for a, _ in sent)

    def test_intact_logged_when_clean(self, monkeypatch, tmp_path):
        orch_mod, sent = self._setup(
            monkeypatch, tmp_path,
            {"yt_dlp/__init__.py": "orig", "yt_dlp/YoutubeDL.py": "orig"},
        )
        self._run_fault(orch_mod)
        assert any("intact" in str(a) for a, _ in sent)

    def test_unrecorded_silent(self, monkeypatch, tmp_path):
        from types import SimpleNamespace

        from minint.foundation import config as config_mod
        from minint.infra.provisioning import orchestrator as orch_mod

        dest = tmp_path / "plug"
        (dest / "yt_dlp").mkdir(parents=True)
        (dest / "yt_dlp" / "__init__.py").write_text("orig")
        _manifest_with(tmp_path, "ytdlp", "plug", {})
        monkeypatch.setattr(config_mod, "writable_base", lambda: str(tmp_path))
        sent = []
        monkeypatch.setattr(
            orch_mod.raw_log, "raw", lambda *a, **k: sent.append((a, k)))
        orch = orch_mod.DependencyOrchestrator()
        orch.handle_runtime_fault(SimpleNamespace(component="ytdlp"), repair=None)
        # 생애주기 라인은 항상 나가므로 내용 라인 부재로 판정한다.
        assert not any("content " in str(a) for a, _ in sent)
