"""F11: bgutil 바인딩 보안 계약 — 루프백 고정.

[왜 이 테스트가 있는가 — 보안]
PO 토큰 서버는 세션 토큰을 만드는 로컬 데몬이다. `0.0.0.0`에 열리면
LAN 전체에 토큰 발급기가 노출된다. 상류(2.0.1) 기본값은 `::1`+`127.0.0.1`
전용이고 `-H`를 주지 않는 한 외부 바인딩이 없으므로, 앱은 스폰 명령에
호스트 인자를 절대 싣지 않는다. 이 계약이 그 부재를 고정한다.

[버전] 상류 최신 2.0.1 == 수급 2.0.1 (2026-10-07 실측) — 상향할 것 없음.
플러그인·서버 버전 skew는 플러그인 자체 `_check_version`이 경고한다.
"""

from unittest.mock import MagicMock, patch


class TestSpawnBindsLoopbackOnly:
    """스폰 명령에 호스트 지정이 없다 — 상류 기본값(루프백)이 산다."""

    def _spawn(self):
        from minint.infra import pot_server_service as srv

        captured: dict = {}

        def _fake_popen(cmd, **kw):
            captured["cmd"] = [str(c) for c in cmd]
            return MagicMock()

        with (
            patch.object(srv, "build_artifact_intact", return_value=(True, "")),
            patch.object(srv, "built_server_js", return_value="/tmp/x/main.js"),
            patch.object(srv, "node_exe", return_value="/tmp/x/node"),
            patch.object(srv, "server_log_path", return_value="/tmp/x/srv.log"),
            patch.object(srv.subprocess, "Popen", side_effect=_fake_popen),
            patch.object(srv, "_wait_port", return_value=True),
            patch.object(srv, "attach_to_parent_lifecycle", return_value=False),
        ):
            proc = srv._spawn_node_server()
        assert proc is not None
        return captured["cmd"]

    def test_no_host_override_flags(self):
        cmd = self._spawn()
        assert "-H" not in cmd, f"호스트 재지정 플래그: {cmd}"
        assert "--host" not in cmd, f"호스트 재지정 플래그: {cmd}"

    def test_no_wildcard_bind(self):
        cmd = self._spawn()
        assert "0.0.0.0" not in cmd, f"와일드카드 바인딩: {cmd}"
        assert "::" not in cmd, f"와일드카드 바인딩: {cmd}"


class TestLoopbackDefaults:
    """프로브·핑·상수의 루프백 고정."""

    def test_default_host_port(self):
        from minint.infra.po_client import DEFAULT_HOST, DEFAULT_PORT

        assert DEFAULT_HOST == "127.0.0.1"
        assert DEFAULT_PORT == 4416

    def test_probe_targets_loopback(self):
        from minint.infra import po_client

        seen: dict = {}

        def _fake_urlopen(req, *a, **k):
            url = req.full_url if hasattr(req, "full_url") else str(req)
            seen["url"] = url
            raise ConnectionRefusedError("down")

        with patch.object(po_client.urllib.request, "urlopen", _fake_urlopen):
            got = po_client.probe_server()
        assert "127.0.0.1" in seen["url"], f"프로브 목적지 이탈: {seen}"
        assert got.reachable is False
