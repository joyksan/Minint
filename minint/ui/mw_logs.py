"""로그 표면 — TUI 미러·F12 창·카드별 로그 창.

    [분할 근거] main_window.py 2,324줄 → 1,000줄 미만. 순수 이동이며
    동작 변경은 없다. MainWindow가 이 믹신을 상속해 메서드 해석 순서만
    바뀐다 — 호출부는 여전히 `win.<method>()`다.
"""
from __future__ import annotations

from PySide6.QtCore import (
    QObject,
    Signal,
)

from minint.foundation.diagnostics import log_emitter_service as log_emitter
from minint.foundation.diagnostics import (
    raw_log_handler as raw_log,
)
from minint.foundation.diagnostics.log_event import LogEvent
from minint.infra.os_platform import reveal_in_file_manager as _open_windows_explorer
from minint.ui.dialogs import (
    VerboseLogWindow,
)

try:
    import winsound
except ImportError:
    winsound = None



class MainWindowLogsMixin:
    def _on_log_clicked(self, target_path) -> None:
        """완료줄 클릭 → 파일 노출, 삭제됐으면 폴더로 폴백 (B2-배선)."""
        import os

        if not target_path:
            return
        _open_windows_explorer(target_path if os.path.exists(target_path) else self.cfg["download_path"])

    def _render_concise(self, event, is_status=False, is_error=False):
        """concise 렌더 — RenderService 위임 껍데기 (Qt 슬롯 유지)."""
        return self._render_service.render_concise(event, is_status, is_error)

    def _mirror_event_full(self, event, is_status=False):
        from minint.ui import log_mirror as _lm

        return _lm.mirror_event_full(self, event, is_status)

    def _mirror_full_log(self, line, is_status=False, component_id: str | None = None):
        from minint.ui import log_mirror as _lm

        return _lm.mirror_full_log(self, line, is_status, component_id)

    def append_concise_log(self, msg, is_status=False, is_error=False, fg_color=None):
        if isinstance(msg, LogEvent):
            msg.is_status = is_status
            msg.is_error = is_error
            raw_log.raw("ui", msg, to_tui=True)
        else:
            raw_log.raw("ui", msg, is_status=is_status, is_error=is_error, to_tui=True)

    def _on_task_event(self, task_id, event):
        """카드별 상세 로그 적재 + 열려 있는 카드 창 라이브 갱신."""
        from minint.ui import log_mirror as _lm

        try:
            line = _lm.stamp_lines(_lm.build_full_line(event))
        except Exception:  # noqa: BLE001 — 조판 실패가 적재를 막지 않음
            return
        self.task_logs.record(task_id, line)
        opened = getattr(self, "_task_log_win", None)
        if opened is not None and opened[0] == task_id:
            try:
                opened[1].append(line)
            except (AttributeError, RuntimeError):
                self._task_log_win = None

    def forget_card_log(self, key: str) -> None:
        """카드가 사라지면 그 로그도 사라진다 — 메모리 수명 = 카드 수명."""
        try:
            self.task_logs.forget(key)
        except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
            pass
        opened = getattr(self, "_task_log_win", None)
        if opened is not None and opened[0] == key:
            self._close_task_log()

    def _close_task_log(self):
        opened = getattr(self, "_task_log_win", None)
        if opened is not None:
            try:
                opened[1].close()
            except RuntimeError:
                pass
            self._task_log_win = None

    def open_task_log(self, task_id: str, title: str = "") -> None:
        """카드 log — 그 태스크의 상세만. F12와 같은 창을 재사용한다."""
        if not task_id:
            return
        self._close_task_log()
        win = VerboseLogWindow(self, title=f"Task Log — {title or task_id}")
        lines = self.task_logs.lines(task_id)
        win.set_content("\n".join(lines) if lines else "(no log yet)")
        self._task_log_win = (task_id, win)
        win.show()
        win.raise_()
        win.activateWindow()

    def open_batch_log(self, batch_id: str, title: str = "",
                       member_ids: list | None = None) -> None:
        """배치 log — 배치 이벤트 + 멤버 로그를 순서대로 이어 붙인다.

        배치 자체 이벤트만 보여주면 yt-dlp 원문이 전부 사라져 빈 창이 된다.
        """
        if not batch_id:
            return
        key = f"batch:{batch_id}"
        blocks: list[str] = []
        head = self.task_logs.lines(key)
        if head:
            blocks.append("─── analysis ───")
            blocks.extend(head)
        tasks = self.task_manager.list_tasks() if hasattr(self, "task_manager") else []
        order = list(member_ids or [])
        if order:
            by_id = {t.task_id: t for t in tasks}
            ordered = [by_id[i] for i in order if i in by_id]
        else:
            ordered = [t for t in tasks if getattr(t, "batch_id", "") == batch_id]
        for idx, task in enumerate(ordered, 1):
            lines = self.task_logs.lines(task.task_id)
            if not lines:
                continue
            blocks.append(f"─── [{idx}/{len(ordered)}] {task.title or task.task_id} ───")
            blocks.extend(lines)
        if not blocks:
            blocks.append("(no log yet)")
        self._close_task_log()
        win = VerboseLogWindow(self, title=f"Batch Log — {title or batch_id}")
        win.set_content("\n".join(blocks))
        self._task_log_win = (key, win)
        win.show()
        win.raise_()
        win.activateWindow()

    def toggle_verbose_log(self):
        """F12 상세 로그 창 토글 — 정돈된 버퍼만 표시."""
        if getattr(self, "verbose_win", None) is not None and self.verbose_win.isVisible():
            self.verbose_win.close()
            return
        if self.verbose_win is None:
            self.verbose_win = VerboseLogWindow(self)
            content = "\n".join(self._full_log_buf)
            if not content.strip():
                content = log_emitter.emit_event("SYS", "OK", "LOG", "empty buffer")
            self.verbose_win.set_content(content)
            self._full_log_win_n = len(self._full_log_buf)
        else:
            pending = list(self._full_log_buf)[self._full_log_win_n:]
            for line in pending:
                # [F12 append-only] 버퍼가 진실 — 재생도 추가만 한다.
                self.verbose_win.append(line)
            self._full_log_win_n = len(self._full_log_buf)
        self.verbose_win.show()
        self.verbose_win.raise_()
        self.verbose_win.activateWindow()

    def add_concise_task_separator(self):
        """새 작업 큐가 시작될 때 개행 1줄을 삽입한다 (구 명칭 유지).

        [v3.13.0 BUG-25 · 단일 신호 계약] 호출자는 **`run_analysis()` 한 곳뿐**이다.
        [용어] 실제 메커니즘은 `QTextCursor.insertBlock()` 1회 = 개행 한 줄이다.
        이전 "빈 줄(여백)" 표현은 상시 tail padding(TAIL_PADDING_BLOCKS = 2)과
        혼동되므로 v3.12.7에서 "개행"으로 정정했다.

        [폐기된 호출 계약 — v3.12.7]
        다음도 1회 호출 대상이라고 적혀 있었으나 **전부 폐기**했다:
          - 다운로드 배치 종료 (on_download_finished)
          - 분석 오류로 종료 (on_analyze_error)
          - 분석 성공으로 종료 (on_analyze_success)
        [이유] 종료 지점에서 넣으면 '아직 살아있는 analyzing을 덮어쓰지 않도록'
        판정이 필요했다. separator는 **동기**인데 결과 3줄은 raw_log → 데몬
        디스패처 → QueuedConnection으로 **비동기** 도착한다. 게다가 그 판정이
        **ANAL 결과 줄 수**에 의존했다 — 실측(2026-09-28):
            [nbuna Playlists (9)]     ← 개행 없음
            [nbuna Releases (43)]       ← 재생목록은 2줄이라 막혔다
            [M과함께] + AVAIL [shorts]  ← 3줄이라 우연히 통과했다
        개행을 **분석 기동**으로 옮기면 판정 자체가 사라진다.
        [사용자 확정] "중요한 건 사용자 url 입력이 아니라, url 분석의 실제 가동을
        플래그화하는 거임. 개행 여부 판단은 로그가 몇 줄이냐? 뭐로 시작하냐?
        가 아니라 로직에서 내보내는 신호 그 자체로 가는 게 맞음."

        [멱등성] 직전 버퍼 항목이 이미 구분자면 중복 추가하지 않는다.
                이 판정은 로그 내용이 아니라 **버퍼 구조**에서 나온다.
        """
        if hasattr(self, "console") and hasattr(self.console, "add_task_separator"):
            self.console.add_task_separator()


class _GuiLogBridge(QObject):
    """순수 raw_log 백그라운드 스레드 이벤트를 Qt GUI 루프로 안전하게 흡수하는 브리지.

    raw_log의 데몬 dispatcher 스레드는 본 브리지의 Signal.emit만 호출하고,
    슬롯은 QueuedConnection으로 메인 스레드 이벤트 루프에서 실행된다 —
    배경 스레드의 QTextEdit 직접 접근(세그폴트/레이스 원인)을 차단한다.
    raw_log는 표준 라이브러리 기반 순수성을 유지하고, 스레드 경계 책임은
    GUI를 점유한 수신층(main.py)이 진다.
    """

    tui_signal = Signal(object, bool, bool)   # (event, is_status, is_error)
    full_signal = Signal(object, bool)        # (event, is_status)
    task_signal = Signal(str, object)         # (task_id, event) — 카드별 상세
