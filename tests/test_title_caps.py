"""E-1 제목 cols 캡 DoD — 146자 표본이 3경로 전부 예산 내 + 원제목 추적 가능."""

from types import SimpleNamespace

from minint.core.media import format_entry_table
from minint.core.task_model import DownloadTask, TaskState
from minint.foundation.diagnostics.log_emitter_service import (
    display_width,
    emit_dl,
    format_log_line_for_event,
)
from minint.foundation.text_parser import cap_title
from minint.pipeline.finalizer_handler import _with_title
from minint.ui.task_card_text import _line1

T146 = "T" * 146
CJK100 = "가" * 100  # 폭 200


def test_cap_title_unit():
    assert cap_title("short", 84) == "short"
    assert cap_title("x" * 84, 84) == "x" * 84
    capped = cap_title(T146, 84)
    assert display_width(capped) <= 84 and capped.endswith("…")
    capped_cjk = cap_title(CJK100, 60)
    assert display_width(capped_cjk) <= 60 and CJK100.startswith(capped_cjk[:-1])


def test_card_l1_capped():
    t = DownloadTask(url="https://youtu.be/x", state=TaskState.QUEUED,
                     title=T146, author="uploader")
    line = _line1(t)
    assert display_width(line) <= 84 and line.endswith("…")
    assert t.title == T146  # 원본 유지
    assert T146.startswith(line.split(" · ", 1)[1][:-1])  # F12 추적 가능


def test_conclusion_dual_channel():
    """E-1b: TUI는 캡, F12·파일(msg)은 원문 — 동일 이벤트 이중 투영."""
    ctx = SimpleNamespace(total_count=2)
    full, short = _with_title(ctx, T146, "batch done")
    assert full == f"{T146} · batch done"
    assert display_width(short) <= 84 and short.endswith("batch done")
    ev = emit_dl(status="DONE", scope="YT", msg=full, tui_msg=short)
    assert ev.msg == full  # F12·파일 원문
    line = format_log_line_for_event(ev)
    assert display_width(line) <= 96 and line.endswith("batch done")
    assert T146 not in line  # TUI 잘림
    single = SimpleNamespace(total_count=1)
    assert _with_title(single, T146, "done") == ("done", "done")


def test_entry_title_capped():
    _, _, spans = format_entry_table(
        [{"title": T146, "kind": "video", "url": "u1"}],
        checked=set(), focus=0)
    lines = ["".join(t for t, _r in (line or [])) for line in spans]
    titled = [ln for ln in lines if "…" in ln or T146[:10] in ln]
    assert titled, lines
    assert all(display_width(ln) <= 96 for ln in titled)
