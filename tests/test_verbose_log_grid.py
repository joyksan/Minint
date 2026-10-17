# tests/test_verbose_log_grid.py
"""[v4.0.0 Plan 11] F12 3칼럼 2선 그리드 오버레이 및 계층/모듈 관측성 단위 테스트."""

import glob
import os
import re
from collections import deque

import pytest
from PySide6.QtWidgets import QApplication

from minint.foundation.diagnostics.log_event import LogEvent, sanitize_module_name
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


def test_mirror_event_full_header_token(qapp):
    """[2026-10-09] F12도 어휘를 가진다 — [STAGE STATUS SCOPE] 토큰.

    전체 발행의 53%가 F12 전용이라, 창에 stage/status/scope가 없으면
    "어느 단계의 어떤 상태"를 알 수 없었다. 토큰 1개로 복원한다.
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
    m = re.search(r"([A-Z]{1,5}) +([A-Z]{1,5}) +([A-Z-]{0,8}) {3}\s*(.*)$", logged_line)
    assert m, f"어휘 토큰이 없다: {logged_line!r}"
    assert (m.group(1), m.group(2), m.group(3)) == ("DL", "OK", "YOUTUBE"), m.groups()
    assert m.group(4) == "download finished", f"토큰 뒤에 원문이 없다: {logged_line!r}"
    # layer/module은 창에서 제거된 대신 파일 로그에 남는다 (C2 유지).
    assert "PIPE" not in logged_line
    assert "youtube_vod" not in logged_line


def test_mirror_event_full_detail_subline_indentation(qapp):
    """detail 서브라인은 3 tag 이후(1행 본문 열) 인덴트."""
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

    # 서브라인은 1행 **본문 시작 열**에 정렬한다 (타임스탬프 11자 + 토큰 폭).
    # 상수 하드코딩 금지 — tag 폭이 바뀌면 정렬이 깨진다.
    body_col = first_line.index("connection failed")
    assert sub_line[:body_col].strip() == ""
    assert sub_line[body_col:] == "HTTP 500 Internal Error"


def test_mirror_event_full_multiline_body_preserves_indent(qapp):
    """[3 tag 인덴트] 본문 개행 시 서브라인은 1행 본문 열에 안착한다."""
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

    # 1행: [HH:MM:SS] [어휘 토큰] fetching manifest
    m = re.search(r"([A-Z]{1,5}) +([A-Z]{1,5}) +([A-Z-]{0,8}) {3}\s*(.*)$", lines[0])
    assert m, f"어휘 토큰이 없다: {lines[0]!r}"
    assert (m.group(1), m.group(2), m.group(3)) == ("PIPE", "RUN", "YOUTUBE"), m.groups()
    assert m.group(4) == "fetching manifest", f"토큰 뒤 원문 없음: {lines[0]!r}"

    # 2행, 3행: 1행 본문 시작 열에 정렬 (상수 하드코딩 금지).
    body_col = lines[0].index("fetching manifest")
    for sub in lines[1:]:
        assert sub[:body_col].strip() == ""

    assert lines[1][body_col:] == "chunk 1 payload: ok"
    assert lines[2][body_col:] == "chunk 2 payload: done"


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
    """[3 tag 인덴트] 소프트 랩 발생 시 2번째 줄 이후가 정확히 34자(3 tag 이후) 위치에서 시작되는지 검증."""
    from minint.ui.dialogs.verbose_log import VerboseLogWindow

    win = VerboseLogWindow()
    win.resize(500, 400)
    win.show()

    char_w = win.te.fontMetrics().horizontalAdvance(" ")
    expected_indent = 34 * char_w

    long_msg = "[00:07:53] " + "very long argument payload to force soft wrap across screen " * 3
    win.append(long_msg)

    doc = win.te.document()
    blk = doc.lastBlock()
    lay = blk.layout()
    assert lay.lineCount() >= 2, "메시지가 2줄 이상으로 소프트 랩되어야 함"

    # line 0: 첫 줄은 0.0에서 시작 (헤더 영역 포함)
    assert lay.lineAt(0).position().x() == 0.0

    # line 1 이후: 줄바꿈된 모든 줄은 정확히 34자 폭(3 tag 이후 메시지 시작선)에서 시작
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
