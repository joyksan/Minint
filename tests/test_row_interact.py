"""Y-2c3a 인터랙션 — zone 탑재·hit·호버 (Qt는 폰트 측정만)."""
from minint.core.task_model import DownloadTask, TaskState
from minint.ui.card_rows import card_to_rows
from minint.ui.row_interact import card_action_at, col_at, hit_zone, l4_row_of
from minint.ui.theme import get_tui_font


def _task():
    return DownloadTask(url="https://youtu.be/aaa111BBB22",
                        state=TaskState.READY)


def test_l4_row_carries_zones():
    rows = card_to_rows(_task())
    assert rows[3].zones
    assert all(not r.zones for r in rows[:3])
    assert [a for a, _s, _e in rows[3].zones][1:] == [
        "retry", "folder", "log", "copy", "options", "abort"]


def test_hit_zone_boundaries():
    zones = (("a", 12, 13), ("b", 16, 17))
    assert hit_zone(zones, 12) == "a"
    assert hit_zone(zones, 13) is None
    assert hit_zone(zones, 16) == "b"


def test_card_action_at(qapp):
    rows = card_to_rows(_task())
    l4 = rows[3]
    _a, s, _e = l4.zones[1]
    assert card_action_at(rows, 3, s) == "retry"
    assert card_action_at(rows, 3, 0) is None
    assert card_action_at(rows, 0, s) is None
    assert card_action_at(rows, 9, s) is None


def test_l4_row_of(qapp):
    rows = card_to_rows(_task()) + card_to_rows(_task())
    assert l4_row_of(rows, 0) == 3
    assert l4_row_of(rows, 5) == 7
    assert l4_row_of(rows, 9) is None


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
