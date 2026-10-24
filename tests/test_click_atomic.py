"""B2: 클릭 userData화 + 35공백 토큰화."""

from types import SimpleNamespace

from PySide6.QtCore import Qt


def test_continuation_keeps_leading_spaces(qapp):
    """35공백 실내용이 절삭 없이 보존된다 (A-F6)."""
    from minint.ui.dialogs.verbose_log import _VerboseLogView

    view = _VerboseLogView()
    cursor = view.textCursor()
    body = " " * 35 + "indented traceback line"
    view.insert_log_entry(cursor, body, is_new_block=True)
    text = view.toPlainText()
    assert body in text, f"35공백 내용 손실: {text!r}"


def test_multiline_continuation_blocks(qapp):
    """서브라인이 별도 블록 + 들여쓰기 포맷으로 들어간다."""
    from minint.ui.dialogs.verbose_log import _VerboseLogView

    view = _VerboseLogView()
    cursor = view.textCursor()
    view.insert_log_entry(cursor, "first\nsecond", is_new_block=True)
    lines = view.toPlainText().splitlines()
    assert lines[-2:] == ["first", "second"], lines


def test_click_resolves_media_ref_atomically(qapp):
    """행 media_ref 클릭 → log_clicked이 경로 그대로 방출한다 (A-F3, 모델 경로)."""
    from PySide6.QtTest import QTest

    from minint.ui.log_console import ConciseLogConsole

    console = ConciseLogConsole()
    view = console.view
    view.resize(1600, 900)
    view.show()
    qapp.processEvents()
    console.append("Test Video Title.mp4 (10.5 MB)",
                   media_ref="/dl/same name.mp4")
    console.append("plain line without ref")
    qapp.processEvents()
    got = []
    view.log_clicked.connect(got.append)
    m = view.model()
    idx = m.index(0, 0)
    view.scrollTo(idx)
    qapp.processEvents()
    rect = view.visualRect(idx)
    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=rect.center())
    qapp.processEvents()
    assert got == ["/dl/same name.mp4"]
    view.hide()


def test_click_without_ref_is_none(qapp):
    """media_ref 없는 행 클릭 → 무방응 (부분일치 오매칭 폐지, A-F3)."""
    from PySide6.QtTest import QTest

    from minint.ui.log_console import ConciseLogConsole

    console = ConciseLogConsole()
    view = console.view
    view.resize(1600, 900)
    view.show()
    qapp.processEvents()
    console.append("plain line without ref")
    qapp.processEvents()
    got = []
    view.log_clicked.connect(got.append)
    m = view.model()
    idx = m.index(0, 0)
    view.scrollTo(idx)
    qapp.processEvents()
    rect = view.visualRect(idx)
    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=rect.center())
    qapp.processEvents()
    assert got == []
    view.hide()


def test_set_content_applies_uniform_format(qapp):
    """set_content는 전 줄 동일 포맷 — 2행부터 강제 들여쓰기 금지.

    [F12 밀림 회귀] 종전엔 idx>0 줄을 continuation(bf_sub: 마진 11px)으로 찍어
    첫 줄 빼고 전부 우측으로 밀렸다. 텍스트가 이미 접두(스탬프/11공백)를
    들고 오므로 블록 포맷은 전 줄 동일해야 한다.
    """
    from minint.ui.dialogs.verbose_log import VerboseLogWindow

    win = VerboseLogWindow()
    try:
        win.set_content("[11:30:28] first\n[11:30:29] second\n           sub")
        doc = win.te.document()
        formats = []
        blk = doc.begin()
        while blk.isValid():
            if blk.text():
                fmt = blk.blockFormat()
                formats.append((fmt.leftMargin(), fmt.textIndent()))
            blk = blk.next()
        assert len(formats) == 3
        assert len(set(formats)) == 1, f"줄별 포맷이 갈라졌다: {formats}"
        assert formats[0][1] < 0, "행잉(첫 줄 0px)이어야 한다"
    finally:
        win.hide()
        win.deleteLater()


def test_success_line_carries_media_ref(monkeypatch, tmp_path):
    """파일 완료줄이 media_ref를 실어 보낸다."""
    from minint.pipeline import progress_emitter_service as pe

    calls = []
    monkeypatch.setattr(
        pe.raw_log, "raw", lambda tag, ev, **kw: calls.append(ev),
    )
    f = tmp_path / "v.mp4"
    f.write_bytes(b"x" * 16)
    ctx = SimpleNamespace()
    pe.log_success_info(ctx, str(f))
    assert len(calls) == 1
    assert getattr(calls[0], "media_ref", None) == str(f)


def test_log_click_reveals_file_or_folder(tmp_path, monkeypatch):
    """클릭 배선: 실존 파일→직접 노출, 삭제됨→폴더 폴백, 일반줄→무반응."""
    import minint.ui.log_windows as logs_mod
    import minint.ui.main_window as mw_mod

    calls = []
    monkeypatch.setattr(logs_mod, "_open_windows_explorer", calls.append)
    fake = SimpleNamespace(cfg={"download_path": str(tmp_path)})
    click = mw_mod.MainWindow._on_log_clicked

    f = tmp_path / "v.mp4"
    f.write_bytes(b"x" * 16)
    click(fake, str(f))
    assert calls == [str(f)]

    click(fake, str(tmp_path / "gone.mp4"))
    assert calls[-1] == str(tmp_path)

    n = len(calls)
    click(fake, None)
    assert len(calls) == n
