"""진행률 바 규격 — 코드 계약과 문서 서술의 정합성 고정.

[배경] HANDOVER §3.5가 실제 구현과 어긋나 있었다 (v3.12.7 정정):
    - GAUGE "고정 10블록" → 실제 16블록
    - GAUGE 글리프 `[██████░░░░]` → 실제 `━╸┈` (Sleek Dash & Head)
    - PCT "3폭" → 실제 숫자 3폭 + '%' = 4폭
    - 구문 선행 `[tag]` → 실제 tag는 deprecated라 렌더하지 않음

[이 테스트의 역할] 레거시가 되살아나지 않도록 폭·글리프를 단언한다.
"""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, '.')

from minint.foundation.diagnostics.log_emitter_service import (
    _log_bar,
    _log_pct,
    _log_speed,
    format_log_line,
)


class TestProgressBarSpec:
    """§3.5 진행률 바 규격 — HANDOVER 서술과 코드가 일치해야 한다."""

    def test_pct_is_four_columns(self):
        """PCT는 숫자 3폭 + '%' = 총 4폭 (' 65%')."""
        assert _log_pct(65) == " 65%", f"실제: {_log_pct(65)!r}"
        assert _log_pct(100) == "100%"
        assert _log_pct(0) == "  0%"
        for pct in (0, 1, 50, 65, 99, 100):
            assert len(_log_pct(pct)) == 4, f"pct={pct} 폭이 4가 아니다"

    def test_pct_none_is_empty(self):
        assert _log_pct(None) == ""

    def test_pct_clamps_out_of_range(self):
        assert _log_pct(-5) == "  0%"
        assert _log_pct(150) == "100%"

    def test_speed_is_eight_columns(self):
        """SPEED는 8폭 우측 정렬."""
        assert _log_speed("12.4M/s") == " 12.4M/s"
        assert len(_log_speed("980.2K/s")) == 8
        for s in ("1B/s", "999.9B/s", "12.4M/s", "980.2K/s"):
            assert len(_log_speed(s)) == 8, f"{s!r} 폭이 8이 아니다"

    def test_speed_empty_markers(self):
        assert _log_speed("") == ""
        assert _log_speed(None) == ""
        assert _log_speed("-") == ""

    def test_long_speed_keeps_leading_zero(self):
        """8자 초과분은 앞에서 자르지 않는다 — "0.10 MB/s"가 ".10 MB/s"로 mangling되던 결함."""
        assert _log_speed("0.10 MB/s") == "0.10 MB/s"
        assert _log_speed("12.40 MB/s") == "12.40 MB/s"

    def test_gauge_is_sixteen_blocks(self):
        """[핵심] GAUGE는 고정 16블록 (문서 '10블록'은 레거시)."""
        for frac in (0.0, 0.1, 0.5, 0.65, 0.99, 1.0):
            assert len(_log_bar(frac)) == 16, (
                f"frac={frac} 게이지 폭이 16이 아니다: {len(_log_bar(frac))}"
            )

    def test_gauge_glyphs_are_sleek_dash_head(self):
        """[핵심] 글리프는 ━(U+2501) · ╸(U+2578, head 기본).

        [U-4 모노] empty 트랙이 ┈(U+2508)에서 ━와 동형으로 — 형태 1종·색 2종.
        문서의 [██████░░░░](제곱 브라켓)는 레거시다.
        """
        assert _log_bar(0.0) == "━" * 16, "0%는 Empty 트랙이어야 한다"
        assert _log_bar(1.0) == "━" * 16, "100%는 Filled 트랙이어야 한다"
        mid = _log_bar(0.5)
        assert "╸" in mid, "중간에 Head(╸)가 없다"
        assert "┈" not in mid, "U-4 모노: ┈ 잔재가 있다"
        assert "[" not in mid and "█" not in mid, "제곱 브라켓은 레거시 글리프다"

    def test_gauge_head_opt_out_is_mono(self):
        """head=False면 헤드 없이 전 구간 ━ (spans는 2토큰)."""
        from minint.foundation.diagnostics.log_emitter_service import bar_spans

        assert "╸" not in _log_bar(0.5, head=False)
        assert _log_bar(0.5, head=False) == "━" * 16
        spans = bar_spans(0.5, 16, head=False)
        assert [r for _, r in spans] == ["bar_filled", "bar_empty"]
        assert "".join(t for t, _ in spans) == "━" * 16

    def test_gauge_none_is_empty(self):
        assert _log_bar(None) == ""

    def test_gauge_clamps_out_of_range(self):
        assert _log_bar(-1.0) == "━" * 16
        assert _log_bar(2.0) == "━" * 16

    def test_field_order_is_gauge_pct_speed_msg(self):
        """순서는 GAUGE → PCT → SPEED → MSG (v3.13.0).

        [정정 이력] 종전엔 `PCT → SPEED → GAUGE`였다. 그때는
        `executor._fmt_progress`가 `GAUGE → PCT → SPEED`로 따로 만들고
        있어 **같은 화면에서 순서가 갈렸다**(실측 2026-09-29):
            DEPS FETCH NODE ━━━ 100% · 43.2 MB/s · 47.6/47.6 MB
            DEPS RUN   BGUT 100% · 1.9 KB/s ━━━ · downloading
        최초 실행이 executor 경로이고 "Sleek Dash & **Head**" 명명이
        게이지 선두를 전제하므로 **GAUGE 선두가 표준**이다.
        게이지 중복(이중 출력)도 같은 원인에서 함께 사라졌다.
        """
        line = format_log_line("DL", "RUN", "YT", "video.mp4",
                               speed="12.4M/s", pct=65, bar_frac=0.65)
        i_gauge = line.index("━")
        i_pct = line.index("65%")
        i_spd = line.index("12.4M/s")
        i_msg = line.index("video.mp4")
        assert i_gauge < i_pct < i_spd < i_msg, f"순서 위반: {line!r}"

    def test_omitted_field_drops_its_separator(self):
        """값이 없는 필드는 구분자까지 함께 제거된다 (' ·  · ' 이 shouldn't 생긴다)."""
        line = format_log_line("DL", "RUN", "YT", "msg", pct=50, bar_frac=0.5)
        assert "M/s" not in line, f"SPEED가 없는데 잔재: {line!r}"
        assert "·" in line, "구분자는 남아 있어야 한다"

    def test_spec_is_absorbed_as_msg_prefix(self):
        """spec은 deprecated지만 MSG 선두 [tag]로 흡수되어 렌더된다 (HANDOVER §3.3).

        즉 '구문 선행 [tag]'는 사라진 게 아니라 MSG 안으로 옮겨졌다.
        신규 발행점은 spec= 전달 금지 — 본 규격은 기존 호환 경로다.
        """
        line = format_log_line("DL", "RUN", "YT", "plain", spec="1080p")
        assert "[1080p]" in line, f"spec이 MSG 선두로 흡수되지 않음: {line!r}"
        assert "· plain" in line, f"MSG 본문이 유실됨: {line!r}"
