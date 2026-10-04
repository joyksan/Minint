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

    # 서브라인: 24칸 들여쓰기 후 ↳ HTTP 500...
    assert "↳ HTTP 500 Internal Error" in sub_line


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
