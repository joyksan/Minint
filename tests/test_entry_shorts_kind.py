"""ENTRY shorts 종류 — 탭 소속 승격 + 주황 역할."""
from minint.core.media import format_entry_table
from minint.pipeline.classifier_service import ItemClassifier
from minint.ui.log_render import _spans_to_segments
from minint.ui.theme import LOG_COLOR_KIND_SHORTS


def test_tab_kind_promotes_shorts_tab_members():
    e = {"ie_key": "Youtube", "url": "https://www.youtube.com/shorts/abc"}
    assert ItemClassifier.apply_tab_kind("video", "https://www.youtube.com/@nbuna/shorts") == "shorts"
    assert ItemClassifier.apply_tab_kind("video", "https://www.youtube.com/watch?v=x") == "video"
    assert ItemClassifier.apply_tab_kind("Playlist", "https://www.youtube.com/@nbuna/shorts") == "Playlist"
    assert ItemClassifier.apply_tab_kind("video", None) == "video"
    assert ItemClassifier.apply_tab_kind("video", "not a url") == "video"
    assert ItemClassifier.normalize_container(e["url"], e) == "video"  # 개별 추측 없음


def test_shorts_row_renders_orange_kind():
    lines, _, spans = format_entry_table(
        [{"title": "t", "kind": "shorts", "duration": None, "url": "u"}])
    assert any("[SHORTS]" in line for line in lines)
    flat = [(t, r) for sg in spans if sg for t, r in sg]
    assert ("[SHORTS] ", "kind_shorts") in flat
    orange = [t for t, c in _spans_to_segments(
        [s for sg in spans if sg for s in sg]) if c == LOG_COLOR_KIND_SHORTS]
    assert any("SHORTS" in t for t in orange)


def test_entry_minibar_column_opt_in():
    """미니바 — progress 있을 때만 10폭 컬럼, join 계약 유지."""
    from minint.core.media_tables import format_entry_table

    entries = [
        {"title": "A", "kind": "video", "duration": 60, "url": "https://youtu.be/a1"},
        {"title": "B", "kind": "video", "duration": 120, "url": "https://youtu.be/b2"},
    ]
    plain, _, _ = format_entry_table(entries)
    prog = {"https://youtu.be/a1": (0.5, "run"),
            "https://youtu.be/b2": (0.0, "error")}
    lines, _, spans = format_entry_table(entries, progress=prog)
    assert len(lines) == len(plain)
    import re
    data = [i for i, ln in enumerate(lines) if re.search(r"\[[• ]\] \d\d ", ln)]
    assert len(data) == 2
    # 미니바 열 정렬 — 같은 컬럼에서 시작한다.
    cols = [lines[i].index("━") for i in data]
    assert cols[0] == cols[1]
    for i in data:
        assert "━" not in plain[i]
    for line, sp in zip(lines, spans):
        if sp is not None:
            assert "".join(t for t, _ in sp) == line
    assert "╸" in lines[data[0]]
    # progress 없으면 컬럼 없음 (기존 레이아웃 불변).
    assert "━" not in "".join(plain[4:])


def test_entry_minibar_failed_red_and_done_full():
    """실패 빨강·완료 만충 (문서 B)."""
    from minint.core.media_tables import format_entry_table

    entries = [{"title": "A", "kind": "video", "duration": 60,
                "url": "https://youtu.be/a1"}]
    _lines, _, spans = format_entry_table(
        entries, progress={"https://youtu.be/a1": (0.0, "error")})
    assert ("━" * 10, "error") in spans[4]
    _lines, _, spans = format_entry_table(
        entries, progress={"https://youtu.be/a1": (1.0, "")})
    assert ("━" * 10, "bar_filled") in spans[4]


def test_refresh_entry_minibar_overlap_and_churn(qapp):
    """ENTRY 미니바 — 겹침만 갱신, 동일 서명 스킵, 미오픈 False."""
    from types import SimpleNamespace

    from minint.core.task_model import DownloadTask, TaskState
    from minint.ui.components.format_picker_overlay import EntryPickerController
    from minint.ui.pick_controller import PickController

    entries = [{"title": "A", "kind": "video", "duration": 60,
                "url": "https://youtu.be/a1"}]
    ctrl = EntryPickerController(entries)
    rendered = []
    ctrl.render_to_console = lambda: rendered.append(True)
    win = SimpleNamespace(_format_picker_controller=ctrl)
    pc = PickController.__new__(PickController)
    pc.win = win
    m = DownloadTask(url="https://youtu.be/a1", task_id="m1")
    m.state = TaskState.DOWNLOADING
    m.update_progress(50.0)
    assert pc.refresh_entry_minibar(None, [m]) is True
    assert rendered == [True]
    assert pc.refresh_entry_minibar(None, [m]) is False  # 동일 서명 스킵
    assert rendered == [True]
    other = DownloadTask(url="https://youtu.be/zz", task_id="m9")
    assert pc.refresh_entry_minibar(None, [other]) is False  # 겹침 없음
    win2 = SimpleNamespace(_format_picker_controller=None)
    pc.win = win2
    assert pc.refresh_entry_minibar(None, [m]) is False  # 미오픈


def test_minibar_tick_bucket_skips_rerender(qapp):
    """5% 버킷 — 버킷 내 틱은 표 재조판 없음."""
    from types import SimpleNamespace

    from minint.core.task_model import DownloadTask, TaskState
    from minint.ui.components.format_picker_overlay import EntryPickerController
    from minint.ui.pick_controller import PickController

    entries = [{"title": "A", "kind": "video", "duration": 60,
                "url": "https://youtu.be/a1"}]
    ctrl = EntryPickerController(entries)
    rendered = []
    ctrl.render_to_console = lambda: rendered.append(True)
    win = SimpleNamespace(_format_picker_controller=ctrl)
    pc = PickController.__new__(PickController)
    pc.win = win
    m = DownloadTask(url="https://youtu.be/a1", task_id="m1")
    m.state = TaskState.DOWNLOADING
    m.update_progress(51.0)
    assert pc.refresh_entry_minibar(None, [m]) is True
    m.update_progress(52.0)
    assert pc.refresh_entry_minibar(None, [m]) is False
    assert rendered == [True]
    m.update_progress(58.0)
    assert pc.refresh_entry_minibar(None, [m]) is True
