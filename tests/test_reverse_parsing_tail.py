"""B8: 잔여 역파싱 제거 — 삭제·구조화·유지 판정."""


def test_dead_parsers_are_gone():
    """죽은 판정기 삭제 — import 자체가 실패해야 한다."""
    import minint.core.diagnostics.log_emitter_service as le
    import minint.pipeline.progress_emitter_service as pe
    import minint.pipeline.target_downloader.naming as nm
    import minint.ui.log_console as lc

    for mod, name in (
        (le, "is_tui_line"), (nm, "_is_youtube_live_url"),
        (pe, "_dl_spec"), (lc, "insert_after_ready"),
    ):
        assert not hasattr(mod, name), f"사망 코드 잔류: {name}"


def test_dedupe_uses_struct_keys():
    """ID만 다른 variant가 소실되지 않는다 (B-F5)."""
    from minint.core.client_opts import _dedupe_by_label

    fmts = [
        {"id": "hls-a", "height": 720, "tbr": 1000, "vcodec": "avc",
         "label": "720p · 1M"},
        {"id": "hls-b", "height": 720, "tbr": 1000, "vcodec": "avc",
         "label": "720p · 1M"},
    ]
    out = _dedupe_by_label(fmts)
    assert [f["id"] for f in out] == ["hls-a", "hls-b"], "실포맷 소실"


def test_channel_single_pass():
    """채널 판정이 1차로 통합됐다 (C-F11)."""
    from minint.core.content_type import detect_content_type

    assert detect_content_type("https://www.youtube.com/@ch") == "channel"
    assert detect_content_type("https://www.youtube.com/channel/UCx") == "channel"
    assert detect_content_type("https://www.youtube.com/watch?v=abcdefghijk") == "video"


def test_env_summary_single_source():
    """버전 요약이 단일 헬퍼에서 나온다 (C-F10)."""
    from minint.infra.provisioning.verdict import Gate
    from minint.infra.updater import summarize_env_versions

    results = [
        ("ytdlp", "OK", "2026.8.19 at /p", Gate.OK),
        ("ffmpeg", "OK", "7.1 at /p", Gate.OK),
    ]
    s = summarize_env_versions(results)
    assert "ytdlp 2026.8.19" in s and "ffmpeg 7.1" in s


def test_stamped_flag_plumbing():
    """event 경로는 미스탬프 확정으로 찍는다 (A-F7)."""
    from minint.ui import log_mirror as lm

    got = {}

    class T:
        _full_log_buf = None
        verbose_win = None

        def _mirror_full_log(self, line, is_status=False):
            got["line"] = line

    lm.mirror_full_log(T(), "[12:00:00] body", stamped=False)
    assert got["line"] == "[12:00:00] body"


def test_combo_hint_role(qapp):
    """힌트가 모델 역할로 보관된다 (A-F9)."""
    from PySide6.QtCore import Qt

    from minint.ui.dialogs.custom_combo import CustomComboBox, HintRole

    cb = CustomComboBox()
    cb.addItem("mkv  ·  all codecs")
    cb.setItemData(0, "all codecs", HintRole)
    assert cb.itemData(0, HintRole) == "all codecs"
    assert cb.itemData(0, Qt.ItemDataRole.UserRole) is None
