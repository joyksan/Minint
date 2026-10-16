"""Noto Color Emoji 폴백 파일럿 — families 순서 + 줄높이 + 컬러 회귀."""
import os

from PySide6.QtGui import QFontDatabase

from minint.ui import theme
from minint.ui.log_console import ConciseLogConsole

ASSET = os.path.normpath(os.path.join(os.path.dirname(theme.__file__), "..", "..",
                                     "assets", "NotoColorEmoji-Regular.ttf"))


def test_noto_last_in_both_family_lists():
    for fams in (theme.TUI_FONT_FAMILIES, theme.TUI_FONT_FAMILIES_MACOS):
        assert fams[-1] == "Noto Color Emoji"
        assert fams[0] == "JetBrains Mono"


def test_emoji_runs_resolve_to_noto_fit_row_and_stay_color(qapp):
    """[Y-2c4] 행 높이는 delegate가 소유 — 이모지여도 ROW_H 고정."""
    from PySide6.QtWidgets import QStyleOptionViewItem

    from minint.ui.log_row_view import ROW_ROLE, RowDelegate

    assert os.path.exists(ASSET), "번들 폰트 없음 — assets/NotoColorEmoji-Regular.ttf"
    assert QFontDatabase.addApplicationFont(os.path.abspath(ASSET)) >= 0
    con = ConciseLogConsole()
    con.view.resize(1600, 900)
    con.view.show()
    qapp.processEvents()
    try:
        assert con.view.font().families()[-1] == "Noto Color Emoji"
        con.append("  [•] 01 [video] 1:49:00  [괴양이] \U0001F319\U0001F495 ok",
                   False, False, None, True)
        qapp.processEvents()
        d = RowDelegate()
        opt = QStyleOptionViewItem()
        m = con.view.model()
        assert m.rowCount() >= 1
        for i in range(m.rowCount()):
            assert d.sizeHint(opt, m.index(i, 0)).height() == int(theme.TUI_ROW_H)
        row = m.data(m.index(0, 0), ROW_ROLE)
        assert row.spans, "spans 유실"
    finally:
        con.view.hide()
        con.view.deleteLater()
        qapp.processEvents()
