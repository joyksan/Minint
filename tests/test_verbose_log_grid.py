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
from minint.ui.tui_grid import VerboseGridOverlay


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_verbose_grid_overlay_column_positions(qapp):
    """VerboseGridOverlay가 문자 슬롯 17, 33에 정확한 x좌표를 산출하는지 검증."""
    view = _VerboseLogView()
    overlay = VerboseGridOverlay(view)

    fm = view.fontMetrics()
    char_w = fm.horizontalAdvance(" ")
    start_x = float(view.document().documentMargin())

    xs = overlay.compute_column_x()
    assert len(xs) == 2

    expected_line1 = int(start_x + 17 * char_w + char_w // 2)
    expected_line2 = int(start_x + 33 * char_w + char_w // 2)

    assert xs[0] == expected_line1
    assert xs[1] == expected_line2


class TestF12GridMatchesTuiColors:
    """[v4.0.0][13] F12 격자·텍스트 색상이 **TUI와 동일**해야 한다.

    [왜 이 계약인가] TUI 선은 `LOG_COLOR_VALUE`(#e8eaed)로 그리는데 F12 선만
    `LOG_COLOR_STRUCT`(#5f6a72) 딤 그레이였다. 명도가 234 대 104로 **2.24배**
    차이 나니 1px 선이 "얇다"고 보였다 — 실제로는 두께가 아니라 대비 문제였다.

    같은 화면에 나란히 놓인 두 표의 격자가 같은 톤이어야 읽힌다. 색은
    리터럴로 박지 않고 theme 상수를 참조해 한쪽만 바뀌는 재발을 막는다.
    """

    def test_f12_grid_line_color_equals_tui(self, qapp):
        from minint.ui.log_console import GridTextEdit
        from minint.ui.tui_grid import TuiGridOverlay

        tui_view = GridTextEdit()
        f12_view = _VerboseLogView()

        tui_grid = TuiGridOverlay(tui_view, column_count=3)
        f12_grid = VerboseGridOverlay(f12_view)

        assert f12_grid.color.name().lower() == tui_grid.color.name().lower(), (
            f"F12 선 {f12_grid.color.name()} != TUI 선 {tui_grid.color.name()}"
        )

    def test_grid_colors_come_from_theme_constants(self, qapp):
        """하드코딩 리터럴이 아니라 theme 상수를 참조해야 한다."""
        from minint.ui import theme
        from minint.ui.log_console import GridTextEdit
        from minint.ui.tui_grid import TuiGridOverlay

        tui_grid = TuiGridOverlay(GridTextEdit(), column_count=3)
        f12_grid = VerboseGridOverlay(_VerboseLogView())

        assert tui_grid.color.name().lower() == theme.LOG_COLOR_VALUE.lower()
        assert f12_grid.color.name().lower() == theme.LOG_COLOR_VALUE.lower()

    def test_f12_default_color_is_not_dim_gray(self, qapp):
        """구형 딤 그레이로 되돌아가지 않게 한다 (회귀 가드)."""
        from minint.ui import theme

        grid = VerboseGridOverlay(_VerboseLogView())
        assert grid.color.name().lower() != theme.LOG_COLOR_STRUCT.lower(), (
            "F12 선이 구형 딤 그레이로 돌아왔다 — 사용자가 '얇다'고 보고한 값"
        )

    def test_f12_text_color_matches_tui_value(self, qapp):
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


def test_verbose_log_window_grid_attachment(qapp):
    """VerboseLogWindow 초기화 시 _VerboseLogView와 VerboseGridOverlay가 정상 부착되는지 검증."""
    win = VerboseLogWindow()
    assert isinstance(win.te, _VerboseLogView)
    assert isinstance(win.te._grid_overlay, VerboseGridOverlay)
    assert win.te._grid_overlay.column_count == 2


def test_mirror_event_full_3column_formatting(qapp):
    """mirror_event_full이 LogEvent를 3칼럼 고정 슬롯(16자 + 13자 + 가변)으로 조판하는지 검증."""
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

    # 포맷: [HH:MM:SS] PIPE    youtube_vod   download finished
    # idx 0~10: [HH:MM:SS]
    # idx 11~15: PIPE
    # idx 16~18: '   ' (슬롯 1, 선: 17)
    # idx 19~31: youtube_vod (13자)
    # idx 32~34: '   ' (슬롯 2, 선: 33)
    # idx 35~: download finished
    assert logged_line[11:16] == "PIPE "
    assert logged_line[16:19] == "   "
    assert logged_line[19:32] == "youtube_vod  "
    assert logged_line[32:35] == "   "
    assert logged_line[35:] == "download finished"


def test_mirror_event_full_detail_subline_indentation(qapp):
    """detail 필드가 있을 경우 서브라인이 3열 시작점에 들여쓰기되는지 검증."""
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
    assert "INFRA" in first_line
    assert "cleaner" in first_line
    assert "connection failed" in first_line

    # 서브라인: 11자 타임스탬프 공백 + 24자 헤더 공백 = 총 35자 공백 인덴트
    assert sub_line.startswith(" " * 35)
    assert sub_line[35:] == "HTTP 500 Internal Error"


def test_mirror_event_full_multiline_body_preserves_35_char_column_gap(qapp):
    """[v4.0.0 Plan 11 Phase 5] 본문에 개행이 포함된 경우 모든 서브라인이 35자 인덴트로 안착하는지 검증."""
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

    # 1행: [HH:MM:SS] PIPE    youtube_vod   fetching manifest
    assert lines[0][11:16] == "PIPE "
    assert lines[0][19:32] == "youtube_vod  "
    assert lines[0][35:] == "fetching manifest"

    # 2행, 3행: 앞 35자는 완전 공백이며 Col 1, Col 2를 절대 침범하지 않음
    for sub in lines[1:]:
        assert sub.startswith(" " * 35)
        # 17번째, 33번째 문자(그리드 세로선 위치)가 순수 공백임을 확인
        assert sub[17] == " "
        assert sub[33] == " "

    assert lines[1][35:] == "chunk 1 payload: ok"
    assert lines[2][35:] == "chunk 2 payload: done"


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
    """[v4.0.0 Plan 11 Phase 5] 소프트 랩 발생 시 2번째 줄 이후가 정확히 35자(Col 3) 위치에서 시작되는지 검증."""
    from minint.ui.dialogs.verbose_log import VerboseLogWindow

    win = VerboseLogWindow()
    win.resize(500, 400)
    win.show()

    char_w = win.te.fontMetrics().horizontalAdvance(" ")
    expected_indent = 35 * char_w

    long_msg = "[00:07:53] WORK   updater       " + "very long argument payload to force soft wrap across screen " * 3
    win.append(long_msg)

    doc = win.te.document()
    blk = doc.lastBlock()
    lay = blk.layout()
    assert lay.lineCount() >= 2, "메시지가 2줄 이상으로 소프트 랩되어야 함"

    # line 0: 첫 줄은 0.0에서 시작 (헤더 영역 포함)
    assert lay.lineAt(0).position().x() == 0.0

    # line 1 이후: 줄바꿈된 모든 줄은 정확히 35자 폭(Col 3 시작선)에서 시작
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
