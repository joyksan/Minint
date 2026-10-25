"""Y-2c3a 인터랙션 — zone 경계·컬럼 매핑 계약."""
from minint.ui.row_interact import col_at, hit_zone
from minint.ui.theme import get_tui_font


def test_hit_zone_boundaries():
    zones = (("a", 12, 13), ("b", 16, 17))
    assert hit_zone(zones, 12) == "a"
    assert hit_zone(zones, 13) is None
    assert hit_zone(zones, 16) == "b"


def test_col_at_cjk(qapp):
    font = get_tui_font()
    from minint.ui.row_interact import char_width_of

    cw = char_width_of(font)
    assert cw > 0
    assert col_at("ab", cw, 0.4 * cw) == 0
    assert col_at("ab", cw, 0.6 * cw) == 1
    # CJK 2폭 — 같은 픽셀에 절반 컬럼.
    assert col_at("가나", cw, 1.5 * cw) == 1
    assert col_at("가나", cw, 3.5 * cw) == 2


def test_col_at_px_measures_glyphs(qapp):
    """px 매핑 — 구분자 `|` 위는 정확히 해당 컬럼 (중립)."""
    from minint.ui.row_interact import col_at_px, hit_zone

    font = get_tui_font()
    fm = __import__("PySide6.QtGui", fromlist=["QFontMetrics"]).QFontMetrics(font)
    row = "            > | R | X"
    zones = (("go", 12, 14), ("retry", 15, 17), ("abort", 20, 22))
    w = fm.horizontalAdvance
    # `>` 획 가운데 → go.
    mid_go = sum(fm.horizontalAdvance(c) for c in row[:12]) + w(">") / 2
    assert hit_zone(zones, col_at_px(row, fm, mid_go)) == "go"
    # `|` 위 → 어느 zone도 아님.
    pipe_x = sum(fm.horizontalAdvance(c) for c in row[:14]) + fm.horizontalAdvance("|") / 2
    assert hit_zone(zones, col_at_px(row, fm, pipe_x)) is None
    # 공백 → 앞 슬롯.
    sp_x = sum(fm.horizontalAdvance(c) for c in row[:13]) + w(" ") / 2
    assert hit_zone(zones, col_at_px(row, fm, sp_x)) == "go"
