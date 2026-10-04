from minint.infra import node_provider_service as node_provider
from minint.infra.ytdlp import binary as ytdlp_binary


def test_ytdlp_resolution_failure_has_no_stale_version(monkeypatch):
    def fail(*_args, **_kwargs):
        raise OSError("offline")

    monkeypatch.setattr(ytdlp_binary.urllib.request, "urlopen", fail)

    assert ytdlp_binary._latest_stable_version() is None


def test_node_resolution_failure_has_no_stale_version(monkeypatch):
    def fail(*_args, **_kwargs):
        raise OSError("offline")

    monkeypatch.setattr(node_provider.urllib.request, "urlopen", fail)

    assert node_provider.latest_lts_node_url() is None
