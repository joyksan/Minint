"""PyPI 버전 조회의 상한 계약 — 기동 임계경로에 네트워크가 들어와도 갇히지 않는다.

[v4.0.0 Deps-21] 기동 직렬화 게이트가 PyPI 조회를 임계경로로 끌어온다.
조회가 DNS 단계에서 행(hang)하면 앱 기동 전체가 멈추므로, 상한은 계약이다.
"""
import io
import json
import time
import urllib.request

from minint.infra import updater


class _Resp:
    def __init__(self, payload):
        self._buf = io.StringIO(json.dumps(payload))

    def __enter__(self):
        return self._buf

    def __exit__(self, *exc):
        return False


def test_hung_lookup_returns_within_budget(monkeypatch):
    """[F-01 측정] 조회가 응답하지 않아도 `timeout+0.5`초 안에 포기한다.

    종전 `with ThreadPoolExecutor`는 블록 종료의 `shutdown(wait=True)`가
    행한 스레드를 기다려 상한이 무효였다 (실측: 0.6s 예산 → 3.0s).
    """
    def _hang(*_args, **_kwargs):
        time.sleep(3)
        return _Resp({"info": {"version": "2099.1.1"}})

    monkeypatch.setattr(urllib.request, "urlopen", _hang)

    start = time.monotonic()
    result = updater.latest_version("yt-dlp", timeout=0.1)
    elapsed = time.monotonic() - start

    assert result is None
    assert elapsed < 1.5, f"상한 초과: {elapsed:.2f}s"


def test_successful_lookup_returns_version(monkeypatch):
    monkeypatch.setattr(
        urllib.request, "urlopen",
        lambda *_a, **_k: _Resp({"info": {"version": "2026.8.19"}}),
    )

    assert updater.latest_version("yt-dlp") == "2026.8.19"


def test_lookup_error_falls_back_to_none(monkeypatch):
    def _boom(*_a, **_k):
        raise OSError("offline")

    monkeypatch.setattr(urllib.request, "urlopen", _boom)

    assert updater.latest_version("yt-dlp") is None
