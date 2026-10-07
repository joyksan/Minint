"""B5/E4: 분석 카드 spans — 생산 토큰 + 렌더 매핑.

[AC] `[251-0]` 라벤더 점등 + suite 그린. E4에서 카드 규격으로 계승.
"""

from minint.core.media import (
    format_analysis_card,
    format_analysis_card_spans,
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
        s = format_analysis_card(v, a, media_kind=kind, availability=avail)
        spans = format_analysis_card_spans(v, a, media_kind=kind, availability=avail)
        assert "".join(t for t, _r in spans) == s, f"join 불일치: {s!r}"


def test_hyphen_id_is_single_format_id_token():
    """`251-0`은 표시 `251` 단일 토큰 — 매칭은 원본 ID로 (U24)."""
    spans = format_analysis_card_spans([_v("398")], [_a("251-0")])
    ids = [t for t, r in spans if r == "format_id"]
    assert "251" in ids, f"하이픈 ID 토큰 누락: {spans}"
    assert "251-0" not in ids
    assert "398" in ids


def test_non_numeric_real_ids_are_format_id():
    """`sb0`·`audio`·`hls-1234` 실ID도 format_id — 구 isdigit 누락 해소."""
    spans = format_analysis_card_spans([_v("sb0")], [_a("audio")])
    ids = [t for t, r in spans if r == "format_id"]
    assert "sb0" in ids and "audio" in ids


def test_empty_ids_have_no_format_id():
    """ID 없으면 format_id 토큰 없음 — 라벤더를 칠하지 않는다."""
    spans = format_analysis_card_spans([], [])
    assert [t for t, r in spans if r == "format_id"] == []


def test_card_roles_cover_design():
    """E4 역할 — accent(불릿·해상도)·dim(코덱)·subtle(상태)."""
    spans = format_analysis_card_spans([_v("398")], [_a("251")])
    roles = {r for _t, r in spans}
    assert {"accent", "dim", "subtle", "format_id"} <= roles, roles


def test_card_role_colors():
    """E4 컬러맵 — 역할별 테마색 투영."""
    from minint.ui.log_console import _spans_to_segments
    from minint.ui.theme import (
        LOG_COLOR_CARD_ACCENT,
        LOG_COLOR_CARD_DIM,
        LOG_COLOR_CARD_SUBTLE,
        LOG_COLOR_FORMAT_ID,
    )

    spans = format_analysis_card_spans([_v("398")], [_a("251")])
    segs = _spans_to_segments(spans)
    by_color: dict = {}
    for t, c in segs:
        by_color.setdefault(c, []).append(t)
    assert len(by_color.get(LOG_COLOR_CARD_ACCENT, [])) >= 2
    assert "398" in by_color.get(LOG_COLOR_FORMAT_ID, [])
    assert "251" in by_color.get(LOG_COLOR_FORMAT_ID, [])
    assert by_color.get(LOG_COLOR_CARD_SUBTLE) == ["VOD  "]
    assert any("H264" in t for t in by_color.get(LOG_COLOR_CARD_DIM, []))


def test_render_mapping_lavenders_hyphen_id():
    """실제 렌더 매핑이 `251-0`을 라벤더로 — 문자열 역파싱 없이."""
    from minint.ui.log_console import _spans_to_segments
    from minint.ui.theme import LOG_COLOR_FORMAT_ID

    spans = format_analysis_card_spans([_v("398")], [_a("251-0")])
    segs = _spans_to_segments(spans)
    assert "".join(t for t, _c in segs) == format_analysis_card(
        [_v("398")], [_a("251-0")]
    )
    lav = [t for t, c in segs if c == LOG_COLOR_FORMAT_ID]
    assert "251" in lav and "398" in lav, f"라벤더 누락: {segs}"


def test_line_segments_prefers_spans_over_text():
    """`_line_segments`가 spans 있으면 텍스트 판정 없이 매핑만 한다."""
    from minint.ui.log_console import _line_segments
    from minint.ui.theme import LOG_COLOR_FORMAT_ID

    v, a = [_v("398")], [_a("251-0")]
    spans = format_analysis_card_spans(v, a)
    line = format_analysis_card(v, a)
    segs = _line_segments(line, False, False, None, spans)
    assert any(
        t == "251" and c == LOG_COLOR_FORMAT_ID for t, c in segs
    ), f"spans 매핑 미적용: {segs}"
