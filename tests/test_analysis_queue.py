"""분석 큐 경계 — 취소 후 재분석이 이전 batch에 붙지 않는다.

[실측] 분석중 취소 → 새 URL 분석 시 이전 카드 바로 아래에
`analyzing...`이 붙는다 (구분 개행 누락). 포맷 선택기를 열었다
닫으면 개행이 나타나므로 버퍼에는 있고 화면에만 없는 상태다 —
동기 separator와 비동기 analyzing 렌더 사이에 끼는 reflow·append가
`_pending_blank`를 죽인다. opener 이벤트의 `new_queue` 선언이
렌더 시점에 멱등하게 보충하므로 정확히 1줄이 보장된다.
"""
from types import SimpleNamespace
from unittest.mock import patch


def _vod_data():
    v = {"id": "136", "height": 720, "fps": 30, "tbr": 2500,
         "vcodec": "avc1.4d401f", "acodec": "none", "proto": "https",
         "ext": "mp4", "asr": 0, "label": "x"}
    a = {"id": "140", "abr": 129, "acodec": "mp4a.40.2", "ext": "m4a",
         "proto": "https", "language": None, "language_preference": -1,
         "asr": 44100, "label": "y"}
    return {"info": {"title": "t", "uploader": "u"},
            "v_list": [v], "a_list": [a], "is_chzzk": False}


def _texts(win):
    return win.te_concise.toPlainText().split("\n")


def test_reanalysis_after_cancel_keeps_boundary(qapp):
    """취소→재분석 실측 재현 — analyzing 앞 빈 줄이 화면에 있어야 한다."""
    from PySide6.QtTest import QTest

    import minint.ui.main_window as main_module
    from minint.core.diagnostics import raw_log_handler as raw_mod

    with patch.object(main_module.MainWindow, "_start_update_check",
                       lambda self: None):
        win = main_module.MainWindow()
        try:
            def _fake_spawn(url, cfg, deep=False):
                win.ctrl.worker_analyze = SimpleNamespace(
                    isRunning=lambda: False)
                win.ctrl._set_analyzing(True)

            win.action_bar.url_input.setText("https://youtu.be/abcDEFghijk")
            with patch.object(win.ctrl, "spawn_analyzer", _fake_spawn):
                win.run_analysis()
                # 카드 ← 성공 경로 직접 마감 (네트워크 없이).
                win.ctrl._set_analyzing(False)
                win.extracted_data = _vod_data()
                win.stop_analysis_anim(ok=True)
                # 분석중 취소 시뮬레이션 후 재분석.
                win.ctrl._set_analyzing(True)
                win.ctrl.abandon_analysis()
                win.run_analysis()
                raw_mod.flush(timeout=2.0)
                QTest.qWait(300)
                raw_mod.flush(timeout=2.0)
                QTest.qWait(300)
                lines = _texts(win)
                idx = next(i for i, line in enumerate(lines)
                           if "analyzing" in line)
                assert idx > 0 and lines[idx - 1].strip() == "", lines
        finally:
            win.hide()
            win.deleteLater()


def test_backstop_repairs_killed_flag(qapp):
    """동기 separator 누락 시뮬레이션 — 렌더 백스톱이 개행을 보충한다."""
    import minint.ui.main_window as main_module
    from minint.core.diagnostics.log_event import LogEvent
    from minint.ui import log_mirror as lm

    with patch.object(main_module.MainWindow, "_start_update_check",
                       lambda self: None):
        win = main_module.MainWindow()
        try:
            fake = SimpleNamespace(console=win.console)
            # 선행 배치 1줄 → 동기 separator 없이 opener 렌더 →
            # 백스톱이 개행 1줄 보장. (빈 버퍼는 개행 생략이 규칙)
            first = LogEvent(stage="ANAL", status="OK", scope="YT",
                             msg="prev")
            lm.render_concise(fake, first, False)
            ev = LogEvent(stage="ANAL", status="RUN", scope="YT",
                          msg="analyzing...", is_status=True)
            ev.new_queue = True
            lm.render_concise(fake, ev, True)
            buf = win.console._buffer
            assert len(buf) >= 2, buf
            assert buf[-2].get("is_separator"), buf
            assert "analyzing..." in buf[-1].get("msg", ""), buf
        finally:
            win.hide()
            win.deleteLater()
