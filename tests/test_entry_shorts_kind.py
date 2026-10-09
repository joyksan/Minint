"""ENTRY shorts 종류 — 탭 소속 승격 + 주황 역할 + 확정 단위."""
from minint.core.media import entry_confirm_unit, format_entry_table
from minint.pipeline.classifier_service import ItemClassifier
from minint.ui.log_console import _spans_to_segments
from minint.ui.theme import LOG_COLOR_KIND_SHORTS


def test_tab_kind_promotes_shorts_tab_members():
    e = {"ie_key": "Youtube", "url": "https://www.youtube.com/shorts/abc"}
    assert ItemClassifier.apply_tab_kind("video", "https://www.youtube.com/@nbuna/shorts") == "shorts"
    assert ItemClassifier.apply_tab_kind("video", "https://www.youtube.com/watch?v=x") == "video"
    assert ItemClassifier.apply_tab_kind("Playlist", "https://www.youtube.com/@nbuna/shorts") == "Playlist"
    assert ItemClassifier.apply_tab_kind("video", None) == "video"
    assert ItemClassifier.apply_tab_kind("video", "not a url") == "video"
    assert e and ItemClassifier.classify_entry_kind(e) == "video"  # 개별 추측 없음


def test_shorts_row_renders_orange_kind():
    lines, _, spans = format_entry_table(
        [{"title": "t", "kind": "shorts", "duration": None, "url": "u"}])
    assert any("[shorts]" in line for line in lines)
    flat = [(t, r) for sg in spans if sg for t, r in sg]
    assert ("[shorts] ", "kind_shorts") in flat
    orange = [t for t, c in _spans_to_segments(
        [s for sg in spans if sg for s in sg]) if c == LOG_COLOR_KIND_SHORTS]
    assert any("shorts" in t for t in orange)


def test_confirm_unit_per_kind():
    assert entry_confirm_unit({"video"}) == "videos selected"
    assert entry_confirm_unit({"shorts"}) == "shorts selected"
    assert entry_confirm_unit({"video", "Playlist"}) == "selected"
    assert entry_confirm_unit(set()) == "videos selected"
