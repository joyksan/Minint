"""추출 단계 로그 라우팅 — 터미널 누수 없이 F12로.

[실측] 분석 단계 yt-dlp 출력이 터미널로 새고 F12에 없었다. 원인 2종:
1. runner가 in-process `logger`를 pop → yt-dlp 기본 로거가 콘솔 직행.
2. logger 없는 probe opts (`_expand_one_playlist` 경로).
"""
from minint.infra.ytdlp import logger_bridge as lb
from minint.infra.ytdlp import runner_service as runner


def test_normalize_keeps_logger():
    """in-process 전달 — bridge가 YoutubeDL까지 흐른다."""
    bridge = lb.YtLoggerBridge()
    out = runner._normalize_ydl_opts({"logger": bridge, "quiet": True})
    assert out.get("logger") is bridge
    # 앱 전용 후크는 여전히 걷어낸다.
    out2 = runner._normalize_ydl_opts({"progress_hooks": [lambda d: None]})
    assert "progress_hooks" not in out2


def _warn_to_tui(monkeypatch, text):
    from minint.foundation.diagnostics import raw_log_handler as raw_mod

    seen = []
    monkeypatch.setattr(
        raw_mod, "raw", lambda tag, ev, **k: seen.append((tag, ev, k)))
    lb.YtLoggerBridge().warning(text)
    assert len(seen) == 1
    return seen[0][2].get("to_tui")


def test_initial_data_warnings_isolated_to_f12(monkeypatch):
    """yt 초기데이터 경고 2종 — 자동 복구되므로 F12-only."""
    assert _warn_to_tui(
        monkeypatch,
        "WARNING: [youtube] unable to extract yt initial data; please report "
        "this issue on https://github.com/yt-dlp/yt-dlp/issues") is False
    assert _warn_to_tui(
        monkeypatch,
        "WARNING: [youtube] Incomplete data received in embedded initial "
        "data; re-fetching using API.") is False


def test_ordinary_warning_goes_f12(monkeypatch):
    """그 외 warning도 F12 — TUI 주인은 카드/슬롯이다 (P1 귀속).

    즉시 행동이 필요한 봇체크만 분류 요약 1줄로 TUI에 낸다.
    """
    assert _warn_to_tui(monkeypatch, "WARNING: [youtube] some new warning") is False


def test_info_goes_f12_only(monkeypatch):
    """추출 info 줄 — F12-only (터미널에 있던 것들)."""
    from minint.foundation.diagnostics import raw_log_handler as raw_mod

    seen = []
    monkeypatch.setattr(
        raw_mod, "raw", lambda tag, ev, **k: seen.append((tag, ev, k)))
    lb.YtLoggerBridge().info("[youtube] Extracting URL: https://example.com/x")
    assert seen and seen[0][2].get("to_tui") is False


def test_probe_injects_fresh_bridge(monkeypatch):
    """logger 없는 probe opts에 호출마다 새 브리지 (버퍼 공유 금지)."""
    import minint.workers.analyzer as analyzer_mod

    captured = []

    def _fake_extract(url, opts):
        captured.append(opts)
        return {}

    monkeypatch.setattr(
        analyzer_mod.ytdlp_runner, "extract_info", _fake_extract)
    analyzer_mod.AnalyzeWorker._probe_one("https://example.com/x", {})
    assert captured and isinstance(
        captured[0].get("logger"), lb.YtLoggerBridge)
