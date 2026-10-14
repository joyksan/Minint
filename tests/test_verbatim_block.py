"""verbatim 블록 회귀 — 강제 렌더링 금지 (제9원칙).

발행자가 조판을 끝낸 텍스트(포맷 선택 표)는 렌더러가 색·구조를 추론하지 않고,
그리드 오버레이도 선을 덧그리지 않는다. 규약은 덕타이핑 한 줄이다:
`getattr(block.userData(), "verbatim", False)`.
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from types import SimpleNamespace

from PySide6.QtWidgets import QApplication

from minint.foundation.diagnostics.log_event import LogEvent
from minint.ui import log_mirror as lm
from minint.ui.log_console import ConciseLogConsole

_app = None


def _ensure_qapp():
    global _app
    if _app is None:
        _app = QApplication.instance() or QApplication([])


def _console():
    _ensure_qapp()
    console = ConciseLogConsole()
    return console.view, console


def _marks(console):
    from minint.ui.log_row_view import ROW_ROLE

    m = console.view.model()
    return [bool(m.data(m.index(i, 0), ROW_ROLE).verbatim)
            for i in range(m.rowCount())]


def test_verbatim_event_skips_parsing_and_marks_blocks():
    _view, console = _console()
    fake = SimpleNamespace(console=console)
    e = LogEvent(
        stage="DL", status="RUN", scope="YT",
        msg="ID RES\n> 399 1080p", component_id="format-picker-table",
    )
    e.verbatim = True
    lm.render_concise(fake, e, False)
    assert console._buffer[-1].get("verbatim") is True
    # 표 2행이 표시되고, 빈 블록(여백)에는 표시가 없다
    assert _marks(console)[:2] == [True, True]


def test_plain_event_has_no_verbatim_mark():
    _view, console = _console()
    fake = SimpleNamespace(console=console)
    e = LogEvent(stage="DL", status="OK", scope="YT", msg="done")
    lm.render_concise(fake, e, False)
    assert console._buffer[-1].get("verbatim") is False
    assert not any(_marks(console))


def test_reflow_preserves_verbatim_marks():
    _view, console = _console()
    fake = SimpleNamespace(console=console)
    e = LogEvent(
        stage="DL", status="RUN", scope="YT",
        msg="ID RES\n> 399 1080p", component_id="format-picker-table",
    )
    e.verbatim = True
    lm.render_concise(fake, e, False)
    console.reflow()
    assert _marks(console)[:2] == [True, True]


def test_close_slot_removes_progress_without_line():
    """슬롯 닫기 — 줄 없이 사라진다. 추적 중이 아니어도 stray 줄 없음."""
    _view, console = _console()
    fake = SimpleNamespace(console=console)
    tick = LogEvent(
        stage="DL", status="RUN", scope="YT", msg="50%",
        component_id="dl_progress", is_progress=True,
    )
    lm.render_concise(fake, tick, False)
    assert len(console._buffer) == 1
    closer = LogEvent(stage="DL", status="OK", scope="YT", msg="")
    closer.close_slot = True
    closer.component_id = "dl_progress"
    lm.render_concise(fake, closer, False)
    assert len(console._buffer) == 0
    # 미추적 슬롯 닫기도 조용함
    lm.render_concise(fake, closer, False)
    assert len(console._buffer) == 0


def test_bare_str_is_dropped_not_rendered():
    """E-5/D-5 bare str는 버스가 감싸므로 미러에 오지 않는다 — 와도 버린다."""
    _view, console = _console()
    fake = SimpleNamespace(console=console)
    n = len(console._buffer)
    lm.render_concise(fake, "bare string", False)
    lm.render_concise(fake, "", False)
    assert len(console._buffer) == n
    assert "bare string" not in "\n".join(console.text_lines())
