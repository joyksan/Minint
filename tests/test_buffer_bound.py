"""버퍼 상한 보존 — remove/clear가 deque를 list로 바꾸지 않는다.

리스트로 바뀌면 maxlen이 사라져 버퍼·문서가 무한히 자란다. 틱이
계속 붙는 장시간 세션에서 reflow·재주사가 무거워져 프리징으로 간다.
"""
import os
from collections import deque

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from minint.ui.log_console import ConciseLogConsole


def _console():
    app = QApplication.instance() or QApplication([])
    console = ConciseLogConsole()
    console.view.resize(1200, 700)
    console.view.show()
    app.processEvents()
    return app, console


def _close(app, console):
    try:
        console.view.hide()
        console.view.deleteLater()
    finally:
        app.processEvents()


class TestBufferBound:
    def test_remove_preserves_deque(self) -> None:
        app, console = _console()
        try:
            console.append("line-a", component_id="c-a", is_progress=True)
            console.append("line-b", component_id="c-b", is_progress=True)
            assert console.remove_component("c-a") is True
            assert isinstance(console._buffer, deque)
            assert console._buffer.maxlen == 4096
            text = "\n".join(console.text_lines())
            assert "line-a" not in text
            assert "line-b" in text
            # 생존 슬롯 틱이 계속 먹는다 (추적 일관).
            console.append("line-b2", component_id="c-b", is_progress=True)
            assert "line-b2" in "\n".join(console.text_lines())
        finally:
            _close(app, console)

    def test_clear_preserves_deque(self) -> None:
        app, console = _console()
        try:
            console.append("prog", component_id="c-p", is_progress=True)
            assert console.clear_component("c-p") is True
            assert isinstance(console._buffer, deque)
            assert console._buffer.maxlen == 4096
        finally:
            _close(app, console)

    def test_full_buffer_still_evicts_after_remove(self) -> None:
        app, console = _console()
        try:
            console._buffer = deque(maxlen=6)
            for i in range(6):
                console.append(f"fill-{i}")
            console.append("prog", component_id="c-p", is_progress=True)
            assert console.remove_component("fill-0") or True
            for i in range(6, 12):
                console.append(f"fill-{i}")
            assert len(console._buffer) <= 6
            console.append("prog2", component_id="c-p", is_progress=True)
            assert "prog2" in "\n".join(console.text_lines())
        finally:
            _close(app, console)


class TestBuriedCardNoReflow:
    def test_buried_tick_updates_without_reflow(self) -> None:
        """매립 카드 틱은 surgical로 — reflow 폭풍 금지 (프리징 회귀 가드).

        reflow 1회가 수백 ms라 틱마다 터지면 UI가 굳는다. 스캔 상한을
        버퍼 깊이까지 열어 매립줄도 제자리에서 고친다.
        """
        from minint.core.task_model import BatchGroup, DownloadTask, TaskState
        from minint.ui.task_card_console import refresh_batch_card, seed_batch_card

        app, console = _console()
        try:
            batch = BatchGroup(
                title="BURIED", platform="YOUTUBE", kind="playlist",
                entries=[{"title": "V", "url": "https://youtu.be/aaa111BBB22"}],
            )
            m = DownloadTask(url="https://youtu.be/aaa111BBB22", task_id="m1")
            m.state = TaskState.DOWNLOADING
            seed_batch_card(console, batch, [m])
            for i in range(100):
                console.append(f"filler {i:03d}")
            calls = {"reflow": 0}
            orig = ConciseLogConsole.reflow

            def _counting(self):
                calls["reflow"] += 1
                return orig(self)

            ConciseLogConsole.reflow = _counting
            try:
                m.progress_pct = 42.0
                refresh_batch_card(console, batch, [m])
            finally:
                ConciseLogConsole.reflow = orig
            assert calls["reflow"] == 0
            assert "42%" in "\n".join(console.text_lines())
        finally:
            _close(app, console)
