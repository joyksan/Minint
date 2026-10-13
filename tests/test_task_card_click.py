### test_task_card_click.py - 카드 4행 버튼 클릭 배선 단위 테스트
"""Slice 3: 4행 S-4 버튼 클릭 → (task_id, action) 판정·배송.

- `hit_button()`: 문자 오프셋 → 액션 순수 판정.
- 실제 `mousePressEvent` 체인: 카드 시드 → C 명중 클릭 → copy 배송,
  구분자 클릭 무반응, 무반응 액션 조용히 삼킴.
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
        row = render_task_card(_task(state=TaskState.READY))[2]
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


def _block_for(te: GridTextEdit, row_text: str):
    block = te.document().begin()
    while block.isValid():
        if block.text() == row_text:
            return block
        block = block.next()
    raise AssertionError("버튼 행 블록을 찾지 못했다")


def _pos_in_zone(te: GridTextEdit, row_text: str, start: int, end: int):
    """zone 안으로 떨어지는 viewport 좌표 — offscreen 폰트 반올림_ENV_ 적응형.

    offscreen 대체 폰트는 cursorRect 왕복이 ±1 흔들린다(실측). 후보 오프셋을
    순서대로 쏴서 zone 안에 떨어지는 좌표를 쓴다. 실렌더링에선 start가 먹는다.
    """

    target = _block_for(te, row_text)
    for off in (start, start + 1, end - 1):
        cursor = QTextCursor(target)
        cursor.setPosition(target.position() + off)
        rect = te.cursorRect(cursor)
        back = te.cursorForPosition(rect.center())
        if back.block() == target and start <= back.positionInBlock() < end:
            return rect.center()
    raise AssertionError(f"zone [{start}, {end}) 도달 불가: {row_text[start:end]!r}")


def _pos_outside_zones(te: GridTextEdit, row_text: str, zones) -> object:
    """어느 zone에도 안 떨어지는 좌표 — 구분자 후보 순회."""

    target = _block_for(te, row_text)
    covered = [(s, e) for _, s, e in zones]
    for off, ch in enumerate(row_text):
        if ch != "|":
            continue
        for cand in (off, off + 1, off - 1):
            cursor = QTextCursor(target)
            cursor.setPosition(target.position() + cand)
            rect = te.cursorRect(cursor)
            back = te.cursorForPosition(rect.center())
            if back.block() == target and not any(
                s <= back.positionInBlock() < e for s, e in covered
            ):
                return rect.center()
    raise AssertionError("zone 밖 좌표를 찾지 못했다")


def _click_at(te: GridTextEdit, pos) -> object:
    from PySide6.QtWidgets import QApplication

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


def _click(te: GridTextEdit, char_offset_in_l4: int, row_text: str):
    return _click_at(te, _pos_in_zone(
        te, row_text, char_offset_in_l4, char_offset_in_l4 + 1))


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
            row = render_task_card(task)[2]
            off = next(s for a, s, _e in button_zones(task.state) if a == "copy")
            _click(te, off, row)
            assert calls == [("copy", task.task_id)]
        finally:
            _close_te(te)

    def test_gap_click_dispatches_nothing(self, qapp) -> None:
        task = _task()
        te = _seeded_te(task)
        try:
            calls: list = []
            _fake_win(te, task, calls)
            from minint.ui.task_card_text import button_zones as _bz
            row = render_task_card(task)[2]
            _click_at(te, _pos_outside_zones(te, row, _bz(task.state)))
            assert calls == []
        finally:
            _close_te(te)

    def test_noop_click_swallowed(self, qapp) -> None:
        # DOWNLOADING의 O(options)는 무반응 — 배송 없이 소비된다.
        # (R존 79는 offscreen 반올림 사각이라 체인 대신 도달 가능 존으로 검증.
        #  정밀 판정은 TestHitButton이 환경 독립으로 커버한다.)
        task = _task(state=TaskState.DOWNLOADING)
        te = _seeded_te(task)
        try:
            calls: list = []
            fake = _fake_win(te, task, calls)
            row = render_task_card(task)[2]
            from minint.ui.main_window import MainWindow
            from minint.ui.task_card_text import button_zones as _bz
            _zones = _bz(task.state)
            _off = next(s for a, s, _e in _zones if a == "options")
            _pos = _pos_in_zone(te, row, _off, _off + 1)
            consumed = MainWindow._on_task_card_click(fake, _pos)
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
        from minint.ui.task_card_batch import render_batch_card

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
            _bl = render_batch_card(batch, members)
            row = _bl[2]
            from minint.ui.task_card_batch import batch_button_zones as _bbz
            _off = next(s for a, s, _e in _bbz(TaskState.DOWNLOADING) if a == "select")
            _click(te, _off, row)
            assert calls == [("select", batch.batch_id)]
        finally:
            _close_te(te)

    def test_batch_gap_click_dispatches_nothing(self, qapp) -> None:
        from types import SimpleNamespace

        from minint.control.task_manager import TaskManager
        from minint.core.task_model import TaskState
        from minint.ui.main_window import MainWindow
        from minint.ui.task_card_batch import render_batch_card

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
            from minint.ui.task_card_batch import batch_button_zones as _bbz
            row = render_batch_card(batch, members)[2]
            _click_at(te, _pos_outside_zones(te, row, _bbz(TaskState.DOWNLOADING)))
            assert calls == []
        finally:
            _close_te(te)


def _hover_at(te: GridTextEdit, pos) -> None:
    from PySide6.QtWidgets import QApplication

    ev = QMouseEvent(
        QEvent.Type.MouseMove,
        QPointF(pos),
        Qt.MouseButton.NoButton,
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
    )
    te.mouseMoveEvent(ev)
    QApplication.instance().processEvents()


def _hover(te: GridTextEdit, char_offset_in_l4: int, row_text: str):
    return _hover_at(te, _pos_in_zone(
        te, row_text, char_offset_in_l4, char_offset_in_l4 + 1))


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
    def test_o_hover_highlights_without_tooltip(self, qapp) -> None:
        # [U-4b] 툴팁 폐지 — hover는 하이라이트만 남는다.
        task = _task()
        te, console = _seeded_hover_te(task, qapp)
        try:
            _fake_hover_win(te, task, console)
            row = render_task_card(task)[2]
            from minint.ui.task_card_text import button_zones as _bz
            _zones = _bz(task.state)
            _off = next(s for a, s, _e in _zones if a == "options")
            _hover_at(te, _pos_in_zone(te, row, _off, _off + 1))
            l4 = next(
                e for e in console._buffer
                if e.get("component_id") == f"card_{task.task_id}#l3"
            )
            assert ("O", "pick_sel") in l4["spans"]
        finally:
            _close_te(te)

    def test_gap_hover_clears(self, qapp) -> None:
        task = _task()
        te, console = _seeded_hover_te(task, qapp)
        try:
            fake = _fake_hover_win(te, task, console)
            row = render_task_card(task)[2]
            from minint.ui.task_card_text import button_zones as _bz
            _zones = _bz(task.state)
            _off = next(s for a, s, _e in _zones if a == "options")
            _hover_at(te, _pos_in_zone(te, row, _off, _off + 1))
            assert fake._hover_key is not None
            from minint.ui.task_card_text import button_zones as _bzz
            _hover_at(te, _pos_outside_zones(te, row, _bzz(task.state)))
            assert fake._hover_key is None
            l4 = next(
                e for e in console._buffer
                if e.get("component_id") == f"card_{task.task_id}#l3"
            )
            assert ("O", "info") in l4["spans"]
            assert all(role != "pick_sel" for _, role in l4["spans"])
        finally:
            _close_te(te)


class TestListClickChain:
    def test_single_row_has_no_select_zone(self, qapp) -> None:
        task = _task(state=TaskState.READY)
        zones = button_zones(task.state)
        assert "select" not in [a for a, _s, _e in zones]
        row = render_task_card(task)[2]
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
        assert len(_rt(long)[2]) == 100

    def test_long_title_click_and_hover(self, qapp) -> None:
        task = _task(state=TaskState.DOWNLOADING, title=self.TITLE_146)
        te = _seeded_te(task)
        try:
            calls: list = []
            _fake_win(te, task, calls)
            row = render_task_card(task)[2]
            off = next(s for a, s, _e in button_zones(task.state) if a == "copy")
            _click_at(te, _pos_in_zone(te, row, off, off + 1))
            assert calls == [("copy", task.task_id)]
        finally:
            _close_te(te)
        te, console = _seeded_hover_te(task, qapp)
        try:
            fake = _fake_hover_win(te, task, console)
            row = render_task_card(task)[2]
            zones = button_zones(task.state)
            off = next(s for a, s, _e in zones if a == "pause")
            _hover_at(te, _pos_in_zone(te, row, off, off + 1))
            assert fake._hover_key is not None
        finally:
            _close_te(te)
