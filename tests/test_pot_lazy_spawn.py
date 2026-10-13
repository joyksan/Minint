"""POT 지연 기동 (lazy) — public 무대기 + 반응형 승격 + TUI 침묵.

[C+A] `_download_vod`는 서버를 미리 띄우지 않는다. public 정상분은
`_ensure_pot_server_ready`를 호출하지 않고(0초), 봇 차단 실패 + 서버
다운일 때만 기동 후 1회 재시도한다. 기동 진단 전량은 F12 전용이다.
"""

import pytest


def _make_ctx():
    from minint.foundation.speed_window import SpeedWindow
    from minint.pipeline.classifier_service import (
        ClassifiedTarget,
        ContentKind,
        StreamCapability,
    )
    from minint.pipeline.dl_context import DownloadContext

    ctx = DownloadContext(
        cfg={},
        current_url="https://youtu.be/xhDSaqgNtVQ",
        speed_win=SpeedWindow(),
    )
    ctx.current_item = ClassifiedTarget(
        url="https://youtu.be/xhDSaqgNtVQ",
        title="t",
        kind=ContentKind.VOD,
        capability=StreamCapability(has_video=True, has_audio=True),
        platform_tag="youtube",
    )
    ctx.failed_targets = []
    return ctx


def test_public_success_never_touches_pot(monkeypatch):
    """정상 public 1회 성공 — ensure 호출 0건 (10초 대기 제거)."""
    import minint.pipeline.target_downloader.youtube_vod as yv

    ctx = _make_ctx()
    calls = {"ensure": 0}

    def _ok_with_bytes(ctx, url):
        # [skip 계약 불변식] 실제 성공은 항상 바이트+hook을 동반한다
        # (실측: 정상 다운로드 14건 hook). mock도 같은 관측 상태를 세운다 —
        # 무hook+무바이트 성공은 병합-레벨 스킵으로 판정된다.
        ctx._downloaded_any = True
        ctx._hook_seen_any = True
        return True, {"title": "t", "formats": []}

    monkeypatch.setattr(
        "minint.pipeline.target_downloader.youtube_vod._ensure_pot_server_ready",
        lambda ctx, timeout=60.0: (calls.__setitem__("ensure", calls["ensure"] + 1), True)[1],
    )
    monkeypatch.setattr(
        "minint.pipeline.target_downloader.youtube_vod._try_download",
        _ok_with_bytes,
    )
    assert yv._download_vod(ctx, "https://youtu.be/xhDSaqgNtVQ") is True
    assert calls["ensure"] == 0


def test_bot_failure_promotes_reactively_once(monkeypatch):
    """봇 차단 실패 + 서버 다운 — 기동 1회 + 재시도 1회 후 성공."""
    import minint.pipeline.target_downloader.youtube_vod as yv

    ctx = _make_ctx()
    calls = {"ensure": 0, "tries": 0}

    def _fail_once_then_ok(ctx, url):
        calls["tries"] += 1
        if calls["tries"] == 1:
            return False, RuntimeError(
                "ERROR: [youtube] xhDSaqgNtVQ: Sign in to confirm you're not a bot"
            )
        # 성공 재시도는 바이트+hook 동반 (위 불변식과 동일).
        ctx._downloaded_any = True
        ctx._hook_seen_any = True
        return True, {"title": "t", "formats": []}

    monkeypatch.setattr(
        "minint.pipeline.target_downloader.youtube_vod._try_download",
        _fail_once_then_ok,
    )
    monkeypatch.setattr(
        "minint.pipeline.target_downloader.youtube_vod._pot_alive",
        lambda: False,
    )
    monkeypatch.setattr(
        "minint.pipeline.target_downloader.youtube_vod._ensure_pot_server_ready",
        lambda ctx, timeout=60.0: (calls.__setitem__("ensure", calls["ensure"] + 1), True)[1],
    )
    assert yv._download_vod(ctx, "https://youtu.be/xhDSaqgNtVQ") is True
    assert calls["ensure"] == 1
    assert calls["tries"] == 2


def test_bot_failure_no_retry_when_server_already_up(monkeypatch):
    """서버가 이미 떠 있으면 무의미한 재시도를 하지 않는다."""
    import minint.pipeline.target_downloader.youtube_vod as yv

    ctx = _make_ctx()
    calls = {"ensure": 0, "tries": 0}

    def _always_bot(ctx, url):
        calls["tries"] += 1
        return False, RuntimeError(
            "ERROR: [youtube] xhDSaqgNtVQ: Sign in to confirm you're not a bot"
        )

    monkeypatch.setattr(
        "minint.pipeline.target_downloader.youtube_vod._try_download", _always_bot
    )
    monkeypatch.setattr(
        "minint.pipeline.target_downloader.youtube_vod._pot_alive", lambda: True
    )
    monkeypatch.setattr(
        "minint.pipeline.target_downloader.youtube_vod._ensure_pot_server_ready",
        lambda ctx, timeout=60.0: (calls.__setitem__("ensure", calls["ensure"] + 1), True)[1],
    )
    assert yv._download_vod(ctx, "https://youtu.be/xhDSaqgNtVQ") is False
    assert calls["ensure"] == 0
    assert calls["tries"] == 1


def test_terminal_error_never_promotes(monkeypatch):
    """비공개(터미널)는 기동 없이 즉시 전파."""
    import minint.pipeline.target_downloader.youtube_vod as yv

    ctx = _make_ctx()
    calls = {"ensure": 0}

    monkeypatch.setattr(
        "minint.pipeline.target_downloader.youtube_vod._try_download",
        lambda ctx, url: (False, RuntimeError("ERROR: [youtube] Private video")),
    )
    monkeypatch.setattr(
        "minint.pipeline.target_downloader.youtube_vod._ensure_pot_server_ready",
        lambda ctx, timeout=60.0: (calls.__setitem__("ensure", calls["ensure"] + 1), True)[1],
    )
    with pytest.raises(RuntimeError, match="Private video"):
        yv._download_vod(ctx, "https://youtu.be/private")
    assert calls["ensure"] == 0


def test_ensure_logs_are_f12_only(monkeypatch):
    """[A] 기동 진단에 to_tui=True 잔재 0건 — 문자열·LogEvent 양쪽."""
    import minint.pipeline.target_downloader.youtube_vod as yv
    from minint.infra import po_client
    from minint.infra import pot_server_service as srv

    sent = []
    monkeypatch.setattr(
        "minint.pipeline.target_downloader.youtube_vod.raw_log",
        type("R", (), {"raw": staticmethod(lambda tag, ev, **k: sent.append(k.get("to_tui")))})(),
    )
    monkeypatch.setattr(po_client, "server_ping", lambda *a, **k: True)

    class _Ctx:
        _download_watchdog = None

    # alive short-circuit — 로그 없이 True
    assert yv._ensure_pot_server_ready(_Ctx(), timeout=1.0) is True

    # spawn 경로 — 전량 F12 전용
    pings = {"n": 0}

    def _ping(*a, **k):
        pings["n"] += 1
        return pings["n"] >= 2

    monkeypatch.setattr(po_client, "server_ping", _ping)
    monkeypatch.setattr(srv, "built_server_js", lambda: "/tmp/x/main.js")
    monkeypatch.setattr(srv, "_spawn_existing", lambda *, log_full_func=None: object())
    assert yv._ensure_pot_server_ready(_Ctx(), timeout=5.0) is True
    assert sent, "spawn 경로에서 로그 0건 — _log 미호출?"
    assert all(t is False for t in sent), sent
