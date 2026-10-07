"""분석 카드 고정폭 — 분석별 최대폭 (실측 수정 3b).

[계약]
- 카드 열폭은 현재 분석의 `v_list`·`a_list` 전체에서 계산한다.
  같은 분석 내에서는 무엇을 골라도 열이 흔들리지 않는다.
- `HE-AAC v1`(8자)·`139-drc`(7자) 같은 실측치가 기존 상수
  (acodec 4 등)를 넘겨도, 폭이 따라가므로 요동이 없다.
- 기본값(폭 미지정)은 기존 상수와 동일 — 기존 테스트 불변.
"""

V_LIST = [
    {"id": "399", "format_id": "399", "height": 1080, "fps": 30,
     "vcodec": "av01", "tbr": 3200},
]
A_LIST = [
    {"id": "251", "format_id": "251", "acodec": "opus", "abr": 160,
     "asr": 48000},
    {"id": "139-drc", "format_id": "139-drc", "acodec": "mp4a.40.5",
     "abr": 48, "asr": 22050},
]


def _line(spans):
    return "".join(text for text, _role in spans)


def test_widths_cover_longest_codec_and_id():
    from minint.core.media import card_field_widths

    widths = card_field_widths(V_LIST, A_LIST)
    assert widths["acodec"] >= len("HE-AAC v1"), widths
    assert widths["ids"] >= len("(399·139-drc)"), widths


def test_kind_column_stable_across_selections():
    """OPUS 선택 ↔ HE-AAC 선택 — KIND 열 시작점이 같다."""
    from minint.core.media import card_field_widths, format_analysis_card_spans

    widths = card_field_widths(V_LIST, A_LIST)
    line_opus = _line(format_analysis_card_spans(
        V_LIST, A_LIST[:1], media_kind="SHORTS",
        availability="public", widths=widths,
    ))
    line_heaac = _line(format_analysis_card_spans(
        V_LIST, A_LIST[1:], media_kind="SHORTS",
        availability="public", widths=widths,
    ))
    assert "HE-AAC v1" in line_heaac
    assert line_opus.index("SHORTS") == line_heaac.index("SHORTS"), (
        f"\n{line_opus}\n{line_heaac}"
    )


def test_default_widths_unchanged():
    """폭 미지정 시 기존 상수 — 기존 테스트·호출부 불변."""
    from minint.core.media import format_analysis_card_spans

    line = _line(format_analysis_card_spans(V_LIST, A_LIST[:1]))
    assert "OPUS" in line


CHZZK_LIST = [
    {"id": "1080p/hdntl=exp=1791427164~acl=abc%2F*~data=hdntl~hmac=zzz",
     "format_id": "1080p/hdntl=exp=1791427164~acl=abc%2F*~data=hdntl~hmac=zzz",
     "height": 1080, "fps": 30, "vcodec": "avc", "tbr": 8400},
]


def test_short_display_id_rules():
    from minint.core.media import short_display_id

    assert short_display_id("1080p/hdntl=exp=1&mac=2") == "1080p"
    assert short_display_id("https://b01-x.example/glive/abc") == "https://b01-x.ex…"
    assert short_display_id("PD_1080P_1920_8000_192") == "PD_1080P_1920_8000_192"
    assert short_display_id("399") == "399"


def test_chzzk_long_id_card_stays_compact():
    """치지직 장문 ID — 카드에 원문이 통째로 나오지 않는다."""
    from minint.core.media import card_field_widths, format_analysis_card_spans

    widths = card_field_widths(CHZZK_LIST, [])
    line = _line(format_analysis_card_spans(
        CHZZK_LIST, [], media_kind="LIVE", widths=widths,
    ))
    assert "hdntl" not in line
    assert "(1080p)" in line


def test_base_format_id_strips_numeric_track_suffix():
    """`251-1`→`251` 표시 — 매칭용 풀 ID는 손대지 않는다 (U24)."""
    from minint.core.media import base_format_id, short_display_id

    assert base_format_id("251-1") == "251"
    assert base_format_id("251-20") == "251"
    assert base_format_id("251-drc") == "251-drc"
    assert base_format_id("251") == "251"
    assert base_format_id("PD_1080P_1920_8000_192") == "PD_1080P_1920_8000_192"
    assert base_format_id("hls-1080p") == "hls-1080p"
    assert short_display_id("251-0") == "251"
