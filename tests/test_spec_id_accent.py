# tests/test_spec_id_accent.py
"""[v4.0.0][13] 스펙 줄 format_id 강조 → [B5] spans 매핑 전환.

[사용자 판단 (2026-10-05)] 첫 구현은 yt-dlp CLI 관행대로 청록(SUCCESS 민트,
#00D8B4)을 썼으나 화면에서 노랗게 튀었다. 사용자 원문: "명확한 분리로 튀는거보다는
흰색이랑 가까운 색인데 id를 식별할 수 있는 색을 원함". 그래서 라벤더
(#b4a7ff)로 바꿨다 — 값색(#e8eaed) 대비 1.76:1 로 흰색에 가깝게 붙으면서도
파스텔 후보 중 가장 잘 분리된다.
[사용자 결정 변경 (2026-10-09 B안, 당일 철회)] ID 서브톤(#808592) 후퇴는
코덱 회색과 동색이라 미적용처럼 보여 철회, 라벤더로 복귀. 라벤더는 Playlist
종류 전용으로도 유지(LOG_COLOR_KIND_PLAYLIST)된다.

[B5] ID 판정은 렌더의 정규식+isdigit이 아니라 발행자 토큰(`format_id` 역할)이
소유한다. `251-0`(하이픈)·`audio`·`sb0`·`hls-1234` 실ID는 전부 강조된다 —
구 파서가 탈락·누락시키던 것들이다. `-` 플레이스홀더는 값이 아니라 미강조.
"""

from minint.core.media import format_analysis_card_spans
from minint.foundation.diagnostics.log_event import TUI_HEADER_CHARS
from minint.ui.log_console import _line_segments
from minint.ui.theme import LOG_COLOR_FORMAT_ID, LOG_COLOR_VALUE


def _spec_flat(v_id, a_id, v_extra=None, a_extra=None):
    """spans 생산 → line 조립 → 실제 렌더 매핑 (생산-소비 연결 계약)."""
    v = {"format_id": v_id, "height": 720, "fps": 25, "tbr": 1000,
         "vcodec": "avc1.64001f", "acodec": "none"}
    a = {"format_id": a_id, "abr": 140, "acodec": "opus"}
    if v_extra:
        v.update(v_extra)
    if a_extra:
        a.update(a_extra)
    spans = format_analysis_card_spans([v], [a])
    header = " " * TUI_HEADER_CHARS
    line = header + "".join(t for t, _r in spans)
    return _line_segments(line, False, False, None, [(header, "value")] + spans)


def _flat(line):
    """spans 없는 줄 — 중립 단색 경로 (회귀 방지용)."""
    return _line_segments(line, False)


class TestSpecIdAccent:
    def test_id_numbers_are_accented(self):
        """398 과 251 이 강조색으로 나와야 한다."""
        segs = _spec_flat("398", "251")
        accent_texts = [t for t, c in segs if c == LOG_COLOR_FORMAT_ID]
        joined = "".join(accent_texts)
        assert "398" in joined, f"비디오 ID 가 강조색이 아님: {segs}"
        assert "251" in joined, f"오디오 ID 가 강조색이 아님: {segs}"

    def test_hyphen_id_is_accented(self):
        """`251-0`은 표시 `251`로 강조 — 매칭은 원본 ID로 (U24)."""
        segs = _spec_flat("398", "251-0")
        joined = "".join(t for t, c in segs if c == LOG_COLOR_FORMAT_ID)
        assert "251" in joined, f"하이픈 ID 미강조: {segs}"

    def test_non_numeric_real_ids_are_accented(self):
        """`sb0`·`hls-1234` 실ID도 강조 — 구 isdigit 누락 해소 (B5)."""
        segs = _spec_flat("sb0", "hls-1234")
        joined = "".join(t for t, c in segs if c == LOG_COLOR_FORMAT_ID)
        assert "sb0" in joined and "hls-1234" in joined, f"실ID 미강조: {segs}"

    def test_codecs_stay_dim_role(self):
        """코덱/비트레이트는 dim 역할이어야 한다 — ID 역할과 분리 (B5)."""
        spans = format_analysis_card_spans(
            [{"format_id": "398", "height": 720, "fps": 25, "tbr": 1000,
              "vcodec": "avc1.64001f", "acodec": "none"}],
            [{"format_id": "251", "abr": 140, "acodec": "opus"}])
        by_role = {}
        for text, role in spans:
            by_role.setdefault(role, []).append(text)
        assert any("H264" in t for t in by_role.get("dim", [])), f"코덱 dim 이탈: {spans}"
        assert any("OPUS" in t for t in by_role.get("dim", [])), f"코덱 dim 이탈: {spans}"
        assert not any("AV1" in t for t in by_role.get("format_id", [])), (
            f"코덱이 ID 역할로 번짐: {spans}")

    def test_reconstruction_preserves_line(self):
        """세그먼트를 이어붙이면 원문 그대로여야 한다 (색칠이 값을 바꾸면 안 된다)."""
        v = {"format_id": "398", "height": 720, "fps": 25, "tbr": 1000,
             "vcodec": "avc1.64001f", "acodec": "none"}
        a = {"format_id": "251", "abr": 140, "acodec": "opus"}
        spans = format_analysis_card_spans([v], [a])
        header = " " * TUI_HEADER_CHARS
        line = header + "".join(t for t, _r in spans)
        full = [(header, "value")] + spans
        segs = _line_segments(line, False, False, None, full)
        assert "".join(t for t, _ in segs) == line, (
            "세그먼트 재구성이 원문과 다르다 — 색칠이 문자열을 망가뜨림"
        )

    def test_plain_line_is_untouched(self):
        """스펙 줄이 아니면 기존 단색 처리가 그대로여야 한다 (회귀 방지)."""
        line = " " * TUI_HEADER_CHARS + "some plain continuation text"
        segs = _flat(line)
        assert all(c == LOG_COLOR_VALUE for _, c in segs)


class TestSpecIdEdgeCases:
    def test_audio_only_line(self):
        """비디오 ID 가 없는 오디오 전용 줄도 ID 만 라벤더여야 한다."""
        v = {"format_id": "", "height": 0, "fps": 0, "tbr": 0,
             "vcodec": "none", "acodec": "none"}
        a = {"format_id": "140", "abr": 128, "acodec": "mp4a.40.2"}
        spans = format_analysis_card_spans([v], [a])
        header = " " * TUI_HEADER_CHARS
        line = header + "".join(t for t, _r in spans)
        full = [(header, "value")] + spans
        segs = _line_segments(line, False, False, None, full)
        joined = "".join(t for t, c in segs if c == LOG_COLOR_FORMAT_ID)
        assert "140" in joined, f"오디오 ID 미강조: {segs}"


class TestIdAccentColorContract:
    """[v4.0.0][13] ID 강조색의 계량 계약 — 눈으로만 판단하면 회귀를 못 잡는다.

    [사용자 요구, 2026-10-05] "명확한 분리로 튀는 것보다 흰색에 가까운 색,
    단 ID 는 식별 가능". 라벤더(#b4a7ff)가 그 균형점이다
    (2026-10-09 B안 서브톤 후퇴는 동색 문제로 당일 철회).
    [사용자 결정, 2026-10-09] 분홍(#e8a7c3) 확정 — 배경 9.95·값색 1.62·최소ΔE 76. 라벤더는 Playlist
    종류 전용(LOG_COLOR_KIND_PLAYLIST)으로 이관됐다.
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

    def test_is_lavender_not_error_or_mint(self):
        """붉은기(에러 오인)와 청록으로 drift하지 않게 한다 (C4 Editorial Ice #828BB8 확정)."""
        from minint.ui.theme import SUCCESS
        assert LOG_COLOR_FORMAT_ID.lower() != SUCCESS.lower()
        assert LOG_COLOR_FORMAT_ID.upper() not in ("#E8A7C3", "#FF0000", "#E06C75", "#DB4B4B")
        assert LOG_COLOR_FORMAT_ID.upper() == "#828BB8"

    def test_muted_but_distinguishable_from_value(self):
        """쿨 그레이 밴드 — 값색과 분리되면서도 튀지 않는다."""
        r = self._contrast(LOG_COLOR_FORMAT_ID, LOG_COLOR_VALUE)
        assert 1.5 <= r <= 2.6, (
            f"값색 대비 {r:.2f}:1 — C4 밴드(1.5~2.6)를 벗어났다"
        )

    def test_far_enough_from_value_color(self):
        """값색에서 **떨어져야** 한다 — 안 그러면 ID 가 묻힌다."""
        r = self._contrast(LOG_COLOR_FORMAT_ID, LOG_COLOR_VALUE)
        assert r >= 1.5, (
            f"값색 대비 {r:.2f}:1 — 너무 가까워 ID 식별이 안 된다"
        )

    def test_readable_on_console_background(self):
        """콘솔 배경 위에서 읽을 수 있어야 한다 (WCAG AA 4.5:1 이상)."""
        from minint.ui.theme import BG_CONSOLE
        r = self._contrast(LOG_COLOR_FORMAT_ID, BG_CONSOLE)
        assert r >= 4.5, f"배경 대비 {r:.1f}:1 — 읽기 부족"

    def test_distinct_from_status_palette_colors(self):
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
