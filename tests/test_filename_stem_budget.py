"""긴 제목 파일명 예산 — 바이트 상한·접미사 보존·초과 재시도 판정."""
import os

from minint.foundation.text_parser import _FILENAME_STEM_BUDGET, fit_filename_stem
from minint.pipeline.target_downloader.naming import _chzzk_filename


def test_fit_keeps_short_names():
    assert fit_filename_stem("title [abc123]") == "title [abc123]"


def test_fit_caps_cjk_by_bytes_without_splitting():
    stem = fit_filename_stem("가" * 120)
    raw = stem.encode("utf-8")
    assert len(raw) <= _FILENAME_STEM_BUDGET
    assert raw.decode("utf-8") == stem  # 깨진 문자 없음
    assert not stem.endswith((" ", "."))


def test_fit_empty_falls_back():
    assert fit_filename_stem("") == "untitled"


def test_chzzk_long_title_keeps_suffix_within_budget():
    out = _chzzk_filename(
        {"title": "나" * 120, "clip_id": "QjdM4sivJh", "channel_name": "ch"},
        {"height": 720},
        {"filename_prefix": "uploader", "filename_suffix": "id_res"},
    )
    assert out.endswith("[QjdM4sivJh] [720p].mp4")
    stem, _ = os.path.splitext(out)
    assert len(stem.encode("utf-8")) <= _FILENAME_STEM_BUDGET


def test_is_name_too_long():
    from minint.pipeline.target_downloader.youtube_vod import _is_name_too_long

    assert _is_name_too_long(OSError(36, "File name too long"))
    assert _is_name_too_long(OSError(63, "File name too long"))
    assert _is_name_too_long(RuntimeError("ERROR: File name too long"))
    assert not _is_name_too_long(ValueError("no video formats found"))


def test_live_basename_caps_title_only():
    from minint.pipeline.live_recorder_handler import _cap_live_basename

    base = _cap_live_basename(
        "[ch] %(title)s [abc123].mp4", {"title": "다" * 120, "id": "abc123"}
    )
    assert base.endswith("[abc123].mp4")
    stem, _ = os.path.splitext(base)
    assert len(stem.encode("utf-8")) <= _FILENAME_STEM_BUDGET
