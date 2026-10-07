"""B2: 클릭 userData화 + 35공백 토큰화."""

from types import SimpleNamespace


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


def test_click_resolves_media_ref_atomically():
    """블록 userData 경로를 그대로 반환한다 (A-F3)."""
    from minint.ui.log_console import GridTextEdit, _MediaRef

    edit = GridTextEdit.__new__(GridTextEdit)
    block = SimpleNamespace(
        userData=lambda: _MediaRef("/dl/same name.mp4"),
    )
    assert edit._extract_target_path(block) == "/dl/same name.mp4"


def test_click_without_ref_is_none():
    """userData 없으면 None — 부분일치 오매칭 폐지 (A-F3)."""
    from minint.ui.log_console import GridTextEdit

    edit = GridTextEdit.__new__(GridTextEdit)
    block = SimpleNamespace(userData=lambda: None)
    assert edit._extract_target_path(block) is None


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
