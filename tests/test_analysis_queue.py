"""분석 큐 경계 — 취소 후 재분석이 이전 batch에 붙지 않는다.

[실측] 분석중 취소 → 새 URL 분석 시 이전 카드 바로 아래에
`analyzing...`이 붙는다 (구분 개행 누락). 포맷 선택기를 열었다
닫으면 개행이 나타나므로 버퍼에는 있고 화면에만 없는 상태다 —
동기 separator와 비동기 analyzing 렌더 사이에 끼는 reflow·append가
`_pending_blank`를 죽인다. opener 이벤트의 `new_queue` 선언이
렌더 시점에 멱등하게 보충하므로 정확히 1줄이 보장된다.

[바 세대 교체 — 사용자 확정 2026-10-10] 같은 batch(URL 유지) 재시작은
같은 슬롯을 0부터 재사용하고, URL 재입력(새 분석)은 새 블록에 새 바를
만든다. separator가 이전 배치 슬롯을 역사로 굳힌다.
"""
from types import SimpleNamespace
from unittest.mock import patch


def _console():
    from PySide6.QtWidgets import QTextEdit

    from minint.ui.log_console import ConciseLogConsole

    te = QTextEdit()
    return te, ConciseLogConsole(te)


def test_separator_keeps_running_slot(qapp):
    """분석 separator는 도는 슬롯을 건드리지 않는다 (실측).

    1번 배치가 도는/중단된 상태에서 새 분석이 와도 옛 바는 그 자리에
    머물고, 도는 틱은 제자리 갱신된다. 굳히기는 다운로드 기동 시
    배치 키가 바뀔 때만 한다.
    """
    _te, console = _console()
    console.append("bar 15%", False, False, None, True,
                   component_id="dl_progress", is_progress=True)
    console.add_task_separator()
    console.append("bar 16%", False, False, None, True,
                   component_id="dl_progress", is_progress=True)
    bars = [e for e in console._buffer
            if e.get("component_id") == "dl_progress"]
    assert len(bars) == 1, bars
    assert bars[0]["msg"] == "bar 16%"
    assert bars[0]["is_progress"] is True


def test_detach_freezes_old_and_opens_new(qapp):
    """detach 후 틱은 새 줄을 만든다 — 새 배치의 바가 옛 블록을 안 고친다."""
    _te, console = _console()
    console.append("bar 15%", False, False, None, True,
                   component_id="dl_progress", is_progress=True)
    console.append("batch done (success: 1)", False, False, None, True,
                   component_id="batch-result", is_progress=True)
    console.detach_batch_slots()
    console.append("bar 0%", False, False, None, True,
                   component_id="dl_progress", is_progress=True)
    bars = [e for e in console._buffer
            if e.get("component_id") == "dl_progress"]
    assert len(bars) == 2, bars
    assert bars[0]["msg"] == "bar 15%"
    assert bars[0]["is_progress"] is False, "옛 바 미동결"
    assert bars[1]["msg"] == "bar 0%"
    assert bars[1]["is_progress"] is True


def test_detach_freezes_stray_duplicates(qapp):
    """추적 밖 핫 중복도 전수 동결 — rebuild가 되살리지 못한다.

    장시간 세션에서 인덱스가 어긋나 추적 밖 hot 엔트리가 남으면
    다음 틱이 옛 블록을 제자리에서 덮는다 (4번째→3번째 실측).
    """
    _te, console = _console()
    console.append("bar old", False, False, None, True,
                   component_id="dl_progress", is_progress=True)
    # [Y-2c4] 인덱스 Karteileiche 삭제 — 동결은 스캔이라 어긋날 인덱스가 없다.
    console.detach_batch_slots()
    hots = [e for e in console._buffer
            if e.get("component_id") == "dl_progress"
            and e.get("is_progress")]
    assert hots == [], hots
    console.append("bar new", False, False, None, True,
                   component_id="dl_progress", is_progress=True)
    bars = [e for e in console._buffer
            if e.get("component_id") == "dl_progress"]
    assert len(bars) == 2, bars
    assert bars[0]["msg"] == "bar old"
    assert bars[1]["msg"] == "bar new"


def test_same_batch_restart_reuses_slot(qapp):
    """같은 batch 재시작 — separator 없이 같은 슬롯 0부터."""
    _te, console = _console()
    console.append("bar 15%", False, False, None, True,
                   component_id="dl_progress", is_progress=True)
    console.append("bar 0%", False, False, None, True,
                   component_id="dl_progress", is_progress=True)
    bars = [e for e in console._buffer
            if e.get("component_id") == "dl_progress"]
    assert len(bars) == 1, bars
    assert bars[0]["msg"] == "bar 0%"


def test_new_analysis_cuts_running_batch(qapp):
    """URL 재입력 — 도는 배치가 끊긴다 (실측: 44% 위 새 카드).

    separator는 항상 박히고, 옛 다운로드는 취소 플래그가 선다.
    마무리는 워커가 옛 슬롯 제자리에 한다.
    """
    from PySide6.QtTest import QTest

    import minint.ui.main_window as main_module
    from minint.foundation.diagnostics import raw_log_handler as raw_mod

    with patch.object(main_module.MainWindow, "_start_update_check",
                       lambda self: None):
        win = main_module.MainWindow()
        try:
            from types import SimpleNamespace

            def _fake_spawn(url, cfg, deep=False, task_id=""):
                win.ctrl.worker_analyze = SimpleNamespace(
                    isRunning=lambda: False)
                win.ctrl._set_analyzing(True)

            win.ctrl.begin_download()
            assert win.ctrl.running is True
            win.action_bar.url_input.setText("https://youtu.be/abcDEFghijk")
            with patch.object(win.ctrl, "spawn_analyzer", _fake_spawn):
                win.run_analysis()
                raw_mod.flush(timeout=2.0)
                QTest.qWait(300)
                raw_mod.flush(timeout=2.0)
                QTest.qWait(300)
            assert win.ctrl.state.canceled is True, "도는 배치 미절단"
            seps = [e for e in win.console._buffer
                    if e.get("is_separator")]
            assert seps, "새 큐 구분자 없음"
        finally:
            win.hide()
            win.deleteLater()


def test_new_analysis_gets_new_bar_even_for_same_url(qapp):
    """새 분석은 동일 URL이어도 새 바 ID를 갖는다.

    분석이 끝나고 줄바꿈하여 새로 등장한 batch는 새 id의 bar를 가져야 한다.
    새 분석(_analysis_seq 증가)이 돌면 이전 배치를 굳히고 새 바를 연다.
    """
    from PySide6.QtTest import QTest

    import minint.ui.main_window as main_module
    from minint.foundation.diagnostics import raw_log_handler as raw_mod

    def _bars(win):
        raw_mod.flush(timeout=2.0)
        QTest.qWait(200)
        return [e for e in win.console._buffer
                if (e.get("component_id") or "").startswith("dl_progress")]

    with patch.object(main_module.MainWindow, "_start_update_check",
                       lambda self: None):
        win = main_module.MainWindow()
        try:
            with patch.object(win.ctrl, "spawn_worker", lambda *a, **k: None):
                win._analysis_seq = 1
                win._start_download(["https://youtu.be/aaa"], "auto", "auto")
                _bars(win)  # 매 기동마다 배수 펌프 — 몰아보내기 유실 방지
                win._analysis_seq = 2  # Enter 재분석이 돌면 새 batch
                win._start_download(["https://youtu.be/aaa"], "auto", "auto")
                bars = _bars(win)
                # 동일 URL이라도 재분석되면 새 세대 ID를 생성한다.
                assert len(bars) == 2, bars
                assert bars[0].get("component_id") == "dl_progress", bars
                assert bars[1].get("component_id") == "dl_progress#1", bars
                assert bars[0]["is_progress"] is False, "옛 바 미동결"
                assert bars[1]["is_progress"] is True

                win._analysis_seq = 3
                win._start_download(["https://youtu.be/bbb"], "auto", "auto")
                bars = _bars(win)
                assert len(bars) == 3, bars
                assert bars[2].get("component_id") == "dl_progress#2", bars
        finally:
            win.hide()
            win.deleteLater()


def test_batch_bars_render_once_each_in_document(qapp):
    """세대 슬롯 — 라이브 세대 틱만 화면에 1번, 은퇴 세대 틱은 부활 금지.

    문서 동기화 — 버퍼만 맞고 화면이 어긋나면 소용없다 (실측).
    `_start_download` 2회로 세대가 갈린 뒤(구 `dl_progress` 은퇴,
    `dl_progress#1` 라이브) 각 틱을 **실 MainWindow 경로**로 쏜다.
    resize(reflow)가 줄을 되살리거나 삼키면 실패한다.

    [왜 실 경로인가] 종전엔 `SimpleNamespace(console=...)`을 self로 넘겨
    `_is_retired_slot`이 `self._dl_epoch`을 0으로 읽게 만들어 은퇴 판정을
    무력화했다. 그래서 은퇴한 세대의 틱까지 그려져 세대 순서 계약이 깨졌다.
    프로덕션에 "은퇴 세대 틱 반영" 경로는 없다 (R3 부활금지).
    """
    from PySide6.QtTest import QTest

    import minint.ui.main_window as main_module
    from minint.foundation.diagnostics import raw_log_handler as raw_mod
    from minint.foundation.diagnostics.log_event import LogEvent

    def _bars(win):
        raw_mod.flush(timeout=2.0)
        QTest.qWait(200)
        return [e for e in win.console._buffer
                if (e.get("component_id") or "").startswith("dl_progress")]

    def _tick(win, cid, msg):
        win._render_concise(
            LogEvent(stage="DL", status="RUN", scope="YT", msg=msg,
                     component_id=cid, is_progress=True))

    with patch.object(main_module.MainWindow, "_start_update_check",
                       lambda self: None):
        win = main_module.MainWindow()
        try:
            with patch.object(win.ctrl, "spawn_worker", lambda *a, **k: None):
                win._start_download(["https://youtu.be/aaa"], "auto", "auto")
                _bars(win)
                win._start_download(["https://youtu.be/bbb"], "auto", "auto")
                bars = _bars(win)
                assert [b.get("component_id") for b in bars] == [
                    "dl_progress", "dl_progress#1"], bars
                assert win._dl_epoch == 1, win._dl_epoch  # 2세대 = 구 세대 은퇴
                rows_before = win.console.store.model.rowCount()

                # 은퇴 세대(구 `dl_progress`) 틱 — 화면에 닿지 않는다.
                _tick(win, "dl_progress", "RETIRED-marker")
                raw_mod.flush(timeout=2.0)
                QTest.qWait(200)
                text = "\n".join(win.console.text_lines())
                assert "RETIRED-marker" not in text, text
                assert win.console.store.model.rowCount() == rows_before, text

                # 라이브 세대(`dl_progress#1`) 틱 — 정확히 1줄.
                _tick(win, "dl_progress#1", "LIVE-marker")
                raw_mod.flush(timeout=2.0)
                QTest.qWait(200)
                text = "\n".join(win.console.text_lines())
                assert text.count("LIVE-marker") == 1, text
                assert "RETIRED-marker" not in text, text

                # reflow(창 조절) 후에도 개수가 그대로여야 한다.
                win.console.reflow()
                text2 = "\n".join(win.console.text_lines())
                assert text2.count("LIVE-marker") == 1, text2
                assert "RETIRED-marker" not in text2, text2
        finally:
            win.hide()
            win.deleteLater()


def test_aborted_batch_restart_reuses_bar_slot(qapp):
    """녹화 중단(abort) 후 URL 유지한 채 재개 시 bar 재활용.

    새 분석 없이 중단된 배치를 재개하는 경우는 동일 세대 ID를 유지하여
    진행 바를 재활용한다.
    """
    from PySide6.QtTest import QTest

    import minint.ui.main_window as main_module
    from minint.foundation.diagnostics import raw_log_handler as raw_mod

    def _bars(win):
        raw_mod.flush(timeout=2.0)
        QTest.qWait(200)
        return [e for e in win.console._buffer
                if (e.get("component_id") or "").startswith("dl_progress")]

    with patch.object(main_module.MainWindow, "_start_update_check",
                       lambda self: None):
        win = main_module.MainWindow()
        try:
            with patch.object(win.ctrl, "spawn_worker", lambda *a, **k: None):
                win._analysis_seq = 1
                win._start_download(["https://youtu.be/aaa"], "auto", "auto")
                bars = _bars(win)
                assert len(bars) == 1
                assert bars[0].get("component_id") == "dl_progress"

                # 다운로드 중단 (ESC / abort)
                win.abort_download()
                assert win._last_dl_aborted is True

                # 새 분석 없이 동일 URL로 Start 재개
                win._start_download(["https://youtu.be/aaa"], "auto", "auto")
                bars = _bars(win)
                # 동일 배치의 재개이므로 슬롯 재활용
                assert len(bars) == 1, bars
                assert bars[0].get("component_id") == "dl_progress", bars
        finally:
            win.hide()
            win.deleteLater()


def test_four_batches_keep_own_bars(qapp):
    """4연속 배치 실측 재현 — 새 배치 틱이 옛 블록 바를 덮지 않는다.

    각 Start는 다른 URL(키 변경) → detach → 새 바. 마지막 배치의
    tick이 와도 앞선 3개 바의 msg가 그대로여야 한다.
    """
    from PySide6.QtTest import QTest

    import minint.ui.main_window as main_module
    from minint.foundation.diagnostics import raw_log_handler as raw_mod

    urls = [f"https://youtu.be/vid{i}0000000" for i in range(4)]

    def _bars(win):
        raw_mod.flush(timeout=2.0)
        QTest.qWait(200)
        return [e for e in win.console._buffer
                if (e.get("component_id") or "").startswith("dl_progress")]

    def _tick(win, cid, msg):
        from minint.foundation.diagnostics.log_event import LogEvent
        from minint.ui import log_mirror as lm

        lm.render_concise(
            SimpleNamespace(console=win.console),
            LogEvent(stage="DL", status="RUN", scope="YT", msg=msg,
                     component_id=cid, is_progress=True),
            False,
        )

    with patch.object(main_module.MainWindow, "_start_update_check",
                       lambda self: None):
        win = main_module.MainWindow()
        try:
            with patch.object(win.ctrl, "spawn_worker", lambda *a, **k: None):
                for u in urls:
                    win.console.add_task_separator()
                    win._start_download([u], "auto", "auto")
                    _bars(win)  # 매 기동마다 배수 펌프 — 몰아보내기 유실 방지
                bars = _bars(win)
                assert len(bars) == 4, bars
                # 배치마다 고유 세대 ID — 고정 ID 재사용 금지.
                cids = [b.get("component_id") for b in bars]
                assert cids == ["dl_progress", "dl_progress#1",
                                "dl_progress#2", "dl_progress#3"], cids
                assert all(b["is_progress"] is False for b in bars[:3]), bars
                assert bars[3]["is_progress"] is True
                # 4번째 배치 틱 — 앞선 바 불변.
                before = [b["msg"] for b in _bars(win)[:3]]
                _tick(win, cids[3], "fourth 50%")
                after = [b["msg"] for b in _bars(win)[:3]]
                assert before == after, (before, after)
                assert "fourth 50%" in _bars(win)[3]["msg"]
        finally:
            win.hide()
            win.deleteLater()


def test_close_then_new_batch_bar_does_not_stick(qapp):
    """닫기 후 새 배치 — 새 틱이 옛 블록 바를 덮지 않는다 (실측).

    _close_dl_batch가 key/seq를 비우면 세대 가드가 다음 배치를 0세대로
    되돌렸다. detach가 남긴 화면 태그에 surgical이 옛 블록을 고쳐, 새 바가
    이전 바에 들러붙었다 (버퍼는 맞고 화면만 어긋나 리사이즈 때야 바로잡힘).
    """
    from PySide6.QtTest import QTest

    import minint.ui.main_window as main_module
    from minint.foundation.diagnostics import raw_log_handler as raw_mod
    from minint.foundation.diagnostics.log_event import LogEvent
    from minint.ui import log_mirror as lm

    def _tick(win, cid, msg):
        lm.render_concise(
            SimpleNamespace(console=win.console),
            LogEvent(stage="DL", status="RUN", scope="YT", msg=msg,
                     component_id=cid, is_progress=True),
            False,
        )

    def _text(win):
        raw_mod.flush(timeout=2.0)
        QTest.qWait(200)
        return "\n".join(win.console.text_lines())

    with patch.object(main_module.MainWindow, "_start_update_check",
                       lambda self: None):
        win = main_module.MainWindow()
        try:
            with patch.object(win.ctrl, "spawn_worker", lambda *a, **k: None):
                win._start_download(["https://youtu.be/aaa"], "auto", "auto")
                _text(win)  # 시드 정착 — 비동기 시드가 뒤늦게 틱을 덮지 않게.
                _tick(win, "dl_progress", "AAA-marker-1")
                assert _text(win).count("AAA-marker-1") == 1
                # 배치 닫기(ESC) 후 새 URL 배치 — detach됐어도 세대 유지.
                win._close_dl_batch()
                win._start_download(["https://youtu.be/bbb"], "auto", "auto")
                _text(win)  # 시드 정착.
                bars = [e for e in win.console._buffer
                        if (e.get("component_id") or "").startswith("dl_progress")]
                assert [b.get("component_id") for b in bars] == [
                    "dl_progress", "dl_progress#1"], bars
                _tick(win, "dl_progress#1", "BBB-marker-2")
                text = _text(win)
                assert text.count("AAA-marker-1") == 1, text
                assert text.count("BBB-marker-2") == 1, text
                assert text.index("AAA-marker-1") < text.index("BBB-marker-2")
        finally:
            win.hide()
            win.deleteLater()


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
    return win.console.text_lines()


def test_reanalysis_after_cancel_keeps_boundary(qapp):
    """취소→재분석 실측 재현 — analyzing 앞 빈 줄이 화면에 있어야 한다."""
    from PySide6.QtTest import QTest

    import minint.ui.main_window as main_module
    from minint.foundation.diagnostics import raw_log_handler as raw_mod

    with patch.object(main_module.MainWindow, "_start_update_check",
                       lambda self: None):
        win = main_module.MainWindow()
        try:
            def _fake_spawn(url, cfg, deep=False, task_id=""):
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
                # 취소분은 결과가 없으므로 강제 재분석 (성공 주입분 비움).
                win.extracted_data = {"info": None, "v_list": [], "a_list": []}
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
    from minint.foundation.diagnostics.log_event import LogEvent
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


def test_worker_tick_carries_batch_epoch(qapp):
    """운반 이음매 — 워커 틱이 자기 배치 세대 ID를 단다 (실측 재현).

    시드·분리 로직은 세대 ID를 쓰는데, 워커 cfg→ctx→틱 체인이 세대를
    잃으면 새 틱이 옛날(0세대) 마감 바를 제자리에서 덮는다.
    Start→worker_cfg→DownloadContext→emit_progress_tick 전체를 관통해
    component_id가 세대 ID인지 단언한다.
    """
    import minint.pipeline.progress_emitter_service as pe
    import minint.ui.main_window as main_module
    from minint.workers.downloader import DownloadWorker

    with patch.object(main_module.MainWindow, "_start_update_check",
                       lambda self: None):
        win = main_module.MainWindow()
        try:
            cfgs = []
            with patch.object(
                    win.ctrl, "spawn_worker",
                    lambda targets, cfg, *a, **k: cfgs.append((targets, cfg))):
                win._start_download(["https://youtu.be/aaa"], "auto", "auto")
                win._start_download(["https://youtu.be/bbb"], "auto", "auto")
            assert [c.get("_slot_epoch") for _, c in cfgs] == [0, 1], cfgs
            # 워커가 받은 cfg로 ctx를 만들고 틱을 쏘면 세대 ID여야 한다.
            seen = []
            orig_raw = pe.raw_log.raw
            pe.raw_log.raw = lambda tag, ev, **k: seen.append((ev, k))
            try:
                for _, cfg in cfgs:
                    worker = DownloadWorker(
                        ["https://youtu.be/x"], dict(cfg),
                        {"canceled": False, "skip": False}, "auto", "auto")
                    ctx = worker.extract()
                    ctx.speed_win = SimpleNamespace(
                        add=lambda *a: None, reset=lambda: None,
                        speed=lambda: 0)
                    ctx.total_count = 1
                    pe.emit_progress_tick(
                        ctx, {"downloaded_bytes": 50.0, "total_bytes": 100.0,
                              "filename": "/tmp/v.mp4"})
            finally:
                pe.raw_log.raw = orig_raw
            cids = [k.get("component_id") for _, k in seen
                    if k.get("is_progress") and k.get("component_id")]
            assert cids, seen
            assert cids[0] == "dl_progress", cids
            assert cids[-1] == "dl_progress#1", cids
        finally:
            win.hide()
            win.deleteLater()
