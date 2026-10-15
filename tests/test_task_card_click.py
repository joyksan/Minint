### test_task_card_click.py - 카드 4행 버튼 클릭 배선 단위 테스트
"""Slice 3: 4행 S-4 버튼 클릭 → (task_id, action) 판정·배송.

- `hit_button()`: 문자 오프셋 → 액션 순수 판정.
- 실제 `mousePressEvent` 체인: 카드 시드 → C 명중 클릭 → copy 배송,
  구분자 클릭 무반응, 무반응 액션 조용히 삼킴.
"""
from __future__ import annotations

from types import SimpleNamespace

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent

from minint.core.task_model import DownloadTask, TaskState
from minint.ui.log_console import ConciseLogConsole
from minint.ui.log_row_view import ROW_ROLE
from minint.ui.row_interact import char_width_of
from minint.ui.task_card_console import seed_task_card
from minint.ui.task_card_text import (
    TUI_PREFIX,
    button_zones,
    hit_button,
    render_task_card,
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
        row = render_task_card(_task(state=TaskState.READY))[3]
        gaps = [i for i, ch in enumerate(row) if ch == " "]
        assert len(gaps) > len(TUI_PREFIX), "버튼 사이 간격이 없다"
        for i in gaps[len(TUI_PREFIX):]:
            assert hit_button(TaskState.READY, i) is None

    def test_out_of_range_miss(self) -> None:
        assert hit_button(TaskState.READY, -1) is None
        assert hit_button(TaskState.READY, 10_000) is None


def _seeded_view(task: DownloadTask):
    from PySide6.QtWidgets import QApplication

    console = ConciseLogConsole()
    view = console.view
    view.resize(1600, 900)
    view.show()
    QApplication.instance().processEvents()
    seed_task_card(console, task)
    QApplication.instance().processEvents()
    return view, console


def _model(view):
    return view.model()


def _row_index(view, row_text: str) -> int:
    m = _model(view)
    for i in range(m.rowCount()):
        r = m.data(m.index(i, 0), ROW_ROLE)
        if r.text == row_text:
            return i
    raise AssertionError("버튼 행을 찾지 못했다")


def _pos_in_zone(view, row_text: str, start: int, end: int):
    """zone 안으로 떨어지는 viewport 좌표 — 직접 컬럼 매핑."""
    from PySide6.QtCore import QPoint

    i = _row_index(view, row_text)
    rect = view.visualRect(_model(view).index(i, 0))
    cw = char_width_of(view.font())
    x = int(rect.x() + (start + 0.5) * cw)
    return QPoint(x, rect.center().y())


def _pos_outside_zones(view, row_text: str, zones) -> object:
    """어느 zone에도 안 떨어지는 좌표 — 구분자 후보 순회."""
    from PySide6.QtCore import QPoint

    covered = [(s, e) for _, s, e in zones]
    i = _row_index(view, row_text)
    rect = view.visualRect(_model(view).index(i, 0))
    cw = char_width_of(view.font())
    for off, ch in enumerate(row_text):
        if ch != "|":
            continue
        for cand in (off, off + 1, off - 1):
            if not any(s <= cand < e for s, e in covered):
                return QPoint(int(rect.x() + (cand + 0.5) * cw), rect.center().y())
    raise AssertionError("zone 밖 좌표를 찾지 못했다")


def _click_at(view, pos) -> object:
    from PySide6.QtWidgets import QApplication

    ev = QMouseEvent(
        QEvent.Type.MouseButtonPress,
        QPointF(pos),
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    view.mousePressEvent(ev)
    QApplication.instance().processEvents()
    return ev


def _click(view, char_offset_in_l4: int, row_text: str):
    return _click_at(view, _pos_in_zone(
        view, row_text, char_offset_in_l4, char_offset_in_l4 + 1))


def _fake_win(view, console, task: DownloadTask, calls: list):
    from minint.ui.main_window import MainWindow

    tm = SimpleNamespace(get_task=lambda tid: task if tid == task.task_id else None)
    fake = SimpleNamespace(
        console=console,
        task_manager=tm,
        _on_card_action_requested=lambda a, tid: calls.append((a, tid)),
    )
    view.task_click_handler = lambda pos: MainWindow._on_task_card_click(fake, pos)
    return fake


def _seeded_batch_view(tm, batch, members):
    from minint.ui.task_card_console import seed_batch_card

    console = ConciseLogConsole()
    view = console.view
    view.resize(1600, 900)
    view.show()
    from PySide6.QtWidgets import QApplication

    QApplication.instance().processEvents()
    seed_batch_card(console, batch, members)
    QApplication.instance().processEvents()
    return view, console


def _close_view(view) -> None:
    """offscreen 위젯 확정 파괴."""
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    try:
        view.hide()
        view.deleteLater()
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
        view, console = _seeded_view(task)
        try:
            calls: list = []
            _fake_win(view, console, task, calls)
            row = render_task_card(task)[3]
            off = next(s for a, s, _e in button_zones(task.state) if a == "copy")
            _click(view, off, row)
            assert calls == [("copy", task.task_id)]
        finally:
            _close_view(view)

    def test_gap_click_dispatches_nothing(self, qapp) -> None:
        task = _task()
        view, console = _seeded_view(task)
        try:
            calls: list = []
            _fake_win(view, console, task, calls)
            from minint.ui.task_card_text import button_zones as _bz
            row = render_task_card(task)[3]
            _click_at(view, _pos_outside_zones(view, row, _bz(task.state)))
            assert calls == []
        finally:
            _close_view(view)

    def test_noop_click_swallowed(self, qapp) -> None:
        # DOWNLOADING의 O(options)는 무반응 — 배송 없이 소비된다.
        # (R존 79는 offscreen 반올림 사각이라 체인 대신 도달 가능 존으로 검증.
        #  정밀 판정은 TestHitButton이 환경 독립으로 커버한다.)
        task = _task(state=TaskState.DOWNLOADING)
        view, console = _seeded_view(task)
        try:
            calls: list = []
            fake = _fake_win(view, console, task, calls)
            row = render_task_card(task)[3]
            from minint.ui.main_window import MainWindow
            from minint.ui.task_card_text import button_zones as _bz
            _zones = _bz(task.state)
            _off = next(s for a, s, _e in _zones if a == "options")
            _pos = _pos_in_zone(view, row, _off, _off + 1)
            consumed = MainWindow._on_task_card_click(fake, _pos)
            assert consumed is True
            assert calls == []
        finally:
            _close_view(view)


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
        from minint.ui.task_card_batch import render_batch_card

        tm = TaskManager(max_concurrent=1)
        batch, members = self._batch_fixture(tm)
        view, _console = _seeded_batch_view(tm, batch, members)
        try:
            calls: list = []
            fake = SimpleNamespace(
                task_manager=tm, console=_console,
                _on_batch_action=lambda a, bid: calls.append((a, bid)),
            )
            view.task_click_handler = lambda pos: MainWindow._on_task_card_click(
                fake, pos
            )
            _bl = render_batch_card(batch, members)
            row = _bl[3]
            from minint.ui.task_card_batch import batch_button_zones as _bbz
            _off = next(s for a, s, _e in _bbz(TaskState.DOWNLOADING) if a == "select")
            _click(view, _off, row)
            assert calls == [("select", batch.batch_id)]
        finally:
            _close_view(view)

    def test_batch_gap_click_dispatches_nothing(self, qapp) -> None:
        from types import SimpleNamespace

        from minint.control.task_manager import TaskManager
        from minint.core.task_model import TaskState
        from minint.ui.main_window import MainWindow
        from minint.ui.task_card_batch import render_batch_card

        tm = TaskManager(max_concurrent=1)
        batch, members = self._batch_fixture(tm)
        view, _console = _seeded_batch_view(tm, batch, members)
        try:
            calls: list = []
            fake = SimpleNamespace(
                task_manager=tm, console=_console,
                _on_batch_action=lambda a, bid: calls.append((a, bid)),
            )
            view.task_click_handler = lambda pos: MainWindow._on_task_card_click(
                fake, pos
            )
            from minint.ui.task_card_batch import batch_button_zones as _bbz
            row = render_batch_card(batch, members)[3]
            _click_at(view, _pos_outside_zones(view, row, _bbz(TaskState.DOWNLOADING)))
            assert calls == []
        finally:
            _close_view(view)


def _hover_at(view, pos) -> None:
    from PySide6.QtWidgets import QApplication

    ev = QMouseEvent(
        QEvent.Type.MouseMove,
        QPointF(pos),
        Qt.MouseButton.NoButton,
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
    )
    view.mouseMoveEvent(ev)
    QApplication.instance().processEvents()


def _hover(view, char_offset_in_l4: int, row_text: str):
    return _hover_at(view, _pos_in_zone(
        view, row_text, char_offset_in_l4, char_offset_in_l4 + 1))


def _fake_hover_win(view, task: DownloadTask, console: ConciseLogConsole):
    from minint.ui.main_window import MainWindow

    tm = SimpleNamespace(get_task=lambda tid: task if tid == task.task_id else None)
    fake = SimpleNamespace(
        task_manager=tm,
        console=console,
    )
    fake._clear_task_hover = lambda: MainWindow._clear_task_hover(fake)
    view.task_hover_handler = lambda pos: MainWindow._on_task_hover(fake, pos)
    return fake


def _seeded_hover_view(task: DownloadTask, qapp):
    from PySide6.QtWidgets import QApplication

    console = ConciseLogConsole()
    view = console.view
    view.resize(1600, 900)
    view.show()
    QApplication.instance().processEvents()
    seed_task_card(console, task)
    QApplication.instance().processEvents()
    return view, console


class TestHoverChain:
    def test_o_hover_highlights_without_tooltip(self, qapp) -> None:
        # [U-4b] 툴팁 폐지 — hover는 하이라이트만 남는다.
        task = _task()
        view, console = _seeded_hover_view(task, qapp)
        try:
            _fake_hover_win(view, task, console)
            row = render_task_card(task)[3]
            from minint.ui.task_card_text import button_zones as _bz
            _zones = _bz(task.state)
            _off = next(s for a, s, _e in _zones if a == "options")
            _hover_at(view, _pos_in_zone(view, row, _off, _off + 1))
            l4 = next(
                e for e in console._buffer
                if e.get("component_id") == f"card_{task.task_id}#l4"
            )
            assert ("O", "pick_sel") in l4["spans"]
        finally:
            _close_view(view)

    def test_gap_hover_clears(self, qapp) -> None:
        task = _task()
        view, console = _seeded_hover_view(task, qapp)
        try:
            fake = _fake_hover_win(view, task, console)
            row = render_task_card(task)[3]
            from minint.ui.task_card_text import button_zones as _bz
            _zones = _bz(task.state)
            _off = next(s for a, s, _e in _zones if a == "options")
            _hover_at(view, _pos_in_zone(view, row, _off, _off + 1))
            assert fake._hover_key is not None
            from minint.ui.task_card_text import button_zones as _bzz
            _hover_at(view, _pos_outside_zones(view, row, _bzz(task.state)))
            assert fake._hover_key is None
            l4 = next(
                e for e in console._buffer
                if e.get("component_id") == f"card_{task.task_id}#l4"
            )
            assert ("O", "info") in l4["spans"]
            assert all(role != "pick_sel" for _, role in l4["spans"])
        finally:
            _close_view(view)


class TestListClickChain:
    def test_single_row_has_no_select_zone(self, qapp) -> None:
        task = _task(state=TaskState.READY)
        zones = button_zones(task.state)
        assert "select" not in [a for a, _s, _e in zones]
        row = render_task_card(task)[3]
        assert "E" not in row.split("|")
        assert "O" in row


class TestLongTitleClickHover:
    """E-5b 장제목 회귀 — L1 캡이 L3 버튼 오프셋을 움직이지 않는다."""

    TITLE_146 = ("지하 70m 승강장의 기묘한 역 도아이역 — 클램프 예산 초과용 장제목 샘플 "
                 "abcdefghijklmnopqrstuvwxyz 0123456789 가나다라마바사아자차카타파하")

    def test_long_title_keeps_l3_identical(self, qapp) -> None:
        from minint.ui.task_card_text import render_task_card as _rt

        short = _task(state=TaskState.DOWNLOADING)
        long = _task(state=TaskState.DOWNLOADING, title=self.TITLE_146)
        assert _rt(long)[2] == _rt(short)[2]
        assert _rt(long)[3] == _rt(short)[3]

    def test_long_title_click_and_hover(self, qapp) -> None:
        task = _task(state=TaskState.DOWNLOADING, title=self.TITLE_146)
        view, console = _seeded_view(task)
        try:
            calls: list = []
            _fake_win(view, console, task, calls)
            row = render_task_card(task)[3]
            off = next(s for a, s, _e in button_zones(task.state) if a == "copy")
            _click_at(view, _pos_in_zone(view, row, off, off + 1))
            assert calls == [("copy", task.task_id)]
        finally:
            _close_view(view)
        view, console = _seeded_hover_view(task, qapp)
        try:
            fake = _fake_hover_win(view, task, console)
            row = render_task_card(task)[3]
            zones = button_zones(task.state)
            off = next(s for a, s, _e in zones if a == "pause")
            _hover_at(view, _pos_in_zone(view, row, off, off + 1))
            assert fake._hover_key is not None
        finally:
            _close_view(view)
