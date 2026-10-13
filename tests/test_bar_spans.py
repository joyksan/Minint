"""A-F5: 바 spans 구조 렌더 — 글리프 역파싱 0건."""


def _tui_line(pct):
    from minint.foundation.diagnostics.log_emitter_service import format_log_line_for_event
    from minint.foundation.diagnostics.log_event import LogEvent

    evt = LogEvent(stage="DL", status="RUN", scope="YT", msg="",
                   pct=float(pct), bar_frac=float(pct) / 100.0)
    return format_log_line_for_event(evt), evt


def test_bar_colors_without_scanning():
    """0/50/100 바가 spans 매핑으로 착색된다."""
    from minint.ui.log_console import _line_segments
    from minint.ui.theme import (
        LOG_COLOR_BAR_EMPTY,
        LOG_COLOR_BAR_FILLED,
        LOG_COLOR_BAR_HEAD,
    )

    for pct, want in (
        (0, LOG_COLOR_BAR_EMPTY),
        (50, LOG_COLOR_BAR_HEAD),
        (100, LOG_COLOR_BAR_FILLED),
    ):
        line, evt = _tui_line(pct)
        segs = _line_segments(line, False, True, None, evt.spans)
        colors = {c for _t, c in segs}
        assert want in colors, f"{pct}% 색 누락"


def test_filename_glyph_does_not_break_bar():
    """파일명에 바 글리프가 있어도 바 구간이 깨지지 않는다."""
    from minint.foundation.diagnostics.log_emitter_service import format_log_line_for_event
    from minint.foundation.diagnostics.log_event import LogEvent
    from minint.ui.log_console import _line_segments
    from minint.ui.theme import LOG_COLOR_BAR_HEAD

    evt = LogEvent(stage="DL", status="RUN", scope="YT",
                   msg="show ━ part1.mp4", pct=50.0, bar_frac=0.5)
    line = format_log_line_for_event(evt)
    segs = _line_segments(line, False, True, None, evt.spans)
    heads = [t for t, c in segs if c == LOG_COLOR_BAR_HEAD]
    assert heads == ["╸"], "heads"
    joined = "".join(t for t, _c in segs)
    assert "show ━ part1.mp4" in joined


def test_render_concise_does_not_duplicate_line():
    """render 정합이 line을 중복하지 않는다 (바 spans 합 == line)."""
    from minint.ui import log_mirror as lm

    class T:
        console = None
        lines = None

        def __init__(self):
            from minint.ui.log_console import GridTextEdit  # noqa
            self.captured = []

    t = T()

    class C:
        def append(self, line, *a, **k):
            t.captured.append((line, k.get("spans")))

    t.console = C()
    from minint.foundation.diagnostics.log_event import LogEvent
    evt = LogEvent(stage="DL", status="RUN", scope="YT", msg="",
                   pct=50.0, bar_frac=0.5)
    lm.render_concise(t, evt)
    assert len(t.captured) == 1
    line, spans = t.captured[0]
    assert "".join(x for x, _r in spans) == line, "spans 합 != line (중복/누락)"
