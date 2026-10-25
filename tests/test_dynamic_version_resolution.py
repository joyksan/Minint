from minint.infra import node_provider_service as node_provider


def test_node_resolution_failure_has_no_stale_version(monkeypatch):
    def fail(*_args, **_kwargs):
        raise OSError("offline")

    monkeypatch.setattr(node_provider.urllib.request, "urlopen", fail)

    assert node_provider.latest_lts_node_url() is None
