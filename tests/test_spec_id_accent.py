# tests/test_spec_id_accent.py
"""[v4.0.0][13] 스펙 줄 format_id 청록색 강조.

[왜 이 계약인가] yt-dlp CLI 는 포맷 ID 를 청록색으로 강조해 "어떤 포맷이
실제 쓰이는지" 를 한눈에 보여준다. 그 관행을 따라 TUI 스펙 줄도 ID 만
청록색(`LOG_COLOR_FETCH` = #00D8B4)으로 칠한다. 나머지 값은 화이트로
두어 대비가 눈으로 확연히 갈리게 한다.

[위험] ID 는 **순수 숫자**가 아니라 `audio`, `sb0`, `hls-1234` 처럼 문자열도
온다. 따라서 정규식으로 아무 숫자나 칠하면 안 되고, 반드시
`[ ID  CODEC  BITRATE ]` 태그 구조 안에서만 잡아야 한다.
"""

from minint.core.diagnostics.log_event import TUI_HEADER_CHARS
from minint.ui.log_console import _line_segments
from minint.ui.theme import LOG_COLOR_FETCH, LOG_COLOR_VALUE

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
        """398 과 251 이 청록색으로 나와야 한다."""
        segs = _flat(SPEC)
        accent_texts = [t for t, c in segs if c == LOG_COLOR_FETCH]
        joined = "".join(accent_texts)
        assert "398" in joined, f"비디오 ID 가 청록색이 아님: {segs}"
        assert "251" in joined, f"오디오 ID 가 청록색이 아님: {segs}"

    def test_codecs_stay_value_color(self):
        """코덱/비트레이트는 화이트여야 한다 — 청록색이 번지면 안 된다."""
        segs = _flat(SPEC)
        joined = "".join(t for t, c in segs if c == LOG_COLOR_FETCH)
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
        joined = "".join(t for t, c in segs if c == LOG_COLOR_FETCH)
        assert "140" in joined, f"오디오 ID 미강조: {segs}"

    def test_non_numeric_id_is_not_highlighted(self):
        """`audio` 같은 비숫자 ID 는 청록색으로 칠하지 않는다.

        [왜] 태그 구조는 잡되 숫자만 강조한다. 그래야 오디오 전용 스트림의
        `audio` 라는 라벨이 값색으로 남아 의미가 유지된다.
        """
        body = "[     audio    128k ]  [ audio ]  VOD  (public)"
        segs = _flat(" " * TUI_HEADER_CHARS + body)
        joined = "".join(t for t, c in segs if c == LOG_COLOR_FETCH)
        assert "audio" not in joined, f"비숫자 ID 가 청록색으로 칠해짐: {segs}"
