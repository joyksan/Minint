"""minint.infra.po_client 단위 테스트 — 순수 HTTP 클라이언트 계층."""
import json
from unittest.mock import MagicMock, patch

import pytest

from minint.infra.po_client import (
    DEFAULT_HOST,
    DEFAULT_PORT,
    ProbeResult,
    ProbeState,
    extract_video_id,
    fetch_po_token,
    probe_server,
    server_ping,
)


class TestServerPing:
    @patch("minint.infra.po_client.urllib.request.urlopen")
    def test_ping_success(self, mock_urlopen):
        resp = MagicMock()
        resp.status = 200
        mock_urlopen.return_value.__enter__ = MagicMock(return_value=resp)
        mock_urlopen.return_value.__exit__ = MagicMock(return_value=False)
        assert server_ping() is True

    @patch("minint.infra.po_client.urllib.request.urlopen")
    def test_ping_failure(self, mock_urlopen):
        mock_urlopen.side_effect = Exception("connection refused")
        assert server_ping() is False


class TestProbeResult:
    """B1: probe 구조화 — 문자열 게이트 대신 reachable/state/detail."""

    @patch("minint.infra.po_client.urllib.request.urlopen")
    def test_ok_is_reachable(self, mock_urlopen):
        resp = MagicMock()
        resp.status = 200
        mock_urlopen.return_value.__enter__ = MagicMock(return_value=resp)
        mock_urlopen.return_value.__exit__ = MagicMock(return_value=False)
        got = probe_server()
        assert isinstance(got, ProbeResult)
        assert got.reachable is True
        assert got.state is ProbeState.OK

    @patch("minint.infra.po_client.urllib.request.urlopen")
    def test_http_error_is_no_response(self, mock_urlopen):
        import urllib.error
        mock_urlopen.side_effect = urllib.error.HTTPError(
            "http://x/ping", 500, "err", {}, None,
        )
        got = probe_server()
        assert got.reachable is False
        assert got.state is ProbeState.NO_RESPONSE
        assert "500" in got.detail

    @patch("minint.infra.po_client.urllib.request.urlopen")
    def test_refused_is_down(self, mock_urlopen):
        import urllib.error
        mock_urlopen.side_effect = urllib.error.URLError(
            ConnectionRefusedError("refused")
        )
        with patch("minint.infra.po_client.socket.create_connection",
                   side_effect=OSError("down")):
            got = probe_server()
        assert got.reachable is False
        assert got.state is ProbeState.DOWN

class TestExtractVideoId:
    @pytest.mark.parametrize(
        "url,expected",
        [
            ("https://www.youtube.com/watch?v=imTeMjjlHUs", "imTeMjjlHUs"),
            ("https://youtu.be/WAQZR0Dsm7k", "WAQZR0Dsm7k"),
            ("https://www.youtube.com/shorts/WAQZR0Dsm7k", "WAQZR0Dsm7k"),
            ("https://www.youtube.com/embed/abcd1234efg", "abcd1234efg"),
            ("https://example.com/notvideo", None),
            ("", None),
        ],
    )
    def test_extract(self, url, expected):
        assert extract_video_id(url) == expected


class TestFetchPoToken:
    @patch("minint.infra.po_client.urllib.request.urlopen")
    def test_fetch_success(self, mock_urlopen):
        resp = MagicMock()
        resp.read.return_value = json.dumps({"poToken": "test_token_123", "visitorData": "visitor_456"}).encode()
        mock_urlopen.return_value.__enter__ = MagicMock(return_value=resp)
        mock_urlopen.return_value.__exit__ = MagicMock(return_value=False)
        token, visitor = fetch_po_token("imTeMjjlHUs")
        assert token == "test_token_123"
        assert visitor == "visitor_456"

    @patch("minint.infra.po_client.urllib.request.urlopen")
    def test_fetch_no_token(self, mock_urlopen):
        resp = MagicMock()
        resp.read.return_value = json.dumps({"poToken": ""}).encode()
        mock_urlopen.return_value.__enter__ = MagicMock(return_value=resp)
        mock_urlopen.return_value.__exit__ = MagicMock(return_value=False)
        assert fetch_po_token("imTeMjjlHUs") == (None, None)

    @patch("minint.infra.po_client.urllib.request.urlopen")
    def test_fetch_error(self, mock_urlopen):
        mock_urlopen.side_effect = Exception("server down")
        assert fetch_po_token("imTeMjjlHUs") == (None, None)


class TestDefaults:
    def test_default_host_port(self):
        assert DEFAULT_HOST == "127.0.0.1"
        assert DEFAULT_PORT == 4416