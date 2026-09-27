"""작업 큐 경계 개행 계약 (HANDOVER §12 불변식 43).

[배경] 이전 불변식은 "미디어 전환 시에만 빈 줄"이라 적혀 있었으나 실제 구현은
"다운로드 배치 종료마다" 개행을 삽입했다. 문서와 구현이 어긋나 있었다.
v3.12.7에서 둘을 일치시켰다 — 호출은 판별 없이 항상 하고,
메커니즘은 "여백"이 아니라 "개행 한 줄"이다.

[계약]
  1. 새 큐마다 개행 1줄이 삽입된다 (insertBlock 1회)
  2. 같은 URL을 반복 다운로드해도 매번 분기한다 (미디어 판별 금지)
  3. 성공/실패 무관하게 분기한다
  4. 다운로드 없이 분석만 끝나도 분기한다
  5. 멱등 — 직전이 이미 구분자면 중복 삽입하지 않는다
"""
import os
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, '.')

from PySide6.QtWidgets import QApplication, QTextEdit  # noqa: E402

from chzzktube.ui.log_console import ConciseLogConsole  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def _sep_count(console):
    return len([e for e in console._buffer if e.get("is_separator")])


class TestTaskQueueSeparator:
    """개행 1줄이 삽입되고, 호출 시점과 무관하게 항상 분기한다."""

    def test_single_separator_is_one_blank_line(self, qapp):
        """구분자 1개는 렌더 텍스트에서 개행 1줄이다."""
        c = ConciseLogConsole(QTextEdit())
        c.append("로그 A")
        c.add_task_separator()
        c.append("로그 B")

        lines = c.te.toPlainText().split("\n")
        # [0]=A, [1]=개행, [2]=B, 이후는 tail padding
        assert lines[0].strip() == "로그 A"
        assert lines[1] == "", f"구분자가 개행 1줄이 아니다: {lines[1]!r}"
        assert lines[2].strip() == "로그 B"
        assert _sep_count(c) == 1

    def test_same_url_repeated_download_always_separates(self, qapp):
        """[핵심] 같은 URL을 3회 연속 다운로드해도 매 사이클마다 분기한다."""
        c = ConciseLogConsole(QTextEdit())
        c.append("ready")
        c.add_task_separator()          # READY -> 첫 분석

        for _ in range(3):
            c.append("ANAL RUN")
            c.append("ANAL OK")
            c.append("DL RUN")
            c.append("DL DONE")
            c.add_task_separator()      # on_download_finished

        assert _sep_count(c) == 4, (
            f"같은 URL 반복 다운로드에서도 매번 분리해야 한다: {_sep_count(c)}개"
        )

    def test_failure_path_also_separates(self, qapp):
        """실패로 끝나도 분리한다 (성공/실패 판별 금지)."""
        c = ConciseLogConsole(QTextEdit())
        c.append("ready")
        c.add_task_separator()
        c.append("ANAL RUN")
        c.append("ANAL FAIL", is_error=True)
        c.add_task_separator()
        assert _sep_count(c) == 2

    def test_analysis_only_no_download_separates(self, qapp):
        """다운로드 없이 분석만 끝나도 분리한다."""
        c = ConciseLogConsole(QTextEdit())
        c.append("ready")
        c.add_task_separator()
        c.append("ANAL RUN")
        c.append("ANAL OK")
        c.add_task_separator()
        assert _sep_count(c) == 2

    def test_separator_is_idempotent(self, qapp):
        """직전이 이미 구분자면 중복 삽입하지 않는다."""
        c = ConciseLogConsole(QTextEdit())
        c.append("로그 A")
        c.add_task_separator()
        c.add_task_separator()
        c.add_task_separator()
        assert _sep_count(c) == 1

    def test_separator_before_any_log_is_noop(self, qapp):
        """문서 시작 전 호출은 무시한다."""
        c = ConciseLogConsole(QTextEdit())
        c.add_task_separator()
        assert _sep_count(c) == 0

    def test_buffer_and_render_agree(self, qapp):
        """버퍼의 구분자 수와 렌더의 중간 빈 줄 수가 일치해야 한다."""
        c = ConciseLogConsole(QTextEdit())
        for i in range(4):
            c.append(f"로그 {i}")
            c.add_task_separator()

        n_sep = _sep_count(c)
        lines = c.te.toPlainText().split("\n")
        # 마지막 tail padding 2줄을 제외한 빈 줄이 구분자 수와 같아야 한다
        mid_blanks = sum(1 for line in lines[:-2] if not line)
        assert mid_blanks == n_sep, (
            f"버퍼({n_sep})와 렌더({mid_blanks}) 불일치 — 개행 손실/중복"
        )
