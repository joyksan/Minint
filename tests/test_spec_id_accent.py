# tests/test_spec_id_accent.py
"""[v4.0.0][13] 스펙 줄 format_id 라벤더 강조.

[사용자 판단 (2026-10-05)] 첫 구현은 yt-dlp CLI 관행대로 청록(SUCCESS 민트,
#00D8B4)을 썼으나 화면에서 노랗게 튀었다. 사용자 원문: "명확한 분리로 튀는거보다는
흰색이랑 가까운 색인데 id를 식별할 수 있는 색을 원함". 그래서 라벤더
(#b4a7ff)로 바꿨다 — 값색(#e8eaed) 대비 1.76:1 로 흰색에 가깝게 붙으면서도
파스텔 후보 중 가장 잘 분리된다.

[위험] ID 는 **순수 숫자**가 아니라 `audio`, `sb0`, `hls-1234` 처럼 문자열도
온다. 따라서 정규식으로 아무 숫자나 칠하면 안 되고, 반드시
`[ID CODEC BITRATE]` 태그 구조 안에서만 잡아야 한다.
"""

from minint.core.diagnostics.log_event import TUI_HEADER_CHARS
from minint.ui.log_console import _line_segments
from minint.ui.theme import LOG_COLOR_FORMAT_ID, LOG_COLOR_VALUE

# 스펙 줄 본문 (헤더 제외) — 괄호 안은 공백 1칸(사용자 확정 규격)
SPEC_BODY = "[398 AV1 51k]  [251 OPUS 143k]  [720p 25]  VOD  (public)"
# [중요] 실제 TUI 는 스펙 줄을 연속 facet 으로 발행한다(is_continuation=True).
# 그래서 헤더 21자가 공백으로 오고, 총 길이가 TUI_HEADER_CHARS 를 넘어
# `_line_segments()` 의 긴 줄 분기로 내려간다. 이 접두가 없으면 분기를
# 타지 않아 색 분리가 일어나지 않는다 — 픽스처는 실제 경로를 그대로
# 재현해야 한다.
SPEC = " " * TUI_HEADER_CHARS + SPEC_BODY


def _flat(line):
    """세그먼트 목록을 (문자열, 색) 로 펴서 색 위치를 찾기 쉽게 한다."""
    return _line_segments(line, False)


class TestSpecIdAccent:
    def test_id_numbers_are_accented(self):
        """398 과 251 이 강조색으로 나와야 한다."""
        segs = _flat(SPEC)
        accent_texts = [t for t, c in segs if c == LOG_COLOR_FORMAT_ID]
        joined = "".join(accent_texts)
        assert "398" in joined, f"비디오 ID 가 강조색이 아님: {segs}"
        assert "251" in joined, f"오디오 ID 가 강조색이 아님: {segs}"

    def test_codecs_stay_value_color(self):
        """코덱/비트레이트는 화이트여야 한다 — 청록색이 번지면 안 된다."""
        segs = _flat(SPEC)
        joined = "".join(t for t, c in segs if c == LOG_COLOR_FORMAT_ID)
        assert "AV1" not in joined, f"코덱이 청록색으로 칠해짐: {segs}"
        assert "OPUS" not in joined, f"코덱이 청록색으로 칠해짐: {segs}"

    def test_reconstruction_preserves_line(self):
        """세그먼트를 이어붙이면 원문 그대로여야 한다 (색칠이 값을 바꾸면 안 된다)."""
        segs = _flat(SPEC)
        assert "".join(t for t, _ in segs) == SPEC, (
            "세그먼트 재구성이 원문과 다르다 — 색칠이 문자열을 망가뜨림"
        )

    def test_plain_line_is_untouched(self):
        """스펙 줄이 아니면 기존 단색 처리가 그대로여야 한다 (회귀 방지)."""
        line = " " * TUI_HEADER_CHARS + "some plain continuation text"
        segs = _flat(line)
        assert all(c == LOG_COLOR_VALUE for _, c in segs)


class TestSpecIdEdgeCases:
    def test_audio_only_line(self):
        """비디오 ID 가 없는 오디오 전용 줄도 ID 만 청록색이어야 한다."""
        body = "[- - -]  [140 AAC-LC 128k]  [audio]  AUDIO"
        segs = _flat(" " * TUI_HEADER_CHARS + body)
        joined = "".join(t for t, c in segs if c == LOG_COLOR_FORMAT_ID)
        assert "140" in joined, f"오디오 ID 미강조: {segs}"

    def test_non_numeric_id_is_not_highlighted(self):
        """`audio` 같은 비숫자 ID 는 강조색으로 칠하지 않는다.

        [왜] 태그 구조는 잡되 숫자만 강조한다. 그래야 오디오 전용 스트림의
        `audio` 라는 라벨이 값색으로 남아 의미가 유지된다.
        """
        body = "[     audio    128k]  [audio]  VOD  (public)"
        segs = _flat(" " * TUI_HEADER_CHARS + body)
        joined = "".join(t for t, c in segs if c == LOG_COLOR_FORMAT_ID)
        assert "audio" not in joined, f"비숫자 ID 가 강조색으로 칠해짐: {segs}"


class TestIdAccentColorContract:
    """[v4.0.0][13] ID 강조색의 계량 계약 — 눈으로만 판단하면 회귀를 못 잡는다.

    [사용자 요구] "명확한 분리로 튀는 것보다 흰색에 가까운 색, 단 ID 는 식별 가능".
    이 두 요구는 반대 방향이라 상충한다. 여기서 균형점을 계량으로 고정한다:
    흰색에 **가깝되**(대비 상한), 식별은 되게 하려면 값색에서 **충분히 떨어져야**
    (대비 하한) 한다.
    """

    @staticmethod
    def _lum(hex_color):
        def lin(c):
            c /= 255
            return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
        return (0.2126 * lin(int(hex_color[1:3], 16))
                + 0.7152 * lin(int(hex_color[3:5], 16))
                + 0.0722 * lin(int(hex_color[5:7], 16)))

    @staticmethod
    def _contrast(a, b):
        l1, l2 = TestIdAccentColorContract._lum(a), TestIdAccentColorContract._lum(b)
        hi, lo = max(l1, l2), min(l1, l2)
        return (hi + 0.05) / (lo + 0.05)

    def test_is_lavender_not_mint(self):
        """청록으로 되돌아가지 않게 한다 (사용자가 '튀는' 다며 기각한 값)."""
        from minint.ui.theme import SUCCESS
        assert LOG_COLOR_FORMAT_ID.lower() != SUCCESS.lower(), (
            "ID 색이 SUCCESS 민트로 돌아왔다 — 화면에서 튀어 보인다고 기각된 값"
        )

    def test_close_enough_to_value_color(self):
        """값색에 **가까워야** 한다 — 확연히 튀지 않아야 한다."""
        r = self._contrast(LOG_COLOR_FORMAT_ID, LOG_COLOR_VALUE)
        assert r < 2.0, (
            f"값색 대비 {r:.2f}:1 — 흰색에서 너무 멀어 '튀는' 다고 느껴진다"
        )

    def test_far_enough_from_value_color(self):
        """값색에서 **떨어져야** 한다 — 안 그러면 ID 가 묻힌다."""
        r = self._contrast(LOG_COLOR_FORMAT_ID, LOG_COLOR_VALUE)
        assert r >= 1.5, (
            f"값색 대비 {r:.2f}:1 — 너무 가까워 ID 식별이 안 된다"
        )

    def test_readable_on_console_background(self):
        """콘솔 배경 위에서 읽을 수 있어야 한다 (WCAG AAA 7:1)."""
        from minint.ui.theme import BG_CONSOLE
        r = self._contrast(LOG_COLOR_FORMAT_ID, BG_CONSOLE)
        assert r >= 7.0, f"배경 대비 {r:.1f}:1 — 읽기 부족"

    def test_distinct_from_other_palette_colors(self):
        """청록·주황·옐로·레드와 구분된다 (다른 상태로 오독 방지)."""
        from minint.ui.theme import ACCENT, ACCENT_ALT, ERROR, WARN

        def delta_e(c1, c2):
            a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
            b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
            return sum((x - y) ** 2 for x, y in zip(a, b)) ** 0.5

        for other in (ACCENT, ACCENT_ALT, WARN, ERROR):
            d = delta_e(LOG_COLOR_FORMAT_ID, other)
            assert d >= 60, f"{other} 와 너무 가깝다 (ΔE {d:.0f}): 오독 위험"

    def test_id_color_is_own_constant_not_shared(self):
        """ID 색은 전용 상수여야 한다 — 다른 의미의 색과 공유하면 안 된다.

        종전 `LOG_COLOR_FETCH` 는 `SUCCESS` 의 별칭이라 '수집 중' 색이 바뀌면
        ID 색도 따라 변했다. 두 용도는 독립이어야 한다.
        """
        from minint.ui.theme import SUCCESS
        assert LOG_COLOR_FORMAT_ID.upper() != SUCCESS.upper()
