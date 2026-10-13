"""작업 블록 브랜드 1회 — opener만 TAG, 후속줄 블랭크.

[정책] 2컬럼 체제에서 하나의 작업은 브랜드 태그를 한 번만 낸다.
타이틀 첫 줄이 브랜드를 맡고, 스펙·진행·경고·결론 후속줄은
is_continuation 선언으로 TAG를 비운다 (렌더 추론 금지 — 발행자가 선언).
F12/파일 토큰은 영향 없이 scope를 유지한다.
"""

from minint.foundation.diagnostics.log_emitter_service import (
    f12_token,
    format_log_line_for_event,
)
from minint.foundation.diagnostics.log_event import LogEvent


def _line(**kw):
    kw.setdefault("stage", "DL")
    kw.setdefault("status", "OK")
    kw.setdefault("scope", "YT")
    return format_log_line_for_event(LogEvent(**kw))


def test_opener_keeps_brand():
    line = _line(msg="[ch] title")
    assert line[:8].strip() == "YOUTUBE", repr(line)


def test_followers_blank_tag():
    for kwargs in (
        {"msg": "spec line", "is_continuation": True},
        {"msg": "", "pct": 0.0, "bar_frac": 0.0, "is_continuation": True},
        {"msg": "65% tick", "pct": 65.0, "bar_frac": 0.65,
         "is_continuation": True},
        {"msg": "batch finished (success: 1)", "is_continuation": True},
        {"msg": '"duration" field is negative, there is an error in extractor',
         "is_continuation": True},
    ):
        line = _line(**kwargs)
        assert line[:8].strip() == "", repr(line)
        assert line[8:11] == "   ", repr(line)


def test_continuation_keeps_f12_scope():
    ev = LogEvent(stage="DL", status="RUN", scope="YT", msg="x",
                  is_continuation=True)
    assert "YOUTUBE" in f12_token(ev), f12_token(ev)


def test_live_tick_blank_but_composed():
    line = _line(stage="LIVE", status="RUN", speed="8.1M/s",
                 msg="pulse · 8.1M/s · recording · f.ts",
                 is_continuation=True)
    assert line[:8].strip() == "", repr(line)
    assert "recording" in line, repr(line)
