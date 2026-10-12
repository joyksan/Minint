"""S-1 파일명 살균 — 외부 메타데이터 경로 탈출 차단."""
from minint.pipeline.target_downloader.naming import (
    _chzzk_filename,
    playlist_folder_name,
    sanitize_path_part,
)


def test_traversal_neutralized():
    assert sanitize_path_part("../../etc/x") == "etc_x"
    assert sanitize_path_part("..") == "untitled"
    assert sanitize_path_part("...") == "untitled"
    assert sanitize_path_part("a/b\\c:d") == "a_b_c_d"
    assert sanitize_path_part("a\x00b") == "a_b"
    assert sanitize_path_part(" . ") == "untitled"


def test_normal_titles_untouched():
    assert sanitize_path_part("한서린 asmr") == "한서린 asmr"
    assert sanitize_path_part("video [abc123]") == "video [abc123]"


def test_folder_and_chzzk():
    assert playlist_folder_name("..") == "playlist"
    assert playlist_folder_name("a/b") == "a_b"
    name = _chzzk_filename(
        {"title": "t", "video_no": "1", "channel_name": "../../c",
         "date": "2026-10-11"},
        {}, {})
    assert ".." not in name and "/" not in name.replace(".mp4", "")
