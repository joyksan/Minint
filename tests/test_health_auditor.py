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
