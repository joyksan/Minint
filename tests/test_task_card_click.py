### test_task_card_click.py - 카드 4행 버튼 클릭 배선 단위 테스트
"""Slice 3: 4행 ASCII 버튼 클릭 → (task_id, action) 판정·배송.

- `hit_button()`: 문자 오프셋 → 액션 순수 판정.
- 실제 `mousePressEvent` 체인: 카드 시드 → [url] 명중 클릭 → copy 배송,
  간격 클릭 무반응, 무반응 액션 조용히 삼킴.
"""
from __future__ import annotations

from types import SimpleNamespace

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent, QTextCursor

from minint.core.task_model import DownloadTask, TaskState
from minint.ui.log_console import ConciseLogConsole, GridTextEdit
from minint.ui.task_card_console import seed_task_card
from minint.ui.task_card_text import (
    TUI_PREFIX,
    button_zones,
    hit_button,
    render_button_row,
)


def _task(**kwargs) -> DownloadTask:
    base = {
        "url": "https://youtu.be/k9Xm2P80aL",
        "task_id": "k9Xm2P80aL",
        "platform": "YOUTUBE",
        "author": "Studio 4SHOP",
        "title": "도아이역",
        "resolution": "1080p60",
        "kind": "VOD",
        "state": TaskState.READY,
    }
    base.update(kwargs)
    return DownloadTask(**base)


class TestHitButton:
    def test_each_button_hit(self) -> None:
        zones = button_zones(TaskState.READY)
        for action, start, end in zones:
            assert hit_button(TaskState.READY, start) == action
            assert hit_button(TaskState.READY, end - 1) == action

    def test_gaps_miss(self) -> None:
        row = render_button_row(TaskState.READY)
        gaps = [i for i, ch in enumerate(row) if ch == " "]
        assert len(gaps) > len(TUI_PREFIX), "버튼 사이 간격이 없다"
        for i in gaps[len(TUI_PREFIX):]:
            assert hit_button(TaskState.READY, i) is None

    def test_out_of_range_miss(self) -> None:
        assert hit_button(TaskState.READY, -1) is None
        assert hit_button(TaskState.READY, 10_000) is None


def _seeded_te(task: DownloadTask):
    from PySide6.QtWidgets import QApplication

    te = GridTextEdit()
    te.resize(1600, 900)
    te.show()
    QApplication.instance().processEvents()
    console = ConciseLogConsole(te)
    seed_task_card(console, task)
    QApplication.instance().processEvents()
    return te


def _click(te: GridTextEdit, char_offset_in_l4: int, row_text: str):
    from PySide6.QtWidgets import QApplication

    block = te.document().begin()
    target = None
    while block.isValid():
        if block.text() == row_text:
            target = block
            break
        block = block.next()
    assert target is not None, "4행 블록을 찾지 못했다"
    cursor = QTextCursor(target)
    cursor.setPosition(target.position() + char_offset_in_l4)
    rect = te.cursorRect(cursor)
    pos = rect.center()
    ev = QMouseEvent(
        QEvent.Type.MouseButtonPress,
        QPointF(pos),
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    te.mousePressEvent(ev)
    QApplication.instance().processEvents()
    return ev


def _fake_win(te: GridTextEdit, task: DownloadTask, calls: list):
    from minint.ui.main_window import MainWindow

    tm = SimpleNamespace(get_task=lambda tid: task if tid == task.task_id else None)
    fake = SimpleNamespace(
        te_concise=te,
        task_manager=tm,
        _on_card_action_requested=lambda a, tid: calls.append((a, tid)),
    )
    te.task_click_handler = lambda pos: MainWindow._on_task_card_click(fake, pos)
    return fake


def _seeded_batch_te(tm, batch, members):
    from minint.ui.log_console import ConciseLogConsole
    from minint.ui.task_card_console import seed_batch_card

    te = GridTextEdit()
    te.resize(1600, 900)
    te.show()
    from PySide6.QtWidgets import QApplication

    QApplication.instance().processEvents()
    console = ConciseLogConsole(te)
    seed_batch_card(console, batch, members)
    QApplication.instance().processEvents()
    return te, console


def _close_te(te: GridTextEdit) -> None:
    """offscreen 위젯 확정 파괴 — 레이아웃 댕글링 teardown crash 방지.

    show()한 GridTextEdit는 TuiTextDocumentLayout이 실제 레이아웃을
    수행하므로, 인터프리터 종료에 맡기면 C++ 파괴 순서가 어긋나
    힙 깨짐(0xC0000374)으로 스위트 전체가 exit 1이 된다.
    문서를 가진 쪽(te)을 먼저 동기 파괴하고 펌프한다.
    """
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    try:
        te.hide()
        te.deleteLater()
    except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
        pass
    try:
        if app is not None:
            app.processEvents()
            app.processEvents()
    except Exception:  # noqa: BLE001, S110 — 펌프 실패 무시
        pass


class TestClickChain:
    def test_url_button_dispatches_copy(self, qapp) -> None:
        task = _task()
        te = _seeded_te(task)
        try:
            calls: list = []
            _fake_win(te, task, calls)
            row = render_button_row(task.state)
            _click(te, row.index("[url]") + 1, row)
            assert calls == [("copy", task.task_id)]
        finally:
            _close_te(te)

    def test_gap_click_dispatches_nothing(self, qapp) -> None:
        task = _task()
        te = _seeded_te(task)
        try:
            calls: list = []
            _fake_win(te, task, calls)
            row = render_button_row(task.state)
            _click(te, row.index("] [") + 1, row)
            assert calls == []
        finally:
            _close_te(te)

    def test_noop_click_swallowed(self, qapp) -> None:
        # READY의 [R]은 무반응 — 배송 없이 소비된다
        task = _task(state=TaskState.READY)
        te = _seeded_te(task)
        try:
            calls: list = []
            fake = _fake_win(te, task, calls)
            row = render_button_row(task.state)
            from minint.ui.main_window import MainWindow

            block = te.document().begin()
            while block.isValid() and block.text() != row:
                block = block.next()
            cursor = QTextCursor(block)
            cursor.setPosition(block.position() + row.index("[R]") + 1)
            consumed = MainWindow._on_task_card_click(
                fake, te.cursorRect(cursor).center()
            )
            assert consumed is True
            assert calls == []
        finally:
            _close_te(te)


class TestBatchClickChain:
    def _batch_fixture(self, tm):
        from minint.core.task_model import DownloadTask, TaskState

        tasks = [
            DownloadTask(
                url=f"https://youtu.be/bclick_{i}",
                task_id=f"bc{i}",
                title=f"멤버{i}",
                state=TaskState.DOWNLOADING,
            )
            for i in range(2)
        ]
        for t in tasks:
            tm.add_task(t, auto_start=False)
        bid = tm.create_batch([t.task_id for t in tasks], title="묶음")
        return tm.get_batch(bid), tasks

    def test_sel_button_dispatches_select(self, qapp) -> None:
        from types import SimpleNamespace

        from minint.control.task_manager import TaskManager
        from minint.core.task_model import TaskState
        from minint.ui.main_window import MainWindow
        from minint.ui.task_card_text import render_batch_button_row

        tm = TaskManager(max_concurrent=1)
        batch, members = self._batch_fixture(tm)
        te, _console = _seeded_batch_te(tm, batch, members)
        try:
            calls: list = []
            fake = SimpleNamespace(
                te_concise=te,
                task_manager=tm,
                _on_batch_action=lambda a, bid: calls.append((a, bid)),
            )
            te.task_click_handler = lambda pos: MainWindow._on_task_card_click(
                fake, pos
            )
            row = render_batch_button_row(TaskState.DOWNLOADING)
            _click(te, row.index("[sel]") + 1, row)
            assert calls == [("select", batch.batch_id)]
        finally:
            _close_te(te)

    def test_batch_gap_click_dispatches_nothing(self, qapp) -> None:
        from types import SimpleNamespace

        from minint.control.task_manager import TaskManager
        from minint.core.task_model import TaskState
        from minint.ui.main_window import MainWindow
        from minint.ui.task_card_text import render_batch_button_row

        tm = TaskManager(max_concurrent=1)
        batch, members = self._batch_fixture(tm)
        te, _console = _seeded_batch_te(tm, batch, members)
        try:
            calls: list = []
            fake = SimpleNamespace(
                te_concise=te,
                task_manager=tm,
                _on_batch_action=lambda a, bid: calls.append((a, bid)),
            )
            te.task_click_handler = lambda pos: MainWindow._on_task_card_click(
                fake, pos
            )
            row = render_batch_button_row(TaskState.DOWNLOADING)
            _click(te, row.index("] [") + 1, row)
            assert calls == []
        finally:
            _close_te(te)


def _hover(te: GridTextEdit, char_offset_in_l4: int, row_text: str):
    from PySide6.QtWidgets import QApplication

    block = te.document().begin()
    target = None
    while block.isValid():
        if block.text() == row_text:
            target = block
            break
        block = block.next()
    assert target is not None, "4행 블록을 찾지 못했다"
    cursor = QTextCursor(target)
    cursor.setPosition(target.position() + char_offset_in_l4)
    rect = te.cursorRect(cursor)
    pos = rect.center()
    ev = QMouseEvent(
        QEvent.Type.MouseMove,
        QPointF(pos),
        Qt.MouseButton.NoButton,
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
    )
    te.mouseMoveEvent(ev)
    QApplication.instance().processEvents()
    return ev


def _fake_hover_win(te: GridTextEdit, task: DownloadTask, console: ConciseLogConsole):
    from minint.ui.main_window import MainWindow

    tm = SimpleNamespace(get_task=lambda tid: task if tid == task.task_id else None)
    fake = SimpleNamespace(
        te_concise=te,
        task_manager=tm,
        console=console,
    )
    fake._clear_task_hover = lambda: MainWindow._clear_task_hover(fake)
    te.task_hover_handler = lambda pos: MainWindow._on_task_hover(fake, pos)
    return fake


def _seeded_hover_te(task: DownloadTask, qapp):
    from PySide6.QtWidgets import QApplication

    te = GridTextEdit()
    te.resize(1600, 900)
    te.show()
    QApplication.instance().processEvents()
    console = ConciseLogConsole(te)
    seed_task_card(console, task)
    QApplication.instance().processEvents()
    return te, console


class TestHoverChain:
    def test_fmt_hover_shows_tooltip_and_highlight(self, qapp) -> None:
        from PySide6.QtWidgets import QToolTip

        task = _task()
        te, console = _seeded_hover_te(task, qapp)
        try:
            _fake_hover_win(te, task, console)
            row = render_button_row(task.state)
            _hover(te, row.index("[fmt]") + 1, row)
            assert QToolTip.text() == "Choose format"
            l4 = next(
                e for e in console._buffer
                if e.get("component_id") == f"card_{task.task_id}#l4"
            )
            assert ("[fmt]", "pick_sel") in l4["spans"]
        finally:
            from PySide6.QtWidgets import QToolTip as _QTT

            _QTT.hideText()
            _close_te(te)

    def test_gap_hover_clears(self, qapp) -> None:
        from PySide6.QtWidgets import QToolTip

        task = _task()
        te, console = _seeded_hover_te(task, qapp)
        try:
            fake = _fake_hover_win(te, task, console)
            row = render_button_row(task.state)
            _hover(te, row.index("[fmt]") + 1, row)
            assert QToolTip.text() == "Choose format"
            assert fake._hover_key is not None
            _hover(te, row.index("] [") + 1, row)
            assert fake._hover_key is None
            l4 = next(
                e for e in console._buffer
                if e.get("component_id") == f"card_{task.task_id}#l4"
            )
            assert ("[fmt]", "info") in l4["spans"]
            assert all(role != "pick_sel" for _, role in l4["spans"])
        finally:
            from PySide6.QtWidgets import QToolTip as _QTT

            _QTT.hideText()
            _close_te(te)


class TestListClickChain:
    def test_sel_button_dispatches_select(self, qapp) -> None:
        from minint.ui.task_card_text import render_list_button_row

        task = _task(kind="playlist", state=TaskState.READY)
        task.title = "PL"
        te = _seeded_te(task)
        try:
            calls: list = []
            _fake_win(te, task, calls)
            row = render_list_button_row(task.state)
            _click(te, row.index("[sel]") + 1, row)
            assert calls == [("select", task.task_id)]
        finally:
            _close_te(te)

    def test_sel_hover_tooltip(self, qapp) -> None:
        from PySide6.QtWidgets import QToolTip

        from minint.ui.task_card_text import render_list_button_row

        task = _task(kind="playlist", state=TaskState.READY)
        task.title = "PL"
        te, console = _seeded_hover_te(task, qapp)
        try:
            _fake_hover_win(te, task, console)
            row = render_list_button_row(task.state)
            _hover(te, row.index("[sel]") + 1, row)
            assert QToolTip.text() == "Select entries"
        finally:
            from PySide6.QtWidgets import QToolTip as _QTT

            _QTT.hideText()
            _close_te(te)
