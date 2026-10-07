# tests/test_verbose_log_grid.py
"""[v4.0.0 Plan 11] F12 3칼럼 2선 그리드 오버레이 및 계층/모듈 관측성 단위 테스트."""

import glob
import os
from collections import deque

import pytest
from PySide6.QtWidgets import QApplication

from minint.core.diagnostics.log_event import LogEvent, sanitize_module_name
from minint.ui.dialogs.verbose_log import VerboseLogWindow, _VerboseLogView
from minint.ui.log_mirror import mirror_event_full


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_f12_text_color_matches_tui_value(qapp):
    """F12 텍스트도 TUI 값색(#e8eaed)을 쓴다 — 구형 #cccccc이 아니다."""
    from minint.ui import theme
    from minint.ui.dialogs.verbose_log import VerboseLogWindow

    win = VerboseLogWindow()
    color = win.te.palette().color(win.te.foregroundRole()).name().lower()
    assert color == theme.LOG_COLOR_VALUE.lower(), (
        f"F12 텍스트 {color} != TUI {theme.LOG_COLOR_VALUE} — "
        "QSS 기본색에 기대고 있다"
    )
    assert color != theme.FG_TEXT.lower(), "F12이 QSS 기본색(#cccccc)에 의존한다"


def test_verbose_log_window_has_no_grid(qapp):
    """[C2 개정] F12 창에 격자 오버레이를 붙이지 않는다 — 나눌 열이 없다."""
    win = VerboseLogWindow()
    assert isinstance(win.te, _VerboseLogView)
    assert not hasattr(win.te, "_grid_overlay")
    win.close()


def test_mirror_event_full_3column_formatting(qapp):
    """[C2 개정] F12는 타임스탬프 + 메시지만 — layer/module 열 삭제.

    파일 로그에는 `[LAYER/module]`이 남는다 (역추적용). 창은 읽는 곳이다.
    """
    class FakeMain:
        def __init__(self):
            self._full_log_buf = deque(maxlen=100)
            self._last_full_was_status = False

    fake = FakeMain()
    ev = LogEvent(
        stage="DL",
        status="OK",
        scope="YT",
        msg="download finished",
        layer="PIPE",
        module="youtube_vod",
    )

    mirror_event_full(fake, ev)
    assert len(fake._full_log_buf) == 1
    logged_line = fake._full_log_buf[0]

    # 포맷: [HH:MM:SS] download finished — layer/module 없음.
    assert logged_line[11:] == "download finished"
    assert "PIPE" not in logged_line
    assert "youtube_vod" not in logged_line


def test_mirror_event_full_detail_subline_indentation(qapp):
    """detail 서브라인은 타임스탬프 폭(11자) 인덴트."""
    class FakeMain:
        def __init__(self):
            self._full_log_buf = deque(maxlen=100)
            self._last_full_was_status = False

    fake = FakeMain()
    ev = LogEvent(
        stage="DEPS",
        status="FAIL",
        scope="NET",
        msg="connection failed",
        detail="HTTP 500 Internal Error",
        layer="INFRA",
        module="cleaner",
    )

    mirror_event_full(fake, ev)
    logged_line = fake._full_log_buf[0]
    lines = logged_line.split("\n")
    assert len(lines) == 2

    first_line, sub_line = lines[0], lines[1]
    assert "connection failed" in first_line
    assert "INFRA" not in first_line
    assert "cleaner" not in first_line

    # 서브라인: 11자 타임스탬프 공백 인덴트.
    assert sub_line.startswith(" " * 11)
    assert sub_line[11:] == "HTTP 500 Internal Error"


def test_mirror_event_full_multiline_body_preserves_indent(qapp):
    """[C2 개정] 본문 개행 시 서브라인은 11자 인덴트에 안착한다."""
    class FakeMain:
        def __init__(self):
            self._full_log_buf = deque(maxlen=100)
            self._last_full_was_status = False

    fake = FakeMain()
    ev = LogEvent(
        stage="PIPE",
        status="RUN",
        scope="YT",
        msg="fetching manifest\nchunk 1 payload: ok\nchunk 2 payload: done",
        layer="PIPE",
        module="youtube_vod",
    )

    mirror_event_full(fake, ev)
    logged_line = fake._full_log_buf[0]
    lines = logged_line.split("\n")
    assert len(lines) == 3

    # 1행: [HH:MM:SS] fetching manifest
    assert lines[0][11:] == "fetching manifest"

    # 2행, 3행: 11자 공백 인덴트.
    for sub in lines[1:]:
        assert sub.startswith(" " * 11)

    assert lines[1][11:] == "chunk 1 payload: ok"
    assert lines[2][11:] == "chunk 2 payload: done"


def test_verbose_log_view_hanging_indent_and_no_horizontal_scroll(qapp):
    """[v4.0.0 Plan 11 Phase 5] _VerboseLogView가 가로 스크롤 없이 WidgetWidth 및 Hanging Indent를 갖추었는지 검증."""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QTextEdit

    from minint.ui.dialogs.verbose_log import VerboseLogWindow

    win = VerboseLogWindow()
    assert win.te.lineWrapMode() == QTextEdit.LineWrapMode.WidgetWidth
    assert win.te.horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff
    win.close()


def test_verbose_log_view_hanging_indent_layout_positions(qapp):
    """[C2 개정] 소프트 랩 발생 시 2번째 줄 이후가 정확히 11자(타임스탬프 폭) 위치에서 시작되는지 검증."""
    from minint.ui.dialogs.verbose_log import VerboseLogWindow

    win = VerboseLogWindow()
    win.resize(500, 400)
    win.show()

    char_w = win.te.fontMetrics().horizontalAdvance(" ")
    expected_indent = 11 * char_w

    long_msg = "[00:07:53] " + "very long argument payload to force soft wrap across screen " * 3
    win.append(long_msg)

    doc = win.te.document()
    blk = doc.lastBlock()
    lay = blk.layout()
    assert lay.lineCount() >= 2, "메시지가 2줄 이상으로 소프트 랩되어야 함"

    # line 0: 첫 줄은 0.0에서 시작 (헤더 영역 포함)
    assert lay.lineAt(0).position().x() == 0.0

    # line 1 이후: 줄바꿈된 모든 줄은 정확히 11자 폭(타임스탬프 시작선)에서 시작
    for i in range(1, lay.lineCount()):
        assert lay.lineAt(i).position().x() == expected_indent
    win.close()


def test_sanitize_module_name_all_codebase_modules_under_13_chars():
    """실제 minint 코드베이스의 모든 89개 모듈이 13자 이내로 100% 안착하는지 전수 검증."""
    files = sorted(glob.glob("minint/**/*.py", recursive=True))
    modules = [
        os.path.splitext(os.path.basename(f))[0]
        for f in files
        if not os.path.basename(f).startswith("__")
    ]

    assert len(modules) >= 80

    over_limit = []
    for mod in modules:
        cleaned = sanitize_module_name(mod)
        if len(cleaned) > 13:
            over_limit.append((mod, cleaned, len(cleaned)))

    assert len(over_limit) == 0, f"13자 초과 모듈 발견: {over_limit}"
