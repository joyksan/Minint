"""ENTRY 고정-비활성 — 진행중 live·도달 불가는 보여주되 체크 불가."""
from minint.ui.pick_controller import _entry_is_disabled


def test_disabled_predicate():
    assert _entry_is_disabled({"url": "u", "live_state": "live"}) is True
    assert _entry_is_disabled({"url": "u", "live_state": "upcoming"}) is True
    assert _entry_is_disabled({"url": "u", "unreachable": True}) is True
    assert _entry_is_disabled({"url": "u", "live_state": "over"}) is False
    assert _entry_is_disabled({"url": "u", "live_state": "unknown"}) is False
    assert _entry_is_disabled({"url": "u"}) is False
    assert _entry_is_disabled({}) is False
    assert _entry_is_disabled(None) is False


def _ctrl(qapp, entries, checked=None):
    from minint.ui.components.format_picker_overlay import (
        EntryPickerController,
    )

    c = EntryPickerController(entries, checked=checked)
    qapp.processEvents()
    return c


def test_default_checked_excludes_disabled(qapp):
    c = _ctrl(qapp, [
        {"title": "a", "kind": "video", "url": "u1"},
        {"title": "b", "kind": "video", "url": "u2", "disabled": True},
        {"title": "c", "kind": "video", "url": "u3"},
    ])
    try:
        assert c.checked == {0, 2}
    finally:
        c.deleteLater()


def test_toggle_refuses_disabled(qapp):
    c = _ctrl(qapp, [
        {"title": "a", "kind": "video", "url": "u1"},
        {"title": "b", "kind": "video", "url": "u2", "disabled": True},
    ])
    try:
        c.toggle_index(1)
        assert c.checked == {0}
        c.toggle_index(0)
        assert c.checked == set()
        c.toggle_all()
        assert c.checked == {0}
        c.focus_index = 1
        c.on_right()
        assert c.checked == {0}
    finally:
        c.deleteLater()


def test_explicit_checked_filters_disabled(qapp):
    c = _ctrl(qapp, [
        {"title": "a", "kind": "video", "url": "u1"},
        {"title": "b", "kind": "video", "url": "u2", "disabled": True},
    ], checked=[0, 1])
    try:
        assert c.checked == {0}
    finally:
        c.deleteLater()


def test_display_kind_promotes_over_to_streamed():
    from minint.ui.pick_controller import _entry_display_kind

    assert _entry_display_kind(
        {"url": "u", "ie_key": "Youtube"}, "") == "video?"
    assert _entry_display_kind(
        {"url": "u", "ie_key": "Youtube", "live_state": "over"}, "") == "STREAMED"
    # live는 [LIVE] 텍스트 (T-19). upcoming은 kind 그대로.
    assert _entry_display_kind(
        {"url": "u", "ie_key": "Youtube", "live_state": "live"}, "") == "LIVE"
    assert _entry_display_kind(
        {"url": "https://www.youtube.com/playlist?list=x",
         "ie_key": "YoutubeTab"}, "") == "Playlist"


def test_display_kind_unverified_marker():
    from minint.ui.pick_controller import _entry_display_kind

    # 미검증 active행은 [video?] — 용기는 알되 존재·생방송·가용성은 모름.
    assert _entry_display_kind({"url": "u", "ie_key": "Youtube"}, "") == "video?"
    # 길이 있으면 검증된 것으로 본다.
    assert _entry_display_kind(
        {"url": "u", "ie_key": "Youtube", "duration": 60}, "") == "video"
    # probe 표식 있으면 검증된 것으로 본다.
    assert _entry_display_kind(
        {"url": "u", "ie_key": "Youtube",
         "live_state": "unknown"}, "") == "video"
    # 비활성행은 dim이 말하므로 ? 없음.
    assert _entry_display_kind(
        {"url": "u", "ie_key": "Youtube",
         "unreachable": True}, "") == "video"


def test_display_kind_ended_end():
    from minint.ui.pick_controller import _entry_display_kind

    assert _entry_display_kind(
        {"url": "u", "ie_key": "Youtube", "live_state": "ended"}, "") == "END"


def test_disabled_includes_ended():
    from minint.ui.pick_controller import _entry_is_disabled

    assert _entry_is_disabled({"url": "u", "live_state": "ended"}) is True


def test_display_kind_live_text():
    from minint.ui.pick_controller import _entry_display_kind

    assert _entry_display_kind(
        {"url": "u", "ie_key": "Youtube", "live_state": "live"}, "") == "LIVE"


def test_display_kind_terminal_texts():
    from minint.ui.pick_controller import _entry_display_kind

    assert _entry_display_kind(
        {"url": "u", "ie_key": "Youtube",
         "error_code": "private video"}, "") == "PRIVATE"
    assert _entry_display_kind(
        {"url": "u", "ie_key": "Youtube",
         "error_code": "unavailable"}, "") == "N/A"
    assert _entry_display_kind(
        {"url": "u", "ie_key": "Youtube",
         "error_code": "not found"}, "") == "N/A"
    # 플리행은 용기 유지.
    assert _entry_display_kind(
        {"url": "u", "ie_key": "YoutubeTab",
         "error_code": "unavailable"}, "") == "Playlist"
    assert _entry_display_kind(
        {"url": "u", "ie_key": "Youtube",
         "error_code": "download failed"}, "") == "video?"


def test_terminal_roles_dim():
    from minint.core.media import format_entry_table

    _, _, spans = format_entry_table(
        [{"title": "P", "kind": "PRIVATE", "url": "u1"},
         {"title": "N", "kind": "N/A", "url": "u2"}],
        checked=set(), focus=0)
    flat = [(t, r) for line in spans for (t, r) in (line or [])]
    assert any("[PRIVATE]" in t for (t, r) in flat), flat
    assert any("[N/A]" in t for (t, r) in flat), flat
    assert any(r == "subtle_dim" for _, r in flat)


def test_entry_title_id_only():
    from minint.ui.pick_controller import _entry_title

    assert _entry_title({"title": "실측", "url": "u"}) == "실측"
    assert _entry_title(
        {"title": "", "url": "https://www.youtube.com/watch?v=Rd78fHWs1j8"}
    ) == "Rd78fHWs1j8"
    assert _entry_title(
        {"title": "", "url": "https://youtu.be/abc12345678"}) == "abc12345678"
    assert _entry_title(
        {"title": "", "url": "https://chzzk.naver.com/video/12345678"}
    ) == "12345678"
    assert _entry_title(
        {"title": "",
         "url": "https://chzzk.naver.com/live/abcdef1234567890abcdef12"}
    ) == "https://chzzk.naver.com/live/abcdef1234567890abcdef12"
    assert _entry_title({}) == ""


def test_have_on_disk_predicate(tmp_path, monkeypatch):
    """HAVE — 아카이브 적중 + 온전품일 때만 True."""
    from types import SimpleNamespace

    import minint.core.download_archive as mod
    from minint.core.download_archive import DownloadArchive
    from minint.ui.pick_controller import _entry_have_on_disk

    url = "https://www.youtube.com/watch?v=Rd78fHWs1j8"
    arch = DownloadArchive(tmp_path / "a.db")
    monkeypatch.setattr(mod, "_default", arch)
    d = tmp_path / "dl"
    d.mkdir()
    win = SimpleNamespace(cfg={"download_path": str(d)})
    try:
        assert _entry_have_on_disk(win, url) is False  # 미기록
        arch.record(url)
        assert _entry_have_on_disk(win, url) is False  # 파일 없음
        (d / "t [Rd78fHWs1j8].mp4").write_bytes(b"x" * 8)
        assert _entry_have_on_disk(win, url) is True  # 온전품
        assert _entry_have_on_disk(win, "") is False
    finally:
        arch.close()


def test_have_badge_renders(tmp_path):
    """HAVE 뱃지가 행에 찍힌다 (최소 표시)."""
    from minint.core.media_tables import format_entry_table

    entries = [{"title": "A", "kind": "video", "duration": 60,
                "url": "https://youtu.be/a1", "badges": ["HAVE"]}]
    lines, _, _spans = format_entry_table(entries)
    assert "[HAVE]" in lines[4]
