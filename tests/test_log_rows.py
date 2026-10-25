"""Y-1 행 모델 — entry→rows 동치 + 스키마 고정 (Qt 불필요)."""
from minint.ui.log_rows import Row, card_id_of, entry_to_rows


def _entry(**kw):
    base = {"msg": "", "is_status": False, "is_error": False,
            "fg_color": None, "no_wrap": True, "component_id": None,
            "is_progress": False, "verbatim": False}
    base.update(kw)
    return base


def test_table_entry_rows():
    rows = entry_to_rows(
        _entry(msg="hdr\nrow0\nrow1\n\n", verbatim=True,
               row_ids=[0, 1, 2, None, None],
               component_id="pick_1"),
        first_key=10)
    assert [r.text for r in rows] == ["hdr", "row0", "row1", "", ""]
    assert [r.row_id for r in rows] == [0, 1, 2, None, None]
    assert all(r.verbatim for r in rows)
    assert [r.key for r in rows] == [10, 11, 12, 13, 14]
    assert rows[0].component_id == "pick_1" and rows[0].live is False


def test_row_ids_mismatch_dropped():
    rows = entry_to_rows(_entry(msg="a\nb", row_ids=[0]))
    assert [r.row_id for r in rows] == [None, None]


def test_separator_row():
    rows = entry_to_rows({"is_separator": True}, first_key=3)
    assert rows == [Row(text="", sep=True, key=3, group=3)]


def test_card_id_parse():
    assert card_id_of("card_abc#l2") == "task:abc"
    assert card_id_of("card_batch_x9#l1") == "batch:x9"
    assert card_id_of("dl_progress") is None
    assert card_id_of(None) is None


def test_progress_row_live():
    rows = entry_to_rows(_entry(msg="bar 15%", component_id="dl_progress",
                                is_progress=True))
    assert len(rows) == 1
    assert rows[0].live is True
    assert rows[0].card_id is None


def test_verbatim_selected_row_mint():
    from minint.ui.theme import LOG_COLOR_ACCENT

    rows = entry_to_rows(_entry(msg="> sel", verbatim=True))
    assert rows[0].spans == (("> sel", LOG_COLOR_ACCENT),)


def test_error_spans_keep_tag():
    from minint.ui.log_render import _line_segments

    line = "YOUTUBE   │ boom"
    e = _entry(msg=line, is_error=True,
               spans=[("YOUTUBE   ", "tag_youtube"), ("│ boom", "value")])
    rows = entry_to_rows(e)
    assert rows[0].spans == tuple(_line_segments(
        line, True, False, None, e["spans"]))


def test_media_ref_kept():
    rows = entry_to_rows(_entry(msg="done", media_ref="/tmp/x.mp4"))
    assert rows[0].media_ref == "/tmp/x.mp4"


def test_row_carries_entry_meta():
    """엔트리 메타가 행에 실린다 — `_buffer` 없이 재빌드하기 위한 전제."""
    rows = entry_to_rows(
        {"msg": "x", "is_error": True, "fg_color": "#123456",
         "no_wrap": True, "component_id": "c"},
        first_key=7,
    )
    r = rows[0]
    assert (r.error, r.fg_color, r.no_wrap, r.group) == (True, "#123456", True, 7)
