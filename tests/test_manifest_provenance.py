import json
from types import SimpleNamespace

from minint.infra.provisioning.committer import Committer
from minint.infra.provisioning.manifest import (
    AcquisitionProvenance,
    ComponentRecord,
    ProvisionManifest,
)


def _record(provenance=None):
    return ComponentRecord(
        name="ytdlp",
        version="2026.10.05",
        source="github",
        mirror="github",
        install_path="yt-dlp",
        verified_at=100.0,
        verify_version="2026.10.05",
        sha256="sha",
        provenance=provenance,
    )


def test_last_successful_provenance_round_trips(tmp_path):
    provenance = AcquisitionProvenance(
        attempted_at=99.0,
        succeeded_at=100.0,
        trigger="heal",
        action="REPAIR",
        source="github",
        mirror="github",
        channel="stable",
        requested_version="2026.10.05",
        installed_version="2026.10.05",
        sha256="sha",
    )
    manifest = ProvisionManifest(components={"ytdlp": _record(provenance)})

    manifest.save(tmp_path)
    loaded = ProvisionManifest.load(tmp_path)

    assert loaded.get_record("ytdlp").provenance == provenance
    data = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    assert data["components"]["ytdlp"]["provenance"]["trigger"] == "heal"


def test_records_without_provenance_remain_compatible(tmp_path):
    manifest = ProvisionManifest(components={"ytdlp": _record()})

    manifest.save(tmp_path)
    loaded = ProvisionManifest.load(tmp_path)

    assert loaded.get_record("ytdlp").provenance is None


def test_committer_records_successful_acquisition_context(tmp_path, monkeypatch):
    committer = Committer(tmp_path)
    monkeypatch.setattr(committer, "_refresh_overlay", lambda: None)
    monkeypatch.setattr(committer, "_refresh_path", lambda: None)
    plan = SimpleNamespace(
        component="ytdlp",
        version="2026.10.05",
        mirror_name="github",
        spec=SimpleNamespace(install_rel_path="yt-dlp"),
        expected_sha256="expected",
        channel="nightly",
        trigger="heal",
    )
    result = SimpleNamespace(
        success=True,
        version="2026.10.05",
        sha256="actual",
    )

    committer.commit([plan], [result])

    record = ProvisionManifest.load(tmp_path).get_record("ytdlp")
    assert record.provenance.trigger == "heal"
    assert record.provenance.action == "REPAIR"
    assert record.provenance.mirror == "github"
    assert record.provenance.channel == "nightly"
    assert record.provenance.installed_version == "2026.10.05"
    assert record.provenance.sha256 == "actual"
