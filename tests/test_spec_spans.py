"""B5/E4: 분석 카드 spans — 생산 토큰 + 렌더 매핑.

[AC] `[251-0]` 강조 점등 + suite 그린. E4에서 카드 규격으로 계승.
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
    """`251-0`은 **통째로** format_id 토큰 — 매칭은 원본 ID로 (C 정정).

    [U24 계약의 정정 — §3-9 근거 기록]
    U24는 카드가 `251-0`→`251`로 접미사를 벗겨 한 토큰으로 보이게 했다.
    실측(2026-10-07 23:22 화면기록)에서 이게 틀렸음이 드러났다 — 포맷 표는
    `251-21`을 그대로 보여준다. 카드는 표에 없는 ID를 제시했고, 완료줄은
    원본(`244+251-21`)을 낸다. SAME 포맷이 세 갈래로 인 화면이다.
    표가 곧 매칭 기준이므로 카드가 따라야 한다 → 접미사 보존.

    살아있는 계약: ID가 **한 토큰**이고 `format_id` 역할을 갖는다.
    """
    spans = format_analysis_card_spans([_v("398")], [_a("251-0")])
    ids = [t for t, r in spans if r == "format_id"]
    assert "251-0" in ids, f"하이픈 ID 토큰 누락: {spans}"
    assert "398" in ids


def test_non_numeric_real_ids_are_format_id():
    """`sb0`·`audio`·`hls-1234` 실ID도 format_id — 구 isdigit 누락 해소."""
    spans = format_analysis_card_spans([_v("sb0")], [_a("audio")])
    ids = [t for t, r in spans if r == "format_id"]
    assert "sb0" in ids and "audio" in ids


def test_empty_ids_have_no_format_id():
    """ID 없으면 format_id 토큰 없음 — 강조하지 않는다."""
    spans = format_analysis_card_spans([], [])
    assert [t for t, r in spans if r == "format_id"] == []


def test_card_separators_share_dim():
    """줄 안 `·` 구분자는 전부 dim — value(흰색) 혼입 금지.
    [2026-10-09] asr `· 48kHz`는 dim인데 v/a 경계 `· `만 value라 한 줄에
    두 색이 섞였다 (drc 라인 실측)."""
    spans = format_analysis_card_spans([_v("398")], [_a("251")])
    dots = [(t, r) for t, r in spans if t.strip() == "·"]
    assert dots, spans
    # ID 그룹 내부 `·`(format_id 분홍)는 제외 — 단독 구분자만 본다.
    bare = [(t, r) for t, r in dots if r != "format_id"]
    assert bare, spans
    assert all(r == "dim" for _, r in bare), dots


def test_card_roles_cover_design():
    """E4 역할 — lead(불릿·해상도)·dim(코덱)·format_id(ID).
    [2026-10-09] 종류별 역할: VOD=accent, SHORTS/LIVE/Playlist 전용,
    CLIP/AUDIO=subtle. VOD 카드에는 subtle 토큰이 없다."""
    from minint.ui.theme import LOG_COLOR_KIND_PLAYLIST
    spans = format_analysis_card_spans([_v("398")], [_a("251")])
    roles = {r for _t, r in spans}
    assert {"accent", "lead", "dim", "format_id"} <= roles, roles
    assert "subtle" not in roles, roles
    cspans = format_analysis_card_spans([_v("398")], [_a("251")], media_kind="AUDIO")
    assert "subtle" in {r for _t, r in cspans}, cspans
    assert LOG_COLOR_KIND_PLAYLIST.upper() == "#B4A7FF"


def test_card_role_colors():
    """E4 컬러맵 — 역할별 테마색 투영."""
    from minint.ui.log_console import _spans_to_segments
    from minint.ui.theme import (
        LOG_COLOR_CARD_ACCENT,
        LOG_COLOR_CARD_DIM,
        LOG_COLOR_CARD_LEAD,
        LOG_COLOR_CARD_SUBTLE,
        LOG_COLOR_FORMAT_ID,
    )

    spans = format_analysis_card_spans([_v("398")], [_a("251")])
    segs = _spans_to_segments(spans)
    by_color: dict = {}
    for t, c in segs:
        by_color.setdefault(c, []).append(t)
    assert by_color.get(LOG_COLOR_CARD_ACCENT) == ["VOD  "]  # 종류만 파랑
    assert by_color.get(LOG_COLOR_CARD_LEAD) == ["▪ ", "720p25   "]  # 리드 한 단위
    assert "398" in by_color.get(LOG_COLOR_FORMAT_ID, [])
    assert "251" in by_color.get(LOG_COLOR_FORMAT_ID, [])
    assert by_color.get(LOG_COLOR_CARD_SUBTLE) is None  # VOD 카드에 subtle 없음
    assert any("H264" in t for t in by_color.get(LOG_COLOR_CARD_DIM, []))


def test_render_mapping_lavenders_hyphen_id():
    """실제 렌더 매핑이 `251-0`을 강조색으로 — 문자열 역파싱 없이 (C 정정)."""
    from minint.ui.log_console import _spans_to_segments
    from minint.ui.theme import LOG_COLOR_FORMAT_ID

    spans = format_analysis_card_spans([_v("398")], [_a("251-0")])
    segs = _spans_to_segments(spans)
    assert "".join(t for t, _c in segs) == format_analysis_card(
        [_v("398")], [_a("251-0")]
    )
    lav = [t for t, c in segs if c == LOG_COLOR_FORMAT_ID]
    assert "251-0" in lav and "398" in lav, f"강조 누락: {segs}"


def test_line_segments_prefers_spans_over_text():
    """`_line_segments`가 spans 있으면 텍스트 판정 없이 매핑만 한다."""
    from minint.ui.log_console import _line_segments
    from minint.ui.theme import LOG_COLOR_FORMAT_ID

    v, a = [_v("398")], [_a("251-0")]
    spans = format_analysis_card_spans(v, a)
    line = format_analysis_card(v, a)
    segs = _line_segments(line, False, False, None, spans)
    assert any(
        t == "251-0" and c == LOG_COLOR_FORMAT_ID for t, c in segs
    ), f"spans 매핑 미적용: {segs}"


def test_dim_suffix_keeps_hue():
    """`*_dim`은 동일 hue 톤다운 — 일괄 회색 덮기가 아니다."""
    from minint.ui.log_console import _spans_to_segments

    (plain,) = [c for _, c in _spans_to_segments([("x", "accent")])]
    (dimmed,) = [c for _, c in _spans_to_segments([("x", "accent_dim")])]
    assert dimmed != plain
    pr, pg, pb = (int(plain[i:i + 2], 16) for i in (1, 3, 5))
    dr, dg, db = (int(dimmed[i:i + 2], 16) for i in (1, 3, 5))
    assert db > dr and db > dg, f"파랑 hue 상실: {dimmed}"  # 여전히 파랑 우세
    assert (dr + dg + db) < (pr + pg + pb), f"어두워지지 않음: {dimmed}"


def test_unchecked_entry_row_uses_dim_roles():
    """미선택행은 _dim 접미사 (마커 제외), 선택행은 그대로.
    전체선택 행([•] all)은 format_id(분홍) / format_id_dim으로 통일감 부여.
    """
    from minint.core.media import format_entry_table

    entries = [
        {"title": "t1", "kind": "video", "duration": 99, "url": "u1"},
        {"title": "t2", "kind": "video", "duration": 99, "url": "u2"},
    ]
    # 부분선택 (checked={0})
    _, _, spans = format_entry_table(entries, checked={0}, focus=1)
    all_roles = [r for _, r in spans[3]]
    on_roles = [r for _, r in spans[4]]
    off_roles = [r for _, r in spans[5]]
    assert "format_id_dim" in all_roles, all_roles  # 부분/미선택 시 톤다운
    assert not any(r.endswith("_dim") for r in on_roles), on_roles
    assert "check_dim" in off_roles and "value_dim" in off_roles, off_roles
    assert "pick_sel" in off_roles  # 포커스 마커 유지

    # 전체선택 (checked={0, 1})
    _, _, spans_full = format_entry_table(entries, checked={0, 1}, focus=0)
    full_all_roles = [r for _, r in spans_full[3]]
    assert "format_id" in full_all_roles, full_all_roles  # 전체선택 시 점등

