"""[G-7] CLI 인자 마스킹 — 비밀값이 F12 로그에 평문으로 남지 않는다."""

from minint.infra.ytdlp import runner_service


class _FakeCompleted:
    returncode = 0
    stdout = "{}"
    stderr = ""


def _logged_detail(monkeypatch, cmd):
    """_run 실행 시 log_f12_cli에 실린 (요약, 상세) 캡처."""
    monkeypatch.setattr(
        "subprocess.run", lambda *a, **k: _FakeCompleted())
    captured = {}
    monkeypatch.setattr(
        runner_service, "log_f12_cli",
        lambda *a, **k: captured.setdefault("call", (a, k)))
    runner_service._run(cmd, 30)
    return captured["call"][0][1]


class TestCliArgMasking:
    def test_proxy_value_masked(self, monkeypatch):
        secret = "http://user:s3cret@proxy.local:8080"
        detail = _logged_detail(
            monkeypatch,
            ["/exe/yt-dlp", "--newline", "--no-warnings",
             "--proxy", secret, "https://youtu.be/x"])
        assert "s3cret" not in detail
        assert "--proxy ***" in detail

    def test_proxy_inline_form_masked(self, monkeypatch):
        detail = _logged_detail(
            monkeypatch,
            ["/exe/yt-dlp", "--newline", "--no-warnings",
             "--proxy=http://user:s3cret@proxy.local:8080",
             "https://youtu.be/x"])
        assert "s3cret" not in detail
        assert "--proxy=***" in detail

    def test_cookies_still_masked(self, monkeypatch):
        detail = _logged_detail(
            monkeypatch,
            ["/exe/yt-dlp", "--newline", "--no-warnings",
             "--cookies", "/tmp/secret-cookies.txt",
             "https://youtu.be/x"])
        assert "secret-cookies" not in detail
        assert "--cookies ***" in detail

    def test_url_userinfo_scrubbed(self, monkeypatch):
        detail = _logged_detail(
            monkeypatch,
            ["/exe/yt-dlp", "--newline", "--no-warnings", "-o", "out.mp4",
             "https://user:s3cret@youtube.com/watch?v=x"])
        assert "s3cret" not in detail
        assert "://***@youtube.com" in detail
