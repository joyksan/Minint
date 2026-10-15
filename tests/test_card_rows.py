"""Y-2b 4줄 카드 — 구조·합치·zone (Qt 불필요)."""
from minint.core.task_model import DownloadTask, TaskState
from minint.ui.card_rows import batch_to_rows, bl4_zones, card_to_rows, l4_zones
from minint.ui.task_card_batch import batch_visual_state


def _task(state=TaskState.READY, **kw):
    t = DownloadTask(url="https://youtu.be/aaa111BBB22", state=state)
    for k, v in kw.items():
        setattr(t, k, v)
    return t


def test_four_rows_backbone():
    rows = card_to_rows(_task())
    assert len(rows) == 4
    assert [r.key for r in rows] == [0, 1, 2, 3]
    assert all(r.card_id and r.card_id.startswith("task:") for r in rows)
    assert [r.component_id for r in rows] == [
        rows[0].component_id.replace("#l1", "#l1"),
        rows[0].component_id.replace("#l1", "#l2"),
        rows[0].component_id.replace("#l1", "#l3"),
        rows[0].component_id.replace("#l1", "#l4"),
    ]


def test_l3_id_first_and_join():
    rows = card_to_rows(_task(TaskState.DOWNLOADING, progress_pct=50.0))
    l3 = rows[2]
    text = "".join(t for t, _r in l3.spans)
    assert text == l3.text, "합치 불일치"
    body = l3.text
    i_id = body.index("[aaa111BBB22]")
    assert "50" in body[:i_id] or "━" in body[:i_id], "바가 id 앞에"
    assert "downloading" in body[i_id:] or "%" in body, body


def test_l4_primary_glyph_and_zones():
    rows = card_to_rows(_task())
    l4 = rows[3]
    text = "".join(t for t, _r in l4.spans)
    assert text == l4.text
    assert text.strip().startswith("> | R | / | L | C |"), text
    zones = l4_zones(_task())
    from minint.ui.task_card_text import toggle_action

    assert [a for a, _s, _e in zones] == [
        toggle_action(TaskState.READY), "retry", "folder", "log", "copy", "options", "abort"]
    assert len(zones) == 7
    # zone이 실제 글리프를 가리킨다 (끝은 분리자 흡수분).
    for _a, s, e in zones:
        assert l4.text[s:s + 1].strip() in (">", "R", "/", "L", "C", "O", "X", "P", "S", "E")


def test_l4_pick_open_swaps_o_to_s():
    rows = card_to_rows(_task(), pick_open=True)
    assert "| S |" in rows[3].text


def test_failed_l3_no_buttons():
    rows = card_to_rows(_task(TaskState.FAILED))
    l3 = rows[2]
    assert "".join(t for t, _r in l3.spans) == l3.text
    assert "[aaa111BBB22]" in l3.text


def _batch():
    from minint.control.task_manager import TaskManager

    tm = TaskManager()
    bid = tm.create_batch(
        [], title="PL", source_url="https://youtu.be/aaa111BBB22",
        kind="playlist", platform="YOUTUBE",
        entries=[{"title": "V1", "url": "https://youtu.be/aaa111BBB22"}],
        expanded={}, selected=[])
    return tm.get_batch(bid)


def test_batch_four_rows():
    b = _batch()
    rows = batch_to_rows(b, [])
    assert len(rows) == 4
    assert all(r.card_id == f"batch:{b.batch_id}" for r in rows)
    assert [r.component_id for r in rows] == [
        f"card_batch_{b.batch_id}#l{n}" for n in (1, 2, 3, 4)]
    for r in rows:
        assert "".join(t for t, _s in r.spans) == r.text, r.text
    l4 = rows[3]
    assert l4.text.strip().startswith("> | R | / | L | C |"), l4.text
    zones = bl4_zones(batch_visual_state([]))
    assert [a for a, _s, _e in zones][1:] == [
        "retry", "folder", "log", "copy", "select", "abort"]
