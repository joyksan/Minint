"""라이브 라우팅 — 단일 URL에 분석 info 동봉 + 시드 블랭크.

[실측 2026-10-10] 유튜브 라이브가 0%에 멈추고 abort가 안 걸렸다.
원인: 워커가 bare URL을 재분류해 라이브를 VOD로 떨어뜨림 —
yt-dlp 직접 다운로드로 가 펄스 틱도 kill 대상도 없었다
(콘솔에 ffmpeg 잔류). 분석 full info는 is_live를 아는데 버렸다.
시드 이벤트에 블랭크가 없어 YOUTUBE가 깜빡였다.
"""
from unittest.mock import patch

from tests.support import call_view

URL = "https://www.youtube.com/watch?v=LeqgELm-EYc"


def _live_info():
    return {"id": "LeqgELm-EYc", "title": "live t",
            "is_live": True, "live_status": "is_live",
            "extractor_key": "Youtube", "age_limit": 0}


def _vod_info():
    info = _live_info()
    info["is_live"] = False
    info["live_status"] = "not_live"
    return info


def _win(main_module):
    with patch.object(main_module.MainWindow, "_start_update_check",
                       lambda self: None):
        win = main_module.MainWindow()
    win.state.analysis.extracted = {"info": _live_info()}
    return win


def test_single_live_attaches_info(qapp):
    """라이브 단일 URL — 워커에 분류 동봉 (릴레이 경로)."""
    import minint.ui.main_window as main_module
    from minint.pipeline.classifier_service import ContentKind

    win = _win(main_module)
    try:
        got = []
        with patch.object(win.ctrl, "spawn_worker",
                           lambda *a, **k: got.append((a, k))):
            call_view(win, '_start_download', [URL], 'auto', 'auto')
        assert len(got) == 1
        targets = got[0][0][0]
        assert len(targets) == 1
        assert getattr(targets[0], "kind", None) == ContentKind.LIVE
    finally:
        win.hide()
        win.deleteLater()


def test_chzzk_live_attaches_info(qapp):
    """치지직 라이브 단일 URL — LIVE_CHZZK 동봉 승격 (유튜브와 동일 처리)."""
    import minint.ui.main_window as main_module
    from minint.pipeline.classifier_service import ContentKind

    chzzk_url = "https://chzzk.naver.com/live/456def"
    with patch.object(main_module.MainWindow, "_start_update_check", lambda self: None):
        win = main_module.MainWindow()
    win.state.analysis.extracted = {
        "info": {
            "live_id": "456def",
            "title": "chzzk live",
            "live_status": "PROGRESS",
            "is_live": True,
            "extractor_key": "ChzzkLive",
        }
    }
    try:
        got = []
        with patch.object(win.ctrl, "spawn_worker", lambda *a, **k: got.append((a, k))):
            call_view(win, '_start_download', [chzzk_url], 'auto', 'auto')
        assert len(got) == 1
        targets = got[0][0][0]
        assert len(targets) == 1
        assert getattr(targets[0], "kind", None) == ContentKind.LIVE
    finally:
        win.hide()
        win.deleteLater()


def test_vod_passthrough(qapp):
    """VOD info — 문자열 그대로 (동작 불변)."""
    import minint.ui.main_window as main_module

    win = _win(main_module)
    win.state.analysis.extracted = {"info": _vod_info()}
    try:
        got = []
        with patch.object(win.ctrl, "spawn_worker",
                           lambda *a, **k: got.append((a, k))):
            call_view(win, '_start_download', [URL], 'auto', 'auto')
        targets = got[0][0][0]
        assert targets == [URL]
    finally:
        win.hide()
        win.deleteLater()


def test_stale_info_passthrough(qapp):
    """다른 영상의 info — id 불일치로 손대지 않는다."""
    import minint.ui.main_window as main_module

    win = _win(main_module)
    stale = _live_info()
    stale["id"] = "OTHER1234567"
    win.state.analysis.extracted = {"info": stale}
    try:
        got = []
        with patch.object(win.ctrl, "spawn_worker",
                           lambda *a, **k: got.append((a, k))):
            call_view(win, '_start_download', [URL], 'auto', 'auto')
        targets = got[0][0][0]
        assert targets == [URL]
    finally:
        win.hide()
        win.deleteLater()


def test_seed_has_no_brand(qapp):
    """시드부터 블랭크 — YOUTUBE 깜빡임 없음."""
    import minint.ui.main_window as main_module

    win = _win(main_module)
    try:
        seen = []
        with (
            patch.object(main_module.raw_log, "raw",
                         lambda tag, ev, **k: seen.append((ev, k))),
            patch.object(win.ctrl, "spawn_worker", lambda *a, **k: None),
        ):
            call_view(win, '_start_download', [URL], 'auto', 'auto')
        seeds = [(ev, k) for ev, k in seen
                 if k.get("component_id") == "dl_progress"
                 and k.get("is_progress")]
        assert seeds, "시드 없음"
        assert seeds[0][0].is_continuation is True
    finally:
        win.hide()
        win.deleteLater()
