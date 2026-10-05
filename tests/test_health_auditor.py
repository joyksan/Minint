from minint.infra.provisioning.auditor import ComponentHealth, HealthAuditor


def test_missing_artifact_is_reported(tmp_path):
    report = HealthAuditor().audit("ffmpeg", tmp_path / "ffmpeg")

    assert report.health is ComponentHealth.MISSING


def test_zero_byte_artifact_is_corrupted(tmp_path):
    artifact = tmp_path / "ffmpeg"
    artifact.touch()

    report = HealthAuditor().audit("ffmpeg", artifact)

    assert report.health is ComponentHealth.CORRUPTED


def test_non_windows_executable_does_not_require_pe_header(tmp_path, monkeypatch):
    artifact = tmp_path / "node"
    artifact.write_bytes(b"#!/bin/sh\n")
    monkeypatch.setattr("minint.infra.provisioning.auditor.sys.platform", "darwin")

    report = HealthAuditor().audit("node", artifact)

    assert report.health is ComponentHealth.HEALTHY


def test_windows_executable_requires_pe_header(tmp_path, monkeypatch):
    artifact = tmp_path / "node.exe"
    artifact.write_bytes(b"not-pe")
    monkeypatch.setattr("minint.infra.provisioning.auditor.sys.platform", "win32")

    report = HealthAuditor().audit("node", artifact)

    assert report.health is ComponentHealth.CORRUPTED


def test_windows_executable_with_pe_header_is_healthy(tmp_path, monkeypatch):
    artifact = tmp_path / "node.exe"
    artifact.write_bytes(b"MZ" + b"\0")
    monkeypatch.setattr("minint.infra.provisioning.auditor.sys.platform", "win32")

    report = HealthAuditor().audit("node", artifact)

    assert report.health is ComponentHealth.HEALTHY


def test_directory_partial_damage_delegates_to_manifest_ssot(tmp_path):
    """[PLAN-20261005-DEPS-13 Task 1.2] 디렉터리 구성원 결손 → CORRUPTED + 결손 표식.

    판정 기준표는 manifest SSOT(`component_intact`/`missing_members`)에 위임한다.
    auditor 자체 기준표 금지 (ADR-027).
    """
    from tests.test_startup_state_partial_damage import _healthy_ytdlp_tree

    pkg = tmp_path / "yt-dlp"
    _healthy_ytdlp_tree(pkg)

    healthy = HealthAuditor().audit("ytdlp", pkg)
    assert healthy.health is ComponentHealth.HEALTHY

    import shutil

    shutil.rmtree(pkg / "yt_dlp" / "extractor")

    damaged = HealthAuditor().audit("ytdlp", pkg)
    assert damaged.health is ComponentHealth.CORRUPTED
    assert "yt_dlp/extractor" in damaged.reason


def test_unknown_component_directory_stays_healthy(tmp_path):
    """[PLAN-20261005-DEPS-13 Task 1.2] 기준 없는 컴포넌트는 과잉 감지 금지."""
    bare = tmp_path / "bare"
    bare.mkdir()

    report = HealthAuditor().audit("unknown-component", bare)

    assert report.health is ComponentHealth.HEALTHY
