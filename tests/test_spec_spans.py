"""B5: 스펙 줄 spans 첫 구현 — 생산 토큰 + 렌더 매핑.

[AC] `[251-0]` 라벤더 점등 + suite 그린.
"""

from minint.core.media import (
    format_clean_stream_spec,
    format_clean_stream_spec_spans,
)


def _v(fid, **kw):
    d = {"format_id": fid, "height": 720, "fps": 25, "tbr": 1000,
         "vcodec": "avc1.64001f", "acodec": "none"}
    d.update(kw)
    return d


def _a(fid, **kw):
    d = {"format_id": fid, "abr": 140, "acodec": "opus"}
    d.update(kw)
    return d


def test_spans_join_equals_str_across_id_shapes():
    """spans 텍스트 합 == str 쌍둥이 (호출부 무수정·출력 동일 계약)."""
    cases = [
        ([_v("398")], [_a("251")], "VOD", "public"),
        ([_v("398")], [_a("251-0")], "VOD", "public"),
        ([_v("sb0")], [_a("audio")], "VOD", "public"),
        ([_v("hls-1234")], [_a("hls-2345")], "LIVE", "-"),
        ([], [], "", ""),
        ([_v("")], [_a("")], "VOD", "public"),
    ]
    for v, a, kind, avail in cases:
        s = format_clean_stream_spec(v, a, media_kind=kind, availability=avail)
        spans = format_clean_stream_spec_spans(v, a, media_kind=kind, availability=avail)
        assert "".join(t for t, _r in spans) == s, f"join 불일치: {s!r}"


def test_hyphen_id_is_single_format_id_token():
    """`251-0`이 단일 format_id 토큰 — 구 isdigit 탈락의 실측 반례 해소."""
    spans = format_clean_stream_spec_spans([_v("398")], [_a("251-0")])
    ids = [t for t, r in spans if r == "format_id"]
    assert "251-0" in ids, f"하이픈 ID 토큰 누락: {spans}"
    assert "398" in ids


def test_non_numeric_real_ids_are_format_id():
    """`sb0`·`audio`·`hls-1234` 실ID도 format_id — 구 isdigit 누락 해소."""
    spans = format_clean_stream_spec_spans([_v("sb0")], [_a("audio")])
    ids = [t for t, r in spans if r == "format_id"]
    assert "sb0" in ids and "audio" in ids


def test_placeholder_dash_is_not_format_id():
    """`-` 플레이스홀더는 value — 라벤더를 칠하지 않는다."""
    spans = format_clean_stream_spec_spans([], [])
    assert [t for t, r in spans if r == "format_id"] == []


def test_render_mapping_lavenders_hyphen_id():
    """실제 렌더 매핑이 `251-0`을 라벤더로 — 문자열 역파싱 없이."""
    from minint.ui.log_console import _spans_to_segments
    from minint.ui.theme import LOG_COLOR_FORMAT_ID, LOG_COLOR_VALUE

    spans = format_clean_stream_spec_spans([_v("398")], [_a("251-0")])
    segs = _spans_to_segments(spans)
    assert "".join(t for t, _c in segs) == format_clean_stream_spec(
        [_v("398")], [_a("251-0")]
    )
    lav = [t for t, c in segs if c == LOG_COLOR_FORMAT_ID]
    assert "251-0" in lav and "398" in lav, f"라벤더 누락: {segs}"
    assert all(
        c == LOG_COLOR_VALUE for t, c in segs if t not in ("398", "251-0")
    ), "ID 외 토큰 오염"


def test_line_segments_prefers_spans_over_text():
    """`_line_segments`가 spans 있으면 텍스트 판정 없이 매핑만 한다."""
    from minint.ui.log_console import _line_segments
    from minint.ui.theme import LOG_COLOR_FORMAT_ID

    v, a = [_v("398")], [_a("251-0")]
    spans = format_clean_stream_spec_spans(v, a)
    line = format_clean_stream_spec(v, a)
    segs = _line_segments(line, False, False, None, spans)
    assert any(
        t == "251-0" and c == LOG_COLOR_FORMAT_ID for t, c in segs
    ), f"spans 매핑 미적용: {segs}"
